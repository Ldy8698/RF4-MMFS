package gameserver

import (
	"encoding/binary"
	"math"
	"strings"
	"time"

	"rf4server/internal/proto"
)

type fatigueSample struct {
	at        time.Time
	gear      int64
	load      float64
	telemetry bool
	// These two flags must come from an independently verified native producer.
	payingLine, nativeHeat bool
	heat                   float64
}

type fatigueSpan struct {
	start, end time.Time
	c          bool
}

type fatiguePolicy struct {
	last           fatigueSample
	spans          []fatigueSpan
	lock, friction float64
	cUnlocked      bool
	window         time.Duration
	mode           string
	multiplier     float64
}

func (p *fatiguePolicy) sample(s fatigueSample) {
	if math.IsNaN(s.load) || math.IsInf(s.load, 0) || s.load < 0 || s.load > 2 ||
		s.gear < 0 || s.gear > 29 {
		*p = fatiguePolicy{window: p.window, cUnlocked: p.cUnlocked}
		return
	}
	old := p.last
	elapsed := s.at.Sub(old.at)
	if elapsed <= 0 || elapsed > 3*time.Second {
		*p = fatiguePolicy{window: p.window, cUnlocked: p.cUnlocked}
	}
	p.last = s
	p.mode, p.multiplier = "NORMAL", 1
	if elapsed <= 0 || elapsed > 3*time.Second || !s.telemetry {
		if !s.telemetry {
			*p = fatiguePolicy{window: p.window, cUnlocked: p.cUnlocked}
		}
		return
	}
	dt := elapsed.Seconds()
	lock := s.gear == 29
	held := lock && old.gear == 29 && old.telemetry && s.load >= .75 && old.load >= .75
	high := held && s.load >= .90 && old.load >= .90
	window := p.window
	if window <= 0 {
		window = 12 * time.Second
	}
	cutoff := s.at.Add(-window)
	var b, c time.Duration
	n := 0
	for _, span := range p.spans {
		if !span.end.After(cutoff) {
			continue
		}
		p.spans[n] = span
		n++
		duration := span.end.Sub(maxTime(span.start, cutoff))
		b += duration
		if span.c {
			c += duration
		}
	}
	p.spans = p.spans[:n]
	if held {
		if len(p.spans) >= 256 {
			*p = fatiguePolicy{window: p.window, cUnlocked: p.cUnlocked}
			return
		}
		challenge := !p.cUnlocked && high && p.lock == 3
		p.spans = append(p.spans, fatigueSpan{old.at, s.at, challenge})
		duration := s.at.Sub(maxTime(old.at, cutoff))
		b += duration
		if challenge {
			c += duration
		}
	}
	switch {
	case p.cUnlocked && high && p.lock >= 3:
		p.lock = math.Min(5, p.lock+.8*dt)
	case held && b >= 2*time.Second && p.lock <= 3:
		p.lock = math.Min(3, p.lock+.8*dt)
	default:
		p.lock = math.Max(0, p.lock-.35*dt)
	}
	if c >= 5*time.Second {
		p.cUnlocked = true
	}
	if !lock && s.gear >= 24 && s.payingLine && old.payingLine &&
		s.nativeHeat && old.nativeHeat && s.heat >= .35 && s.heat <= 1 && old.heat >= .35 && old.heat <= 1 && s.load >= .30 {
		cap := 1.0
		if s.heat >= .75 && s.load >= .70 {
			cap = 2.5
		}
		p.friction = math.Min(cap, p.friction+.6*dt)
	} else {
		p.friction = 0
	}
	switch {
	case p.lock > 0 && p.lock >= p.friction:
		p.mode = "LOCK_B"
		if p.lock > 3 {
			p.mode = "LOCK_C"
		}
		p.multiplier = 1 + p.lock
	case p.friction > 0:
		p.mode = "FRICTION_A"
		if p.friction > 1 {
			p.mode = "FRICTION_B"
		}
		p.multiplier = 1 + p.friction
	}
}

func maxTime(a, b time.Time) time.Time {
	if a.After(b) {
		return a
	}
	return b
}

// The fatigue controller consumes the native f6 average of per-sample load
// ratios. A quotient of separately averaged forces is not equivalent to f6.
// Other DTO measurements are outside the lock-qualification contract.
func readLocalLockTelemetry(ctx *Ctx, rodGUID string) (ratio, limit float64, reason string) {
	if !ctx.DecodeOK {
		return 0, 0, "14_8_DECODE_FAILED"
	}
	if len(ctx.Body) != 138 || ctx.Tree.ArgCount() != 3 {
		return 0, 0, "14_8_ENVELOPE_LAYOUT"
	}
	rod, snapshot, tail := ctx.Tree.ArgItem(0), ctx.Tree.ArgItem(1), ctx.Tree.ArgItem(2)
	if rod == nil || rod.Kind != proto.KindGuid || !strings.EqualFold(rod.Hex, rodGUID) {
		return 0, 0, "14_8_ROD_MISMATCH"
	}
	if snapshot == nil || snapshot.Kind != proto.KindObj || snapshot.Class != "cdhlhfejmai" ||
		snapshot.FieldCount() != 25 || tail == nil || tail.Kind != proto.KindU32 {
		return 0, 0, "14_8_DTO_LAYOUT"
	}
	for field := 5; field <= 6; field++ {
		offset := 29 + 4*field
		raw := binary.LittleEndian.Uint32(ctx.Body[offset : offset+4])
		decoded := snapshot.Field(field)
		// Some schema tables represent a 32-bit float as a U32 bit slot.
		if decoded.Op == "FLOAT" && math.Float32bits(decoded.F32()) == raw {
			continue
		}
		if decoded.Op != "U32" || decoded.Num == nil || *decoded.Num != uint64(raw) {
			return 0, 0, "14_8_FIELD_LAYOUT"
		}
	}
	limit, ok := fishRigLimitFromLoad(ctx.Body)
	if !ok {
		return 0, 0, "14_8_INVALID_WEAKEST_LIMIT"
	}
	ratio = float64(math.Float32frombits(binary.LittleEndian.Uint32(ctx.Body[53:57])))
	if math.IsNaN(ratio) || math.IsInf(ratio, 0) || ratio < 0 || ratio > 2 {
		return 0, 0, "14_8_INVALID_TENSION_RATIO"
	}
	return ratio, limit, "14_8_READY"
}

type dynamicFatigue struct {
	policy          fatiguePolicy
	owner           *Session
	fish, rod, reel string
	cast            uint64
	gearRevision    uint64
	limit           float64
	inputStatus     string
}

func (f *dynamicFatigue) record(ctx *Ctx, st *FishState, w fightReelWear, now time.Time, valid bool, window time.Duration) {
	if !valid || ctx.Sess.Closed() {
		*f = dynamicFatigue{inputStatus: "14_8_FIGHT_NOT_HELD"}
		return
	}
	if f.owner != ctx.Sess || f.fish != w.fishGUID || f.rod != w.rodGUID || f.reel != w.reelGUID || f.cast != st.castGeneration {
		*f = dynamicFatigue{owner: ctx.Sess, fish: w.fishGUID, rod: w.rodGUID, reel: w.reelGUID, cast: st.castGeneration, policy: fatiguePolicy{window: window}}
	}
	ratio, limit, reason := readLocalLockTelemetry(ctx, w.rodGUID)
	previous := f.inputStatus
	f.inputStatus = reason
	if reason != "14_8_READY" {
		f.policy = fatiguePolicy{window: window, cUnlocked: f.policy.cUnlocked}
	} else {
		f.limit = limit
		f.policy.sample(fatigueSample{at: now, gear: w.setting, load: ratio, telemetry: true})
	}
	if reason != previous {
		ctx.Log.Info("fatigue.14_8", "reason", reason, "body_len", len(ctx.Body), "cast", f.cast,
			"rod", shortGUID(f.rod), "gear", w.setting)
	}
}

func (f *dynamicFatigue) directive(st *FishState, sess *Session, d *fatigueDirective, now time.Time) {
	if f.owner != sess || f.cast != st.castGeneration || st.Pending == nil || st.Pending.FishGUID != f.fish ||
		st.GearGuid != f.rod || st.reelWear.reelGUID != f.reel {
		if f.inputStatus != "" && f.owner == nil {
			d.LocalLockStatus = f.inputStatus
		}
		return
	}
	d.Fish, d.Rod, d.Reel, d.Cast = f.fish, f.rod, f.reel, f.cast
	d.LocalLockStatus = f.inputStatus
	ms := f.policy.last.at.Add(3 * time.Second).Sub(now).Milliseconds()
	if ms <= 0 {
		if d.LocalLockStatus == "14_8_READY" {
			d.LocalLockStatus = "14_8_STALE"
		}
		return
	}
	last := f.policy.last
	if last.telemetry && last.gear >= -1 && last.gear <= 29 {
		d.LocalLock = &localLockInput{Gear: last.gear, Ratio: last.load, TimeMS: last.at.UnixMilli(),
			ValidMS: ms, WindowMS: f.policy.window.Milliseconds(), RigLimit: f.limit, GearRevision: f.gearRevision}
	}
	if f.policy.multiplier > 1 {
		d.Mode, d.Requested, d.Milliseconds = f.policy.mode, f.policy.multiplier, ms
	}
	d.Observed = st.fatigueObserved
}

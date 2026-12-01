package gameserver

import (
	"encoding/json"
	"io"
	"math"
	"net/http"
	"os"
	"time"
)

type nativeWearEvent struct {
	Version         int                `json:"version"`
	Fish            string             `json:"fish"`
	Rod             string             `json:"rod"`
	Reel            string             `json:"reel"`
	Cast            uint64             `json:"cast"`
	FeedSequence    uint64             `json:"feed_sequence"`
	Sequence        uint64             `json:"sequence"`
	SampleMS        int64              `json:"sample_ms"`
	GearRevision    uint64             `json:"gear_revision"`
	Gear            int                `json:"gear"`
	Ratio           float64            `json:"ratio"`
	Mode            string             `json:"mode"`
	Profile         string             `json:"profile"`
	Pressure        uint64             `json:"pressure_generation,omitempty"`
	Heat            float64            `json:"heat_h,omitempty"`
	Benefit         *nativeLockBenefit `json:"lock_benefit,omitempty"`
	FatigueCapped   bool               `json:"fatigue_capped,omitempty"`
	PerfectAttempt  uint64             `json:"perfect_attempt,omitempty"`
	PerfectRule     string             `json:"perfect_rule,omitempty"`
	ThermalRevision *uint64            `json:"thermal_revision,omitempty"`
	Temperature     *float64           `json:"temperature,omitempty"`
}

// Evidence from the previous lock grant on the same native Fish. Matched
// includes eligible target calls that ran at 1x; only writes earned a bonus.
type nativeLockBenefit struct {
	Multiplier    float64 `json:"multiplier"`
	Baseline      float64 `json:"baseline"`
	Millis        int64   `json:"millis"`
	Writes        uint64  `json:"writes"`
	Matched       uint64  `json:"matched"`
	PerfectWrites uint64  `json:"perfect_writes,omitempty"`
}

func (b *nativeLockBenefit) valid(cap float64) bool {
	return b == nil || (b.Multiplier > 1 && b.Multiplier <= cap && b.Baseline >= 1 && b.Baseline <= 3.5 &&
		b.Millis > 0 && b.Millis <= 350 && b.Writes > 0 && b.Writes <= b.Matched)
}

type nativeWearLease struct {
	owner         *Session
	event         nativeWearEvent
	at            time.Time
	finalProgress finalWearProgress
}

const perfectStackRule = "STACK_20"

func (e nativeWearEvent) perfectPeakCap() float64 {
	if e.Version == 5 && e.Profile == lockBCV24R2Profile {
		if e.PerfectRule == perfectStackRule {
			return 32.767
		}
		return 12
	}
	return 10
}

func (e nativeWearEvent) perfectReleaseLoad() float64 {
	if e.Version == 5 && e.Profile == lockBCV24R2Profile {
		return .55
	}
	return .75
}

func (e nativeWearEvent) valid() bool {
	v24 := e.Version == 5 && isLockBCV24Profile(e.Profile)
	if e.PerfectRule != "" && (!v24 || e.Profile != lockBCV24R2Profile || e.PerfectRule != perfectStackRule) {
		return false
	}
	v23 := v24 || e.Version == 4 && e.Profile == lockBCV23Profile
	v2 := v23 || e.Version == 3 && e.Profile == lockBCV2Profile
	if (!v2 && ((e.Version != 1 && e.Version != 2) || e.Profile != "FORMAL" || e.Pressure != 0 || e.FatigueCapped)) ||
		(v2 && e.Pressure == 0) || e.Sequence == 0 ||
		e.FeedSequence == 0 || e.SampleMS < 0 || e.Gear < 0 || e.Gear > 29 ||
		!(e.Ratio >= 0 && e.Ratio <= 2) || !(e.Heat >= 0 && e.Heat <= 1) {
		return false
	}
	if (e.ThermalRevision != nil || e.Temperature != nil) && (!v24 || !e.thermalProofValid()) {
		return false
	}
	if !v24 && !e.isLock() && e.Benefit != nil {
		return false
	}
	if e.Mode != "LOCK_PERFECT" && (e.PerfectAttempt != 0 || (!v24 && e.Benefit != nil && e.Benefit.PerfectWrites != 0)) {
		return false
	}
	if v24 {
		// V2.4 attaches a receipt for the grant published by the previous
		// endpoint, even if this endpoint enters a different stage.
		if b := e.Benefit; b != nil {
			if !b.valid(e.perfectPeakCap()) || e.Gear != 29 || e.FatigueCapped ||
				(b.Multiplier > 10 && b.PerfectWrites != b.Writes) {
				return false
			}
		}
		e.Benefit = nil
	}
	switch e.Mode {
	case "NORMAL":
		return true
	case "FRICTION_A":
		return e.Gear < 29
	case "FRICTION_B":
		return e.Version >= 2 && e.Gear < 29 && e.Heat > .75
	case "LOCK_B":
		return !e.FatigueCapped && e.Gear == 29 && ((v2 && e.Ratio >= .40 && e.Benefit.valid(3.2)) ||
			(e.Version == 2 && e.Ratio >= .75 && e.Benefit.valid(6)))
	case "LOCK_C":
		return !e.FatigueCapped && e.Gear == 29 && ((v2 && e.Ratio >= .55 && e.Benefit.valid(7)) ||
			(e.Version == 2 && e.Ratio >= .90 && e.Benefit.valid(6)))
	case "LOCK_PERFECT":
		if v24 {
			return !e.FatigueCapped && e.Gear == 29 && e.Ratio >= e.perfectReleaseLoad() && e.PerfectAttempt > 0
		}
		return v23 && !e.FatigueCapped && e.Gear == 29 && e.Ratio >= .55 && e.PerfectAttempt > 0 &&
			e.Benefit.valid(10) && (e.Benefit == nil || e.Benefit.PerfectWrites == e.Benefit.Writes)
	default:
		return false
	}
}

func (e nativeWearEvent) acceptsReceipt(b *nativeLockBenefit, endpoint nativeWearEvent) bool {
	load := min(e.Ratio, endpoint.Ratio)
	switch e.Mode {
	case "LOCK_B":
		return load >= .40 && b.PerfectWrites == 0 && b.valid(3.2)
	case "LOCK_C":
		return load >= .55 && b.PerfectWrites == 0 && b.valid(7)
	case "LOCK_PERFECT":
		floor := e.perfectReleaseLoad()
		peak := e.perfectPeakCap()
		if e.Profile != lockBCV24R2Profile {
			peak = 8 + (peak-8)*min(1., max(0., (e.Ratio-floor)/(.90-floor)))
		}
		return load >= floor && e.PerfectAttempt > 0 && e.PerfectRule == endpoint.PerfectRule &&
			b.PerfectWrites == b.Writes && b.valid(peak)
	default:
		return false
	}
}

func (e nativeWearEvent) isLock() bool {
	return e.Mode == "LOCK_B" || e.Mode == "LOCK_C" || e.Mode == "LOCK_PERFECT"
}

func (e nativeWearEvent) sameScope(old nativeWearEvent) bool {
	return e.Fish == old.Fish && e.Rod == old.Rod && e.Reel == old.Reel && e.Cast == old.Cast
}

// addNativeWearLocked uses adjacent measured endpoints. Loss of data, mode
// changes, or native gear changes cannot add time retroactively.
func (s *Server) addNativeWearLocked(st *FishState, sess *Session, event nativeWearEvent, now time.Time) bool {
	old := st.wearNative
	if old.owner == sess && old.event.sameScope(event) && (event.Sequence <= old.event.Sequence || event.SampleMS <= old.event.SampleMS ||
		event.Pressure < old.event.Pressure) {
		return false
	}
	cap := st.wearFatigueCap
	if cap.owner == sess && cap.event.Fish == event.Fish && cap.event.Cast == event.Cast && event.isLock() {
		return false
	}
	if event.FatigueCapped {
		st.wearFatigueCap = nativeWearLease{owner: sess, event: event}
	}
	st.wearNative = nativeWearLease{owner: sess, event: event, at: now}
	if old.owner != sess || !old.event.sameScope(event) ||
		old.event.Gear != event.Gear || old.event.GearRevision != event.GearRevision ||
		old.event.Version != event.Version || old.event.Pressure != event.Pressure {
		return true
	}
	if s.finalNativeWear != nil {
		s.applyFinalNativeInterval(st, old, event, now)
		return true
	}
	mode := event.Mode
	intervalReceipt := event.Version == 5 && event.Benefit != nil
	if intervalReceipt {
		if event.Sequence-old.event.Sequence != 1 || !old.event.acceptsReceipt(event.Benefit, event) {
			return true
		}
		mode = old.event.Mode
	} else if old.event.Mode != mode || old.event.PerfectAttempt != event.PerfectAttempt || mode == "NORMAL" {
		return true
	}
	gap := event.SampleMS - old.event.SampleMS
	receipt := now.Sub(old.at)
	if gap <= 0 || gap > 650 || receipt <= 0 || receipt > 750*time.Millisecond {
		return true
	}
	seconds := min(float64(gap)/1000, receipt.Seconds())
	if intervalReceipt {
		if event.Benefit.Millis > gap {
			return true
		}
		seconds = float64(event.Benefit.Millis) / 1000
	}
	load := math.Pow(min(1., min(event.Ratio, old.event.Ratio)), 2.2)
	policy := s.cfg.FrictionMod.Defaults()
	var washer, drive, bonus float64
	if mode == "FRICTION_A" || mode == "FRICTION_B" {
		abstract := .000005 * load * seconds
		if mode == "FRICTION_B" {
			abstract *= s.wearRate("wear_native_overheat_factor", 2, 1, 10)
		}
		washer = abstract * policy.WasherLifePerAbstract
		if policy.MainDriveEnabled {
			drive = abstract * policy.MainDriveLifePerAbstract
		}
	} else if b := event.Benefit; b != nil && policy.MainDriveEnabled {
		seconds = min(seconds, float64(b.Millis)/1000)
		increment := math.Max(0, b.Multiplier-b.Baseline)
		coverage := float64(b.Writes) / float64(b.Matched)
		bonus = increment * coverage
		rate := s.wearRate("wear_native_lock_drive_per_gain_s", 0, 0, .001)
		drive = rate * load * bonus * seconds
		if event.Version >= 3 {
			weight := 1.0
			if mode == "LOCK_C" || mode == "LOCK_PERFECT" {
				weight = 2.5
			}
			drive = lockBCV2Drive(s.lockBCV2Cost, load, increment, coverage, seconds, weight)
		}
	}
	s.recordNativeWearDebit(st, event, mode, seconds, washer, drive, bonus)
	return true
}

func (s *Server) recordNativeWearDebit(st *FishState, event nativeWearEvent, mode string, seconds, washer, drive, bonus float64) {
	if os.Getenv("WEAR01_EVIDENCE") == "1" && (washer > 0 || drive > 0 || bonus > 0) {
		s.log.Info("WEAR01_NATIVE_WEAR", "fish", event.Fish, "rod", event.Rod, "reel", event.Reel,
			"cast", event.Cast, "mode", mode, "sequence", event.Sequence, "effective_seconds", seconds,
			"observed_bonus", bonus, "washer_life", washer, "drive_life", drive)
	}
	if washer == 0 && drive == 0 {
		return
	}
	w := &st.reelWear
	// SlipWear is the total debit, while modExtraWasher records its native
	// subset for evidence. Only SlipWear is debited.
	w.SlipWear += washer
	w.modExtraWasher += washer
	w.modExtraMainDrive += drive
	w.nativeAuthority = true
}

func (s *Server) wearRate(key string, fallback, low, high float64) float64 {
	v := s.tunableF(key, fallback)
	if !(v >= low && v <= high) {
		return fallback
	}
	return v
}

func (c *fatigueIPC) nativeWearPost(w http.ResponseWriter, r *http.Request) {
	var event nativeWearEvent
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 2048))
	dec.DisallowUnknownFields()
	if dec.Decode(&event) != nil || dec.Decode(new(any)) != io.EOF || !event.valid() ||
		(event.Version >= 3) != c.server.lockBCV2Enabled || (event.Version >= 4) != c.server.lockBCV23Enabled ||
		(event.Version == 5) != c.server.lockBCV24Enabled ||
		(event.Version == 5 && event.Profile != c.server.lockBCV24ProfileID()) ||
		(c.server.finalNativeWear == nil && event.ThermalRevision != nil) {
		w.WriteHeader(http.StatusBadRequest)
		return
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	sess := c.currentSession()
	if sess == nil || sess != c.session || r.Header.Get("X-Fatigue-Session") != c.nonce ||
		r.Header.Get("X-Fatigue-Epoch") != c.epoch || event.Sequence <= c.nativeSequence ||
		event.FeedSequence > c.sequence || c.sequence-event.FeedSequence > 2 {
		w.WriteHeader(http.StatusConflict)
		return
	}
	// Every POST is checked against the authoritative live cast snapshot.
	d := fatigueDirective{}
	c.snapshot(sess, &d)
	if d.Fish != event.Fish || d.Rod != event.Rod || d.Reel != event.Reel || d.Cast != event.Cast ||
		d.LocalLock == nil || d.LocalLockStatus != "14_8_READY" ||
		(event.Version < 3 && event.Mode != "NORMAL" && int64(event.Gear) != d.LocalLock.Gear) {
		w.WriteHeader(http.StatusConflict)
		return
	}
	s := c.server
	s.fishMu.Lock()
	st := s.fishStates[c.uid][s.heldFishingRods[c.uid]]
	s.fishMu.Unlock()
	if st == nil {
		w.WriteHeader(http.StatusConflict)
		return
	}
	st.mu.Lock()
	if sess.Closed() || !s.modHeld(c.uid, st) || st.wearPut || st.castGeneration != event.Cast ||
		st.Pending == nil || st.Pending.FishGUID != event.Fish || st.GearGuid != event.Rod ||
		st.reelWear.reelGUID != event.Reel || !st.CastActive || !st.Hooked || st.Resolved {
		st.mu.Unlock()
		w.WriteHeader(http.StatusConflict)
		return
	}
	now := time.Now()
	current := fatigueDirective{}
	st.dynamicFatigue.directive(st, sess, &current, now)
	if current.LocalLock == nil || current.LocalLock.GearRevision != d.LocalLock.GearRevision ||
		(event.Version < 3 && event.Mode != "NORMAL" && int64(event.Gear) != current.LocalLock.Gear) {
		st.mu.Unlock()
		w.WriteHeader(http.StatusConflict)
		return
	}
	// The live 14/8 proves the server-side load stream is current. A native
	// 29-to-28 transition can arrive before the next 14/8 and must revoke now.
	oldMode := st.wearNative.event.Mode
	if !s.addNativeWearLocked(st, sess, event, now) {
		st.mu.Unlock()
		w.WriteHeader(http.StatusConflict)
		return
	}
	c.nativeSequence = event.Sequence
	var pending fightReelWear
	var staged bool
	if now.Sub(st.reelWear.lastFlushAt).Seconds() >= s.wearBatchInterval() ||
		(oldMode != "" && oldMode != "NORMAL" && oldMode != event.Mode) {
		pending, staged = s.flushWearSegmentLocked(c.uid, &st.reelWear, now)
	}
	st.mu.Unlock()
	if staged {
		s.processWearBatch(s.dbCtx(), pending.batchID)
	}
	w.WriteHeader(http.StatusNoContent)
}

func lockBCV2Drive(rate, loadWeight, increment, coverage, seconds, phaseWeight float64) float64 {
	return rate * loadWeight * math.Pow(increment, 1.2) * coverage * seconds * phaseWeight
}

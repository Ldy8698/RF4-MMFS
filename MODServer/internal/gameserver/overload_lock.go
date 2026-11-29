package gameserver

import (
	"encoding/binary"
	"math"
	"strings"
	"time"

	"rf4server/internal/config"
	"rf4server/internal/proto"
)

// fightTelemetry is client-reported evidence for a single receipt. Authority
// over eligibility and wear remains with the local server.
type fightTelemetry struct {
	Source         string  `json:"source"`
	LineMovementMM float64 `json:"line_movement_mm"`
	Stamina        float64 `json:"stamina_ratio"`
	RigLimitKg     float64 `json:"rig_limit_kgf"`
	TensionRatio   float64 `json:"tension_ratio"`
	TensionKg      float64 `json:"tension_kgf"`
}

func readLockTelemetry(ctx *Ctx, rodGUID string) *fightTelemetry {
	if !ctx.DecodeOK || len(ctx.Body) != 138 || ctx.Tree.ArgCount() != 3 {
		return nil
	}
	rod, snapshot, tail := ctx.Tree.ArgItem(0), ctx.Tree.ArgItem(1), ctx.Tree.ArgItem(2)
	if rod == nil || rod.Kind != proto.KindGuid || !strings.EqualFold(rod.Hex, rodGUID) ||
		snapshot == nil || snapshot.Class != "cdhlhfejmai" || snapshot.FieldCount() != 25 ||
		tail == nil || tail.Kind != proto.KindU32 {
		return nil
	}
	var value [5]float64
	for i := range value {
		offset := 41 + 4*i
		bits := binary.LittleEndian.Uint32(ctx.Body[offset : offset+4])
		field := snapshot.Field(3 + i)
		value[i] = float64(math.Float32frombits(bits))
		if field.Num == nil || *field.Num != uint64(bits) || math.IsNaN(value[i]) || math.IsInf(value[i], 0) {
			return nil
		}
	}
	stamina, staminaOK := fishStaminaFromLoad(ctx.Body)
	limit, limitOK := fishRigLimitFromLoad(ctx.Body)
	if value[0] < 0 || !staminaOK || !limitOK || value[3] < 0 || value[3] > 2 ||
		value[4] < 0 || math.Abs(value[3]-value[4]/limit) > .02 {
		return nil
	}
	return &fightTelemetry{"CLIENT_TELEMETRY", value[0], math.Min(1, stamina), limit, value[3], value[4]}
}

// Lock pressure uses separate accumulation from slip pressure. A loss of B
// conditions stops wear immediately and requires a fresh entry after cooldown.
func (m *frictionModState) stepLock(c config.FrictionMod, w fightReelWear, result FrictionModStatus, dt float64, now time.Time) FrictionModStatus {
	sample := w.lockTelemetry
	result.Source = "SERVER_PULL_RIG_MODEL"
	result.Telemetry = sample
	modelLoad := w.pullKg * sample.Stamina / w.lockRigKg
	result.ModelLoad01 = modClamp(modelLoad)
	result.Reason = "LOCK_BUILDUP"
	if sample.TensionRatio < .75 || modelLoad < .80 {
		if m.frictionS > 0 {
			m.lockCooldownUntil = now.Add(3 * time.Second)
		}
		m.frictionS, m.highS, m.gain = 0, 0, 1
		m.lockBMeasured, m.lockCMeasured = false, false
		result.Reason = "LOCK_LOAD_TOO_LOW"
	}
	if now.Before(m.lockCooldownUntil) {
		result.Mode, result.Reason = "COOLDOWN", "LOCK_COOLDOWN"
		return result
	}
	if result.Reason == "LOCK_LOAD_TOO_LOW" {
		return result
	}
	extreme := sample.TensionRatio >= .95 && modelLoad >= 1.10
	if !extreme {
		m.highS = 0
	} else if m.lockCMeasured {
		m.highS = math.Min(16, m.highS+dt)
	}
	m.lockCMeasured = extreme
	if m.lockBMeasured {
		m.frictionS = math.Min(14, m.frictionS+dt)
	}
	m.lockBMeasured = true
	if m.frictionS < 4 {
		return result
	}
	result.Mode, result.Reason = "LOCK_B", "LOCK_HIGH_LOAD"
	cap := 4.0
	target := 1 + 3*modSmooth((m.frictionS-4)/10)
	if m.highS >= 8 {
		result.Mode, result.Reason = "LOCK_C", "LOCK_EXTREME_LOAD"
		cap = 6
		target = 4 + 2*modSmooth((m.highS-8)/8)
	}
	m.gain = math.Min(cap, math.Min(target, m.gain+1.8*dt))
	result.RequestedFatigue = m.gain
	// Charge only the fraction of the interval after sustained B entry.
	activeSeconds := math.Min(dt, m.frictionS-4)
	if c.MainDriveEnabled {
		extremeSeconds := math.Min(activeSeconds, math.Max(0, m.highS-8))
		result.ExtraMainDriveLife = (2*activeSeconds + extremeSeconds) * .000005 *
			math.Pow(modClamp(sample.TensionRatio), 2.2) * c.MainDriveLifePerAbstract
	}
	return result
}

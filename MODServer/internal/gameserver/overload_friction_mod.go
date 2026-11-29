package gameserver

import (
	"fmt"
	"math"
	"time"

	"rf4server/internal/config"
)

// FrictionModStatus is reusable local MOD telemetry. It is never native-client certification.
// Samples expire at ValidUntilUnixMS; no client may treat the last mode as a permanent grant.
type FrictionModStatus struct {
	Telemetry          *fightTelemetry `json:"client_telemetry,omitempty"`
	ExtraMainDriveLife float64         `json:"extra_main_drive_life"`
	Version            int             `json:"version"`
	Authority          string          `json:"authority"`
	Source             string          `json:"source"`
	FishGUID           string          `json:"fish_guid"`
	RodGUID            string          `json:"rod_guid"`
	ReelGUID           string          `json:"reel_guid"`
	Generation         uint64          `json:"generation"`
	Mode               string          `json:"mode"`
	Reason             string          `json:"reason"`
	SlipPhase          string          `json:"slip_phase"`
	SlipSeconds        float64         `json:"slip_seconds"`
	HeatProxy          float64         `json:"heat_proxy"`
	ModelLoad01        float64         `json:"model_load01"`
	RequestedFatigue   float64         `json:"requested_fatigue_multiplier"`
	AppliedFatigue     float64         `json:"applied_fatigue_multiplier"`
	ExtraWasherLife    float64         `json:"extra_washer_life"`
	SampleUnixMS       int64           `json:"sample_unix_ms"`
	ValidUntilUnixMS   int64           `json:"valid_until_unix_ms"`
}

type frictionModState struct {
	owner                                *Session
	key                                  string
	generation                           uint64
	last                                 time.Time
	heat, stress, frictionS, highS, gain float64
	slipping                             bool
	lastFeedback                         time.Time
	lockCooldownUntil                    time.Time
	locked                               bool
	lockBMeasured, lockCMeasured         bool
	status                               FrictionModStatus
}

func (m *frictionModState) revoke(reason string) {
	gen := m.generation + 1
	feedbackAt := m.lastFeedback
	*m = frictionModState{generation: gen, gain: 1, lastFeedback: feedbackAt, status: FrictionModStatus{Version: 1, Authority: "LOCAL_MOD_SERVER", Source: "SERVER_PULL_DRAG_MODEL", Mode: "NORMAL", Reason: reason, RequestedFatigue: 1, AppliedFatigue: 1}}
}
func modClamp(x float64) float64  { return math.Max(0, math.Min(1, x)) }
func modSmooth(x float64) float64 { x = modClamp(x); return x * x * (3 - 2*x) }

// step ports the friction subset of MF's PressureIntegrator/ModeSupervisor,
// MultiplierCurveEngine, GainSmoother and StressWearEngine (M3-D/OF-1).
// Heat duty and pull/rated normalization are explicit LOCAL simulation inputs.
func (m *frictionModState) step(c config.FrictionMod, sess *Session, key string, w fightReelWear, now time.Time, valid bool) FrictionModStatus {
	c = c.Defaults()
	locked := w.setting == 29
	if m.owner != sess || m.key != key || m.locked != locked {
		m.revoke("IDENTITY_CHANGED")
		m.owner = sess
		m.key = key
		m.locked = locked
	}
	result := FrictionModStatus{Version: 1, Authority: "LOCAL_MOD_SERVER", Source: "SERVER_PULL_DRAG_MODEL", FishGUID: w.fishGUID, RodGUID: w.rodGUID, ReelGUID: w.reelGUID, Generation: m.generation, Mode: "NORMAL", Reason: "WARMUP", RequestedFatigue: 1, AppliedFatigue: 1, SampleUnixMS: now.UnixMilli(), ValidUntilUnixMS: now.Add(5 * time.Second).UnixMilli()}
	if !c.Enabled || c.Validate() != nil || !valid || sess == nil || sess.Closed() || !w.valid || w.fishGUID == "" || w.rodGUID == "" || w.reelGUID == "" || w.ratedKg <= 0 || w.dragKg <= 0 || w.pullKg <= 0 || w.modSlipDeadband <= 0 || math.IsNaN(w.modSlipDeadband) || math.IsInf(w.modSlipDeadband, 0) || math.IsNaN(w.pullKg) || math.IsInf(w.pullKg, 0) || math.IsNaN(w.ratedKg) || math.IsInf(w.ratedKg, 0) || math.IsNaN(w.dragKg) || math.IsInf(w.dragKg, 0) || w.setting < 0 || w.setting > 29 || locked && (!c.LockEnabled || w.lockTelemetry == nil || !(w.lockRigKg > 0) || math.IsInf(w.lockRigKg, 0)) {
		m.revoke("INELIGIBLE_OR_LOCK_CONTRACT_UNKNOWN")
		result.Generation = m.generation
		result.Reason = "INELIGIBLE_OR_LOCK_CONTRACT_UNKNOWN"
		result.ValidUntilUnixMS = now.UnixMilli()
		m.status = result
		return result
	}
	if locked {
		result.Source = "SERVER_PULL_RIG_MODEL"
		result.ValidUntilUnixMS = now.Add(3 * time.Second).UnixMilli()
		result.Telemetry = w.lockTelemetry
	}
	if m.last.IsZero() {
		m.last = now
		m.status = result
		return result
	}
	dt := now.Sub(m.last).Seconds()
	m.last = now
	if dt <= 0 || dt > 5 || locked && dt > 3 {
		m.revoke("STALE_OR_NONMONOTONIC")
		m.owner = sess
		m.key = key
		m.locked = locked
		m.last = now
		result.Generation = m.generation
		result.Reason = "STALE_OR_NONMONOTONIC"
		result.Telemetry = nil
		result.ValidUntilUnixMS = now.UnixMilli()
		m.status = result
		return result
	}
	if locked {
		m.status = m.stepLock(c, w, result, dt, now)
		return m.status
	}
	load := modClamp(w.pullKg / w.ratedKg)
	// Use the exact upstream slip decision, supplied with its calibrated deadband.
	slip := w.pullKg > w.dragKg*w.modSlipDeadband+1e-9
	result.SlipPhase = "STOPPED"
	if slip {
		if m.slipping {
			result.SlipPhase = "CONTINUING"
		} else {
			result.SlipPhase = "STARTED"
		}
	}
	m.slipping = slip
	extra := 0.0
	extraDrive := 0.0
	for remaining := dt; remaining > 1e-9; {
		step := math.Min(1, remaining)
		remaining -= step
		if slip {
			m.heat = modClamp(m.heat + c.HeatRisePerSec*load*step)
		} else {
			m.heat = modClamp(m.heat - c.HeatDecayPerSec*step)
		}
		active := slip && w.setting >= int64(c.HighGear) && m.heat >= .35 && load >= .30
		high := active && m.heat >= .75 && load >= .70
		if !active {
			m.frictionS = 0
			m.highS = 0
			m.gain = 1
			m.stress = modClamp(m.stress - .02*step)
			result.Mode = "NORMAL"
			result.Reason = "FRICTION_CONDITIONS_FALSE"
			if m.heat > 0 {
				result.Mode = "COOLDOWN"
			}
			continue
		}
		m.frictionS += step
		if high {
			m.highS += step
		} else {
			m.highS = 0
		}
		h, l := modClamp((m.heat-.35)/.65), modClamp((load-.30)/.70)
		target, cap, penalty := 1+(2-1)*modSmooth(math.Sqrt(h*l)*modClamp(m.frictionS/12)), 2.0, 1.0
		result.Mode = "FRICTION_A"
		if high && m.highS >= 6 {
			result.Mode = "FRICTION_B"
			target = 2 + (3.5-2)*modSmooth(h*l*modClamp((m.highS-6+1)/12))
			cap = 3.5
			penalty = 1.8
		}
		if m.gain < 1 {
			m.gain = 1
		}
		rate := 1.8
		if target < m.gain {
			rate = 5
		}
		m.gain = math.Max(1, math.Min(cap, m.gain+math.Max(-rate*step, math.Min(rate*step, target-m.gain))))
		m.stress = modClamp(m.stress + .05*load*step)
		abstract := .000005 * math.Pow(load, 2.2) * (1 + 2*m.stress) * penalty * step
		extra += abstract * c.WasherLifePerAbstract
		if c.MainDriveEnabled {
			extraDrive += abstract * c.MainDriveLifePerAbstract
		}
		result.Reason = "LOCAL_SIMULATION_ONLY"
	}
	result.SlipSeconds = m.frictionS
	result.HeatProxy = m.heat
	result.ModelLoad01 = load
	result.RequestedFatigue = m.gain
	result.ExtraWasherLife = extra
	result.ExtraMainDriveLife = extraDrive
	m.status = result
	return result
}

// caller holds st.mu; this lookup never creates/loading fishing states.
func (s *Server) modHeld(uid int64, st *FishState) bool {
	s.fishMu.Lock()
	defer s.fishMu.Unlock()
	return !st.wearPut && s.fishStates[uid][s.heldFishingRods[uid]] == st
}
func (s *Server) revokeFrictionSession(sess *Session) {
	if !s.cfg.FrictionMod.Enabled {
		return
	}
	s.fishMu.Lock()
	states := make([]*FishState, 0)
	for _, st := range s.fishStates[sess.Userid] {
		states = append(states, st)
	}
	s.fishMu.Unlock()
	for _, st := range states {
		st.mu.Lock()
		owned := st.frictionMOD.owner == sess || st.wearLoadSession == sess || st.wearNative.owner == sess
		if owned {
			st.frictionMOD.revoke("SESSION_CLOSED")
			st.dynamicFatigue = dynamicFatigue{}
			st.wearNative = nativeWearLease{}
		}
		st.mu.Unlock()
		if owned {
			s.flushRevokedWear(sess.Userid, st)
		}
	}
}
func (s *Server) reportFrictionMod(ctx *Ctx, status FrictionModStatus, due bool) {
	if !due {
		return
	}
	ctx.Log.Info("of.mod.pressure", "authority", status.Authority, "status", status)
	if s.cfg.FrictionMod.Feedback {
		ctx.Sess.Push(24, 27, buildChatEchoPush("", fmt.Sprintf("[LOCAL MOD] %s · 疲劳候选×%.2f（未施加）· 额外摩擦片磨损入账 %.6f%% · 主传动磨损入账 %.6f%%", status.Mode, status.RequestedFatigue, status.ExtraWasherLife*100, status.ExtraMainDriveLife*100), uint64(ctx.Sess.Userid), 1))
	}
}

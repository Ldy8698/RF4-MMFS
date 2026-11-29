package gameserver

import (
	"encoding/json"
	"fmt"
	"io"
	"math"
	"os"
	"time"
)

// finalNativeWear selects the existing SQLite ledger and component outbox.
// A missing profile keeps the original development behavior.
type finalNativeWear struct {
	Lock                         finalWearRule `json:"lock"`
	Washer                       finalWearRule `json:"washer"`
	BaseWasherReferenceOilFactor float64       `json:"base_washer_reference_oil_factor"`
}

type finalWearRule struct {
	Enabled    bool    `json:"enabled"`
	MinLoad    float64 `json:"min_load"`
	Rate       float64 `json:"life_rate"`
	MaxRate    float64 `json:"max_life_per_second"`
	HoldMS     int     `json:"hold_ms"`
	RampMS     int     `json:"ramp_ms"`
	RecoveryMS int     `json:"recovery_ms"`
}

func loadFinalNativeWear(path string) (*finalNativeWear, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	dec := json.NewDecoder(io.LimitReader(file, 16*1024))
	dec.DisallowUnknownFields()
	rules := finalNativeWear{BaseWasherReferenceOilFactor: 1}
	if err = dec.Decode(&rules); err != nil {
		return nil, err
	}
	if dec.Decode(new(any)) != io.EOF || !rules.Lock.valid() || !rules.Washer.valid() ||
		rules.BaseWasherReferenceOilFactor < .4 || rules.BaseWasherReferenceOilFactor > 1.2 {
		return nil, fmt.Errorf("invalid final native wear policy")
	}
	return &rules, nil
}

func (r finalWearRule) valid() bool {
	return r.MinLoad > 0 && r.MinLoad <= 1 && r.Rate > 0 && r.Rate <= .001 &&
		r.MaxRate > 0 && r.MaxRate <= .001 && r.HoldMS >= 0 && r.HoldMS <= 10000 &&
		r.RampMS > 0 && r.RampMS <= 20000 && r.RecoveryMS > 0 && r.RecoveryMS <= 20000
}

type finalWearRun struct {
	held, ramp float64
}

func (r *finalWearRun) debit(p finalWearRule, seconds, rate float64) float64 {
	if !p.Enabled || rate <= 0 {
		r.held = 0
		r.ramp = max(0, r.ramp-seconds*1000/float64(p.RecoveryMS))
		return 0
	}
	hold := float64(p.HoldMS) / 1000
	dt := max(0, r.held+seconds-hold) - max(0, r.held-hold)
	r.held = min(hold, r.held+seconds)
	toCap := min(dt, (1-r.ramp)*float64(p.RampMS)/1000)
	next := min(1, r.ramp+toCap*1000/float64(p.RampMS))
	weighted := toCap*(r.ramp+next)/2 + dt - toCap
	r.ramp = next
	return min(p.MaxRate, rate) * weighted
}

type finalWearProgress struct {
	lock, washer finalWearRun
}

func (e nativeWearEvent) thermalProofValid() bool {
	if e.ThermalRevision == nil || e.Temperature == nil || *e.ThermalRevision > math.MaxUint32 {
		return false
	}
	t := *e.Temperature
	return t >= 0 && t <= 250 && math.Abs(e.Heat-min(1, max(0, (t-90)/110))) <= .0001
}

func (s *Server) computeFinalNativeWear(st *FishState, old, current nativeWearEvent, mode string, seconds float64, receipt bool) (washer, drive, bonus float64) {
	p := s.finalNativeWear
	w := &st.reelWear
	stress := min(old.Ratio, current.Ratio)
	loadWeight := math.Pow(min(1., stress), 2.2)
	var lockRate, frictionRate float64
	bound := w.valid && w.fishGUID == current.Fish && w.rodGUID == current.Rod && w.reelGUID == current.Reel

	if receipt && old.isLock() && current.isLock() && !current.FatigueCapped &&
		bound && w.driveGUID != "" && stress >= p.Lock.MinLoad && s.cfg.FrictionMod.MainDriveEnabled {
		evidence := current.Benefit
		increment := max(0, evidence.Multiplier-evidence.Baseline)
		coverage := float64(evidence.Writes) / float64(evidence.Matched)
		bonus = increment * coverage
		lockRate = lockBCV2Drive(p.Lock.Rate, loadWeight, increment, coverage, 1, 1)
	}
	if (mode == "FRICTION_A" || mode == "FRICTION_B") && current.Gear >= s.cfg.FrictionMod.Defaults().HighGear &&
		bound && w.washerGUID != "" && stress >= p.Washer.MinLoad &&
		old.thermalProofValid() && current.thermalProofValid() &&
		*current.ThermalRevision > *old.ThermalRevision && *current.Temperature >= *old.Temperature {
		frictionRate = p.Washer.Rate * loadWeight
		if mode == "FRICTION_B" {
			frictionRate *= s.wearRate("wear_native_overheat_factor", 2, 1, 10)
		}
	}
	run := &st.wearNative.finalProgress
	washer = run.washer.debit(p.Washer, seconds, frictionRate)
	drive = run.lock.debit(p.Lock, seconds, lockRate)
	return washer, drive, bonus
}

func (s *Server) applyFinalNativeInterval(st *FishState, old nativeWearLease, event nativeWearEvent, now time.Time) {
	gap := event.SampleMS - old.event.SampleMS
	received := now.Sub(old.at)
	if event.Sequence-old.event.Sequence != 1 || gap <= 0 || gap > 650 || received <= 0 || received > 750*time.Millisecond {
		return
	}
	st.wearNative.finalProgress = old.finalProgress
	mode := "NORMAL"
	proof := event.Benefit
	seconds := min(float64(gap)/1000, received.Seconds())
	qualified := proof != nil && proof.Millis <= gap && old.event.acceptsReceipt(proof, event)
	if qualified {
		mode = old.event.Mode
		seconds = float64(proof.Millis) / 1000
	} else if old.event.Mode == event.Mode && (event.Mode == "FRICTION_A" || event.Mode == "FRICTION_B") {
		mode = event.Mode
	}
	washer, drive, bonus := s.computeFinalNativeWear(st, old.event, event, mode, seconds, qualified)
	s.recordNativeWearDebit(st, event, mode, seconds, washer, drive, bonus)
}

package config

import (
	"fmt"
	"math"
)

// FrictionMod is a version-1 LOCAL_MOD_SERVER balance contract, not RF4 native constants.
// Only an explicitly enabled local server changes washer wear. Client fatigue is NOT written.
type FrictionMod struct {
	LockEnabled              bool    `yaml:"lock_enabled"`
	MainDriveEnabled         bool    `yaml:"main_drive_enabled"`
	MainDriveLifePerAbstract float64 `yaml:"main_drive_life_per_abstract"`
	Enabled                  bool    `yaml:"enabled"`
	Feedback                 bool    `yaml:"feedback"`
	HighGear                 int     `yaml:"high_gear"`
	HeatRisePerSec           float64 `yaml:"heat_rise_per_sec"`
	HeatDecayPerSec          float64 `yaml:"heat_decay_per_sec"`
	WasherLifePerAbstract    float64 `yaml:"washer_life_per_abstract"`
}

func (c FrictionMod) Defaults() FrictionMod {
	if c.MainDriveLifePerAbstract == 0 {
		c.MainDriveLifePerAbstract = .05
	}
	if c.HighGear == 0 {
		c.HighGear = 24
	}
	if c.HeatRisePerSec == 0 {
		c.HeatRisePerSec = .08
	}
	if c.HeatDecayPerSec == 0 {
		c.HeatDecayPerSec = .03
	}
	if c.WasherLifePerAbstract == 0 {
		c.WasherLifePerAbstract = .1
	}
	return c
}
func (c FrictionMod) Validate() error {
	c = c.Defaults()
	if c.HighGear < 1 || c.HighGear > 28 {
		return fmt.Errorf("friction_mod.high_gear must be in [1,28]; 29 is outside the friction contract")
	}
	for _, v := range []float64{c.HeatRisePerSec, c.HeatDecayPerSec, c.WasherLifePerAbstract, c.MainDriveLifePerAbstract} {
		if math.IsNaN(v) || math.IsInf(v, 0) || v <= 0 || v > 1 {
			return fmt.Errorf("friction_mod rates/conversion must be finite in (0,1]")
		}
	}
	return nil
}

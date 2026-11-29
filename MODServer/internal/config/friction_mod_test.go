package config

import (
	"math"
	"testing"
)

func TestFrictionModConfig(t *testing.T) {
	if err := (FrictionMod{}).Validate(); err != nil {
		t.Fatal(err)
	}
	for _, cfg := range []FrictionMod{{Enabled: true, HighGear: 29}, {Enabled: true, HeatRisePerSec: math.NaN()}, {HeatDecayPerSec: -1}, {WasherLifePerAbstract: math.Inf(1)}} {
		if cfg.Validate() == nil {
			t.Fatal("invalid MOD config accepted", cfg)
		}
	}
	if (FrictionMod{}).Enabled {
		t.Fatal("MOD defaults on")
	}
}

func TestMainDriveConfigDefaultsAndBounds(t *testing.T) {
	c := FrictionMod{}.Defaults()
	if c.MainDriveEnabled || c.MainDriveLifePerAbstract != .05 {
		t.Fatal(c)
	}
	for _, v := range []float64{-1, 2, math.NaN(), math.Inf(1)} {
		if (FrictionMod{MainDriveEnabled: true, MainDriveLifePerAbstract: v}).Validate() == nil {
			t.Fatal("invalid main drive conversion accepted", v)
		}
	}
}

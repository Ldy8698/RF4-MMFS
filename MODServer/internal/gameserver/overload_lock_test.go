package gameserver

import (
	"math"
	"testing"
	"time"

	"rf4server/internal/config"
	"rf4server/internal/proto"
	"rf4server/internal/wiregen"
)

func lockLoadBody(t *testing.T, rod string, limit, tension float32) []byte {
	t.Helper()
	tree := proto.Args524(proto.Guid(rod), wiregen.MustMakeObj("cdhlhfejmai", map[int]*proto.Value{
		3: proto.F32(100), 4: proto.F32(1), 5: proto.F32(limit),
		6: proto.F32(tension), 7: proto.F32(limit * tension),
	}), proto.U32(0))
	body, err := proto.EncodeValue(tree, wiregen.Table())
	if err != nil {
		t.Fatal(err)
	}
	return body
}

func TestOverloadCoreTelemetryLayout(t *testing.T) {
	rod := "11111111111111111111111111111111"
	body := lockLoadBody(t, rod, 10, 1)
	tree, _, err := proto.DecodeValue(body, 0, wiregen.Table())
	if err != nil {
		t.Fatal(err)
	}
	ctx := &Ctx{Body: body, Tree: tree, DecodeOK: true}
	sample := readLockTelemetry(ctx, rod)
	if sample == nil || sample.LineMovementMM != 100 || sample.Stamina != 1 || sample.RigLimitKg != 10 || sample.TensionKg != 10 || sample.Source != "CLIENT_TELEMETRY" {
		t.Fatalf("body len=%d, args=%d, telemetry=%+v", len(body), tree.ArgCount(), sample)
	}
	if readLockTelemetry(ctx, "22222222222222222222222222222222") != nil {
		t.Fatal("foreign rod accepted")
	}
	for _, invalid := range [][]byte{body[:57], lockLoadBody(t, rod, 10, float32(math.NaN())), lockLoadBody(t, rod, 10, 2.1)} {
		ctx.Body = invalid
		ctx.Tree, _, err = proto.DecodeValue(invalid, 0, wiregen.Table())
		ctx.DecodeOK = err == nil
		if readLockTelemetry(ctx, rod) != nil {
			t.Fatal("invalid telemetry accepted")
		}
	}
}

func TestOverloadCoreLockLifecycle(t *testing.T) {
	cfg := config.FrictionMod{Enabled: true, LockEnabled: true, MainDriveEnabled: true}
	var state frictionModState
	session := &Session{}
	wear := fightReelWear{valid: true, setting: 29, fishGUID: "fish", rodGUID: "rod", reelGUID: "reel",
		pullKg: 20, ratedKg: 10, dragKg: 12, modSlipDeadband: 1.05, lockRigKg: 10,
		lockTelemetry: &fightTelemetry{Stamina: 1, TensionRatio: 1}}
	now := time.Now()
	tick := func() FrictionModStatus {
		now = now.Add(time.Second)
		got := state.step(cfg, session, "identity", wear, now, true)
		if got.AppliedFatigue != 1 || got.ExtraWasherLife != 0 {
			t.Fatalf("lock changed fatigue or washer: %+v", got)
		}
		return got
	}
	var seenB bool
	var got FrictionModStatus
	for i := 0; i < 22; i++ {
		got = tick()
		if got.Mode == "LOCK_B" {
			seenB = true
			if got.RequestedFatigue > 4 {
				t.Fatal(got)
			}
		}
	}
	if !seenB || got.Mode != "LOCK_C" || got.RequestedFatigue != 6 || got.ExtraMainDriveLife <= 0 {
		t.Fatal(got)
	}
	wear.lockTelemetry.TensionRatio = .85
	if got = tick(); got.Mode != "LOCK_B" || got.RequestedFatigue > 4 {
		t.Fatal(got)
	}
	wear.lockTelemetry.TensionRatio = .4
	if got = tick(); got.Mode != "COOLDOWN" || got.ExtraMainDriveLife != 0 || got.RequestedFatigue != 1 {
		t.Fatal(got)
	}
	wear.lockTelemetry.TensionRatio = 1
	if got = tick(); got.Mode != "COOLDOWN" {
		t.Fatal(got)
	}
	wear.lockTelemetry = nil
	if got = tick(); got.Mode != "NORMAL" || got.ValidUntilUnixMS != got.SampleUnixMS {
		t.Fatal(got)
	}
	wear.lockTelemetry = &fightTelemetry{Stamina: 1, TensionRatio: 1}
	tick()
	now = now.Add(4 * time.Second)
	if got = tick(); got.Reason != "STALE_OR_NONMONOTONIC" {
		t.Fatal(got)
	}
	wear.setting = 28
	if got = tick(); got.Mode != "NORMAL" || got.Telemetry != nil {
		t.Fatal(got)
	}
	cfg.Enabled = false
	wear.setting = 29
	if got = tick(); got.Mode != "NORMAL" || got.ExtraMainDriveLife != 0 {
		t.Fatal(got)
	}
}

package gameserver

import (
	"encoding/json"
	"math"
	"rf4server/internal/proto"
	"rf4server/internal/tunnel"
	"strings"
	"sync"
	"testing"
	"time"

	"rf4server/internal/config"
	"rf4server/internal/logging"
)

func TestMODFrictionCycleAndImmediateRevoke(t *testing.T) {
	cfg := config.FrictionMod{Enabled: true}
	sess := &Session{}
	w := newFightWearForTest(10, 5, 10, 1)
	w.modSlipDeadband = 1.05
	m := frictionModState{}
	now := time.Unix(1000, 0)
	if x := m.step(cfg, sess, "one", w, now, true); x.ExtraWasherLife != 0 || x.RequestedFatigue != 1 {
		t.Fatal(x)
	}
	seenA, seenB, extra := false, false, 0.0
	for i := 1; i <= 50; i++ {
		x := m.step(cfg, sess, "one", w, now.Add(time.Duration(i)*time.Second), true)
		seenA = seenA || x.Mode == "FRICTION_A"
		seenB = seenB || x.Mode == "FRICTION_B"
		extra += x.ExtraWasherLife
		if x.AppliedFatigue != 1 || x.RequestedFatigue > 3.5 || x.Authority != "LOCAL_MOD_SERVER" {
			t.Fatal(x)
		}
	}
	if !seenA || !seenB || extra <= 0 || m.status.RequestedFatigue < 3.4 {
		t.Fatalf("A=%v B=%v state=%+v", seenA, seenB, m.status)
	}
	w.pullKg = 4
	x := m.step(cfg, sess, "one", w, now.Add(51*time.Second), true)
	if x.RequestedFatigue != 1 || x.ExtraWasherLife != 0 || x.Mode != "COOLDOWN" || m.highS != 0 {
		t.Fatal(x)
	}
	for i := 52; i < 100; i++ {
		m.step(cfg, sess, "one", w, now.Add(time.Duration(i)*time.Second), true)
	}
	if m.status.HeatProxy != 0 || m.status.Mode != "NORMAL" {
		t.Fatal(m.status)
	}
}

func TestMODFrictionBoundaries(t *testing.T) {
	for _, name := range []string{"locked29", "missing", "negative", "NaN", "Infinity", "expired", "duplicate", "fish_changed", "reel_changed", "session_changed", "invalid_configuration", "disabled", "character_changed"} {
		t.Run(name, func(t *testing.T) {
			cfg := config.FrictionMod{Enabled: true}
			s := &Session{}
			w := newFightWearForTest(10, 5, 10, 1)
			w.modSlipDeadband = 1.05
			m := frictionModState{}
			now := time.Unix(1000, 0)
			for i := 0; i <= 40; i++ {
				m.step(cfg, s, "one", w, now.Add(time.Duration(i)*time.Second), true)
			}
			if m.status.Mode != "FRICTION_B" {
				t.Fatal(m.status)
			}
			key, valid, at := "one", true, now.Add(41*time.Second)
			switch name {
			case "locked29":
				w.setting = 29
			case "missing":
				valid = false
			case "negative":
				w.pullKg = -1
			case "NaN":
				w.pullKg = math.NaN()
			case "Infinity":
				w.dragKg = math.Inf(1)
			case "expired":
				at = now.Add(60 * time.Second)
			case "duplicate":
				at = now.Add(40 * time.Second)
			case "fish_changed":
				key = "fish2"
			case "reel_changed":
				key = "reel2"
			case "session_changed":
				s = &Session{}
			case "disabled":
				cfg.Enabled = false
			case "character_changed":
				key = "other-character"
			case "invalid_configuration":
				cfg.HeatRisePerSec = math.NaN()
			}
			x := m.step(cfg, s, key, w, at, valid)
			if x.RequestedFatigue != 1 || x.AppliedFatigue != 1 || x.ExtraWasherLife != 0 {
				t.Fatal(x)
			}
		})
	}
}

func modProductionFixture(t *testing.T, feedback bool) (*Server, *Session, *FishState, string, string) {
	t.Helper()
	s, _ := newRigTestServer(t)
	s.cfg.FrictionMod = config.FrictionMod{Enabled: true, Feedback: feedback, MainDriveEnabled: true}
	st, rod, reel := castRigWithReel(t, s, 9221)
	stopFishingRecoveryTimers(s)
	sess := newProbeSess(s)
	f := &RolledFish{FishGUID: newFishGUID(), Species: "carp", WeightG: 50000, Grade: 3, GearGUID: rod}
	if !s.setOwnedRodSetting(t.Context(), sess.Userid, rod, reelDragSettingKey, 25, 6) {
		t.Fatal("drag setting failed")
	}
	st.mu.Lock()
	st.Pending = f
	st.CastActive = true
	st.Hooked = true
	st.Resolved = false
	st.mu.Unlock()
	t.Cleanup(func() { stopFishingRecoveryTimers(s) })
	return s, sess, st, rod, reel
}

// Goes through the actual 14/8 handler, production cache, wear ledger, SQLite
// transaction and reel-performance refresh. Receipt boundaries are controlled
// to simulate 40 seconds without sleeps; this is not an RF4 client sample.
func TestMODFrictionProductionSettlement(t *testing.T) {
	s, sess, st, rod, reel := modProductionFixture(t, false)
	before := wearReelRow(t, s.DB, t.Context(), reel)
	_, _, life0 := s.reelPartStateFromRow(t.Context(), before, reelPartCatWasher)
	c := &Ctx{Sess: sess, Main: 14, Sub: 8, DecodeOK: true, Log: logging.Discard()}
	hFishingLoad(c)
	for i := 0; i < 40; i++ {
		st.mu.Lock()
		st.frictionMOD.last = time.Now().Add(-time.Second)
		st.reelWear.lastLoadAt = time.Now().Add(-time.Second)
		st.mu.Unlock()
		hFishingLoad(c)
	}
	st.mu.Lock()
	status := st.frictionMOD.status
	extra := st.reelWear.modExtraWasher
	owed := st.reelWear.SlipWear
	st.mu.Unlock()
	if status.Mode != "FRICTION_B" || status.AppliedFatigue != 1 || extra <= 0 {
		t.Fatalf("rod=%s status=%+v extra=%v", rod, status, extra)
	}
	pre := wearReelRow(t, s.DB, t.Context(), reel)
	_, _, lifePre := s.reelPartStateFromRow(t.Context(), pre, reelPartCatWasher)
	s.settleFightReelWearState(t.Context(), st, sess.Userid, "14/4")
	after := wearReelRow(t, s.DB, t.Context(), reel)
	_, _, life1 := s.reelPartStateFromRow(t.Context(), after, reelPartCatWasher)
	if !(life1 < life0) {
		t.Fatalf("no persisted washer wear: %v -> %v", life0, life1)
	}
	if math.Abs((lifePre-life1)-owed) > 1e-6 {
		t.Fatalf("persisted loss != total original+MOD ledger: delta=%v owed=%v extra=%v", lifePre-life1, owed, extra)
	}
	t.Logf("washer life %v -> %v, pending total=%v, additional MOD=%v", lifePre, life1, owed, extra)
	fields := after.FieldsJSON
	s.settleFightReelWearState(t.Context(), st, sess.Userid, "14/4")
	if got := wearReelRow(t, s.DB, t.Context(), reel); got.FieldsJSON != fields {
		t.Fatal("replayed terminal deducted twice")
	}
	st.mu.Lock()
	defer st.mu.Unlock()
	if st.frictionMOD.status.RequestedFatigue != 1 || st.frictionMOD.owner != nil {
		t.Fatal("terminal not revoked")
	}
}

func TestMODFrictionLifecycle(t *testing.T) {
	for _, event := range []string{"rod", "disconnect", "reconnect", "fish", "fish_wrong_rod", "fish_no_rod", "broken_reel", "reel_swap", "unhook", "break"} {
		t.Run(event, func(t *testing.T) {
			s, sess, st, _, reel := modProductionFixture(t, false)
			c := &Ctx{Sess: sess, Main: 14, Sub: 8, DecodeOK: true, Log: logging.Discard()}
			hFishingLoad(c)
			st.mu.Lock()
			st.frictionMOD.heat = 1
			st.frictionMOD.highS = 20
			st.frictionMOD.frictionS = 20
			st.frictionMOD.gain = 3.5
			st.frictionMOD.status.RequestedFatigue = 3.5
			st.frictionMOD.last = time.Now().Add(-time.Second)
			st.mu.Unlock()
			switch event {
			case "rod":
				rod, err := s.CreateItem(t.Context(), sess.Userid, "tele_10012_tl16", "backpack", 1)
				if err != nil {
					t.Fatal(err)
				}
				s.selectFishingRod(sess.Userid, rod.GUID)
			case "disconnect":
				s.revokeFrictionSession(sess)
			case "reconnect":
				c.Sess = newProbeSess(s)
				hFishingLoad(c)
			case "fish":
				st.mu.Lock()
				st.Pending = &RolledFish{FishGUID: newFishGUID(), Species: "carp", WeightG: 50000, GearGUID: st.GearGuid}
				st.mu.Unlock()
				hFishingLoad(c)
			case "reel_swap":
				newReel, err := s.CreateItem(t.Context(), sess.Userid, "spin_5820", "backpack", 1)
				if err != nil {
					t.Fatal(err)
				}
				mountReelOnRod(t, s, st.GearGuid, newReel.GUID)
				hFishingLoad(c)
			case "fish_wrong_rod":
				st.mu.Lock()
				st.Pending.GearGUID = "another-rod"
				st.mu.Unlock()
				hFishingLoad(c)
			case "fish_no_rod":
				st.mu.Lock()
				st.Pending.GearGUID = ""
				st.mu.Unlock()
				hFishingLoad(c)
			case "broken_reel":
				if err := s.DB.SetItemDurability(t.Context(), reel, 0); err != nil {
					t.Fatal(err)
				}
				hFishingLoad(c)
			case "unhook":
				st.mu.Lock()
				st.Hooked = false
				st.mu.Unlock()
				hFishingLoad(c)
			case "break":
				s.settleFightReelWearState(t.Context(), st, sess.Userid, "17/9")
			}
			st.mu.Lock()
			defer st.mu.Unlock()
			if st.frictionMOD.status.RequestedFatigue != 1 || st.frictionMOD.status.ExtraWasherLife != 0 || st.frictionMOD.status.ExtraMainDriveLife != 0 {
				t.Fatal(st.frictionMOD.status)
			}
		})
	}
}

func TestMODFrictionFeedbackContract(t *testing.T) {
	s, sess, peer, st, _ := staminaReportFixture(t)
	s.cfg.FrictionMod = config.FrictionMod{Enabled: true, Feedback: true}
	ch := collectHookedChat(peer)
	status := FrictionModStatus{Authority: "LOCAL_MOD_SERVER", Mode: "FRICTION_A", RequestedFatigue: 2, AppliedFatigue: 1}
	s.reportFrictionMod(&Ctx{Sess: sess, Log: logging.Discard()}, status, true)
	texts := finishHookedChat(t, sess, ch)
	if len(texts) != 1 || !strings.Contains(texts[0], "LOCAL MOD") || !strings.Contains(texts[0], "未施加") {
		t.Fatalf("chat contract: %v", texts)
	}
	st.mu.Lock()
	st.frictionMOD.owner = sess
	st.frictionMOD.gain = 3
	st.mu.Unlock()
	sess.stopCh = make(chan struct{})
	gsSessionsActive.Add(1)
	sess.Close("offline_mod_test")
	st.mu.Lock()
	defer st.mu.Unlock()
	if st.frictionMOD.owner != nil {
		t.Fatal("Close retained MOD owner")
	}
}

// Full local, authenticated tunnel records -> envelope dispatcher -> 14/8 ->
// transactional wear -> real 4/22 and 24/27 frames. No RF4 process is involved.
func TestMODFrictionLocalWireSession(t *testing.T) {
	s, initial, st, _, _ := modProductionFixture(t, true)
	server, peer := cleanupTestTunnel(t, s.cfg.Tunnel.PSK)
	var mu sync.Mutex
	var chats []string
	wearFrames := 0
	pong := make(chan struct{}, 1)
	readerDone := make(chan struct{})
	handlerDone := make(chan struct{})
	go func() {
		defer close(readerDone)
		for {
			kind, _, payload, err := peer.ReadRecord()
			if err != nil {
				return
			}
			if kind == tunnel.TypePong {
				pong <- struct{}{}
				continue
			}
			env, ok := proto.ParseEnvelope(payload)
			if !ok {
				continue
			}
			mu.Lock()
			if env.Main == 4 && env.Sub == 22 {
				wearFrames++
			}
			if env.Main == 24 && env.Sub == 27 {
				v, _, err := proto.DecodeValue(env.Body, 0, s.Table())
				if err == nil && v.ArgCount() > 0 {
					field := v.ArgItem(0).Field(1)
					chats = append(chats, field.StrOr())
				}
			}
			mu.Unlock()
		}
	}()
	go func() { defer close(handlerDone); s.handleTunnel(server) }()
	barrier := func() {
		t.Helper()
		if err := peer.WriteRecord(tunnel.TypePing, 0, nil); err != nil {
			t.Fatal(err)
		}
		select {
		case <-pong:
		case <-time.After(5 * time.Second):
			t.Fatal("local tunnel barrier timeout")
		}
	}
	open, _ := json.Marshal(tunnel.OpenPayload{Userid: initial.Userid, Token: "local|mod|1000001|test", Reconnect: true})
	if err := peer.WriteRecord(tunnel.TypeOpen, 9001, open); err != nil {
		t.Fatal(err)
	}
	barrier()
	if s.byID(9001) == nil {
		t.Fatal("local session not opened")
	}
	body, err := proto.EncodeValue(proto.Args524(), s.Table())
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i <= 40; i++ {
		if i > 0 {
			st.mu.Lock()
			st.frictionMOD.last = time.Now().Add(-time.Second)
			st.frictionMOD.lastFeedback = time.Now().Add(-6 * time.Second)
			st.reelWear.lastLoadAt = time.Now().Add(-time.Second)
			st.reelWear.lastFlushAt = time.Now().Add(-3 * time.Second)
			st.mu.Unlock()
		}
		frame := proto.BuildRequestEnvelope(uint32(100+i), 14, 8, append(append([]byte(nil), body...), 0))
		if err := peer.WriteRecord(tunnel.TypeData, 9001, frame); err != nil {
			t.Fatal(err)
		}
		barrier()
	}
	st.mu.Lock()
	status := st.frictionMOD.status
	st.mu.Unlock()
	if status.Mode != "FRICTION_B" || status.AppliedFatigue != 1 {
		t.Fatal(status)
	}
	mu.Lock()
	seen := false
	for _, text := range chats {
		seen = seen || (strings.Contains(text, "LOCAL MOD") && strings.Contains(text, "FRICTION_B") && strings.Contains(text, "未施加"))
	}
	frames := wearFrames
	mu.Unlock()
	if !seen || frames == 0 {
		t.Fatalf("no real protocol feedback: B=%v wearFrames=%d", seen, frames)
	}
	_ = peer.Close()
	select {
	case <-handlerDone:
	case <-time.After(5 * time.Second):
		t.Fatal("local session did not clean up")
	}
	<-readerDone
	st.mu.Lock()
	defer st.mu.Unlock()
	if st.frictionMOD.owner != nil || st.frictionMOD.status.RequestedFatigue != 1 {
		t.Fatal("tunnel disconnect retained pressure")
	}
}

func TestMODFrictionDisabledExactOriginalAccounting(t *testing.T) {
	s, sess, st, rod, _ := modProductionFixture(t, false)
	s.cfg.FrictionMod.Enabled = false
	st.mu.Lock()
	fish := st.Pending
	st.mu.Unlock()
	cache := s.fightReelCache(t.Context(), sess.Userid, rod, fish)
	before := time.Now().Add(-time.Second)
	cache.lastLoadAt = before
	cache.lastFlushAt = time.Now()
	st.mu.Lock()
	st.reelWear = cache
	st.mu.Unlock()
	hFishingLoad(&Ctx{Sess: sess, Main: 14, Sub: 8, DecodeOK: true, Log: logging.Discard()})
	st.mu.Lock()
	defer st.mu.Unlock()
	cur := st.reelWear
	_, wear, stress, slip := s.fightReelTickWear(cache, cur.lastLoadAt.Sub(before).Seconds())
	if cur.SlipWear != wear || cur.StressSecs != stress || cur.SlipSecs != slip || cur.modExtraWasher != 0 || st.frictionMOD.owner != nil {
		t.Fatalf("MOD off changed original accounting: %+v", cur)
	}
}

package gameserver

import (
	"encoding/json"
	"fmt"
	"math"
	"rf4server/internal/config"
	"rf4server/internal/logging"
	"rf4server/internal/proto"
	"rf4server/internal/tunnel"
	"strings"
	"sync"
	"testing"
	"time"
)

func driveDurabilities(v *proto.Value, class, guid string) []float64 {
	if v == nil {
		return nil
	}
	var out []float64
	if v.Class == class && fieldGuidHex(v, fieldIdxByCS(class, csGUID)) == guid {
		out = append(out, reelChildDurability(v))
	}
	for _, f := range v.Fields {
		out = append(out, driveDurabilities(f.Val, class, guid)...)
	}
	for _, i := range v.Items {
		out = append(out, driveDurabilities(i, class, guid)...)
	}
	for _, pair := range v.Pairs {
		out = append(out, driveDurabilities(pair.V, class, guid)...)
	}
	return out
}
func TestMainDriveLocalWireSession(t *testing.T) {
	s, initial, st, _, reelGUID := modProductionFixture(t, true)
	s.cfg.FrictionMod.MainDriveEnabled = true
	row := wearReelRow(t, s.DB, t.Context(), reelGUID)
	gear, _ := snapshotPart(t, s, snapshotFields(t, row.FieldsJSON), reelPartCatGear)
	gearGUID := fieldGuidHex(gear, fieldIdxByCS(gear.Class, csGUID))
	gearClass := gear.Class
	beforeGear := reelChildDurability(gear)
	server, peer := cleanupTestTunnel(t, s.cfg.Tunnel.PSK)
	var mu sync.Mutex
	var chats []string
	wearFrames := 0
	observedGear := []float64{}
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
				tree, _, decodeErr := proto.DecodeValue(env.Body, 0, s.Table())
				if decodeErr == nil {
					observedGear = append(observedGear, driveDurabilities(tree, gearClass, gearGUID)...)
				}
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
	seenGear := append([]float64(nil), observedGear...)
	mu.Unlock()
	if !seen || frames == 0 {
		t.Fatalf("no real protocol feedback: B=%v wearFrames=%d", seen, frames)
	}
	afterRow := wearReelRow(t, s.DB, t.Context(), reelGUID)
	_, _, afterGear := s.reelPartStateFromRow(t.Context(), afterRow, reelPartCatGear)
	matched := false
	for _, v := range seenGear {
		matched = matched || math.Abs(v-afterGear) < 1e-7
	}
	if afterGear >= beforeGear || !matched || status.ExtraMainDriveLife <= 0 {
		t.Fatalf("gear protocol evidence missing: before=%v DB=%v observed=%v status=%+v", beforeGear, afterGear, seenGear, status)
	}
	t.Logf("LOCAL_PROTOCOL: gear GUID=%s durability %v -> %v, decoded snapshots=%d", gearGUID, beforeGear, afterGear, len(seenGear))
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

func TestMainDriveSeparateCalculationAndFlags(t *testing.T) {
	cfg := config.FrictionMod{Enabled: true, MainDriveEnabled: true, MainDriveLifePerAbstract: .2, WasherLifePerAbstract: .1}
	w := newFightWearForTest(10, 5, 10, 1)
	w.modSlipDeadband = 1.05
	session := &Session{}
	m := frictionModState{}
	now := time.Unix(1000, 0)
	for i := 0; i < 50; i++ {
		x := m.step(cfg, session, "one", w, now.Add(time.Duration(i)*time.Second), true)
		if math.Abs(x.ExtraMainDriveLife-2*x.ExtraWasherLife) > 1e-12 {
			t.Fatal(x)
		}
	}
	cfg.MainDriveEnabled = false
	x := m.step(cfg, session, "one", w, now.Add(50*time.Second), true)
	if x.ExtraMainDriveLife != 0 || x.ExtraWasherLife <= 0 {
		t.Fatal(x)
	}
	cfg.MainDriveEnabled = true
	cfg.Enabled = false
	x = m.step(cfg, session, "one", w, now.Add(51*time.Second), true)
	if x.ExtraMainDriveLife != 0 || x.ExtraWasherLife != 0 {
		t.Fatal(x)
	}
}
func TestMainDriveActualSettlementAndReplay(t *testing.T) {
	for _, enabled := range []bool{false, true} {
		t.Run(fmt.Sprint(enabled), func(t *testing.T) {
			s, sess, st, _, reel := modProductionFixture(t, false)
			s.cfg.FrictionMod.MainDriveEnabled = enabled
			ctx := &Ctx{Sess: sess, Main: 14, Sub: 8, DecodeOK: true, Log: logging.Discard()}
			hFishingLoad(ctx)
			for i := 0; i < 40; i++ {
				st.mu.Lock()
				st.frictionMOD.last = time.Now().Add(-time.Second)
				st.reelWear.lastLoadAt = time.Now().Add(-time.Second)
				st.reelWear.lastFlushAt = time.Now()
				st.mu.Unlock()
				hFishingLoad(ctx)
			}
			st.mu.Lock()
			owed := st.reelWear.modExtraMainDrive
			counts := st.reelWear.partCounts()
			washerOwed := st.reelWear.SlipWear
			st.mu.Unlock()
			if enabled != (owed > 0) {
				t.Fatal("no extra gear charge")
			}
			row := wearReelRow(t, s.DB, t.Context(), reel)
			fields := snapshotFields(t, row.FieldsJSON)
			gear, def := snapshotPart(t, s, fields, reelPartCatGear)
			g0 := reelChildDurability(gear)
			_, _, w0 := s.reelPartStateFromRow(t.Context(), row, reelPartCatWasher)
			original := reelPartWearFor(reelPartCatGear, reelPartQuality(def), counts, s.reelStressRateFor(reelPartCatGear))
			s.settleFightReelWearState(t.Context(), st, sess.Userid, "14/4")
			after := wearReelRow(t, s.DB, t.Context(), reel)
			_, _, g1 := s.reelPartStateFromRow(t.Context(), after, reelPartCatGear)
			_, _, w1 := s.reelPartStateFromRow(t.Context(), after, reelPartCatWasher)
			if math.Abs((g0-g1)-(original+owed)) > 1e-6 || math.Abs((w0-w1)-washerOwed) > 1e-6 {
				t.Fatalf("separate ledgers failed: gear %v -> %v original=%v extra=%v washer %v -> %v owed=%v", g0, g1, original, owed, w0, w1, washerOwed)
			}
			perf := reelPerfForTest(t, s, s.DB, t.Context(), reel)
			fresh, err := s.buildReelPerformance(t.Context(), after)
			if err != nil || math.Abs(perf.LockedDragKg-fresh.LockedDragKg) > 1e-6 {
				t.Fatal("performance not synchronized")
			}
			previous := after.FieldsJSON
			s.settleFightReelWearState(t.Context(), st, sess.Userid, "14/4")
			if wearReelRow(t, s.DB, t.Context(), reel).FieldsJSON != previous {
				t.Fatal("replay double charge")
			}
			t.Logf("DB_GEAR: %v -> %v, base=%v extra=%v; washer distinct", g0, g1, original, owed)
		})
	}
}

func TestMainDriveTransactionRollback(t *testing.T) {
	s, sess, st, rod, reel := modProductionFixture(t, false)
	row := wearReelRow(t, s.DB, t.Context(), reel)
	before := row.FieldsJSON
	q := fmt.Sprintf("CREATE TRIGGER drive_fail BEFORE UPDATE OF fields_json ON item WHEN OLD.guid='%s' BEGIN SELECT RAISE(ABORT,'owned test'); END", reel)
	if _, err := s.DB.SQL.ExecContext(t.Context(), q); err != nil {
		t.Fatal(err)
	}
	ledger := fightReelWear{valid: true, reelGUID: reel, rodGUID: rod, modExtraMainDrive: .001}
	if s.applyFightReelWear(t.Context(), sess.Userid, ledger, "owned-test", false) {
		t.Fatal("failed transaction reported success")
	}
	if wearReelRow(t, s.DB, t.Context(), reel).FieldsJSON != before {
		t.Fatal("partial gear transaction escaped rollback")
	}
	if _, err := s.DB.SQL.ExecContext(t.Context(), "DROP TRIGGER drive_fail"); err != nil {
		t.Fatal(err)
	}
	st.mu.Lock()
	st.reelWear = ledger
	st.mu.Unlock()
	s.settleFightReelWearState(t.Context(), st, sess.Userid, "14/4")
	after := wearReelRow(t, s.DB, t.Context(), reel).FieldsJSON
	if after == before {
		t.Fatal("no gear-only persistence")
	}
	s.settleFightReelWearState(t.Context(), st, sess.Userid, "14/4")
	if wearReelRow(t, s.DB, t.Context(), reel).FieldsJSON != after {
		t.Fatal("replay charged gear twice")
	}
}

package gameserver

import (
	"math"
	"testing"
	"time"

	"rf4server/internal/store"
)

func TestWear01CommitFailureAndRestart(t *testing.T) {
	s, sess, st, rod, reel := modProductionFixture(t, false)
	ctx := t.Context()
	db := s.DB
	exec := func(q string) {
		t.Helper()
		if _, err := db.SQL.ExecContext(ctx, q); err != nil {
			t.Fatal(err)
		}
	}
	status := func(id string) int {
		t.Helper()
		var v int
		if err := db.SQL.QueryRowContext(ctx, "SELECT status FROM fight_wear_batches WHERE id=?", id).Scan(&v); err != nil {
			t.Fatal(err)
		}
		return v
	}
	original := wearReelRow(t, db, ctx, reel)
	_, _, washer0 := s.reelPartStateFromRow(ctx, original, reelPartCatWasher)
	_, _, drive0 := s.reelPartStateFromRow(ctx, original, reelPartCatGear)
	st.reelWear = fightReelWear{reelGUID: reel, rodGUID: rod, SlipWear: .10, modExtraWasher: .03, modExtraMainDrive: .20}
	exec("CREATE TRIGGER wear_fail_queue BEFORE INSERT ON fight_wear_batches BEGIN SELECT RAISE(ABORT,'injected queue error'); END")
	s.settleFightReelWearState(ctx, st, sess.Userid, "14/4")
	if st.reelWear.staged || st.reelWear.SlipWear != .10 {
		t.Fatal("enqueue failure consumed ledger")
	}
	exec("DROP TRIGGER wear_fail_queue")
	exec("PRAGMA foreign_keys=ON")
	exec("CREATE TABLE wear_test_parent(id INTEGER PRIMARY KEY)")
	exec("CREATE TABLE wear_test_child(id INTEGER REFERENCES wear_test_parent(id) DEFERRABLE INITIALLY DEFERRED)")
	exec("CREATE TRIGGER wear_fail_commit AFTER INSERT ON item_damage_log BEGIN INSERT INTO wear_test_child VALUES(1); END")
	s.settleFightReelWearState(ctx, st, sess.Userid, "14/4")
	id := st.reelWear.batchID
	if id == "" || !st.reelWear.staged || status(id) != 0 {
		t.Fatalf("failed commit was marked complete: id=%q staged=%v status=%d", id, st.reelWear.staged, status(id))
	}
	if got := wearReelRow(t, db, ctx, reel); got.FieldsJSON != original.FieldsJSON || got.Durability != original.Durability {
		t.Fatal("component write survived failed commit")
	}
	exec("DROP TRIGGER wear_fail_commit")
	if err := db.SQL.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := store.Open(db.Path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = reopened.SQL.Close() })
	other := NewServer(s.cfg, s.log, nil)
	other.SetDB(reopened)
	// A registered session with no tunnel rejects the existing 4/22 Push.
	// Replay must only re-read the committed tree, and keep delivery pending.
	peer := newProbeSess(other)
	other.sessions[peer.ID] = peer
	db = reopened
	other.recoverWearBatches(ctx)
	if status(id) != 1 {
		t.Fatal("expected committed batch awaiting 4/22 without a connection")
	}
	final := wearReelRow(t, db, ctx, reel)
	_, _, washer1 := other.reelPartStateFromRow(ctx, final, reelPartCatWasher)
	_, _, drive1 := other.reelPartStateFromRow(ctx, final, reelPartCatGear)
	if math.Abs(washer1-(washer0-.10)) > 1e-6 || math.Abs(drive1-(drive0-.20)) > 1e-6 {
		t.Fatalf("unexpected committed component lives %.8f %.8f", washer1, drive1)
	}
	if !other.processWearBatch(ctx, id) || !other.processWearBatch(ctx, id) {
		t.Fatal("committed replay rejected")
	}
	if v := wearReelRow(t, db, ctx, reel); v.FieldsJSON != final.FieldsJSON {
		t.Fatal("notification retry charged wear twice")
	}
	// Reopening after commit must also only retry delivery.
	if err := db.SQL.Close(); err != nil {
		t.Fatal(err)
	}
	again, err := store.Open(db.Path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = again.SQL.Close() })
	other = NewServer(s.cfg, s.log, nil)
	other.SetDB(again)
	other.recoverWearBatches(ctx)
	if v := wearReelRow(t, again, ctx, reel); v.FieldsJSON != final.FieldsJSON {
		t.Fatal("restart charged committed wear twice")
	}
	t.Logf("deferred FK commit failed, rollback verified; replay washer %.8f -> %.8f, drive %.8f -> %.8f; committed delivery retries unchanged", washer0, washer1, drive0, drive1)
}

func TestWear01InterleavedHighPressure(t *testing.T) {
	s, sess, _, rod, reel := modProductionFixture(t, false)
	ctx := t.Context()
	cfg := s.cfg.FrictionMod
	cfg.LockEnabled = true
	input := newFightWearForTest(10, 5, 10, 1)
	input.modSlipDeadband = 1.05
	now := time.Unix(1000, 0)
	var state frictionModState
	var totalWasher, totalDrive float64
	for _, locked := range []bool{false, true, false} {
		input.setting = 25
		if locked {
			input.setting = 29
			input.lockRigKg = 10
			input.lockTelemetry = &fightTelemetry{Stamina: 1, TensionRatio: 1}
		}
		var washer, drive float64
		for range 42 {
			now = now.Add(time.Second)
			out := state.step(cfg, sess, "same-fight", input, now, true)
			if locked && out.ExtraWasherLife != 0 {
				t.Fatalf("lock sample inherited friction washer loss: %+v", out)
			}
			washer += out.ExtraWasherLife
			drive += out.ExtraMainDriveLife
		}
		if (washer > 0) == locked || drive <= 0 {
			t.Fatalf("mode locked=%v: washer=%v drive=%v", locked, washer, drive)
		}
		batch := fightReelWear{rodGUID: rod, reelGUID: reel, SlipWear: washer, modExtraWasher: washer, modExtraMainDrive: drive}
		if !s.applyFightReelWear(ctx, sess.Userid, batch, "interleave", true) {
			t.Fatal("interleaved batch did not commit")
		}
		totalWasher += washer
		totalDrive += drive
	}
	row := wearReelRow(t, s.DB, ctx, reel)
	_, _, washer := s.reelPartStateFromRow(ctx, row, reelPartCatWasher)
	_, _, drive := s.reelPartStateFromRow(ctx, row, reelPartCatGear)
	if math.Abs(1-washer-totalWasher) > 1e-6 || math.Abs(1-drive-totalDrive) > 1e-6 {
		t.Fatalf("interleaved totals did not match: washer %.8f vs %.8f drive %.8f vs %.8f", 1-washer, totalWasher, 1-drive, totalDrive)
	}
	t.Logf("friction → lock → friction: washer 1 -> %.8f, main drive 1 -> %.8f; no lock washer debit", washer, drive)
}

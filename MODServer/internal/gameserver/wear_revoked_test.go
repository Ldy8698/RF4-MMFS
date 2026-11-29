package gameserver

import "testing"

func TestWear01RevokedTailRetriesWithoutRequest(t *testing.T) {
	s, sess, st, rod, reel := modProductionFixture(t, false)
	ctx := t.Context()
	w := fightReelWear{reelGUID: reel, rodGUID: rod, SlipWear: .1, modExtraMainDrive: .2}
	st.reelWear = w
	if _, err := s.DB.SQL.ExecContext(ctx, "CREATE TRIGGER wear_pause BEFORE INSERT ON fight_wear_batches BEGIN SELECT RAISE(ABORT,'wear staging paused'); END"); err != nil {
		t.Fatal(err)
	}
	s.flushRevokedWear(sess.Userid, st)
	if _, ok := s.wearRevokedRetries.Load(st); !ok {
		t.Fatal("tail was lost instead of queued")
	}
	if _, err := s.DB.SQL.ExecContext(ctx, "DROP TRIGGER wear_pause"); err != nil {
		t.Fatal(err)
	}
	s.retryRevokedWear(ctx)
	s.retryRevokedWear(ctx)
	if _, ok := s.wearRevokedRetries.Load(st); ok {
		t.Fatal("completed tail remained queued")
	}
	got := wearReelRow(t, s.DB, ctx, reel)
	_, _, washer := s.reelPartStateFromRow(ctx, got, reelPartCatWasher)
	_, _, drive := s.reelPartStateFromRow(ctx, got, reelPartCatGear)
	if washer < .89999 || washer > .90001 || drive < .79999 || drive > .80001 {
		t.Fatal(washer, drive)
	}
	t.Logf("revoked tail retried once without a new 14/8 sample; washer %.8f drive %.8f", washer, drive)
}

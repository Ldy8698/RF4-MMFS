package gameserver

import (
	"context"
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"math"
	"os"
	"time"

	"rf4server/internal/proto"
	"rf4server/internal/store"
)

type wearBatch struct {
	Fish, Rod, Reel, Leader, WasherGUID, DriveGUID string
	Stress, Slip, Washer, Drive                    float64
	Detail                                         map[string]any
	Log                                            bool
	Changes                                        *[]wearComponentRef `json:"changes,omitempty"`
	DriveEvidence                                  *wearDriveEvidence  `json:"drive_evidence,omitempty"`
}

type wearDriveEvidence struct{ Base, Extra float64 }

var errWearUnavailable = errors.New("wear target no longer available")
var errWearChanged = errors.New("wear target changed while preparing update")

func wearAmountsValid(w fightReelWear) bool {
	for _, n := range []float64{w.StressSecs, w.SlipWear, w.modExtraWasher, w.modExtraMainDrive} {
		if n < 0 || math.IsNaN(n) || math.IsInf(n, 0) {
			return false
		}
	}
	return true
}

func (s *Server) stageFightWearLocked(ctx context.Context, uid int64, w *fightReelWear, writeLog bool) (fightReelWear, bool) {
	candidate := *w
	pending, ok := candidate.claimLocked()
	if !ok {
		return pending, false
	}
	if s.DB == nil || !wearAmountsValid(pending) || !s.resolveFightReelGUID(ctx, &pending) {
		return pending, false
	}
	if !pending.identityCaptured {
		// Callers restoring a legacy ledger may only have the reel GUID.
		row, err := s.DB.GetItemByGUID(ctx, pending.reelGUID)
		if err != nil && !errors.Is(err, sql.ErrNoRows) {
			return pending, false
		}
		if err == nil && row.UID == uid {
			fields, _ := FieldsFromJSON(row.FieldsJSON)
			pending.washerGUID = s.wearPartGUID(ctx, fields, reelPartCatWasher)
			pending.driveGUID = s.wearPartGUID(ctx, fields, reelPartCatGear)
		}
	}
	if pending.batchID == "" {
		w.batchID = rand.Text()
		pending.batchID = w.batchID
	}
	batch := wearBatch{Fish: pending.fishGUID, Rod: pending.rodGUID, Reel: pending.reelGUID,
		Leader: pending.leaderGUID, WasherGUID: pending.washerGUID, DriveGUID: pending.driveGUID,
		Stress: pending.StressSecs, Slip: pending.SlipWear, Washer: pending.modExtraWasher, Drive: pending.modExtraMainDrive,
		Detail: fightWearDetailFields(pending, clampUnit(pending.SlipWear), nil), Log: writeLog}
	body, err := json.Marshal(batch)
	if err == nil {
		_, err = s.DB.SQL.ExecContext(ctx, "INSERT INTO fight_wear_batches(id,uid,payload) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING", pending.batchID, uid, string(body))
	}
	if err != nil {
		s.log.Warn("fight wear batch remains in memory", "batch", pending.batchID, "error", err)
		return pending, false
	}
	*w = pending
	return pending, true
}

// Prepare from committed snapshots outside the transaction. Recheck each
// snapshot inside it before writing so concurrent repair/swap is not lost.
type wearItemEdit struct{ before, after store.Item }

func (s *Server) writeWearEdit(ctx context.Context, tx *sql.Tx, edit wearItemEdit) error {
	old, row := edit.before, edit.after
	current, err := s.DB.GetItemByGUIDTx(ctx, tx, old.GUID)
	if err != nil {
		return err
	}
	if current == nil || current.UID != old.UID || current.FieldsJSON != old.FieldsJSON ||
		current.Qty != old.Qty || current.Durability != old.Durability ||
		current.Workmanship != old.Workmanship || current.RigGUID != old.RigGUID ||
		current.ItemID != old.ItemID || current.WireClass != old.WireClass {
		return errWearChanged
	}
	return s.DB.UpdateItemFieldsTx(ctx, tx, row.GUID, row.FieldsJSON, row.Qty, row.Durability, row.Workmanship, row.RigGUID)
}

func (s *Server) syncWearBatch(ctx context.Context, uid int64, id string, batch wearBatch) bool {
	sessions := s.sessionsForUID(uid)
	if len(sessions) == 0 {
		return false
	}
	if batch.Changes != nil {
		children, standalone, err := s.loadChangedWearParts(ctx, uid, *batch.Changes)
		if err != nil {
			return false
		}
		ok := true
		for _, session := range sessions {
			for _, group := range [][]committedWearPart{children, standalone} {
				if len(group) == 0 {
					continue
				}
				trees := make([]*proto.Value, 0, len(group))
				for _, part := range group {
					trees = append(trees, part.tree)
				}
				callID := session.Push(4, 22, proto.Args(proto.S("61"), trees...))
				if callID == 0 {
					ok = false
				}
				if os.Getenv("WEAR01_EVIDENCE") == "1" {
					for _, part := range group {
						s.logChangedWearPart(ctx, uid, id, batch.Reel, callID, part)
					}
				}
			}
		}
		return ok
	}
	// Committed outbox entries from older binaries did not persist a delta.
	trees, err := s.fightWearComponentTrees(ctx, uid, fightReelWear{rodGUID: batch.Rod, reelGUID: batch.Reel})
	if err != nil {
		return false
	}
	var leader *proto.Value
	if batch.Leader != "" {
		row, err := s.DB.GetItemByGUID(ctx, batch.Leader)
		if err != nil && !errors.Is(err, sql.ErrNoRows) {
			return false
		}
		if row != nil && row.UID == uid {
			leader, err = s.ItemToTree(ctx, row)
			if err != nil {
				return false
			}
		}
	}
	ok := true
	for _, session := range sessions {
		if len(trees) > 0 {
			callID := session.Push(4, 22, proto.Args(proto.S("61"), trees...))
			if callID == 0 {
				ok = false
			}
			if os.Getenv("WEAR01_EVIDENCE") == "1" {
				s.logWearPacket(ctx, uid, id, batch, callID, trees)
			}
		}
		if leader != nil && session.Push(4, 22, proto.Args(proto.S("61"), leader)) == 0 {
			ok = false
		}
	}
	return ok
}

func (s *Server) logChangedWearPart(ctx context.Context, uid int64, id, reel string, callID uint32, part committedWearPart) {
	child, ref := part.tree, part.ref
	life := wearPartWireLife(child)
	if ref.Owner == ref.GUID {
		idx := fieldIdxByCS(child.Class, csDurability)
		if fieldOpAt(child.Class, idx) == "FLOAT" {
			field := child.Field(idx)
			life = float64(field.F32())
		}
	}
	s.log.InfoContext(ctx, "WEAR01_PACKET", "batch", id, "uid", uid, "reel", reel,
		"owner_guid", ref.Owner, "category", ref.Category, "part", wearCategoryLabel(ref.Category), "part_guid", ref.GUID,
		"guid_index", fieldIdxByCS(child.Class, csGUID), "life_index", fieldIdxByCS(child.Class, csDurability),
		"version_index", fieldIdxByCS(child.Class, csCreated), "version", u64Of(child.Field(fieldIdxByCS(child.Class, csCreated)).Num),
		"durability", life, "call_id", callID)
}

func wearCategoryLabel(cat int64) string {
	switch cat {
	case reelPartCatWasher:
		return "washer"
	case reelPartCatGear:
		return "main_drive"
	case reelPartCatOil:
		return "oil"
	case reelPartCatBearing:
		return "bearing"
	case reelPartCatSpool:
		return "spool"
	case reelPartCatRodBlank:
		return "rod_blank"
	case reelPartCatGuides:
		return "rod_guides"
	case gearCatLeader, gearCatLeaderWire:
		return "leader"
	default:
		return "component"
	}
}

// Record only the two wear components from the payload given to Session.Push.
func (s *Server) logWearPacket(ctx context.Context, uid int64, id string, batch wearBatch, callID uint32, trees []*proto.Value) {
	for _, child := range trees {
		guidIndex := fieldIdxByCS(child.Class, csGUID)
		lifeIndex := fieldIdxByCS(child.Class, csDurability)
		if guidIndex < 0 || lifeIndex < 0 || !validReelChildWearLife(child) {
			continue
		}
		guid := child.Field(guidIndex).Hex
		part := ""
		switch {
		case guid != "" && guid == batch.WasherGUID:
			part = "washer"
		case guid != "" && guid == batch.DriveGUID:
			part = "main_drive"
		default:
			continue
		}
		s.log.InfoContext(ctx, "WEAR01_PACKET", "batch", id, "uid", uid, "reel", batch.Reel, "part", part,
			"part_guid", guid, "guid_index", guidIndex, "life_index", lifeIndex,
			"durability", reelChildDurability(child), "call_id", callID)
	}
}

func (s *Server) processWearBatch(ctx context.Context, id string) bool {
	s.fightWearMu.Lock()
	defer s.fightWearMu.Unlock()
	var uid int64
	var payload string
	var status int
	if err := s.DB.SQL.QueryRowContext(ctx, "SELECT uid,payload,status FROM fight_wear_batches WHERE id=?", id).Scan(&uid, &payload, &status); err != nil {
		return false
	}
	if status == 2 || status == 3 {
		return status == 2
	}
	var b wearBatch
	if json.Unmarshal([]byte(payload), &b) != nil {
		return false
	}
	if status == 0 {
		w := fightReelWear{batchID: id, fishGUID: b.Fish, rodGUID: b.Rod, reelGUID: b.Reel, leaderGUID: b.Leader,
			StressSecs: b.Stress, SlipWear: b.Slip, modExtraWasher: b.Washer, modExtraMainDrive: b.Drive, washerGUID: b.WasherGUID, driveGUID: b.DriveGUID}
		err := s.commitFightWear(ctx, uid, w, &b)
		if errors.Is(err, errWearUnavailable) {
			_, _ = s.DB.SQL.ExecContext(ctx, "UPDATE fight_wear_batches SET status=3 WHERE id=? AND status=0", id)
			s.log.Warn("fight wear target unavailable", "batch", id, "reel", b.Reel)
			return false
		}
		if err != nil {
			s.log.Warn("fight wear batch pending", "batch", id, "error", err)
			return false
		}
		if os.Getenv("WEAR01_EVIDENCE") == "1" {
			fields := []any{"batch", id, "uid", uid, "reel", b.Reel, "rod", b.Rod, "fish", b.Fish,
				"total_slip_life", b.Slip, "extra_washer_life", b.Washer, "extra_main_drive_life", b.Drive,
				"terminal_or_rollover", b.Log, "authority", b.Detail["authority"]}
			if b.DriveEvidence != nil {
				fields = append(fields, "base_drive_applied", b.DriveEvidence.Base, "extra_drive_applied", b.DriveEvidence.Extra)
			}
			s.log.InfoContext(ctx, "WEAR01_COMMIT", fields...)
		}
	}
	if s.syncWearBatch(ctx, uid, id, b) {
		_, _ = s.DB.SQL.ExecContext(ctx, "UPDATE fight_wear_batches SET status=2,payload='' WHERE id=? AND status=1", id)
	}
	return true
}

func (s *Server) recoverWearBatches(ctx context.Context) {
	// Pending debits take precedence. A rotating cursor is unnecessary for
	// committed rows because only users with a live session need sync now.
	for _, status := range []int{0, 1} {
		rows, err := s.DB.SQL.QueryContext(ctx, "SELECT id,uid FROM fight_wear_batches WHERE status=? ORDER BY rowid", status)
		if err != nil {
			continue
		}
		var ids []string
		for rows.Next() {
			var id string
			var uid int64
			if rows.Scan(&id, &uid) == nil && (status == 0 || len(s.sessionsForUID(uid)) > 0) {
				ids = append(ids, id)
				if len(ids) == 64 {
					break
				}
			}
		}
		_ = rows.Close()
		for _, id := range ids {
			s.processWearBatch(ctx, id)
		}
	}
}

func (s *Server) runWearRecovery(stop <-chan struct{}, done chan<- struct{}) {
	defer close(done)
	if s.DB == nil {
		return
	}
	ticker := time.NewTicker(2 * time.Second)
	defer ticker.Stop()
	for {
		ctx, cancel := context.WithTimeout(s.dbCtx(), 5*time.Second)
		s.retryRevokedWear(ctx)
		s.recoverWearBatches(ctx)
		cancel()
		select {
		case <-stop:
			return
		case <-ticker.C:
		}
	}
}

func (s *Server) wearPartGUID(ctx context.Context, fields []proto.Field, category int64) string {
	child, _, _, ok := s.selectedReelPart(ctx, fields, category)
	if !ok || child == nil || !validReelChildWearLife(child) {
		return ""
	}
	idx := fieldIdxByCS(child.Class, csGUID)
	if idx < 0 || idx >= len(child.Fields) {
		return ""
	}
	part := child.Field(idx).Hex
	if raw, err := hex.DecodeString(part); err == nil && len(raw) == 16 {
		return part
	}
	return ""
}

// Keep the existing production default. Overrides are bounded to avoid
// converting a fast telemetry feed into per-frame storage writes.
func (s *Server) wearBatchInterval() float64 {
	seconds := s.tunableF("fight_wear_batch_interval_seconds", fightWearStreamIntervalSeconds)
	if seconds < 0.5 || seconds > 10 || math.IsNaN(seconds) {
		return fightWearStreamIntervalSeconds
	}
	return seconds
}

func (s *Server) flushWearSegmentLocked(uid int64, ledger *fightReelWear, now time.Time) (fightReelWear, bool) {
	pending, ok := s.stageFightWearLocked(s.dbCtx(), uid, ledger, false)
	if ok {
		ledger.SlipTicks, ledger.SlipSecs, ledger.SlipWear = 0, 0, 0
		ledger.StressSecs, ledger.BreakHits = 0, 0
		ledger.modExtraWasher, ledger.modExtraMainDrive = 0, 0
		ledger.nativeAuthority = false
		ledger.staged, ledger.batchID, ledger.lastFlushAt = false, "", now
	}
	return pending, ok
}

// Called only after the relevant authorization was withdrawn. No interval is
// invented between the latest measurement and a put/switch/disconnect event.
func (s *Server) flushRevokedWear(uid int64, st *FishState) {
	if s.DB == nil {
		return
	}
	st.mu.Lock()
	pending, ok := s.flushWearSegmentLocked(uid, &st.reelWear, time.Now())
	copy := st.reelWear
	if _, owed := copy.claimLocked(); !ok && owed && wearAmountsValid(copy) {
		s.wearRevokedRetries.Store(st, uid)
	} else {
		s.wearRevokedRetries.Delete(st)
	}
	st.mu.Unlock()
	if ok {
		s.processWearBatch(s.dbCtx(), pending.batchID)
	}
}

func (s *Server) retryRevokedWear(ctx context.Context) {
	s.wearRevokedRetries.Range(func(key, value any) bool {
		if ctx.Err() != nil {
			return false
		}
		s.flushRevokedWear(value.(int64), key.(*FishState))
		return true
	})
}

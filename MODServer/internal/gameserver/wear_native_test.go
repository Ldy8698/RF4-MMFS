package gameserver

import (
	"bytes"
	"encoding/json"
	"math"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"rf4server/internal/config"
	"rf4server/internal/logging"
)

func TestWear01NativeInputAndStreaming(t *testing.T) {
	t.Run("formal", func(t *testing.T) { testWearNativeStreaming(t, 2) })
	t.Run("profile01", func(t *testing.T) { testWearNativeStreaming(t, 3) })
	t.Run("perfect23", func(t *testing.T) { testWearNativeStreaming(t, 4) })
	t.Run("reward24", func(t *testing.T) { testWearNativeStreaming(t, 5) })
	t.Run("reward24_R2", func(t *testing.T) { testWearNativeStreaming(t, 5, lockBCV24R2Profile) })
}

func TestFightResumeIPCRequiresSameLiveCastAndFreshTelemetry(t *testing.T) {
	s, sess, fight, rod, reel := modProductionFixture(t, false)
	s.lockBCV24Enabled = true
	s.dynamicFatigueWindow = 12 * time.Second
	sess.localPeer = true
	s.sessions[sess.ID] = sess
	fight.castGeneration = 44
	fight.reelWear.reelGUID = reel
	req := fightResumeRequest{Rod: rod, Reel: reel, Fish: fight.Pending.FishGUID, Cast: 44, FeedSequence: 3}
	other := s.selectFishingRod(sess.Userid, baitTestRod(t, s))
	h := &fatigueIPC{server: s, uid: sess.Userid, session: sess, nonce: "bound", epoch: "current", token: "Bearer test", sequence: 3}
	server := httptest.NewServer(h)
	defer server.Close()
	post := func(body fightResumeRequest, nonce string, want int) {
		t.Helper()
		payload, err := json.Marshal(body)
		if err != nil {
			t.Fatal(err)
		}
		request, err := http.NewRequest(http.MethodPost, server.URL+"/v1/fight-resume", bytes.NewReader(payload))
		if err != nil {
			t.Fatal(err)
		}
		request.Header.Set("Authorization", "Bearer test")
		request.Header.Set("X-Fatigue-Epoch", "current")
		request.Header.Set("X-Fatigue-Session", nonce)
		response, err := server.Client().Do(request)
		if err != nil {
			t.Fatal(err)
		}
		response.Body.Close()
		if response.StatusCode != want {
			t.Fatalf("resume HTTP %d, want %d", response.StatusCode, want)
		}
	}
	other.mu.Lock()
	other.Hooked, other.CastActive = true, true
	other.Pending = &RolledFish{FishGUID: newFishGUID(), GearGUID: other.GearGuid}
	other.mu.Unlock()
	post(req, "bound", 409)
	other.mu.Lock()
	other.Hooked, other.CastActive, other.Pending = false, false, nil
	other.mu.Unlock()
	wrong := req
	wrong.Cast++
	post(wrong, "bound", 409)
	post(req, "wrong-session", 409)
	post(req, "bound", 204)
	post(req, "bound", 409)
	d := fatigueDirective{}
	h.snapshot(sess, &d)
	if s.fishingState(sess.Userid) != fight || d.LocalLock != nil || d.LocalLockStatus != "14_8_WAITING_FOR_SCOPED_SAMPLE" {
		t.Fatalf("resume must wait for fresh load from the restored fight: %+v", d)
	}
}

func testWearNativeStreaming(t *testing.T, version int, profiles ...string) {
	t.Helper()
	v2, v23 := version >= 3, version >= 4
	v24 := version == 5
	s, sess, st, rod, reel := modProductionFixture(t, false)
	if err := s.DB.TunableSet(t.Context(), "wear_native_lock_drive_per_gain_s", "0.000001", "test candidate"); err != nil {
		t.Fatal(err)
	}
	s.tunAt = time.Time{}
	s.nativeWearEnabled = true
	s.lockBCV2Enabled = v2
	s.lockBCV23Enabled = v23
	s.lockBCV24Enabled = v24
	if len(profiles) != 0 {
		s.lockBCV24Selected = profiles[0]
	}
	if v2 {
		// Make one 250ms B debit visible at float32 life precision.
		s.lockBCV2Cost = .00001
	}
	s.dynamicFatigueWindow = 12 * time.Second
	sess.localPeer = true
	s.sessions[sess.ID] = sess
	h := &fatigueIPC{server: s, uid: sess.Userid, session: sess, nonce: "bound", epoch: "current", token: "Bearer test", sequence: 3}
	server := httptest.NewServer(h)
	defer server.Close()
	now := time.Now()
	st.mu.Lock()
	st.castGeneration = 7
	fish := st.Pending
	st.reelWear = s.fightReelCache(t.Context(), sess.Userid, rod, fish)
	st.dynamicFatigue = dynamicFatigue{owner: sess, fish: fish.FishGUID, rod: rod, reel: reel, cast: 7, inputStatus: "14_8_READY",
		policy: fatiguePolicy{window: 12 * time.Second, last: fatigueSample{at: now, gear: 29, load: 1, telemetry: true}}, limit: 10}
	st.mu.Unlock()
	initial := wearReelRow(t, s.DB, t.Context(), reel)
	post := func(event nativeWearEvent, auth, nonce string, want int) {
		t.Helper()
		payload, err := json.Marshal(event)
		if err != nil {
			t.Fatal(err)
		}
		req, err := http.NewRequest("POST", server.URL+"/v1/wear-native", bytes.NewReader(payload))
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set("Authorization", auth)
		req.Header.Set("X-Fatigue-Epoch", "current")
		req.Header.Set("X-Fatigue-Session", nonce)
		resp, err := server.Client().Do(req)
		if err != nil {
			t.Fatal(err)
		}
		resp.Body.Close()
		if resp.StatusCode != want {
			t.Fatalf("event %+v returned %d, expected %d", event, resp.StatusCode, want)
		}
	}
	event := nativeWearEvent{Version: 2, Fish: fish.FishGUID, Rod: rod, Reel: reel, Cast: 7, FeedSequence: 3,
		Sequence: 1, SampleMS: 200, Gear: 29, Ratio: 1, Mode: "LOCK_B", Profile: "FORMAL", Benefit: &nativeLockBenefit{Multiplier: 2, Baseline: 1, Millis: 250, Writes: 10, Matched: 10}}
	eventBRate := 1.
	if v2 {
		post(event, h.token, h.nonce, 400)
		event.Version, event.Profile, event.Pressure = 3, lockBCV2Profile, 1
		if v23 {
			event.Version, event.Profile = 4, lockBCV23Profile
		}
		if v24 {
			event.Version, event.Profile = 5, s.lockBCV24ProfileID()
		}
		event.Ratio, eventBRate = .48, .48
		event.Benefit.Writes = 5
		// The authentic native reader observed 29 before slow 14/8 did.
		st.mu.Lock()
		st.dynamicFatigue.policy.last.gear = 28
		st.mu.Unlock()
	}
	post(event, "Bearer wrong", h.nonce, 403)
	post(event, h.token, "previous", 409)
	bad := event
	bad.Profile = "TEST_PROFILE"
	if len(profiles) != 0 {
		bad.Profile = lockBCV24Profile
	}
	post(bad, h.token, h.nonce, 400)
	bad = event
	bad.Cast++
	post(bad, h.token, h.nonce, 409)
	post(event, h.token, h.nonce, 204)
	post(event, h.token, h.nonce, 409)
	// Advance only the authenticated receipt clock. The active fight stays hooked.
	st.mu.Lock()
	st.wearNative.at = time.Now().Add(-300 * time.Millisecond)
	st.mu.Unlock()
	event.Sequence++
	event.SampleMS += 250
	post(event, h.token, h.nonce, 204)
	got := wearReelRow(t, s.DB, t.Context(), reel)
	_, _, life := s.reelPartStateFromRow(t.Context(), got, reelPartCatGear)
	_, _, washer := s.reelPartStateFromRow(t.Context(), got, reelPartCatWasher)
	if life >= 1 || washer != 1 || got.FieldsJSON == initial.FieldsJSON {
		t.Fatalf("expected visible drive-only change, life=%g washer=%g", life, washer)
	}
	if v2 {
		want := 1 - lockBCV2Drive(s.lockBCV2Cost, math.Pow(eventBRate, 2.2), 1, .5, .25, 1)
		if math.Abs(life-want) > 3e-8 {
			t.Fatalf("V2 B life %.9f want %.9f", life, want)
		}
	}
	batches := 0
	if err := s.DB.SQL.QueryRow("SELECT COUNT(*) FROM fight_wear_batches WHERE status=1").Scan(&batches); err != nil || batches != 1 {
		t.Fatal(batches, err)
	}
	st.mu.Lock()
	if !st.Hooked || st.Resolved {
		t.Fatal("stream relied on terminal")
	}
	st.dynamicFatigue.policy.last.at = time.Now()
	st.mu.Unlock()
	event.Sequence++
	event.SampleMS += 250
	event.Mode = "LOCK_C"
	event.Benefit = &nativeLockBenefit{Multiplier: 4.5, Baseline: 1.5, Millis: 250, Writes: 10, Matched: 10}
	if v2 {
		event.Ratio, event.Benefit.Multiplier = .67, 7
	}
	if v24 {
		event.Benefit = nil // First C endpoint still follows a B grant.
	}
	post(event, h.token, h.nonce, 204)
	st.mu.Lock()
	st.wearNative.at = time.Now().Add(-300 * time.Millisecond)
	st.reelWear.lastFlushAt = time.Now().Add(-time.Minute)
	st.mu.Unlock()
	event.Sequence++
	event.SampleMS += 250
	if v24 {
		event.Mode = "NORMAL" // A final C receipt accompanies the next stage.
		event.Benefit = &nativeLockBenefit{Multiplier: 7, Baseline: 1.5, Millis: 250, Writes: 10, Matched: 10}
	}
	post(event, h.token, h.nonce, 204)
	got = wearReelRow(t, s.DB, t.Context(), reel)
	_, _, cLife := s.reelPartStateFromRow(t.Context(), got, reelPartCatGear)
	_, _, cWasher := s.reelPartStateFromRow(t.Context(), got, reelPartCatWasher)
	if cLife >= life || cWasher != 1 || life-cLife <= 1-life {
		t.Fatalf("lock C effect must exceed B over the same 250ms: B=%g C=%g washer=%g", life, cLife, cWasher)
	}
	if v2 {
		want := life - lockBCV2Drive(s.lockBCV2Cost, math.Pow(.67, 2.2), 5.5, 1, .25, 2.5)
		if math.Abs(cLife-want) > 6e-8 {
			t.Fatalf("V2 C life %.9f want %.9f", cLife, want)
		}
	}
	t.Logf("active Fish SQLite gear 1 -> %.8f (B) -> %.8f (C); washer unchanged", life, cLife)
	if v23 {
		event.Sequence++
		event.SampleMS += 250
		ready := event
		ready.Mode, ready.Benefit = "NORMAL", nil
		post(ready, h.token, h.nonce, 204)
		event.Sequence++
		event.SampleMS += 250
		bad := event
		bad.Benefit = &nativeLockBenefit{Multiplier: 10, Baseline: 1, Millis: 250, Writes: 10, Matched: 10}
		if v24 {
			bad.Benefit.Multiplier = 10.001
		}
		post(bad, h.token, h.nonce, 400)
		event.Mode, event.PerfectAttempt, event.Ratio, event.Benefit = "LOCK_PERFECT", 1, .75, nil
		perfectLoad := .75
		if v24 {
			perfectLoad = .90
			event.Ratio = perfectLoad
		}
		post(event, h.token, h.nonce, 204) // Target only, zero cost.
		if row := wearReelRow(t, s.DB, t.Context(), reel); row.FieldsJSON != got.FieldsJSON {
			t.Fatal("perfect target without proof consumed durability")
		}
		st.mu.Lock()
		st.wearNative.at = time.Now().Add(-300 * time.Millisecond)
		st.reelWear.lastFlushAt = time.Now().Add(-time.Minute)
		st.dynamicFatigue.policy.last.at = time.Now()
		st.mu.Unlock()
		event.Sequence++
		event.SampleMS += 250
		event.Benefit = &nativeLockBenefit{Multiplier: 10, Baseline: 2, Millis: 250, Writes: 8, Matched: 10}
		if !v24 {
			post(event, h.token, h.nonce, 400)
		}
		event.Benefit.PerfectWrites = 8
		perfectPeak := event.perfectPeakCap()
		event.Benefit.Multiplier = perfectPeak + .001
		post(event, h.token, h.nonce, 400)
		event.Benefit.Multiplier = perfectPeak
		if v24 {
			event.Mode, event.PerfectAttempt = "NORMAL", 0
		}
		post(event, h.token, h.nonce, 204)
		post(event, h.token, h.nonce, 409)
		got = wearReelRow(t, s.DB, t.Context(), reel)
		_, _, perfectLife := s.reelPartStateFromRow(t.Context(), got, reelPartCatGear)
		want := cLife - lockBCV2Drive(s.lockBCV2Cost, math.Pow(perfectLoad, 2.2), perfectPeak-2, .8, .25, 2.5)
		if math.Abs(perfectLife-want) > 6e-8 {
			t.Fatalf("perfect SQLite %.9f want %.9f", perfectLife, want)
		}
		var payload string
		var batch wearBatch
		if err := s.DB.SQL.QueryRow("SELECT payload FROM fight_wear_batches WHERE status=1 ORDER BY rowid DESC LIMIT 1").Scan(&payload); err != nil ||
			json.Unmarshal([]byte(payload), &batch) != nil || batch.Changes == nil || len(*batch.Changes) != 1 ||
			(*batch.Changes)[0].Category != reelPartCatGear {
			t.Fatal("perfect update did not produce the existing single drive 4/22 record")
		}
		t.Logf("confirmed perfect 10x changes only drive %.9f -> %.9f", cLife, perfectLife)
		cLife = perfectLife
	}
	if v2 {
		full := event
		full.Sequence++
		full.SampleMS += 250
		full.Mode, full.Benefit, full.FatigueCapped = "NORMAL", nil, true
		full.PerfectAttempt = 0
		post(full, h.token, h.nonce, 204)
		post(full, h.token, h.nonce, 409)
		st.mu.Lock()
		// Simulate a put-down/retake clearing the ordinary live wear lease.
		// Only normal mechanical stress remains available to this batch.
		st.wearNative = nativeWearLease{}
		st.dynamicFatigue.policy.last.at = time.Now()
		st.reelWear.StressSecs = 12
		st.reelWear.lastFlushAt = time.Now().Add(-time.Minute)
		st.mu.Unlock()
		event.Sequence = full.Sequence + 1
		event.SampleMS = full.SampleMS + 250
		if v24 {
			event.Mode, event.PerfectAttempt = "LOCK_PERFECT", 1
		}
		post(event, h.token, h.nonce, 409)
		full.Sequence, full.SampleMS = event.Sequence, event.SampleMS
		post(full, h.token, h.nonce, 204)
		got = wearReelRow(t, s.DB, t.Context(), reel)
		_, _, cappedLife := s.reelPartStateFromRow(t.Context(), got, reelPartCatGear)
		var lastPayload string
		err := s.DB.SQL.QueryRow("SELECT payload FROM fight_wear_batches WHERE status=1 ORDER BY rowid DESC LIMIT 1").Scan(&lastPayload)
		var cappedBatch wearBatch
		if err != nil || json.Unmarshal([]byte(lastPayload), &cappedBatch) != nil ||
			cappedBatch.Drive != 0 || cappedBatch.DriveEvidence == nil || cappedBatch.DriveEvidence.Base <= 0 ||
			cappedBatch.DriveEvidence.Extra != 0 || cappedLife >= cLife {
			t.Fatalf("capped batch must contain base drive only: life=%g, %+v, %v", cappedLife, cappedBatch, err)
		}
		t.Logf("confirmed full: base %.9g extra %.9g SQLite drive %.9f -> %.9f", cappedBatch.DriveEvidence.Base, cappedBatch.DriveEvidence.Extra, cLife, cappedLife)
	}
	st.mu.Lock()
	st.wearPut = true
	st.wearNative = nativeWearLease{}
	st.mu.Unlock()
	event.Sequence++
	event.SampleMS += 250
	post(event, h.token, h.nonce, 409)
	if v := wearReelRow(t, s.DB, t.Context(), reel); v.FieldsJSON != got.FieldsJSON {
		t.Fatal("put rod charged wear")
	}

	// A new valid scope can add native heat wear exactly once on top of
	// a nonzero base slip ledger. Neither the mode label nor a grant is
	// interpreted as a second washer debit.
	st.mu.Lock()
	st.wearPut = false
	st.castGeneration++
	st.dynamicFatigue.cast = st.castGeneration
	st.dynamicFatigue.policy.last.gear = 28
	st.dynamicFatigue.policy.last.at = time.Now()
	st.reelWear.SlipWear = .003
	st.reelWear.lastFlushAt = time.Now()
	st.mu.Unlock()
	event.Cast++
	event.Sequence++
	event.SampleMS += 250
	event.Gear, event.Mode, event.Heat, event.Benefit = 28, "FRICTION_B", .85, nil
	event.PerfectAttempt = 0
	event.Ratio = 1
	post(event, h.token, h.nonce, 204)
	st.mu.Lock()
	st.wearNative.at = time.Now().Add(-300 * time.Millisecond)
	st.reelWear.lastFlushAt = time.Now().Add(-time.Minute)
	st.mu.Unlock()
	event.Sequence++
	event.SampleMS += 250
	post(event, h.token, h.nonce, 204)
	post(event, h.token, h.nonce, 409)
	got = wearReelRow(t, s.DB, t.Context(), reel)
	_, _, washer = s.reelPartStateFromRow(t.Context(), got, reelPartCatWasher)
	const expected = 1 - .003 - .000005*2*.25*.1
	if math.Abs(washer-expected) > 8e-8 {
		t.Fatalf("hot washer debit %.9f want %.9f", washer, expected)
	}
	var payload string
	if err := s.DB.SQL.QueryRow("SELECT payload FROM fight_wear_batches WHERE status=1 ORDER BY rowid DESC LIMIT 1").Scan(&payload); err != nil {
		t.Fatal(err)
	}
	var batch wearBatch
	if err := json.Unmarshal([]byte(payload), &batch); err != nil || batch.Changes == nil {
		t.Fatalf("hot batch has no component outbox: %v", err)
	}
	parts, _, err := s.loadChangedWearParts(t.Context(), sess.Userid, *batch.Changes)
	if err != nil || len(parts) != 2 {
		t.Fatalf("hot batch must contain washer and drive deltas: %+v %v", parts, err)
	}
	t.Logf("overheat SQLite washer %.9f, base and native debit applied once; 4/22 candidates %d", washer, len(parts))
}

func TestWear01FullFatigueScope(t *testing.T) {
	s := NewServer(config.Game{}, logging.Discard(), nil)
	st, sess := &FishState{}, &Session{}
	now := time.Now()
	full := nativeWearEvent{Version: 3, Profile: lockBCV2Profile, Fish: "first", Cast: 1,
		Sequence: 1, FeedSequence: 1, SampleMS: 100, Pressure: 1, Gear: 29, Ratio: .8,
		Mode: "NORMAL", FatigueCapped: true}
	if !full.valid() || !s.addNativeWearLocked(st, sess, full, now) {
		t.Fatal("valid cap not accepted")
	}
	lock := full
	lock.Sequence, lock.SampleMS, lock.Mode, lock.FatigueCapped = 2, 250, "LOCK_C", false
	if s.addNativeWearLocked(st, sess, lock, now.Add(150*time.Millisecond)) {
		t.Fatal("same fish wrongly rearmed")
	}
	lock.Sequence, lock.Fish, lock.Cast = 3, "next", 2
	if !s.addNativeWearLocked(st, sess, lock, now.Add(200*time.Millisecond)) {
		t.Fatal("next fish inherited cap")
	}
}

func TestWear01NativeBenefitAndOverheat(t *testing.T) {
	s := NewServer(config.Game{FrictionMod: config.FrictionMod{MainDriveEnabled: true}}, logging.Discard(), nil)
	check := func(got, want float64) {
		t.Helper()
		if math.Abs(got-want) > 1e-14 {
			t.Fatalf("got %.16g want %.16g", got, want)
		}
	}
	now := time.Now()
	base := nativeWearEvent{Version: 2, Profile: "FORMAL", Sequence: 1, FeedSequence: 1,
		SampleMS: 1000, Gear: 29, Ratio: .92, Mode: "LOCK_B", Cast: 1}
	sess := &Session{}
	s.tunCache = map[string]float64{}
	s.tunAt = now
	measure := func(first, next nativeWearEvent, gap time.Duration) fightReelWear {
		t.Helper()
		next.Sequence = first.Sequence + 1
		next.SampleMS = first.SampleMS + gap.Milliseconds()
		st := &FishState{reelWear: fightReelWear{SlipWear: .01, StressSecs: 7}}
		if !s.addNativeWearLocked(st, sess, first, now) || !s.addNativeWearLocked(st, sess, next, now.Add(gap)) {
			t.Fatal("unexpected refusal of fixture")
		}
		before := st.reelWear
		if s.addNativeWearLocked(st, sess, next, now.Add(gap+time.Millisecond)) || st.reelWear.SlipWear != before.SlipWear || st.reelWear.modExtraMainDrive != before.modExtraMainDrive {
			t.Fatal("replay billed twice")
		}
		return before
	}
	proof := nativeLockBenefit{Multiplier: 2, Baseline: 1.5, Millis: 150, Writes: 2, Matched: 4}
	verified := base
	verified.Benefit = &proof
	check(measure(base, verified, 250*time.Millisecond).modExtraMainDrive, 0) // default disabled
	s.tunCache["wear_native_lock_drive_per_gain_s"] = .000001
	qualifying := .000001 * math.Pow(.92, 2.2) * .5 * .5 * .15
	check(measure(base, verified, 250*time.Millisecond).modExtraMainDrive, qualifying)
	check(measure(base, base, 250*time.Millisecond).modExtraMainDrive, 0)
	lower := proof
	lower.Multiplier = 1.75
	down := verified
	down.Benefit = &lower
	check(measure(base, down, 250*time.Millisecond).modExtraMainDrive, qualifying/2)
	lower.Multiplier = 1.5
	check(measure(base, down, 250*time.Millisecond).modExtraMainDrive, 0)
	check(measure(base, verified, 651*time.Millisecond).modExtraMainDrive, 0)
	interrupted := verified
	interrupted.GearRevision++
	check(measure(base, interrupted, 250*time.Millisecond).modExtraMainDrive, 0)
	interrupted = verified
	interrupted.Cast++
	check(measure(base, interrupted, 250*time.Millisecond).modExtraMainDrive, 0)
	weaker := verified
	weaker.Ratio = .78
	check(measure(base, weaker, 250*time.Millisecond).modExtraMainDrive, qualifying*math.Pow(.78/.92, 2.2))

	warm := base
	warm.Mode, warm.Gear, warm.Heat = "FRICTION_A", 28, .6
	hot := warm
	hot.Mode, hot.Heat = "FRICTION_B", .85
	cold := warm
	cold.Mode, cold.Heat = "NORMAL", .3
	a, b := measure(warm, warm, 250*time.Millisecond), measure(hot, hot, 250*time.Millisecond)
	check(b.modExtraWasher, 2*a.modExtraWasher)
	check(b.modExtraMainDrive, 2*a.modExtraMainDrive)
	check(b.SlipWear, .01+b.modExtraWasher)
	check(b.StressSecs, 7)
	check(measure(hot, cold, 250*time.Millisecond).modExtraWasher, 0)
	check(measure(warm, hot, 250*time.Millisecond).modExtraWasher, 0)
	if !hot.valid() || !verified.valid() {
		t.Fatal("valid evidence rejected")
	}
	hot.Heat = .75
	legacy := verified
	legacy.Version = 1
	bad := proof
	bad.Writes = bad.Matched + 1
	invalid := verified
	invalid.Benefit = &bad
	if hot.valid() || legacy.valid() || invalid.valid() {
		t.Fatal("unsupported evidence accepted")
	}
}

func TestWear01V24ReceiptAuthority(t *testing.T) {
	endpoint := nativeWearEvent{Ratio: .90}
	proof := nativeLockBenefit{Multiplier: 10, Baseline: 3.2, Millis: 100, Writes: 8, Matched: 10}
	issued := nativeWearEvent{Mode: "LOCK_C", Ratio: .90}
	if issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("ordinary receipt exceeded 7x")
	}
	issued.Mode, issued.PerfectAttempt, issued.Ratio = "LOCK_PERFECT", 1, .75
	proof.PerfectWrites = 8
	if issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("receipt exceeded the peak authorized by the issuing load")
	}
	proof.Multiplier = 8
	if !issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("valid 8x receipt was rejected")
	}
	endpoint.Ratio = .74
	if issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("interval crossed the perfect load floor")
	}
	issued.Profile, issued.Version, issued.Ratio = lockBCV24R2Profile, 5, .55
	endpoint.Ratio = .55
	proof.Multiplier = 12
	if !issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("R2.1 fixed 12x receipt at 55% was rejected")
	}
	endpoint.Ratio = .549
	if issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("R2.1 receipt accepted a below-floor endpoint")
	}
	endpoint.Ratio = .55
	proof.Multiplier = 12.001
	if issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("R2.1 receipt exceeded the fixed peak cap")
	}
	issued.PerfectRule, endpoint.PerfectRule = perfectStackRule, perfectStackRule
	issued.Gear, issued.Sequence, issued.FeedSequence, issued.Pressure = 29, 1, 1, 1
	for _, multiplier := range []float64{20, 20.1, 21, 32.767} {
		proof.Multiplier = multiplier
		issued.Benefit = &proof
		if !issued.valid() || !issued.acceptsReceipt(&proof, endpoint) {
			t.Fatalf("3.0 perfect evidence rejected at %g", multiplier)
		}
	}
	proof.Multiplier = 32.768
	if issued.valid() || issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("3.0 perfect evidence exceeded native cap")
	}
	proof.Multiplier = 21
	endpoint.PerfectRule = ""
	if issued.acceptsReceipt(&proof, endpoint) {
		t.Fatal("3.0 receipt accepted across two different rules")
	}
	issued.PerfectRule = "unknown"
	if issued.valid() {
		t.Fatal("unsupported perfect rule accepted")
	}
}

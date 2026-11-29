package gameserver

import (
	"bytes"
	"encoding/json"
	"math"
	"net"
	"net/http"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"rf4server/internal/proto"
	"rf4server/internal/store"
	"rf4server/internal/testutil"
)

func TestWear01FinalRates(t *testing.T) {
	rule := finalWearRule{Enabled: true, MinLoad: .6, Rate: .00001, MaxRate: .00005, HoldMS: 400, RampMS: 1200, RecoveryMS: 1200}
	var run finalWearRun
	near := func(got, want float64) {
		t.Helper()
		if math.Abs(got-want) > 1e-12 {
			t.Fatalf("got %.12f want %.12f", got, want)
		}
	}
	near(run.debit(rule, .4, .001), 0)
	near(run.debit(rule, .6, .001), .00005*.6*.25)
	near(run.debit(rule, .6, .001), .00005*.6*.75)
	for range 100 {
		near(run.debit(rule, .5, .001), .000025)
	}
	near(run.debit(rule, .6, 0), 0)
	near(run.ramp, .5)
	near(run.debit(rule, .4, .001), 0)
	near(run.debit(rule, .6, .001), .00005*.6*.75)
	rule.Enabled = false
	near(run.debit(rule, .6, .001), 0)

	fraction := .8
	temp := math.NaN()
	rev := uint64(1)
	e := nativeWearEvent{Heat: fraction, Temperature: &temp, ThermalRevision: &rev}
	if e.thermalProofValid() {
		t.Fatal("non-finite temperature accepted")
	}
	temp = 178
	if !e.thermalProofValid() {
		t.Fatal("coherent thermal input rejected")
	}
	e.Heat = .01
	if e.thermalProofValid() {
		t.Fatal("incoherent heat accepted")
	}
}

func TestWear01FinalBaseWasherReference(t *testing.T) {
	const seconds = 112
	w := newFightWearForTest(20, 20, 44, .9)
	w.oilMatch = reelOilMatchDedicated
	s := &Server{}
	_, old, _, _ := s.fightReelTickWear(w, seconds)
	s.finalNativeWear = &finalNativeWear{BaseWasherReferenceOilFactor: .45}
	count, adjusted, stress, slip := s.fightReelTickWear(w, seconds)
	if count != 1 || stress != seconds || slip != seconds || math.Abs(adjusted-.00027) > .000002 ||
		math.Abs(old-adjusted*.45) > 1e-12 {
		t.Fatalf("old=%g adjusted=%g stress=%g slip=%g count=%d", old, adjusted, stress, slip, count)
	}
	w.oilMatch = reelOilMatchMismatch
	_, mismatch, _, _ := s.fightReelTickWear(w, seconds)
	if math.Abs(mismatch-2*adjusted) > 1e-12 {
		t.Fatalf("relative dedicated-oil protection changed: dedicated=%g mismatch=%g", adjusted, mismatch)
	}
	s.finalNativeWear.BaseWasherReferenceOilFactor = 1
	w.oilMatch = reelOilMatchDedicated
	_, rollback, _, _ := s.fightReelTickWear(w, seconds)
	if rollback != old {
		t.Fatalf("factor 1 did not restore old rate: old=%g new=%g", old, rollback)
	}
	s.finalNativeWear.BaseWasherReferenceOilFactor = .45
	w.pullKg = w.dragKg * 1.04
	if _, debit, stress, slip := s.fightReelTickWear(w, seconds); debit != 0 || stress != seconds || slip != 0 {
		t.Fatalf("calibration changed low-load qualification: debit=%g stress=%g slip=%g", debit, stress, slip)
	}
}

func TestWear01FinalNativeGatewayAndPersistence(t *testing.T) {
	ctx := t.Context()
	s, initial, st, rod, reel := modProductionFixture(t, false)
	s.cfg.Tunnel.PSK = testutil.TestPSK
	fixturePath := filepath.Join("..", "..", "native-extra-wear.example.json")
	t.Setenv("WEAR01_FINAL_PROFILE", fixturePath)
	t.Setenv("WEAR01_NATIVE", "1")
	t.Setenv("LOCK_BC_V2_PROFILE", lockBCV24R2Profile)
	t.Setenv("LOCK_BC_V2_COST_RATE", "")
	t.Setenv("LOCAL_FATIGUE_DYNAMIC_WINDOW", "12s")
	secret := strings.Repeat("a1", 32)
	auth := "Bearer " + secret

	listen := func() net.Listener {
		t.Helper()
		ln, err := net.Listen("tcp", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		return ln
	}
	ln := listen()
	t.Cleanup(func() { ln.Close(); s.CloseAll() })
	go s.Serve(ln)
	portListener := listen()
	port := portListener.Addr().(*net.TCPAddr).Port
	portListener.Close()
	if err := s.StartFatigueIPC(ctx, port, initial.Userid, secret); err != nil {
		t.Fatal(err)
	}
	endpoint := "http://127.0.0.1:" + strconv.Itoa(port)
	gw := testutil.StartGateway(t, ln.Addr().String(), testutil.TestPSK)
	token, uid := gw.Login(t)
	if uid != initial.Userid {
		t.Fatalf("wrong player %d", uid)
	}
	client := testutil.NewFakeClient(t, gw.RealAddr)
	client.Dial(token, false)
	defer client.Close()
	if boot := client.WaitPush(8 * time.Second); boot.Main != 0 || boot.Sub != 1 {
		t.Fatalf("unexpected bootstrap: %d/%d", boot.Main, boot.Sub)
	}

	rigIDs := s.rigGearIDs(ctx, uid, rod)
	limit := gearBreakLimitKg(s.loadGearSpecForRig(ctx, rigIDs, rod))
	client.SendRequest(100, 14, 8, lockLoadBody(t, rod, float32(limit), .90)...)
	client.SendRequest(101, 1, 1)
	deadline := time.NewTimer(8 * time.Second)
	defer deadline.Stop()
	for received := false; !received; {
		select {
		case response := <-client.RespCh:
			received = response.CallID == 101
		case <-deadline.C:
			t.Fatal("14/8 was not processed")
		}
	}

	var directive fatigueDirective
	request := func(method, path string, event *nativeWearEvent, want int) *http.Response {
		t.Helper()
		data, err := json.Marshal(event)
		if err != nil {
			t.Fatal(err)
		}
		req, err := http.NewRequestWithContext(ctx, method, endpoint+path, bytes.NewReader(data))
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set("Authorization", auth)
		if directive.Nonce != "" {
			req.Header.Set("X-Fatigue-Session", directive.Nonce)
			req.Header.Set("X-Fatigue-Epoch", directive.Epoch)
		}
		reply, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		if reply.StatusCode != want {
			reply.Body.Close()
			t.Fatalf("HTTP %d want %d, event %+v", reply.StatusCode, want, event)
		}
		return reply
	}
	bind := func() {
		t.Helper()
		reply := request("GET", "/v1/fatigue", nil, 200)
		defer reply.Body.Close()
		if err := json.NewDecoder(reply.Body).Decode(&directive); err != nil {
			t.Fatal(err)
		}
		if directive.WearContract != 5 || directive.LockBCProfile != lockBCV24R2Profile ||
			reply.Header.Get("X-Final-Native-Wear") != "1" || directive.LocalLockStatus != "14_8_READY" {
			t.Fatalf("wrong isolated bridge state: %+v", directive)
		}
	}
	firstReply := request("GET", "/v1/fatigue", nil, 200)
	if err := json.NewDecoder(firstReply.Body).Decode(&directive); err != nil {
		t.Fatal(err)
	}
	firstReply.Body.Close()
	bind()

	type part struct {
		class, guid string
		life        float64
	}
	read := func() (part, part) {
		t.Helper()
		fields := snapshotFields(t, wearReelRow(t, s.DB, ctx, reel).FieldsJSON)
		component := func(category int64) part {
			child, _ := snapshotPart(t, s, fields, category)
			return part{child.Class, fieldGuidHex(child, fieldIdxByCS(child.Class, csGUID)), wearPartWireLife(child)}
		}
		return component(reelPartCatGear), component(reelPartCatWasher)
	}
	waitWire := func(expected part) {
		t.Helper()
		timer := time.NewTimer(8 * time.Second)
		defer timer.Stop()
		for {
			select {
			case message := <-client.PushCh:
				if message.Main != 4 || message.Sub != 22 {
					continue
				}
				tree, _, err := proto.DecodeValue(message.Body, 0, s.Table())
				if err != nil {
					t.Fatal(err)
				}
				for _, life := range driveDurabilities(tree, expected.class, expected.guid) {
					if math.Abs(life-expected.life) < 1e-9 {
						return
					}
				}
			case <-timer.C:
				t.Fatalf("4/22 did not deliver %.9f for %s", expected.life, expected.guid)
			}
		}
	}
	firstDrive, firstWasher := read()
	event := nativeWearEvent{Version: 5, Fish: directive.Fish, Rod: rod, Reel: reel, Cast: directive.Cast,
		FeedSequence: directive.Sequence, Gear: 25, GearRevision: 1, Ratio: .9, Mode: "NORMAL", Profile: lockBCV24R2Profile, Pressure: 1}
	post := func(want int) { reply := request("POST", "/v1/wear-native", &event, want); reply.Body.Close() }
	next := func() {
		t.Helper()
		st.mu.Lock()
		st.wearNative.at = time.Now().Add(-300 * time.Millisecond)
		st.dynamicFatigue.policy.last.at = time.Now()
		st.reelWear.lastFlushAt = time.Now().Add(-time.Minute)
		st.mu.Unlock()
		event.Sequence++
		event.SampleMS += 250
		post(204)
	}
	st.mu.Lock()
	st.reelWear.StressSecs += 20
	st.reelWear.SlipWear += .0001
	st.mu.Unlock()
	next()
	baseDrive, baseWasher := read()
	if baseDrive.life >= firstDrive.life || baseWasher.life >= firstWasher.life {
		t.Fatal("ordinary baseline failed to wear")
	}
	var normal wearBatch
	var payload string
	// The fake client does not ACK, so the durable outbox retains this stream batch.
	if err := s.DB.SQL.QueryRow("SELECT payload FROM fight_wear_batches WHERE length(payload)>0 ORDER BY rowid DESC LIMIT 1").Scan(&payload); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal([]byte(payload), &normal); err != nil {
		t.Fatal(err)
	}
	if normal.Washer != 0 || normal.Drive != 0 {
		t.Fatal("ordinary produced extra wear")
	}

	event.Sequence++
	event.SampleMS += 250
	event.Reel = rod
	post(409)
	event.Reel = reel
	event.Cast++
	post(409)
	event.Cast--

	event.Gear, event.GearRevision, event.Mode = 29, 2, "LOCK_C"
	next()
	event.Benefit = &nativeLockBenefit{Multiplier: 6, Baseline: 3.2, Millis: 250, Writes: 8, Matched: 10}
	for range 20 {
		next()
	}
	afterDrive, washerHeld := read()
	if afterDrive.life >= baseDrive.life || washerHeld != baseWasher {
		t.Fatalf("lock part mismatch %+v %+v", afterDrive, washerHeld)
	}
	post(409)
	waitWire(afterDrive)

	event.Gear, event.GearRevision, event.Mode, event.Benefit = 27, 3, "FRICTION_B", nil
	for i := range 20 {
		thermal := uint64(i + 1)
		temp := 183. + .01*float64(i)
		event.Heat = (temp - 90) / 110
		event.ThermalRevision, event.Temperature = &thermal, &temp
		next()
	}
	driveHeld, afterWasher := read()
	if afterWasher.life >= baseWasher.life || driveHeld != afterDrive {
		t.Fatalf("friction part mismatch %+v %+v", driveHeld, afterWasher)
	}
	waitWire(afterWasher)

	// Still hot but no fresh positive native branch input. No further debit.
	for range 4 {
		next()
	}
	if d, w := read(); d != afterDrive || w != afterWasher {
		t.Fatal("stopped slip still charged")
	}
	event.ThermalRevision, event.Temperature = nil, nil
	event.Gear, event.GearRevision, event.Mode = 28, 4, "NORMAL"
	next()
	st.mu.Lock()
	st.wearPut = true
	st.mu.Unlock()
	event.Sequence++
	event.SampleMS += 250
	post(409)
	st.mu.Lock()
	st.wearPut = false
	st.Hooked = false
	st.mu.Unlock()
	post(409)
	st.mu.Lock()
	st.Hooked = true
	st.Resolved = true
	st.mu.Unlock()
	post(409)
	if d, w := read(); d != afterDrive || w != afterWasher {
		t.Fatal("lifecycle rejection changed durability")
	}

	client.Close()
	reopened, err := store.Open(s.DB.Path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.SQL.Close()
	again := NewServer(s.cfg, s.log, nil)
	again.SetDB(reopened)
	again.recoverWearBatches(ctx)
	row := wearReelRow(t, reopened, ctx, reel)
	fields := snapshotFields(t, row.FieldsJSON)
	drive, _ := snapshotPart(t, again, fields, reelPartCatGear)
	washer, _ := snapshotPart(t, again, fields, reelPartCatWasher)
	if wearPartWireLife(drive) != afterDrive.life || wearPartWireLife(washer) != afterWasher.life {
		t.Fatal("reopening SQLite changed committed wear")
	}
	t.Logf("actual loopback 4/22 values equal SQLite; drive %s %.9f -> normal %.9f -> lock %.9f; washer %s %.9f -> normal %.9f -> hot-slip %.9f",
		afterDrive.guid, firstDrive.life, baseDrive.life, afterDrive.life, afterWasher.guid, firstWasher.life, baseWasher.life, afterWasher.life)
}

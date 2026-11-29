package gameserver

import (
	"encoding/binary"
	"encoding/json"
	"math"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"

	"rf4server/internal/testutil"
)

func TestDynamicFatiguePolicy(t *testing.T) {
	var p fatiguePolicy
	now := time.Now()
	step := func(gear int64, load float64, payout, heat bool, temperature float64) {
		now = now.Add(time.Second)
		p.sample(fatigueSample{at: now, gear: gear, load: load, telemetry: true, payingLine: payout, nativeHeat: heat, heat: temperature})
	}
	step(29, .76, false, false, 0)
	step(29, .76, false, false, 0)
	if p.multiplier != 1 {
		t.Fatal("B entered early")
	}
	for range 10 {
		step(29, .76, false, false, 0)
	}
	if p.mode != "LOCK_B" || p.multiplier != 4 {
		t.Fatal(p)
	}
	for range 10 {
		step(29, .95, false, false, 0)
	}
	if p.mode != "LOCK_C" || p.multiplier != 6 {
		t.Fatal(p)
	}
	step(28, .95, false, false, 0)
	if !(p.multiplier < 6 && p.multiplier > 4) {
		t.Fatal(p)
	}
	remaining := p.multiplier
	step(29, .95, false, false, 0)
	if p.multiplier >= remaining {
		t.Fatal("unobserved lock interval credited")
	}
	remaining = p.multiplier
	step(29, .95, false, false, 0)
	if p.multiplier <= remaining || p.multiplier > 6 {
		t.Fatal(p)
	}
	p = fatiguePolicy{}
	for range 8 {
		step(28, .80, true, false, .95)
	}
	if p.multiplier != 1 {
		t.Fatal("unverified heat granted gain")
	}
	for range 5 {
		step(28, .40, true, true, .4)
	}
	if p.mode != "FRICTION_A" || p.multiplier != 2 {
		t.Fatal(p)
	}
	for range 8 {
		step(28, .80, true, true, .8)
	}
	if p.mode != "FRICTION_B" || p.multiplier != 3.5 {
		t.Fatal(p)
	}
	step(28, .80, false, true, .8)
	if p.multiplier != 1 {
		t.Fatal(p)
	}
	now = now.Add(10 * time.Second)
	step(29, 1, false, false, 0)
	if p.multiplier != 1 {
		t.Fatal("expired evidence retained")
	}
}

func TestDynamicFatigueDirective(t *testing.T) {
	s, sess, st, rod, reel := modProductionFixture(t, false)
	s.dynamicFatigueWindow = 12 * time.Second
	st.mu.Lock()
	st.reelWear.reelGUID = reel
	st.dynamicFatigue = dynamicFatigue{owner: sess, fish: st.Pending.FishGUID, rod: rod, reel: reel, cast: st.castGeneration,
		policy: fatiguePolicy{mode: "LOCK_B", multiplier: 3, last: fatigueSample{at: time.Now()}}}
	st.mu.Unlock()
	c := fatigueIPC{server: s, uid: sess.Userid}
	read := func() fatigueDirective {
		d := fatigueDirective{Requested: 1, Applied: 1, Mode: "NORMAL"}
		c.snapshot(sess, &d)
		return d
	}
	d := read()
	if d.Mode != "LOCK_B" || d.Applied != 1 || d.Requested != 3 || d.Milliseconds <= 0 || d.Milliseconds > 3000 {
		t.Fatal(d)
	}
	st.mu.Lock()
	st.Hooked = false
	st.mu.Unlock()
	if d = read(); d.Requested != 1 || d.Milliseconds != 0 {
		t.Fatal(d)
	}
}

func TestLocalLockFeedIncludesNormalAndGearTransition(t *testing.T) {
	s, sess, st, rod, reel := modProductionFixture(t, false)
	s.dynamicFatigueWindow = 12 * time.Second
	now := time.Now()
	st.reelWear.reelGUID = reel
	st.dynamicFatigue = dynamicFatigue{
		owner: sess, fish: st.Pending.FishGUID, rod: rod, reel: reel, cast: st.castGeneration,
		policy: fatiguePolicy{window: s.dynamicFatigueWindow, last: fatigueSample{
			at: now, gear: 29, load: .9, telemetry: true,
		}},
	}
	c := fatigueIPC{server: s, uid: sess.Userid}
	snap := func() fatigueDirective {
		d := fatigueDirective{Requested: 1, Applied: 1}
		c.snapshot(sess, &d)
		return d
	}
	d := snap()
	if d.LocalLock == nil || d.LocalLock.Gear != 29 || d.LocalLock.Ratio != .9 ||
		d.LocalLock.WindowMS != 12000 || d.LocalLock.TimeMS != now.UnixMilli() ||
		d.Requested != 1 || d.Rod != rod || d.Reel != reel {
		t.Fatalf("invalid normal feed: %+v", d)
	}
	st.dynamicFatigue.policy.last.gear = -1
	if d = snap(); d.LocalLock == nil || d.LocalLock.Gear != -1 {
		t.Fatalf("missing transition fence: %+v", d)
	}
	st.dynamicFatigue.policy.last.at = now.Add(-10 * time.Second)
	if d = snap(); d.LocalLock != nil {
		t.Fatal("expired feed survived")
	}
	st.dynamicFatigue.policy.last.at = now
	st.castGeneration++
	if d = snap(); d.LocalLock != nil {
		t.Fatal("previous cast survived")
	}
}

func TestLocalLockProgressivePolicy(t *testing.T) {
	p := fatiguePolicy{window: 12 * time.Second}
	at := time.Now()
	step := func(gear int64, load float64) float64 {
		p.sample(fatigueSample{at: at, gear: gear, load: load, telemetry: true})
		at = at.Add(time.Second)
		return p.multiplier
	}
	for i := 0; i < 6; i++ {
		if got := step(29, .95); p.cUnlocked || got > 4 {
			t.Fatalf("early C at step %d: %v", i, got)
		}
	}
	for i := 0; i < 4; i++ {
		if got := step(29, .95); got != 4 || p.cUnlocked {
			t.Fatalf("challenge step %d: %v unlocked=%v", i, got, p.cUnlocked)
		}
	}
	if got := step(29, .95); got != 4 || !p.cUnlocked {
		t.Fatalf("C unlock must remain at 4x: %v", got)
	}
	if got := step(29, .95); got <= 4 || got >= 6 {
		t.Fatalf("C should grow continuously: %v", got)
	}
	for range 5 {
		step(29, .95)
	}
	if p.multiplier != 6 {
		t.Fatal(p.multiplier)
	}
	for range 8 {
		step(28, .95)
	}
	if p.multiplier <= 1 || p.multiplier >= 4 || !p.cUnlocked {
		t.Fatal(p.multiplier, p.cUnlocked)
	}
	for range 8 {
		step(29, .80)
	}
	if p.multiplier != 4 || !p.cUnlocked {
		t.Fatal(p.multiplier, p.cUnlocked)
	}
	step(29, .95)
	if got := step(29, .95); got <= 4 || got >= 6 {
		t.Fatal(got)
	}
}

func TestLocalLockWireFeed(t *testing.T) {
	s, initial, fish, rod, reel := modProductionFixture(t, false)
	s.dynamicFatigueWindow = 12 * time.Second
	s.cfg.Tunnel.PSK = testutil.TestPSK
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { listener.Close(); s.CloseAll() })
	go s.Serve(listener)
	gw := testutil.StartGateway(t, listener.Addr().String(), testutil.TestPSK)
	token, uid := gw.Login(t)
	if uid != initial.Userid {
		t.Fatal(uid)
	}
	client := testutil.NewFakeClient(t, gw.RealAddr)
	client.Dial(token, false)
	defer client.Close()
	if boot := client.WaitPush(5 * time.Second); boot == nil || boot.Main != 0 {
		t.Fatal("no bootstrap")
	}

	auth := "Bearer " + strings.Repeat("ac", 32)
	controller := &fatigueIPC{server: s, uid: uid, token: auth, epoch: "AAAAAAAAAAAAAAAAAAAAAAAAAA"}
	httpServer := httptest.NewServer(controller)
	defer httpServer.Close()
	var nonce string
	fetch := func(want int) (d fatigueDirective) {
		t.Helper()
		req, err := http.NewRequest("GET", httpServer.URL+"/v1/fatigue", nil)
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set("Authorization", auth)
		req.Header.Set("X-Fatigue-Session", nonce)
		client := httpServer.Client()
		client.Timeout = 3 * time.Second
		response, err := client.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer response.Body.Close()
		if response.StatusCode != want {
			t.Fatal(response.StatusCode, want)
		}
		if want == 200 {
			if err := json.NewDecoder(response.Body).Decode(&d); err != nil {
				t.Fatal(err)
			}
		}
		return d
	}
	first := fetch(200)
	nonce = first.Nonce
	if nonce == "" || first.LocalLockRevision != 2 || first.LocalLock != nil {
		t.Fatal(first)
	}
	if !s.setOwnedRodSetting(t.Context(), uid, rod, reelDragSettingKey, 29, 6) {
		t.Fatal("gear not saved")
	}
	// Encode the documented 14/8 shape, then independently vary f7. The native
	// f6 time-averaged ratio must survive both a different f7/f5 and a different
	// synthetic server limit. The production path must use f6.
	body := lockLoadBody(t, rod, 123, .95)
	binary.LittleEndian.PutUint32(body[57:61], math.Float32bits(7))
	send := func(call uint32, frame []byte) {
		t.Helper()
		client.SendRequest(call, 14, 8, frame...)
		client.SendRequest(call+1, 1, 1)
		timer := time.NewTimer(5 * time.Second)
		defer timer.Stop()
		for {
			select {
			case reply := <-client.RespCh:
				if reply.CallID == call+1 {
					return
				}
			case <-timer.C:
				t.Fatal("no Gateway barrier")
			}
		}
	}
	send(100, body)
	d := fetch(200)
	if d.LocalLockStatus != "14_8_READY" || d.LocalLock == nil || d.LocalLock.RigLimit != 123 ||
		math.Abs(d.LocalLock.Ratio-.95) > 1e-6 || d.LocalLock.Gear != 29 || d.Rod != rod || d.Reel != reel || d.Cast == 0 {
		t.Fatalf("missing production input: %+v", d)
	}
	if path := os.Getenv("RF4_LOCK_TEST_ROW"); path != "" {
		raw, err := json.Marshal(d)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, raw, 0600); err != nil {
			t.Fatal(err)
		}
	}
	binary.LittleEndian.PutUint32(body[53:57], math.Float32bits(float32(math.NaN())))
	send(102, body)
	d = fetch(200)
	if d.LocalLockStatus != "14_8_INVALID_TENSION_RATIO" || d.LocalLock != nil {
		t.Fatal(d)
	}
	fish.mu.Lock()
	fish.castGeneration++
	fish.mu.Unlock()
	d = fetch(200)
	if d.LocalLock != nil || d.Rod != "" {
		t.Fatal(d)
	}
	client.Close()
	deadline := time.Now().Add(3 * time.Second)
	for controller.currentSession() != nil {
		if time.Now().After(deadline) {
			t.Fatal("session still active")
		}
		time.Sleep(10 * time.Millisecond)
	}
	fetch(409)
}

func TestLocalLockExactBQualificationBoundary(t *testing.T) {
	var p fatiguePolicy
	now := time.Now()
	for _, ms := range []int{0, 1001, 998, 1} {
		now = now.Add(time.Duration(ms) * time.Millisecond)
		p.sample(fatigueSample{at: now, gear: 29, load: .8, telemetry: true})
		if ms != 1 && p.multiplier != 1 {
			t.Fatalf("B qualified before 2 seconds: %v", p.multiplier)
		}
	}
	if p.multiplier <= 1 {
		t.Fatal("B did not qualify at exactly 2 seconds")
	}
}

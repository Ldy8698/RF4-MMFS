package gameserver

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"rf4server/internal/config"
	"rf4server/internal/logging"
)

func TestFatigueIPCSessionAndLease(t *testing.T) {
	s, session, fish, rod, reel := modProductionFixture(t, false)
	session.localPeer = true
	s.lockBCV24Enabled = true
	s.mu.Lock()
	s.sessions = map[uint64]*Session{session.ID: session}
	s.mu.Unlock()
	h := &fatigueIPC{server: s, uid: session.Userid, token: "Bearer " + strings.Repeat("ce", 32), epoch: "epoch-for-test"}
	endpoint := httptest.NewServer(h)
	defer endpoint.Close()
	fetch := func(auth, binding string, want int) (d fatigueDirective) {
		t.Helper()
		request, err := http.NewRequest("GET", endpoint.URL+"/v1/fatigue", nil)
		if err != nil {
			t.Fatal(err)
		}
		request.Header.Set("Authorization", auth)
		if binding != "" {
			request.Header.Set("X-Fatigue-Session", binding)
		}
		response, err := endpoint.Client().Do(request)
		if err != nil {
			t.Fatal(err)
		}
		defer response.Body.Close()
		if response.StatusCode != want {
			body, _ := io.ReadAll(response.Body)
			t.Fatalf("status %d want %d (%s)", response.StatusCode, want, body)
		}
		if got := response.Header.Get("X-Perfect-C-Rule"); want == 200 && got != "STACK_20" || want == 403 && got != "" {
			t.Fatalf("status %d: unexpected perfect rule %q", want, got)
		}
		if want == 200 && json.NewDecoder(response.Body).Decode(&d) != nil {
			t.Fatal("no directive")
		}
		return d
	}
	fetch("Bearer wrong", "", 403)
	bound := fetch(h.token, "", 200)
	if bound.Nonce == "" || bound.Requested != 1 || bound.Milliseconds != 0 {
		t.Fatal(bound)
	}
	now := time.Now()
	fish.mu.Lock()
	id := fish.Pending.FishGUID
	fish.reelWear.reelGUID = reel
	fish.frictionMOD.owner = session
	fish.frictionMOD.last = now
	fish.frictionMOD.status = FrictionModStatus{FishGUID: id, RodGUID: rod, ReelGUID: reel, Mode: "LOCK_C", RequestedFatigue: 4.5, ValidUntilUnixMS: now.Add(3 * time.Second).UnixMilli()}
	fish.fatigueObserved = &fatigueObservation{Source: "CLIENT_TELEMETRY", Ratio: .72, ReceivedMS: now.UnixMilli()}
	fish.mu.Unlock()
	live := fetch(h.token, bound.Nonce, 200)
	if live.Requested != 4.5 || live.Applied != 1 || live.Milliseconds <= 0 || live.Milliseconds > 3000 || live.Observed == nil || live.Fish != id || live.Sequence <= bound.Sequence {
		t.Fatal(live)
	}
	fetch(h.token, "wrong-nonce", 409)
	fish.mu.Lock()
	fish.frictionMOD.last = now.Add(-6 * time.Second)
	fish.mu.Unlock()
	expired := fetch(h.token, bound.Nonce, 200)
	if expired.Requested != 1 || expired.Milliseconds != 0 || expired.Observed != nil {
		t.Fatal(expired)
	}
	s.revokeFrictionSession(session)
	s.mu.Lock()
	other := newSession(s, session.ID+1, "other", session.Userid, nil)
	other.localPeer = true
	s.sessions[other.ID] = other
	s.mu.Unlock()
	fetch(h.token, bound.Nonce, 409)
	s.mu.Lock()
	delete(s.sessions, session.ID)
	s.mu.Unlock()
	fetch(h.token, bound.Nonce, 409)
	if reset := fetch(h.token, "", 200); reset.Nonce == bound.Nonce || reset.Requested != 1 {
		t.Fatal(reset)
	}
}

func TestFatigueIPCConfigFailsClosed(t *testing.T) {
	s := NewServer(config.Game{}, logging.Discard(), nil)
	if err := s.StartFatigueIPC(t.Context(), 19507, 1000001, "short"); err == nil {
		t.Fatal("short capability accepted")
	}
}

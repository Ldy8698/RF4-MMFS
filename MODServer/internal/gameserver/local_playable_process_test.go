package gameserver

import (
	"encoding/json"
	"fmt"
	"log/slog"
	"math"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"rf4server/internal/proto"
	"rf4server/internal/testutil"
	"rf4server/internal/tunnel"
)

func TestLocalPlayableProcesses(t *testing.T) {
	path := os.Getenv("LOCAL_PLAY_STATE")
	if path == "" {
		t.Skip("requires isolated local playable supervisor")
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var state struct {
		Status string
		Ports  map[string]int
	}
	if err := json.Unmarshal(data, &state); err != nil {
		t.Fatal(err)
	}
	if state.Status != "ready" {
		t.Fatal("supervisor not ready")
	}

	conn, err := net.DialTimeout("tcp", loopbackPort(state.Ports["tunnel"]), 3*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	if peer, err := tunnel.HandshakeClient(conn, "intentionally-incorrect-acceptance-key"); err == nil {
		peer.Close()
		t.Fatal("incorrect PSK accepted")
	}

	realtime := loopbackPort(state.Ports["realtime"])
	gw := testutil.GatewayHandle{LoginURL: "https://" + loopbackPort(state.Ports["https"]) +
		"/login.php?login=local-offline-acceptance&version=4.0.25034&region=CN", RealAddr: realtime}
	token, _ := gw.Login(t)
	client := testutil.NewFakeClient(t, realtime)
	client.Dial(token, false)
	defer client.Close()
	if boot := client.WaitPush(5 * time.Second); boot == nil || boot.Main != 0 {
		t.Fatal("GameServer bootstrap missing through Gateway")
	}
	client.SendRequest(100, 1, 1)
	if response := client.WaitResponse(5 * time.Second); response == nil || response.CallID != 100 || response.Marker != -2 || len(response.Body) < 2 || response.Body[0] != 0x14 || string(response.Body[2:]) != AcceptedVersion {
		t.Fatal("GameServer response missing through Gateway")
	}
	t.Log("wrong tunnel PSK rejected; matching Gateway/GameServer PSK carried bootstrap and request/response")
	if port := state.Ports["fatigue_ipc"]; port != 0 {
		request, err := http.NewRequest(http.MethodGet, "http://"+loopbackPort(port)+"/v1/fatigue", nil)
		if err != nil {
			t.Fatal(err)
		}
		request.Header.Set("Authorization", "Bearer "+os.Getenv("LOCAL_FATIGUE_CAPABILITY"))
		httpc := &http.Client{Timeout: 3 * time.Second}
		response, err := httpc.Do(request)
		if err != nil {
			t.Fatal(err)
		}
		defer response.Body.Close()
		var directive fatigueDirective
		if response.StatusCode != http.StatusOK || json.NewDecoder(response.Body).Decode(&directive) != nil ||
			directive.Nonce == "" || directive.Mode != "NORMAL" || directive.Applied != 1 || directive.Milliseconds != 0 {
			t.Fatalf("built IPC did not enroll the Gateway's active local user: status=%d", response.StatusCode)
		}
		t.Log("built IPC enrolled authenticated active loopback session; enrollment did not grant gain")
	}
}

func loopbackPort(port int) string {
	return fmt.Sprintf("127.0.0.1:%d", port)
}

func TestLocalPlayableGatewayWear(t *testing.T) {
	gatewayWear(t, false, true)
}

func TestOverloadCoreGatewayWear(t *testing.T) {
	withExtra := gatewayWear(t, true, true)
	base := gatewayWear(t, true, false)
	if base-withExtra < .00001 {
		t.Fatalf("lock add-on did not persist: gear with extra=%v baseline=%v", withExtra, base)
	}
}

func gatewayWear(t *testing.T, lock, mainDrive bool) float64 {
	t.Helper()
	s, initial, fish, rodGUID, reelGUID := modProductionFixture(t, true)
	t.Setenv("WEAR01_EVIDENCE", "1")
	evidence, err := os.Create(filepath.Join(t.TempDir(), "wire.log"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = evidence.Close() })
	s.log = slog.New(slog.NewTextHandler(evidence, nil))
	gear, _ := snapshotPart(t, s, snapshotFields(t, wearReelRow(t, s.DB, t.Context(), reelGUID).FieldsJSON), reelPartCatGear)
	guid := fieldGuidHex(gear, fieldIdxByCS(gear.Class, csGUID))
	before := reelChildDurability(gear)
	washer, _ := snapshotPart(t, s, snapshotFields(t, wearReelRow(t, s.DB, t.Context(), reelGUID).FieldsJSON), reelPartCatWasher)
	washerGUID := fieldGuidHex(washer, fieldIdxByCS(washer.Class, csGUID))
	washerBefore := reelChildDurability(washer)
	var observedWasher []float64

	s.cfg.Tunnel.PSK = testutil.TestPSK
	s.cfg.FrictionMod.LockEnabled = lock
	s.cfg.FrictionMod.MainDriveEnabled = mainDrive
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { listener.Close(); s.CloseAll() })
	go s.Serve(listener)
	gw := testutil.StartGateway(t, listener.Addr().String(), testutil.TestPSK)
	token, uid := gw.Login(t)
	if uid != initial.Userid {
		t.Fatalf("fixture user %d, gateway user %d", initial.Userid, uid)
	}
	client := testutil.NewFakeClient(t, gw.RealAddr)
	client.Dial(token, false)
	defer client.Close()
	if boot := client.WaitPush(10 * time.Second); boot.Main != 0 || boot.Sub != 1 {
		t.Fatalf("unexpected bootstrap: %d/%d", boot.Main, boot.Sub)
	}
	body, err := proto.EncodeValue(proto.Args524(), s.Table())
	if err != nil {
		t.Fatal(err)
	}
	first, second := "FRICTION_A", "FRICTION_B"
	if lock {
		// Isolate the main-drive add-on from real Gateway timing. The normal
		// baseline stress rate remains covered by the friction and base tests.
		if err := s.DB.TunableSet(t.Context(), "wear_stress_gear_per_s", "0", "test"); err != nil {
			t.Fatal(err)
		}
		s.tunAt = time.Time{}
		if !s.setOwnedRodSetting(t.Context(), uid, rodGUID, reelDragSettingKey, 29, 6) {
			t.Fatal("could not set lock gear")
		}
		ids := s.rigGearIDs(t.Context(), uid, rodGUID)
		limit := gearBreakLimitKg(s.loadGearSpecForRig(t.Context(), ids, rodGUID))
		body = lockLoadBody(t, rodGUID, float32(limit), 1.0)
		first, second = "LOCK_B", "LOCK_C"
	}
	var seenA, seenB bool
	var observed []float64
	var totalExtra float64
	for step := 0; step <= 40; step++ {
		if step > 0 {
			fish.mu.Lock()
			fish.frictionMOD.last = time.Now().Add(-time.Second)
			fish.frictionMOD.lastFeedback = time.Now().Add(-6 * time.Second)
			fish.reelWear.lastLoadAt = time.Now().Add(-time.Second)
			fish.reelWear.lastFlushAt = time.Now().Add(-3 * time.Second)
			fish.mu.Unlock()
		}
		client.SendRequest(uint32(100+step*2), 14, 8, body...)
		barrier := uint32(101 + step*2)
		client.SendRequest(barrier, 1, 1)
		wait := time.NewTimer(10 * time.Second)
		for received := false; !received; {
			select {
			case response := <-client.RespCh:
				received = response.CallID == barrier
			case <-wait.C:
				t.Fatalf("missing Gateway barrier at step %d (call %d)", step, barrier)
			}
		}
		wait.Stop()
		fish.mu.Lock()
		status := fish.frictionMOD.status
		fish.mu.Unlock()
		totalExtra += status.ExtraMainDriveLife
		if lock && (status.ExtraWasherLife != 0 || status.AppliedFatigue != 1 || strings.HasPrefix(status.Mode, "FRICTION_")) {
			t.Fatalf("lock stacked other effects: %+v", status)
		}
		for len(client.PushCh) > 0 {
			push := <-client.PushCh
			if push.Main != 4 && push.Main != 24 {
				continue
			}
			tree, _, err := proto.DecodeValue(push.Body, 0, s.Table())
			if err != nil {
				continue
			}
			if push.Main == 4 && push.Sub == 22 {
				observed = append(observed, driveDurabilities(tree, gear.Class, guid)...)
				observedWasher = append(observedWasher, driveDurabilities(tree, washer.Class, washerGUID)...)
			}
			if push.Main == 24 && push.Sub == 27 && tree.ArgCount() > 0 {
				field := tree.ArgItem(0).Field(1)
				message := field.StrOr()
				seenA = seenA || strings.Contains(message, first)
				seenB = seenB || strings.Contains(message, second)
			}
		}
	}
	row := wearReelRow(t, s.DB, t.Context(), reelGUID)
	_, _, after := s.reelPartStateFromRow(t.Context(), row, reelPartCatGear)
	matched := false
	for _, durability := range observed {
		matched = matched || math.Abs(durability-after) < 1e-7
	}
	wantDecrease := !lock || mainDrive
	if !seenA || !seenB || (wantDecrease && (after >= before || !matched)) ||
		(!wantDecrease && (after != before || len(observed) != 0)) {
		fish.mu.Lock()
		t.Logf("mode=%+v, telemetry=%+v, gearSetting=%d raw length=%d", fish.frictionMOD.status, fish.frictionMOD.status.Telemetry, fish.reelWear.setting, len(body))
		fish.mu.Unlock()
		t.Fatalf("Gateway feedback incomplete: first=%v second=%v gear=%v to %v matching=%v observations=%d",
			seenA, seenB, before, after, matched, len(observed))
	}
	if mainDrive != (totalExtra > 0) {
		t.Fatalf("main drive flag=%v, accrued extra=%v", mainDrive, totalExtra)
	}
	_, _, washerAfter := s.reelPartStateFromRow(t.Context(), row, reelPartCatWasher)
	washerMatched := false
	for _, life := range observedWasher {
		washerMatched = washerMatched || math.Abs(life-washerAfter) < 1e-7
	}
	if !washerMatched || washerAfter > washerBefore || (!lock && washerAfter >= washerBefore) {
		t.Fatalf("washer 4/22 mismatch or unexpected wear: before=%.8f after=%.8f observed=%v", washerBefore, washerAfter, observedWasher)
	}
	audit, err := os.ReadFile(evidence.Name())
	if err != nil {
		t.Fatal(err)
	}
	matches := []string{"msg=WEAR01_PACKET", "msg=WEAR01_COMMIT", "part_guid=" + washerGUID}
	if wantDecrease {
		matches = append(matches, "part_guid="+guid)
	}
	for _, match := range matches {
		if !strings.Contains(string(audit), match) {
			t.Fatalf("missing wear evidence %q", match)
		}
	}
	t.Logf("4/22 matched committed washer %.8f -> %.8f and logged the changed component GUIDs", washerBefore, washerAfter)
	t.Logf("Gateway carried %s/%s with %d 4/22 snapshots; SQLite gear %v -> %v, cumulative extra=%v", first, second, len(observed), before, after, totalExtra)
	if !lock && mainDrive {
		client.Close()
		if _, err := s.DB.SQL.ExecContext(t.Context(), "UPDATE fight_wear_batches SET status=1,payload=? WHERE rowid=(SELECT MAX(rowid) FROM fight_wear_batches WHERE uid=?)",
			fmt.Sprintf(`{"Rod":%q,"Reel":%q}`, rodGUID, reelGUID), uid); err != nil {
			t.Fatal(err)
		}
		token, signedIn := gw.Login(t)
		if signedIn != uid {
			t.Fatalf("re-login changed user: %d", signedIn)
		}
		next := testutil.NewFakeClient(t, gw.RealAddr)
		next.Dial(token, false)
		defer next.Close()
		timer := time.NewTimer(10 * time.Second)
		defer timer.Stop()
		found := false
		for !found {
			select {
			case push := <-next.PushCh:
				if push.Main != 4 || push.Sub != 22 {
					continue
				}
				tree, _, err := proto.DecodeValue(push.Body, 0, s.Table())
				if err != nil {
					t.Fatal(err)
				}
				driveValues := driveDurabilities(tree, gear.Class, guid)
				washerValues := driveDurabilities(tree, washer.Class, washerGUID)
				found = len(driveValues) == 1 && math.Abs(driveValues[0]-after) < 1e-7 &&
					len(washerValues) == 1 && math.Abs(washerValues[0]-washerAfter) < 1e-7
			case <-timer.C:
				t.Fatal("4/22 committed snapshot missing after re-login")
			}
		}
		if latest := wearReelRow(t, s.DB, t.Context(), reelGUID); latest.FieldsJSON != row.FieldsJSON || latest.Durability != row.Durability {
			t.Fatal("re-login synchronization changed committed wear")
		}
		t.Logf("4/22 after re-login matched both components without a new debit")
	}
	return after
}

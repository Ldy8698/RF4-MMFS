package gameserver

import (
	"context"
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strconv"
	"sync"
	"time"
)

type localLockInput struct {
	GearRevision uint64  `json:"gear_revision"`
	RigLimit     float64 `json:"rig_limit_kgf"`
	Gear         int64   `json:"gear"`
	Ratio        float64 `json:"ratio"`
	TimeMS       int64   `json:"time_ms"`
	ValidMS      int64   `json:"valid_ms"`
	WindowMS     int64   `json:"window_ms"`
}

type fatigueDirective struct {
	LockBCProfile     string              `json:"lock_bc_profile,omitempty"`
	LockBCCostRate    *float64            `json:"lock_bc_cost_rate,omitempty"`
	WearContract      int                 `json:"wear_contract,omitempty"`
	LocalLockRevision int                 `json:"local_lock_revision,omitempty"`
	LocalLockStatus   string              `json:"local_lock_status,omitempty"`
	LocalLock         *localLockInput     `json:"local_lock,omitempty"`
	Version           int                 `json:"schema_version"`
	Epoch             string              `json:"server_epoch"`
	Nonce             string              `json:"session_nonce"`
	Fish              string              `json:"fish_guid"`
	Rod               string              `json:"rod_guid"`
	Reel              string              `json:"reel_guid"`
	Cast              uint64              `json:"cast_generation"`
	Sequence          uint64              `json:"sequence"`
	Mode              string              `json:"mode"`
	Requested         float64             `json:"requested_multiplier"`
	Milliseconds      int64               `json:"valid_for_ms"`
	Applied           float64             `json:"applied_fatigue"`
	Observed          *fatigueObservation `json:"observed_fatigue,omitempty"`
}

type fatigueObservation struct {
	Source     string  `json:"source"`
	Ratio      float64 `json:"remaining_ratio"`
	ReceivedMS int64   `json:"received_unix_ms"`
}

type fatigueIPC struct {
	nativeSequence uint64
	mu             sync.Mutex
	server         *Server
	uid            int64
	token          string
	epoch, nonce   string
	session        *Session
	sequence       uint64
}

const lockBCV2Profile = "LOCK_BC_V2_TEST_PROFILE_01_APPROVED"
const lockBCV23Profile = "LOCK_BC_V23_PERFECT_CANDIDATE"
const lockBCV24Profile = "LOCK_BC_V24_REWARD_REBALANCE_CANDIDATE"
const lockBCV24R2Profile = "C_SMOOTH_GAIN_LOCK_R2_RATE4"

func isLockBCV24Profile(profile string) bool {
	return profile == lockBCV24Profile || profile == lockBCV24R2Profile
}

func (s *Server) lockBCV24ProfileID() string {
	if s.lockBCV24Selected != "" {
		return s.lockBCV24Selected
	}
	return lockBCV24Profile
}

func (s *Server) StartFatigueIPC(ctx context.Context, port int, uid int64, token string) error {
	secret, err := hex.DecodeString(token)
	if err != nil || len(secret) != 32 || port < 1024 || port > 65535 || uid <= 0 {
		return fmt.Errorf("fatigue IPC requires a loopback port, explicit eligible user and 32-byte hex capability")
	}
	window := time.Duration(0)
	if value := os.Getenv("LOCAL_FATIGUE_DYNAMIC_WINDOW"); value != "" {
		window, err = time.ParseDuration(value)
		if err != nil || window < 5*time.Second || window > 30*time.Second {
			return fmt.Errorf("dynamic fatigue window must be in [5s,30s]")
		}
	}
	nativeWear := os.Getenv("WEAR01_NATIVE") == "1" && window > 0
	profile := os.Getenv("LOCK_BC_V2_PROFILE")
	cost := 0.0
	v24 := isLockBCV24Profile(profile)
	v23 := profile == lockBCV23Profile || v24
	v2 := profile == lockBCV2Profile || v23
	if profile != "" && (!v2 || !nativeWear) {
		return fmt.Errorf("LOCK-BC-V2 requires the approved isolated native profile")
	}
	if value := os.Getenv("LOCK_BC_V2_COST_RATE"); value != "" {
		cost, err = strconv.ParseFloat(value, 64)
		if err != nil || !v2 || !(cost >= 0 && cost <= .001) {
			return fmt.Errorf("LOCK-BC-V2 candidate cost must be within [0,.001] in its isolated profile")
		}
	}
	var final *finalNativeWear
	if path := os.Getenv("WEAR01_FINAL_PROFILE"); path != "" {
		if !nativeWear || profile != lockBCV24R2Profile || cost != 0 || !s.cfg.FrictionMod.Enabled {
			return fmt.Errorf("final native wear requires isolated R2, native authority and no legacy candidate cost")
		}
		final, err = loadFinalNativeWear(path)
		if err != nil {
			return fmt.Errorf("load final native wear: %w", err)
		}
		if final.Lock.Enabled && !s.cfg.FrictionMod.MainDriveEnabled {
			return fmt.Errorf("final lock wear requires the existing main-drive component switch")
		}
	}
	listener, err := net.Listen("tcp4", fmt.Sprintf("127.0.0.1:%d", port))
	if err != nil {
		return err
	}
	s.nativeWearEnabled = nativeWear
	s.finalNativeWear = final
	if final != nil {
		s.log.Info("WEAR01_FINAL_ENABLED", "profile", profile, "lock", final.Lock.Enabled, "washer", final.Washer.Enabled,
			"base_washer_reference_oil_factor", final.BaseWasherReferenceOilFactor)
	}
	s.lockBCV2Enabled, s.lockBCV23Enabled, s.lockBCV2Cost = v2, v23, cost
	s.lockBCV24Enabled = v24
	if v24 {
		s.lockBCV24Selected = profile
	}
	controller := &fatigueIPC{server: s, uid: uid, token: "Bearer " + token, epoch: rand.Text()}
	endpoint := &http.Server{Handler: controller, ReadHeaderTimeout: 2 * time.Second, ReadTimeout: 2 * time.Second, WriteTimeout: 2 * time.Second, IdleTimeout: 3 * time.Second, MaxHeaderBytes: 4096}
	s.fatigueObserve = true
	s.dynamicFatigueWindow = window
	go func() { <-ctx.Done(); _ = endpoint.Close() }()
	go func() {
		if err := endpoint.Serve(listener); err != nil && err != http.ErrServerClosed {
			s.log.Error("fatigue IPC terminated", "err", err)
		}
	}()
	return nil
}

func (c *fatigueIPC) currentSession() *Session {
	c.server.mu.Lock()
	defer c.server.mu.Unlock()
	var match *Session
	for _, session := range c.server.sessions {
		if session.Userid == c.uid && session.localPeer && !session.Closed() {
			if match != nil {
				return nil
			}
			match = session
		}
	}
	return match
}

func (c *fatigueIPC) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	if r.Host != r.Context().Value(http.LocalAddrContextKey).(net.Addr).String() ||
		len(r.Header.Values("Authorization")) != 1 ||
		subtle.ConstantTimeCompare([]byte(r.Header.Get("Authorization")), []byte(c.token)) != 1 {
		w.WriteHeader(http.StatusForbidden)
		return
	}
	if c.server.nativeWearEnabled && r.Method == http.MethodPost && r.URL.Path == "/v1/wear-native" {
		c.nativeWearPost(w, r)
		return
	}
	if c.server.lockBCV24Enabled && r.Method == http.MethodPost && r.URL.Path == "/v1/fight-resume" {
		c.fightResumePost(w, r)
		return
	}
	if r.Method != http.MethodGet || r.URL.Path != "/v1/fatigue" {
		w.WriteHeader(http.StatusNotFound)
		return
	}
	if c.server.lockBCV24Enabled {
		// A capability holder can confirm the isolated executable's active
		// profile before enrolling the live game session.
		w.Header().Set("X-Lock-BC-Profile", c.server.lockBCV24ProfileID())
		w.Header().Set("X-Wear-Contract", "5")
		w.Header().Set("X-Perfect-C-Rule", perfectStackRule)
		if c.server.finalNativeWear != nil {
			w.Header().Set("X-Final-Native-Wear", "1")
		}
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	sess := c.currentSession()
	if sess != c.session {
		c.session, c.nonce = sess, rand.Text()
		c.sequence, c.nativeSequence = 0, 0
	}
	if sess == nil {
		w.WriteHeader(http.StatusConflict)
		return
	}
	// An empty binding requests initial enrollment. An old binding may never
	// silently move to a newly connected game session.
	binding := r.Header.Get("X-Fatigue-Session")
	if binding != "" && binding != c.nonce {
		w.WriteHeader(http.StatusConflict)
		return
	}
	c.sequence++
	result := fatigueDirective{Version: 1, Epoch: c.epoch, Nonce: c.nonce, Sequence: c.sequence, Mode: "NORMAL", Requested: 1, Applied: 1}
	if c.server.nativeWearEnabled {
		result.WearContract = 2
		if c.server.lockBCV2Enabled {
			result.WearContract = 3
			result.LockBCProfile = lockBCV2Profile
			result.LockBCCostRate = &c.server.lockBCV2Cost
			if c.server.lockBCV23Enabled {
				result.WearContract = 4
				result.LockBCProfile = lockBCV23Profile
			}
			if c.server.lockBCV24Enabled {
				result.WearContract = 5
				result.LockBCProfile = c.server.lockBCV24ProfileID()
			}
		}
	}
	if c.server.dynamicFatigueWindow > 0 {
		result.LocalLockRevision = 2
	}
	if binding != "" {
		c.snapshot(sess, &result)
	}
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(result)
}

type fightResumeRequest struct {
	Rod          string `json:"rod"`
	Reel         string `json:"reel"`
	Fish         string `json:"fish"`
	Cast         uint64 `json:"cast"`
	FeedSequence uint64 `json:"feed_sequence"`
}

func (c *fatigueIPC) fightResumePost(w http.ResponseWriter, r *http.Request) {
	var req fightResumeRequest
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 512))
	dec.DisallowUnknownFields()
	if dec.Decode(&req) != nil || dec.Decode(new(any)) != io.EOF || len(req.Rod) != 32 ||
		len(req.Reel) != 32 || len(req.Fish) != 32 || req.Cast == 0 || req.FeedSequence == 0 {
		w.WriteHeader(http.StatusBadRequest)
		return
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	sess := c.currentSession()
	if sess == nil || sess != c.session || r.Header.Get("X-Fatigue-Session") != c.nonce ||
		r.Header.Get("X-Fatigue-Epoch") != c.epoch || req.FeedSequence != c.sequence {
		w.Header().Set("X-Fight-Resume-Reason", "SESSION_OR_FEED_MISMATCH")
		w.WriteHeader(http.StatusConflict)
		return
	}
	if reason := c.server.resumeClientHeldFight(sess, req); reason != "" {
		w.Header().Set("X-Fight-Resume-Reason", reason)
		w.WriteHeader(http.StatusConflict)
		return
	}
	c.server.log.Info("MF 恢复手持搏鱼竿", "rod", shortGUID(req.Rod), "cast", req.Cast)
	w.WriteHeader(http.StatusNoContent)
}

func (c *fatigueIPC) snapshot(sess *Session, d *fatigueDirective) {
	s := c.server
	if !s.cfg.FrictionMod.Enabled {
		return
	}
	if s.dynamicFatigueWindow > 0 {
		d.LocalLockStatus = "14_8_NO_HELD_ROD"
	}
	s.fishMu.Lock()
	st := s.fishStates[c.uid][s.heldFishingRods[c.uid]]
	s.fishMu.Unlock()
	if st == nil {
		return
	}
	st.mu.Lock()
	defer st.mu.Unlock()
	if s.dynamicFatigueWindow > 0 {
		d.LocalLockStatus = "14_8_NO_ACTIVE_FIGHT"
		if !sess.Closed() && st.Hooked && st.CastActive && !st.Resolved && s.modHeld(c.uid, st) {
			d.LocalLockStatus = "14_8_WAITING_FOR_SCOPED_SAMPLE"
			st.dynamicFatigue.directive(st, sess, d, time.Now())
		}
		return
	}
	status := st.frictionMOD.status
	if sess.Closed() || st.frictionMOD.owner != sess || !st.Hooked || !st.CastActive ||
		st.Resolved || st.Pending == nil || st.Pending.FishGUID != status.FishGUID ||
		st.GearGuid != status.RodGUID || st.reelWear.reelGUID != status.ReelGUID || !s.modHeld(c.uid, st) {
		return
	}
	now := time.Now()
	remaining := status.ValidUntilUnixMS - now.UnixMilli()
	// Time validity is bounded by both server status and monotonic receipt time.
	ttl := 5 * time.Second
	if status.Mode == "LOCK_B" || status.Mode == "LOCK_C" {
		ttl = 3 * time.Second
	}
	remaining = min(remaining, st.frictionMOD.last.Add(ttl).Sub(now).Milliseconds())
	if remaining <= 0 {
		return
	}
	d.Fish, d.Rod, d.Reel, d.Cast = status.FishGUID, status.RodGUID, status.ReelGUID, st.castGeneration
	d.Observed = st.fatigueObserved
	modeCap := map[string]float64{"FRICTION_A": 2, "FRICTION_B": 3.5, "LOCK_B": 4, "LOCK_C": 6}[status.Mode]
	if modeCap == 0 || !(status.RequestedFatigue >= 1 && status.RequestedFatigue <= modeCap) {
		return
	}
	d.Mode, d.Requested, d.Milliseconds = status.Mode, status.RequestedFatigue, remaining
}

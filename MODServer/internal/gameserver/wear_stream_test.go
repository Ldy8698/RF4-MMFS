package gameserver

// 搏鱼中裸部件树下发的契约回归：Push4_22Trees 发出的每个子对象都要过 4/22 的
// item 实例白名单（session.go 守门人）。2026-11-11 实测翻过车：轮树里的非部件
// 辅助对象（pcfflcdpjgk/166）混进推送，352 帧全数被"拒发推送：形状与合同不符"
// 吞掉，客户端一个字节都没收到。这条测试钉住：收集器只准发部件品类。

import (
	"context"
	"encoding/json"
	"testing"

	"rf4server/internal/proto"
)

// TestFightWearComponentTreesPassContractWhitelist 用真实电轮+竿+前导装配验证：
// 受力落库后收集到的裸部件子树全部命中 itemTypeIDs 白名单。
func TestFightWearComponentTreesPassContractWhitelist(t *testing.T) {
	srv, db := newRigTestServer(t)
	ctx := context.Background()
	const uid = int64(1000001)
	rod, err := srv.CreateItem(ctx, uid, "feeder_10125_FD360", "backpack", 1)
	if err != nil {
		t.Fatalf("造竿失败: %v", err)
	}
	reel, err := srv.CreateItem(ctx, uid, "elcon_5968", "backpack", 1) // 电轮：带电机与非部件辅助子件
	if err != nil {
		t.Fatalf("造电轮失败: %v", err)
	}
	mountReelOnRod(t, srv, rod.GUID, reel.GUID)

	row := wearReelRow(t, db, ctx, reel.GUID)
	rated, ok := srv.reelWasherRatedFromRow(ctx, row)
	if !ok || rated <= 0 {
		t.Fatal("读不到摩擦片额定制动力")
	}
	w := fightReelWear{
		valid: true, fishGUID: "fish0000000000000000000000000001",
		rodGUID: rod.GUID, reelGUID: reel.GUID,
		setting: 25, dragKg: 5, ratedKg: rated, pullKg: 7.5,
		StressSecs: 17,
	}
	if !srv.applyFightReelWear(ctx, uid, w, "14/4", false) {
		t.Fatal("受力磨损应落库")
	}

	ledger := w
	ledger.leaderGUID = ""
	trees, err := srv.fightWearComponentTrees(ctx, uid, ledger)
	if err != nil {
		t.Fatal(err)
	}
	if len(trees) == 0 {
		t.Fatal("受力落库后应收集到部件子树")
	}
	for i, tree := range trees {
		if reason := matchPattern("item", tree); reason != "" {
			t.Fatalf("子树 %d 未过 4/22 契约白名单: %s", i, reason)
		}
	}
	// 官服帧的部件品类一个都不能少：轮侧五件 + 竿侧竿坯/导环。
	// 电轮电机（f14）在白名单内、允许下发，但存在与否取决于装配，不做强断言。
	got := map[int64]bool{}
	for _, tree := range trees {
		def := srv.reelPartDef(ctx, tree)
		if def == nil {
			t.Fatalf("子树 %d 解析不出部件定义", len(got))
		}
		if !fightWearPartCategories[def.Category] {
			t.Fatalf("子树品类 %d 不在 fightWearPartCategories 白名单内，树里只准出现官服帧实际出现的部件品类", def.Category)
		}
		got[def.Category] = true
	}
	for _, category := range []int64{reelPartCatOil, reelPartCatGear, reelPartCatBearing,
		reelPartCatSpool, reelPartCatWasher, reelPartCatRodBlank, reelPartCatGuides} {
		if !got[category] {
			t.Fatalf("部件品类 %d 应出现在下发集合，实得 %v", category, got)
		}
	}
}

func TestWear01ChangedComponentOutboxVersions(t *testing.T) {
	s, sess, _, _, reel := modProductionFixture(t, false)
	ctx := t.Context()
	feeder, err := s.CreateItem(ctx, sess.Userid, "feeder_10125_FD360", "backpack", 1)
	if err != nil {
		t.Fatal(err)
	}
	rod := feeder.GUID
	mountReelOnRod(t, s, rod, reel)
	leader, err := s.CreateItem(ctx, sess.Userid, "fc_leader_40048", "backpack", 1)
	if err != nil {
		t.Fatal(err)
	}
	initial, err := s.fightWearComponentTrees(ctx, sess.Userid, fightReelWear{rodGUID: rod, reelGUID: reel})
	if err != nil {
		t.Fatal(err)
	}
	version := func(tree *proto.Value) uint64 {
		return u64Of(tree.Field(fieldIdxByCS(tree.Class, csCreated)).Num)
	}
	versions := map[string]uint64{}
	for _, tree := range initial {
		if guid, valid := wearChildIdentity(tree); valid {
			versions[guid] = version(tree)
		}
	}
	run := func(ledger fightReelWear) ([]wearComponentRef, []committedWearPart, []committedWearPart) {
		t.Helper()
		ledger.rodGUID, ledger.reelGUID = rod, reel
		if !s.applyFightReelWear(ctx, sess.Userid, ledger, "wear fixture", false) {
			t.Fatal("batch failed")
		}
		var payload string
		var status int
		if err := s.DB.SQL.QueryRowContext(ctx, "SELECT payload,status FROM fight_wear_batches ORDER BY rowid DESC LIMIT 1").Scan(&payload, &status); err != nil {
			t.Fatal(err)
		}
		// The fixture has a session without a tunnel. A batch can finish
		// without sending only when it has no wire-visible changes.
		if status == 2 && payload == "" {
			return nil, nil, nil
		}
		var batch wearBatch
		if err := json.Unmarshal([]byte(payload), &batch); err != nil || batch.Changes == nil {
			t.Fatalf("no durable changed component list: %s %v", payload, err)
		}
		children, standalone, err := s.loadChangedWearParts(ctx, sess.Userid, *batch.Changes)
		if err != nil {
			t.Fatal(err)
		}
		return *batch.Changes, children, standalone
	}
	refs, children, standalone := run(fightReelWear{SlipWear: .10, StressSecs: 40, leaderGUID: leader.GUID})
	want := map[int64]bool{reelPartCatOil: true, reelPartCatGear: true, reelPartCatBearing: true,
		reelPartCatSpool: true, reelPartCatWasher: true, reelPartCatRodBlank: true, reelPartCatGuides: true}
	if len(refs) != 8 || len(children) != 7 || len(standalone) != 1 {
		t.Fatalf("parts: %+v; children %d standalone %d", refs, len(children), len(standalone))
	}
	for _, p := range children {
		if !want[p.ref.Category] || version(p.tree) <= versions[p.ref.GUID] || wearPartWireLife(p.tree) >= 1 {
			t.Fatalf("unexpected or stale changed part %+v", p.ref)
		}
		delete(want, p.ref.Category)
		versions[p.ref.GUID] = version(p.tree)
	}
	if standalone[0].ref.GUID != leader.GUID || version(standalone[0].tree) == 0 {
		t.Fatal("standalone leader lost identity or version")
	}
	for _, group := range [][]committedWearPart{children, standalone} {
		trees := make([]*proto.Value, 0, len(group))
		for _, part := range group {
			trees = append(trees, part.tree)
		}
		if reason := checkPushArgsStrict(4, 22, proto.Args(proto.S("61"), trees...)); reason != "" {
			t.Fatalf("4/22 rejected: %s", reason)
		}
	}
	refs, children, standalone = run(fightReelWear{modExtraMainDrive: .05})
	if len(refs) != 1 || len(children) != 1 || len(standalone) != 0 ||
		refs[0].Category != reelPartCatGear || version(children[0].tree) <= versions[refs[0].GUID] {
		t.Fatalf("drive-only batch included unchanged or stale components: %+v", refs)
	}
	refs, children, standalone = run(fightReelWear{modExtraMainDrive: 1e-12})
	if len(refs)+len(children)+len(standalone) != 0 {
		t.Fatalf("no wire change still emitted: %+v", refs)
	}
}

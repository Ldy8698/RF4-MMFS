package gameserver

// 搏鱼中受力磨损的逐帧下发。
//
// 官服搏鱼 4/22 帧的形状是 args("61") 裸部件子树（lure2 46 帧 + 底钓2 274 帧逐帧
// 验证：竿坯/手柄/导环/轴承/线杯/摩擦片/轮油/旋钮/主齿轮作为独立对象并列，客户端
// 按 GUID 原位更新零件数值），因此不会重建鱼实体。我们绝不能走全量 4/22（竿+线
// 全树重建会打断冲刺与体力阶段，见 hFishingLoad 注释），必须按这个形状只发部件子树，
// 且只发官服帧里实际出现的部件品类——轮树里还存有非部件辅助对象（如 f14 电机扩展位
// 之外的 pcfflcdpjgk 记录对象），混进推送会被 4/22 的 item 白名单契约整条拒发
// （2026-11-11 实测：实得 166，352 帧全数被守门人吞掉）。

import (
	"context"
	"database/sql"
	"encoding/hex"
	"errors"
	"strings"

	"rf4server/internal/proto"
	"rf4server/internal/store"
)

// fightWearPartCategories 是官服搏鱼帧实际出现的部件品类白名单：
// 轮侧轴承/线杯/摩擦片/轮油/旋钮/主齿轮（+电轮电机），竿侧竿坯/手柄/导环。
var fightWearPartCategories = map[int64]bool{
	reelPartCatBearing:   true,
	reelPartCatSpool:     true,
	reelPartCatWasher:    true,
	reelPartCatOil:       true,
	reelPartCatHandle:    true,
	reelPartCatGear:      true,
	reelPartCatMotor:     true,
	reelPartCatRodBlank:  true,
	reelPartCatRodHandle: true,
	reelPartCatGuides:    true,
}

// fightWearComponentTrees 收集受力磨损物品树里的部件子树：轮树与竿树统一按
// fightWearPartCategories 过滤（按子件 numeric_id 解析定义取品类），非部件辅助
// 对象与无法解析定义的子件一律跳过。
func (s *Server) fightWearComponentTrees(ctx context.Context, uid int64, w fightReelWear) ([]*proto.Value, error) {
	out := []*proto.Value{}
	if s == nil || s.DB == nil {
		return out, nil
	}
	for _, guid := range []string{w.reelGUID, w.rodGUID} {
		if guid == "" {
			continue
		}
		row, err := s.DB.GetItemByGUID(ctx, guid)
		if err != nil && !errors.Is(err, sql.ErrNoRows) {
			return nil, err
		}
		if row == nil || row.UID != uid {
			continue
		}
		fields, ferr := FieldsFromJSON(row.FieldsJSON)
		if ferr != nil {
			return nil, ferr
		}
		for i := range fields {
			child := fields[i].Val
			if child == nil || child.Kind != proto.KindObj {
				continue
			}
			def := s.reelPartDef(ctx, child)
			if def == nil || !fightWearPartCategories[def.Category] {
				continue
			}
			out = append(out, child)
		}
	}
	return out, nil
}

// Owner is the containing item for embedded parts and the item itself for a
// standalone leader. Durable references let retries re-read current values.
type wearComponentRef struct {
	Owner    string
	GUID     string
	Category int64
}

type committedWearPart struct {
	ref  wearComponentRef
	tree *proto.Value
}

func wearChildIdentity(child *proto.Value) (string, bool) {
	if child == nil || child.Kind != proto.KindObj {
		return "", false
	}
	guid := strings.ToLower(child.Field(fieldIdxByCS(child.Class, csGUID)).Hex)
	if len(guid) != 32 || guid == zeroGUID {
		return "", false
	}
	var bytes [16]byte
	_, err := hex.Decode(bytes[:], []byte(guid))
	return guid, err == nil
}

func snapshotWearLife(fields []proto.Field) map[string]float64 {
	result := make(map[string]float64)
	for _, field := range fields {
		child := field.Val
		guid, valid := wearChildIdentity(child)
		if valid && validReelChildWearLife(child) && fieldIdxByCS(child.Class, csDurability) >= 0 {
			result[guid] = wearPartWireLife(child)
		}
	}
	return result
}

func wearPartWireLife(child *proto.Value) float64 {
	life := reelChildDurability(child)
	if fieldOpAt(child.Class, fieldIdxByCS(child.Class, csDurability)) == "FLOAT" {
		return float64(float32(life))
	}
	return life
}

// The live inventory version belongs to the child GUID carried by 4/22.
// Bumping the parent alone leaves a valid packet that RF4 can ignore as old.
func (s *Server) versionChangedWearParts(ctx context.Context, owner string, before map[string]float64, fields []proto.Field) []wearComponentRef {
	var refs []wearComponentRef
	for _, field := range fields {
		child := field.Val
		guid, valid := wearChildIdentity(child)
		old, existed := before[guid]
		if !valid || !existed || !validReelChildWearLife(child) ||
			wearPartWireLife(child) >= old {
			continue
		}
		def := s.reelPartDef(ctx, child)
		if def == nil || !fightWearPartCategories[def.Category] {
			continue
		}
		bumpCreatedTicks(child.Fields, child.Class)
		refs = append(refs, wearComponentRef{owner, guid, def.Category})
	}
	return refs
}

func (s *Server) loadChangedWearParts(ctx context.Context, uid int64, refs []wearComponentRef) (children, standalone []committedWearPart, err error) {
	items := make(map[string]*store.Item)
	fields := make(map[string][]proto.Field)
	for _, ref := range refs {
		row, loaded := items[ref.Owner]
		if !loaded {
			row, err = s.DB.GetItemByGUID(ctx, ref.Owner)
			if err != nil && !errors.Is(err, sql.ErrNoRows) {
				return nil, nil, err
			}
			items[ref.Owner] = row
		}
		if row == nil || row.UID != uid {
			continue
		}
		if ref.Owner == ref.GUID {
			if ref.Category != gearCatLeader && ref.Category != gearCatLeaderWire {
				continue
			}
			def, err := s.itemDefForRow(ctx, row)
			if err != nil {
				return nil, nil, err
			}
			if def == nil || def.Category != ref.Category {
				continue
			}
			tree, err := s.ItemToTree(ctx, row)
			if err != nil {
				return nil, nil, err
			}
			if tree != nil {
				standalone = append(standalone, committedWearPart{ref, tree})
			}
			continue
		}
		decoded, loaded := fields[ref.Owner]
		if !loaded {
			decoded, err = FieldsFromJSON(row.FieldsJSON)
			if err != nil {
				return nil, nil, err
			}
			fields[ref.Owner] = decoded
		}
		for _, field := range decoded {
			child := field.Val
			guid, valid := wearChildIdentity(child)
			if !valid || guid != ref.GUID {
				continue
			}
			def := s.reelPartDef(ctx, child)
			if def != nil && def.Category == ref.Category && fightWearPartCategories[def.Category] {
				children = append(children, committedWearPart{ref, child})
			}
			break
		}
	}
	return children, standalone, nil
}

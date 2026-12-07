"""asset_registry のスロット制約・門・世代のテスト

目的:
    生成物が骨の寸法を動かさないこと、空のスロットでも動くこと、1つずつ戻せることを固定する。

意図:
    「上手い絵が来たので机の高さが変わった」を防ぐのがこの層の存在理由。制約の判定と、
    プレースホルダへの落ち方だけをテストする（生成そのものは対象外）。

前提:
    画像・メッシュは作らない（AssetReport を直接組み立てる）。

参照:
    SPEC-UI-082
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ui.asset_registry import (  # noqa: E402
    SCENE_VRAM_BUDGET_MB, SLOTS, AssetError, AssetReport, AssetStore, Provenance, inspect,
)

DESK = "room.desk"
BACKDROP = "room.backdrop"
IDLE = "motion.idle"

GEN = Provenance(source="generated", model="sdxl-anime", prompt="a desk, studio light",
                 seed="12345", workflow="desk.json", generated_at="2026-12-04")


def slot(sid):
    """idからスロットを引く（テスト用の短縮）。"""
    return next(s for s in SLOTS if s.id == sid)


class SlotInspectTest(unittest.TestCase):
    """スロットの制約に対する判定。"""

    def test_backdrop_within_budget_passes(self):
        r = inspect(slot(BACKDROP), AssetReport.texture(4096, 2048))
        self.assertTrue(r.ok)

    def test_oversized_panorama_blocks(self):
        r = inspect(slot(BACKDROP), AssetReport.texture(16384, 8192))
        self.assertFalse(r.ok)
        self.assertIn("VRAM", r.summary())

    def test_near_limit_warns_only(self):
        # 8192x4096 は 171MB＝上限180MBの95%。通すが「余裕なし」と言う
        r = inspect(slot(BACKDROP), AssetReport.texture(8192, 4096))
        self.assertTrue(r.ok)
        self.assertEqual([f.code for f in r.warnings], ["VRAM_TIGHT"])

    def test_desk_height_mismatch_blocks(self):
        r = inspect(slot(DESK), AssetReport.prop(20000, height_m=0.95))
        self.assertFalse(r.ok)
        self.assertIn("高さ", r.summary())

    def test_desk_within_height_passes(self):
        r = inspect(slot(DESK), AssetReport.prop(21000, height_m=0.725))
        self.assertTrue(r.ok)

    def test_polygon_over_budget_blocks(self):
        r = inspect(slot(DESK), AssetReport.prop(90000, height_m=0.72))
        self.assertFalse(r.ok)

    def test_loop_mismatch_blocks(self):
        r = inspect(slot(IDLE), AssetReport.motion(loop=False))
        self.assertFalse(r.ok)
        self.assertIn("ループ", r.summary())

    def test_root_motion_blocks(self):
        r = inspect(slot(IDLE), AssetReport.motion(loop=True, root_motion=True))
        self.assertFalse(r.ok)

    def test_clean_motion_passes(self):
        r = inspect(slot(IDLE), AssetReport.motion(loop=True))
        self.assertTrue(r.ok)


class StoreTest(unittest.TestCase):
    """登録・配置・プレースホルダ・世代。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = AssetStore(self.root / "assets")
        self.png = self.root / "desk.png"
        self.png.write_bytes(b"fake-png")

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_slots_resolve_to_placeholder(self):
        cur = self.store.resolve()
        self.assertEqual(len(cur), len(SLOTS))
        self.assertTrue(all(v["placeholder"] for v in cur.values()))
        self.assertEqual(cur[DESK]["placeholder_id"], "placeholder_desk")

    def test_register_copies_and_keeps_original(self):
        rec = self.store.register(DESK, self.png, AssetReport.prop(20000, 0.72), GEN)
        self.assertTrue(self.png.is_file())
        self.assertTrue(Path(rec["file"]).is_file())

    def test_register_broken_asset_is_kept_for_tracking(self):
        rec = self.store.register(DESK, self.png, AssetReport.prop(90000, 0.72), GEN)
        self.assertFalse(rec["inspection"]["ok"])
        with self.assertRaises(AssetError):
            self.store.activate(rec["asset_id"])

    def test_activate_clears_placeholder(self):
        rec = self.store.register(DESK, self.png, AssetReport.prop(20000, 0.72), GEN)
        cur = self.store.activate(rec["asset_id"])
        self.assertFalse(cur["restart_required"])
        self.assertFalse(self.store.resolve()[DESK]["placeholder"])

    def test_missing_provenance_blocks_activation(self):
        rec = self.store.register(DESK, self.png, AssetReport.prop(20000, 0.72),
                                  Provenance(source="generated", model="sdxl"))
        with self.assertRaises(AssetError) as ctx:
            self.store.activate(rec["asset_id"])
        self.assertIn("プロンプト", ctx.exception.why)

    def test_external_asset_needs_license(self):
        rec = self.store.register(DESK, self.png, AssetReport.prop(20000, 0.72),
                                  Provenance(source="external"))
        with self.assertRaises(AssetError) as ctx:
            self.store.activate(rec["asset_id"])
        self.assertIn("ライセンス", ctx.exception.why)

    def test_slot_isolation_rollback(self):
        backdrop = self.root / "bg.png"
        backdrop.write_bytes(b"fake-bg")
        a = self.store.register(BACKDROP, backdrop, AssetReport.texture(2048, 1024), GEN)
        b = self.store.register(DESK, self.png, AssetReport.prop(20000, 0.72), GEN)
        self.store.activate(a["asset_id"])
        self.store.activate(b["asset_id"])
        desk2 = self.root / "desk2.png"
        desk2.write_bytes(b"fake-png-2")
        c = self.store.register(DESK, desk2, AssetReport.prop(22000, 0.72), GEN)
        self.store.activate(c["asset_id"])
        out = self.store.rollback(DESK)
        self.assertEqual(out["asset_id"], b["asset_id"])
        self.assertEqual(self.store.resolve()[BACKDROP]["asset_id"], a["asset_id"])

    def test_rollback_needs_two_generations(self):
        rec = self.store.register(DESK, self.png, AssetReport.prop(20000, 0.72), GEN)
        self.store.activate(rec["asset_id"])
        with self.assertRaises(AssetError):
            self.store.rollback(DESK)

    def test_history_keeps_three(self):
        for i in range(4):
            f = self.root / f"d{i}.png"
            f.write_bytes(f"bytes{i}".encode())
            rec = self.store.register(DESK, f, AssetReport.prop(20000, 0.72), GEN)
            self.store.activate(rec["asset_id"])
        self.assertEqual(len(self.store.history(DESK)), 3)

    def test_unknown_slot_says_define_first(self):
        with self.assertRaises(AssetError) as ctx:
            self.store.slot("room.spaceship")
        self.assertIn("SLOTS", ctx.exception.next_step)

    def test_budget_sums_textures_not_props(self):
        b = self.store.budget()
        self.assertEqual(b["used_mb"], slot(BACKDROP).vram_mb)
        self.assertTrue(b["ok"])
        self.assertLessEqual(b["used_mb"], SCENE_VRAM_BUDGET_MB)


if __name__ == "__main__":
    unittest.main()

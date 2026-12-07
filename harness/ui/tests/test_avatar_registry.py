"""avatar_registry の検査・門・世代のテスト

目的:
    「登録はできるが既定にはできない」「戻せる」「再起動なしで状態が残る」を機械で固定する。

意図:
    画面の見た目ではなく、止まる条件と残る条件をテストする。ここが緩むと、
    壊れたVRMが既定になったり、差し替えで作業中の状態が消える。

前提:
    VRMの解析は行わない（VrmReport を直接組み立てる）。

参照:
    SPEC-UI-072 / 検収基準 37〜39
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ui.avatar_registry import (  # noqa: E402
    POLY_BLOCK, REQUIRED_BONES, AvatarError, AvatarStore, LicenseRecord,
    VrmReport, inspect,
)

FULL_LICENSE = LicenseRecord("https://vroid.com/sample", "CC0相当", "2026-12-02")


def report(bones=None, expr=("blink", "aa", "joy"), poly=88000, ver="1.0", h=1.45):
    """完全な実測値を作る（引数だけ壊す）。"""
    return VrmReport.of(bones if bones is not None else REQUIRED_BONES,
                        expr, poly, ver, h)


class InspectTest(unittest.TestCase):
    """検査の合否とスケール。"""

    def test_complete_passes_without_findings(self):
        r = inspect(report())
        self.assertTrue(r.ok)
        self.assertEqual(r.findings, [])
        self.assertAlmostEqual(r.scale, 1.0, places=2)

    def test_missing_bone_blocks_and_names_it(self):
        r = inspect(report(bones=[b for b in REQUIRED_BONES if b != "leftHand"]))
        self.assertFalse(r.ok)
        self.assertIn("leftHand", r.summary())

    def test_missing_expression_blocks(self):
        r = inspect(report(expr=("aa", "joy")))
        self.assertFalse(r.ok)
        self.assertIn("blink", r.summary())

    def test_vrm10_happy_counts_as_joy(self):
        r = inspect(report(expr=("blink", "aa", "happy")))
        self.assertTrue(r.ok)

    def test_polygon_warn_does_not_block(self):
        r = inspect(report(poly=130000))
        self.assertTrue(r.ok)
        self.assertEqual([f.code for f in r.warnings], ["POLY_WARN"])

    def test_polygon_over_hard_limit_blocks(self):
        r = inspect(report(poly=POLY_BLOCK + 1))
        self.assertFalse(r.ok)

    def test_unknown_version_warns_only(self):
        r = inspect(report(ver="0.9"))
        self.assertTrue(r.ok)
        self.assertIn("VERSION_UNKNOWN", [f.code for f in r.warnings])

    def test_height_gap_warns_and_scales(self):
        r = inspect(report(h=1.70))
        self.assertTrue(r.ok)
        self.assertAlmostEqual(r.scale, 1.45 / 1.70, places=2)
        self.assertIn("HEIGHT_GAP", [f.code for f in r.warnings])

    def test_missing_height_keeps_scale_one(self):
        r = inspect(report(h=None))
        self.assertEqual(r.scale, 1.0)
        self.assertIn("HEIGHT_UNKNOWN", [f.code for f in r.warnings])


class StoreTest(unittest.TestCase):
    """登録・既定・適用・巻き戻し。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.vrm = self.root / "incoming" / "sample.vrm"
        self.vrm.parent.mkdir()
        self.vrm.write_bytes(b"VRM-fake-bytes")
        self.store = AvatarStore(self.root / "avatars", keep=3)

    def tearDown(self):
        self.tmp.cleanup()

    def test_register_copies_and_keeps_original(self):
        rec = self.store.register(self.vrm, report(), license=FULL_LICENSE)
        self.assertTrue(self.vrm.is_file())
        self.assertTrue(Path(rec["file"]).is_file())
        self.assertTrue(rec["inspection"]["ok"])

    def test_same_file_registers_once(self):
        self.store.register(self.vrm, report(), license=FULL_LICENSE)
        self.store.register(self.vrm, report(), license=FULL_LICENSE)
        self.assertEqual(len(self.store.list_all()), 1)

    def test_register_without_license_cannot_be_default(self):
        rec = self.store.register(self.vrm, report())
        self.assertFalse(rec["default"])
        with self.assertRaises(AvatarError) as ctx:
            self.store.set_default(rec["avatar_id"])
        self.assertIn("ライセンス", ctx.exception.why)
        self.assertTrue(ctx.exception.next_step)

    def test_broken_vrm_registers_but_default_is_blocked(self):
        rec = self.store.register(self.vrm, report(bones=("hips", "head")),
                                  license=FULL_LICENSE)
        self.assertFalse(rec["inspection"]["ok"])
        with self.assertRaises(AvatarError) as ctx:
            self.store.set_default(rec["avatar_id"])
        self.assertIn("ボーン", ctx.exception.why)

    def test_set_default_moves_the_flag(self):
        a = self.store.register(self.vrm, report(), name="A", license=FULL_LICENSE)
        other = self.root / "b.vrm"
        other.write_bytes(b"other")
        b = self.store.register(other, report(), name="B", license=FULL_LICENSE)
        self.store.set_default(a["avatar_id"])
        self.store.set_default(b["avatar_id"])
        flags = {r["avatar_id"]: r["default"] for r in self.store.list_all()}
        self.assertEqual(flags[b["avatar_id"]], True)
        self.assertEqual(flags[a["avatar_id"]], False)

    def test_activate_preserves_state_and_needs_no_restart(self):
        rec = self.store.register(self.vrm, report(), license=FULL_LICENSE)
        cur = self.store.activate(rec["avatar_id"], state="working")
        self.assertEqual(cur["state"], "working")
        self.assertFalse(cur["restart_required"])
        self.assertEqual(self.store.current()["avatar_id"], rec["avatar_id"])

    def test_activate_reports_warnings(self):
        rec = self.store.register(self.vrm, report(h=1.70), license=FULL_LICENSE)
        cur = self.store.activate(rec["avatar_id"])
        self.assertTrue(any("身長差" in w for w in cur["warnings"]))

    def test_history_keeps_three_generations(self):
        rec = self.store.register(self.vrm, report(), license=FULL_LICENSE)
        for _ in range(4):
            self.store.activate(rec["avatar_id"])
        self.assertEqual(len(self.store.history()), 3)
        self.assertEqual(self.store.history()[0]["generation"], "gen-0004")

    def test_rollback_returns_previous_avatar(self):
        a = self.store.register(self.vrm, report(), name="A", license=FULL_LICENSE)
        other = self.root / "b.vrm"
        other.write_bytes(b"other-bytes")
        b = self.store.register(other, report(), name="B", license=FULL_LICENSE)
        self.store.activate(a["avatar_id"])
        self.store.activate(b["avatar_id"])
        cur = self.store.rollback()
        self.assertEqual(cur["avatar_id"], a["avatar_id"])
        self.assertEqual(cur["reason"], "rollback")

    def test_rollback_needs_two_generations(self):
        rec = self.store.register(self.vrm, report(), license=FULL_LICENSE)
        self.store.activate(rec["avatar_id"])
        with self.assertRaises(AvatarError):
            self.store.rollback()

    def test_activate_detects_missing_file(self):
        rec = self.store.register(self.vrm, report(), license=FULL_LICENSE)
        Path(rec["file"]).unlink()
        with self.assertRaises(AvatarError) as ctx:
            self.store.activate(rec["avatar_id"])
        self.assertIn("実ファイル", ctx.exception.what)

    def test_unknown_id_says_register_again(self):
        with self.assertRaises(AvatarError) as ctx:
            self.store.get("vrm-nope")
        self.assertIn("登録", ctx.exception.next_step)

    def test_default_sorts_first(self):
        self.store.register(self.vrm, report(), name="A", license=FULL_LICENSE)
        other = self.root / "z.vrm"
        other.write_bytes(b"z")
        z = self.store.register(other, report(), name="Z", license=FULL_LICENSE)
        self.store.set_default(z["avatar_id"])
        self.assertEqual(self.store.list_all()[0]["name"], "Z")


if __name__ == "__main__":
    unittest.main()

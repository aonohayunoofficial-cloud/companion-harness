"""asset_brief の依頼組み立てのテスト

目的:
    依頼文がスロットの制約から導出されていること、穴と文言が1対1であることを固定する。

意図:
    依頼文に制約が写っていないと、生成のたびに寸法違反の素材が返る。ここが緩むと
    スロットの検査だけが正しく、生成が永久に通らない状態になる。

前提:
    ComfyUI には接続しない（ペイロードの組み立てまで）。

参照:
    SPEC-UI-082 / 065
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ui.asset_brief import (  # noqa: E402
    BRIEF_TEXT, Brief, compose, extra_briefs, missing_briefs, to_comfy_payload,
)
from ui.asset_registry import SLOTS  # noqa: E402


def slot(sid):
    """idからスロットを引く。"""
    return next(s for s in SLOTS if s.id == sid)


class TableTest(unittest.TestCase):
    """穴と文言の対応。"""

    def test_every_slot_has_text(self):
        self.assertEqual(missing_briefs(), [])

    def test_no_orphan_text(self):
        self.assertEqual(extra_briefs(), [])

    def test_text_count_matches_slots(self):
        self.assertEqual(len(BRIEF_TEXT), len(SLOTS))


class ComposeTest(unittest.TestCase):
    """依頼文の組み立て。"""

    def test_constraints_come_from_slot(self):
        b = compose(slot("room.desk"), seed=42)
        self.assertEqual(b.constraints["polygons"], 24000)
        self.assertAlmostEqual(b.constraints["height_m"], 0.72)

    def test_backdrop_size_and_budget_reported(self):
        b = compose(slot("room.backdrop"), seed=7)
        self.assertEqual(b.size, (4096, 2048))
        self.assertEqual(b.constraints["vram_mb"], 180)

    def test_prompt_includes_style_once(self):
        b = compose(slot("room.desk"), seed=1)
        p = b.prompt()
        self.assertIn("work desk", p)
        self.assertEqual(p.count("no people"), 1)

    def test_negative_always_blocks_people(self):
        for s in SLOTS:
            b = compose(s, seed=1)
            self.assertIn("people", b.negative, s.id)

    def test_risks_are_at_most_two(self):
        for s in SLOTS:
            self.assertLessEqual(len(compose(s, seed=1).risks), 2, s.id)

    def test_desk_risk_names_the_height(self):
        b = compose(slot("room.desk"), seed=1)
        self.assertTrue(any("0.72" in r for r in b.risks))

    def test_frame_is_not_generated(self):
        b = compose(slot("ui.frame"), seed=1)
        self.assertEqual(b.workflow, "")

    def test_brief_roundtrips_to_dict(self):
        b = compose(slot("motion.idle"), seed=9)
        d = json.loads(json.dumps(b.to_dict(), ensure_ascii=False))
        self.assertEqual(d["seed"], 9)
        self.assertTrue(d["constraints"]["loop"])


class PayloadTest(unittest.TestCase):
    """ComfyUI へのペイロード。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wf = Path(self.tmp.name) / "wf.json"
        self.wf.write_text(json.dumps({
            "3": {"inputs": {"seed": 0}},
            "6": {"inputs": {"text": ""}},
            "7": {"inputs": {"text": ""}},
            "5": {"inputs": {"width": 512, "height": 512}},
        }), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_payload_fills_prompt_and_seed(self):
        b = compose(slot("room.backdrop"), seed=123)
        g = to_comfy_payload(b, self.wf, size_node="5")
        self.assertIn("studio room", g["6"]["inputs"]["text"])
        self.assertEqual(g["3"]["inputs"]["seed"], 123)
        self.assertEqual(g["5"]["inputs"]["width"], 4096)

    def test_missing_node_raises_instead_of_silently_skipping(self):
        b = compose(slot("room.backdrop"), seed=1)
        with self.assertRaises(KeyError):
            to_comfy_payload(b, self.wf, positive_node="99")

    def test_no_size_node_leaves_resolution_alone(self):
        b = compose(slot("room.backdrop"), seed=1)
        g = to_comfy_payload(b, self.wf)
        self.assertEqual(g["5"]["inputs"]["width"], 512)


if __name__ == "__main__":
    unittest.main()

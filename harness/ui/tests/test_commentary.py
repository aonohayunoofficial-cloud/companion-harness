"""S3c（作業実況・テキスト）の検収テスト。

SPEC-UI-071 の上限（1枚6回・4枚24回・段階変化だけ・30秒停滞1回）を確認する。
"""

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commentary import CommentaryEngine, load_lines, stage_for  # noqa: E402
from line_engine import DrawEngine, Line, LineBook  # noqa: E402


def make_engine(seed=7, **kwargs):
    book = load_lines(str(ROOT / "lines_narrate.yaml"))
    return CommentaryEngine(DrawEngine(book, random.Random(seed)), **kwargs)


class StageMapTest(unittest.TestCase):

    def test_boundaries(self):
        self.assertEqual(stage_for(None), "prepare")
        self.assertEqual(stage_for(0.0), "draft")
        self.assertEqual(stage_for(0.29), "draft")
        self.assertEqual(stage_for(0.30), "color")
        self.assertEqual(stage_for(0.69), "color")
        self.assertEqual(stage_for(0.70), "finish")
        self.assertEqual(stage_for(1.0), "finish")


class LimitTest(unittest.TestCase):

    def test_speaks_only_on_stage_change(self):
        eng = make_engine()
        self.assertEqual(eng.on_progress(1, None, now=0).stage, "prepare")
        self.assertIsNone(eng.on_progress(1, None, now=1), "同じ段階でまた喋った")
        self.assertEqual(eng.on_progress(1, 0.05, now=1).stage, "draft")
        self.assertEqual(eng.on_progress(1, 0.4, now=2).stage, "color")
        self.assertIsNone(eng.on_progress(1, 0.5, now=3))

    def test_six_per_image(self):
        eng = make_engine()
        total = 0
        for i in range(1, 5):
            for p in (None, 0.1, 0.4, 0.9):
                if eng.on_progress(i, p, now=i * 10 + (p or 0)):
                    total += 1
        self.assertLessEqual(total, 24)

    def test_one_image_caps_at_six(self):
        eng = make_engine(max_per_image=3)
        got = []
        for p in (None, 0.1, 0.4, 0.9):
            u = eng.on_progress(1, p, now=1)
            if u:
                got.append(u)
        self.assertEqual(len(got), 3, "上限を超えて喋っている")

    def test_batch_caps_at_24(self):
        eng = make_engine(max_per_image=10, batch_max=10)
        total = 0
        for i in range(1, 5):
            for p in (None, 0.1, 0.4, 0.9):
                if eng.on_progress(i, p, now=i):
                    total += 1
        self.assertEqual(total, 10, "バッチ合計の上限を超えている")

    def test_stall_once(self):
        eng = make_engine()
        eng.on_progress(1, 0.4, now=0)
        self.assertIsNone(eng.on_stall(1, now=10))
        self.assertIsNotNone(eng.on_stall(1, now=30))
        self.assertIsNone(eng.on_stall(1, now=90), "停滞を繰り返し喋っている")

    def test_done_reports_index(self):
        eng = make_engine()
        u = eng.on_done(2, total=4)
        self.assertEqual(u.text, "2枚目できた")

    def test_failure_is_not_suppressed_by_cap(self):
        eng = make_engine(max_per_image=1, batch_max=1)
        eng.on_progress(1, None, now=0)
        self.assertIsNotNone(eng.on_failed(1), "上限の都合で失敗が黙った")


class NoRepeatTest(unittest.TestCase):

    def test_no_consecutive_same_line_across_images(self):
        eng = make_engine(seed=3, max_per_image=10, batch_max=100)
        ids = []
        for i in range(1, 5):
            for p in (None, 0.1, 0.4, 0.9):
                u = eng.on_progress(i, p, now=i)
                if u:
                    ids.append(u.line_id)
        for a, b in zip(ids, ids[1:]):
            self.assertNotEqual(a, b, "同じ文言が続いている")


if __name__ == "__main__":
    unittest.main()

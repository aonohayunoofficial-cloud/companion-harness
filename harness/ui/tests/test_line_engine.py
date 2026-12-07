"""SPEC-UI-078 / 078-A の検収を機械的に確認する。

検収基準 52〜58 のうち、抽選に関わるものを実際に走らせて確かめる。
"""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from line_engine import (  # noqa: E402
    DEFAULT_LEVEL, LEVEL_WEIGHT, Line, LineBook, DrawEngine,
)


def make_book(n: int = 10, tag: str = "draft") -> LineBook:
    book = LineBook()
    for i in range(n):
        book.add(Line(id=f"{tag}-{i:02d}", text=f"セリフ{i}", tag=tag))
    book.add(Line(id="generic-01", text="……えっと", tag=""))
    return book


class TestLevels(unittest.TestCase):
    """52〜54: 👍👎は1段階だけ。4で止まる。1で止まる。"""

    def test_thumb_up_caps_at_4(self):
        book = make_book()
        lid = "draft-00"
        seq = []
        for _ in range(10):
            seq.append(book.thumb_up(lid))
        self.assertEqual(seq[:3], [4, 4, 4])
        self.assertEqual(book.lines[lid].level, 4)
        self.assertNotEqual(book.lines[lid].level, 5)

    def test_thumb_down_floors_at_1(self):
        book = make_book()
        lid = "draft-00"
        for _ in range(10):
            book.thumb_down(lid)
        self.assertEqual(book.lines[lid].level, 1)

    def test_auto_never_reaches_zero_or_five(self):
        book = make_book()
        for lid in book.lines:
            for _ in range(20):
                book.thumb_down(lid)
        self.assertTrue(all(ln.level >= 1 for ln in book.lines.values()),
                        "👎で0になったセリフがある")
        for lid in book.lines:
            for _ in range(20):
                book.thumb_up(lid)
        self.assertTrue(all(ln.level <= 4 for ln in book.lines.values()),
                        "👍で5に届いたセリフがある")

    def test_only_explicit_suppress_makes_zero(self):
        book = make_book()
        book.suppress("draft-00")
        self.assertEqual(book.lines["draft-00"].level, 0)
        book.thumb_up("draft-00")
        self.assertGreater(book.lines["draft-00"].level, 0, "抑制中に👍で復帰しない")

    def test_manual_fix_is_5(self):
        book = make_book()
        book.fix("draft-01")
        self.assertEqual(book.lines["draft-01"].level, 5)


class TestNoEmptyDraw(unittest.TestCase):
    """55〜56: 抽選が空にならない。"""

    def test_all_level1_still_draws(self):
        book = make_book(4)
        for ln in book.by_tag("draft"):
            ln.level = 1
        eng = DrawEngine(book, random.Random(1))
        for _ in range(50):
            line, _note = eng.draw("draft")
            self.assertIsNotNone(line)

    def test_single_pattern_never_silent(self):
        book = make_book(1)
        eng = DrawEngine(book, random.Random(2))
        for _ in range(50):
            line, note = eng.draw("draft")
            self.assertIsNotNone(line, "1本しかないタグで無音になった")
            self.assertIn(note, ("normal", "exclusion_released"))

    def test_all_suppressed_falls_back_to_generic(self):
        book = make_book(3)
        for ln in book.by_tag("draft"):
            book.suppress(ln.id)
        eng = DrawEngine(book, random.Random(3))
        line, note = eng.draw("draft")
        self.assertIsNotNone(line)
        self.assertEqual(line.tag, "", "汎用セリフに落ちていない")
        self.assertEqual(note, "fallback(all_suppressed)")

    def test_unknown_tag_uses_fallback(self):
        book = make_book(3)
        eng = DrawEngine(book, random.Random(4))
        line, note = eng.draw("no-such-tag")
        self.assertIsNotNone(line)
        self.assertEqual(note, "fallback(no_tag)")


class TestSkew(unittest.TestCase):
    """57〜58: 全員👎→1本👍 でも固定化しない。"""

    def _worst_case(self, n: int = 10) -> tuple[LineBook, str]:
        book = make_book(n)
        for ln in book.by_tag("draft"):
            ln.level = 1                      # 全員👎の下限
        book.lines["draft-00"].level = 4      # 1本だけ👍の上限
        return book, "draft-00"

    def test_skew_rate_under_30_percent(self):
        book, target = self._worst_case(10)
        eng = DrawEngine(book, random.Random(20261204))
        n = 3000
        hits = sum(1 for _ in range(n) if eng.draw("draft")[0].id == target)
        rate = hits / n
        # 直前除外と窓ルールが効くので、単純計算の22.9%より下がる
        self.assertLessEqual(rate, 0.30, f"出現率が高すぎる: {rate:.3f}")
        self.assertGreater(rate, 0.05, f"👍が効いていない: {rate:.3f}")

    def test_skew_rate_two_patterns_is_bounded(self):
        """2本しかないタグでも、窓ルールで偏りが抑えられること。"""
        book, target = self._worst_case(2)
        eng = DrawEngine(book, random.Random(7))
        n = 2000
        hits = sum(1 for _ in range(n) if eng.draw("draft")[0].id == target)
        rate = hits / n
        self.assertLessEqual(rate, 0.60, f"2本タグで偏りすぎ: {rate:.3f}")

    def test_no_three_in_a_row(self):
        book, _ = self._worst_case(10)
        eng = DrawEngine(book, random.Random(99))
        seq = [eng.draw("draft")[0].id for _ in range(2000)]
        for i in range(len(seq) - 2):
            self.assertFalse(
                seq[i] == seq[i + 1] == seq[i + 2],
                f"3連続が出た: {seq[i]} (index {i})",
            )

    def test_level5_ignores_window(self):
        book = make_book(6)
        book.fix("draft-03")
        eng = DrawEngine(book, random.Random(11))
        seq = [eng.draw("draft")[0].id for _ in range(200)]
        self.assertGreater(seq.count("draft-03"), 30, "手動固定が効いていない")


class TestDecay(unittest.TestCase):
    def test_decay_moves_one_step_toward_3(self):
        book = make_book(4)
        book.lines["draft-00"].level = 4
        book.lines["draft-01"].level = 1
        book.lines["draft-02"].level = 5
        ages = {lid: 40 for lid in book.lines}
        changed = book.decay(ages, days=30)
        self.assertEqual(book.lines["draft-00"].level, 3)
        self.assertEqual(book.lines["draft-01"].level, 2)
        self.assertEqual(book.lines["draft-02"].level, 5, "手動固定は減衰しない")
        self.assertIn("draft-00", changed)

    def test_decay_skips_recent(self):
        book = make_book(2)
        book.lines["draft-00"].level = 4
        book.decay({"draft-00": 3}, days=30)
        self.assertEqual(book.lines["draft-00"].level, 4)


class TestWeights(unittest.TestCase):
    def test_weight_table(self):
        self.assertEqual(LEVEL_WEIGHT[0], 0.0)
        self.assertLess(LEVEL_WEIGHT[1], LEVEL_WEIGHT[2])
        self.assertLess(LEVEL_WEIGHT[2], LEVEL_WEIGHT[3])
        self.assertLess(LEVEL_WEIGHT[3], LEVEL_WEIGHT[4])
        self.assertLess(LEVEL_WEIGHT[4], LEVEL_WEIGHT[5])
        # 自動で動く範囲の比は 2.67 倍まで
        self.assertAlmostEqual(LEVEL_WEIGHT[4] / LEVEL_WEIGHT[1], 2.666, places=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

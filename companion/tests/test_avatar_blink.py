"""TASK-17: まばたきのテスト（2026-12-28）。

意図: ページの中の決まりだけを確かめる。実際に目が閉じるかは Edge の絵で人が見る。
"""
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(HERE), "avatar.html")


class AvatarBlinkTest(unittest.TestCase):
    def test_blink_runs_only_after_ready(self):
        """何を: まばたきの項目の有無を調べ、表示の準備が済んだあとの繰り返しの中だけで動かす。
        なぜ: 項目のない VRM でも止まらず、髪を落ち着かせる計算にも影響させないため。
        """
        with open(PAGE, encoding="utf-8") as f:
            src = f.read()
        self.assertIn('face.getExpression("blink")', src)
        self.assertIn('face.setValue("blink", lid)', src)
        self.assertEqual(src.count("blink(); step();"), 1)
        ready = src.index('dataset.state = "ready"')
        self.assertGreater(src.index("blink(); step();"), ready)


if __name__ == "__main__":
    unittest.main()
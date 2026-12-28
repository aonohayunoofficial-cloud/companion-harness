"""TASK-17: 口の動きのテスト（2026-12-28）。

意図: 画面どうしの受け渡しの決まりだけを確かめる。口の形は Edge の絵で人が見る。
"""
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class AvatarMouthTest(unittest.TestCase):
    def test_console_sends_spoken_lines_only(self):
        """何を: 会話の画面は、キャラの言葉だけを自分の体のページへ渡す。
        なぜ: エラーやツールの結果で口が動くと不自然で、宛先を絞らないと他のページに文が渡るため。
        """
        src = read("console.html")
        self.assertIn('const SPOKEN = ["reply", "cannot_do", "confirm", "report"];', src)
        self.assertIn('{ type: "talk", text: String(e.text).slice(0, 2000) }, location.origin)', src)
        self.assertEqual(src.count("talk(e);"), 1)

    def test_page_checks_sender_and_runs_after_ready(self):
        """何を: 体のページは送り主を確かめ、口は表示の準備が済んだあとの繰り返しの中だけで動かす。
        なぜ: 他のページから動かされず、髪を落ち着かせる計算にも影響させないため。
        """
        src = read("avatar.html")
        self.assertIn("if (ev.source !== parent || ev.origin !== location.origin) return;", src)
        self.assertEqual(src.count("mouth(); blink(); step();"), 1)
        ready = src.index('dataset.state = "ready"')
        self.assertGreater(src.index("mouth(); blink(); step();"), ready)

    def test_o_is_round_and_hides_teeth(self):
        """何を: 「お」は「う」の形を混ぜて丸くし、その間だけ上の歯を隠す。
        なぜ: 元の「お」は横に広く歯も見え、「え」に見えたため（ユーザーが6つの絵から選んだ形）。
        """
        src = read("avatar.html")
        self.assertIn("{ oh: 0.5 * full, ou: 0.7 * full, teeth: 1 }", src)
        self.assertIn('"Fcl_HA_Hide"', src)


if __name__ == "__main__":
    unittest.main()
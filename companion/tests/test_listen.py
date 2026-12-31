"""TASK-32: when the companion answers the voice of a streamer. No real LLM is used."""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CO = os.path.dirname(HERE)
for p in (CO, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import test_call_name  # noqa: E402
from server import Hub  # noqa: E402


class Page:
    def __init__(self):
        self.got = []

    def send_json(self, e):
        self.got.append(e)
        return True


class ListenTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def head(self, *replies):
        return test_call_name.CallNameTest.head(self, *replies)

    def test_own_name_is_saved_told_and_removed(self):
        """The name is typed by the user, so its form is checked like the other name."""
        h = self.head("うん。")
        self.assertTrue(h.change_settings({"persona": {"own_name": "ソラ"}}))
        self.assertFalse(h.change_settings({"persona": {"own_name": "「x」"}}))
        self.assertEqual("ソラ", h.settings()["persona"]["own_name"])
        h.handle_user_message("やあ")
        self.assertIn("あなたの名前は「ソラ」", h.llm.sent[0][0]["content"])
        self.assertTrue(h.change_settings({"persona": {"own_name": ""}}))
        self.assertNotIn("own_name", h.settings()["persona"])

    def test_called_by_name_needs_no_judge(self):
        """Speech recognition may write the name in the other kana."""
        h = self.head()
        h.change_settings({"persona": {"own_name": "ソラ"}})
        self.assertFalse(h.listen("ねえそら、聞いて"))
        self.assertEqual([], h.llm.sent)

    def test_only_speech_in_a_stream_may_stay_unanswered(self):
        h = self.head("いいえ", "うん、そうだね。", "うん、おはよう。")
        hub, page = Hub(h, "unused"), Page()
        hub.add(page)
        hub.watch = types.SimpleNamespace(broken=False, error=None, open_games=(), active={"obs64.exe": "named"})

        def say(**msg):
            page.got = []
            hub.on_text(json.dumps(dict(msg, type="user_message")))
            return [e["type"] for e in page.got]

        self.assertEqual(["heard"], say(text="よし、回復しよう", spoken=True))
        self.assertIn("say", say(text="よし、回復しよう"))
        hub.watch.active = {}
        self.assertIn("say", say(text="おはよう", spoken=True))
        self.assertEqual(3, len(h.llm.sent))

    def test_overheard_words_help_the_next_answer_only(self):
        """She may know what happened just before, but it must not fill the history."""
        h = self.head("いいえ", "うん、見てたよ。", "うん。")
        self.assertTrue(h.listen("敵が多いなあ"))
        h.handle_user_message("今の見た？")
        self.assertIn("敵が多いなあ", h.llm.sent[1][-1]["content"])
        self.assertEqual("今の見た？", h.history[0]["content"])
        h.handle_user_message("そっか")
        self.assertNotIn("敵が多いなあ", json.dumps(h.llm.sent[2], ensure_ascii=False))

    def test_judge_says_yes_or_fails(self):
        """A failure stays silent, because talking over a stream is worse."""
        h = self.head("はい", RuntimeError("x"))
        self.assertFalse(h.listen("今何時？"))
        self.assertTrue(h.listen("今何時？"))


if __name__ == "__main__":
    unittest.main()

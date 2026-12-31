"""TASK-32: the companion talks about live comments. No real LLM and no network."""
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
from test_listen import Page  # noqa: E402
from test_persona import FakeLLM  # noqa: E402
from viewers import Comment  # noqa: E402
from youtube_live import Live  # noqa: E402


class LLM(FakeLLM):
    def __init__(self, *replies):
        super().__init__(*replies)
        self.tools = []

    def chat(self, messages, tools):
        self.tools.append(tools)
        return super().chat(messages, tools)


def comment(n, text, kind="comment"):
    return Comment("youtube", "c%d" % n, "u%d" % n, "@たろう%d" % n, text, kind)


class CommentsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def start(self, recent, *replies, state="receiving"):
        self.h = test_call_name.CallNameTest.head(self)
        self.h.llm = LLM(*replies)
        self.hub, self.page = Hub(self.h, "unused"), Page()
        self.hub.add(self.page)
        self.hub.watch = types.SimpleNamespace(broken=False, error=None, open_games=(),
                                               active={"obs64.exe": "named"})
        self.hub.live = types.SimpleNamespace(recent=recent, status=lambda: {"state": state, "count": 0})

    def send(self, **msg):
        self.page.got = []
        self.hub.on_text(json.dumps(msg))
        return [e["text"] for e in self.page.got if e["type"] == "say"]

    def test_asked_about_comments(self):
        """Outside text may reach the LLM only without tools, and must not stay in the log."""
        self.start([comment(1, "ラーメン食べた")], "ラーメンの話が来てるよ。", "うん、そうだね。")
        self.assertEqual(["ラーメンの話が来てるよ。"], self.send(type="user_message", text="コメント来てる？"))
        self.assertIn("ラーメン食べた", self.h.llm.sent[0][-1]["content"])
        self.assertEqual([], self.h.llm.tools[0])
        for name in os.listdir(os.path.join(self.dir, "logs_dir")):
            with open(os.path.join(self.dir, "logs_dir", name), encoding="utf-8") as f:
                self.assertNotIn("ラーメン", f.read())
        self.send(type="user_message", text="今日は寒いね")
        self.assertNotIn("ラーメン食べた", self.h.llm.sent[1][-1]["content"])
        self.assertTrue(self.h.llm.tools[1])

    def test_not_receiving_is_told(self):
        """She must not say "no comments" when she cannot see them."""
        self.start([], "今は見えてないんだ。", state="looking")
        self.send(type="user_message", text="コメント来てる？")
        self.assertIn("受け取れていない", self.h.llm.sent[0][-1]["content"])

    def test_one_topic_when_it_is_quiet(self):
        self.start([comment(1, "猫を飼い始めた")], "猫を飼い始めた人がいるよ。")
        self.assertEqual([], self.send(type="quiet", seconds=5))
        self.assertEqual(["猫を飼い始めた人がいるよ。"], self.send(type="quiet", seconds=15))
        self.assertEqual("assistant", self.h.history[-1]["role"])
        self.assertEqual([], self.send(type="quiet", seconds=18))
        self.hub.live.recent = self.hub.live.recent + [comment(2, "犬もいいよ")]
        self.assertEqual([], self.send(type="quiet", seconds=30))  # too soon after the last topic
        self.assertEqual(1, len(self.h.llm.sent))

    def test_gift_is_told_once_by_a_fixed_line(self):
        self.start([comment(1, "500円", "gift")])
        said = self.send(type="quiet", seconds=3)
        self.assertEqual(1, len(said))
        self.assertIn("たろう1さん", said[0])
        self.assertEqual([], self.send(type="quiet", seconds=6))
        self.assertEqual([], self.h.llm.sent)

    def test_deleted_comment_is_not_talked_about(self):
        live = Live(os.path.join(self.dir, "k"), os.path.join(self.dir, "c.json"),
                    os.path.join(self.dir, "v.db"), lambda: True)
        self.addCleanup(live.memory.close)
        live.take([{"id": i, "snippet": {"type": "textMessageEvent", "displayMessage": i},
                    "authorDetails": {"channelId": "u", "displayName": "n"}} for i in ("a", "b")])
        self.assertEqual(["a", "b"], [c.id for c in live.recent])
        live.take([{"snippet": {"type": "messageDeletedEvent", "messageDeletedDetails": {"deletedMessageId": "a"}}}])
        self.assertEqual(["b"], [c.id for c in live.recent])

    def test_comment_reply_is_grounded_in_the_comments(self):
        """TASK-32: the prompt must ask her to use what the comments say and add nothing else."""
        self.start([comment(1, "ラーメン食べた")], "ラーメンの話が来てるよ。")
        self.send(type="user_message", text="コメント来てる？")
        sent = self.h.llm.sent[0][-1]["content"]
        self.assertIn("本文に書かれている内容", sent)
        self.assertIn("推測で足さない", sent)


if __name__ == "__main__":
    unittest.main()

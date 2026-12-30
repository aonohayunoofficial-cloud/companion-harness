"""TASK-31: the rest during a game. No GPU, no LLM and no network are used."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CO = os.path.dirname(HERE)
if CO not in sys.path:
    sys.path.insert(0, CO)
from head import Head, load_config  # noqa: E402
from persona import Persona  # noqa: E402
from rest import SCENES, Lines  # noqa: E402
from server import Hub  # noqa: E402


class FakeLLM:
    def __init__(self):
        self.chats = self.loads = self.unloads = 0
        self.ok = True

    def chat(self, messages, tools):
        self.chats += 1
        return {"role": "assistant", "content": "[face:normal] うん、いいよ。"}

    def load(self):
        self.loads += 1
        return True

    def unload(self):
        self.unloads += 1
        return self.ok


class FakeWatch:
    broken = False
    error = None

    def __init__(self):
        self.active = {}


class RestTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)
        cfg = load_config(os.path.join(CO, "config", "head.yaml"))
        for key in ("state_dir", "logs_dir", "memory_dir"):
            cfg["paths"][key] = os.path.join(self.dir, key)
            os.makedirs(cfg["paths"][key])
        for key in ("voice", "comfy"):
            cfg.pop(key, None)
        self.llm = FakeLLM()
        self.head = Head(cfg, self.llm, "fake", {})
        self.lines = self.head.lines.people["優しい"]

    def test_whole_rest(self):
        h = self.head
        self.assertEqual([], h.rest_step("work"))
        self.assertIn(h.rest_step("rest")[0]["text"], self.lines["yield"])
        self.assertEqual([], h.rest_step("rest"))
        self.assertEqual(1, self.llm.unloads)
        self.assertIn(h.handle_user_message("いる？")[-1]["text"], self.lines["rest"])
        self.assertEqual(0, self.llm.chats)
        self.assertEqual("いる？", h.history[0]["content"])
        ask = h.rest_step("work")
        self.assertEqual("ask", ask[0]["kind"])
        self.assertIn(ask[0]["text"], self.lines["ask"])
        self.assertEqual([], h.rest_step("work"))
        h.rest_step("rest")  # the game got busy again
        self.assertFalse(h.asking)
        h.rest_step("work")
        self.assertIn(h.wake(True)[0]["text"], self.lines["back"])
        h.llm_loading.join(5)
        self.assertEqual(1, self.llm.loads)
        h.handle_user_message("おはよう")
        self.assertGreater(self.llm.chats, 0)

    def test_stream_and_game_mode_end_the_rest_without_loading(self):
        for mode in ("stream", "game"):
            self.head.rest_step("rest")
            self.assertEqual([], self.head.rest_step("unknown"))
            self.assertTrue(self.head.resting)
            self.assertEqual(1, len(self.head.rest_step(mode)))
            self.assertFalse(self.head.resting)
        self.assertEqual(0, self.llm.loads)

    def test_failed_release_is_tried_three_times(self):
        self.llm.ok = False
        for _ in range(6):
            self.head.rest_step("rest")
        self.assertEqual(3, self.llm.unloads)

    def test_lines_fit_the_personality(self):
        p = Persona({"name": "優しい"})
        for scene in SCENES:
            for text in self.lines[scene]:
                self.assertEqual([], p.problems(text, "", None), text)
        self.assertIn(Lines().pick("no such name", "rest"), self.lines["rest"])

    def test_button_works_only_when_asked(self):
        hub = Hub(self.head, "unused")
        hub.watch = FakeWatch()
        hub.watch.active = {"game.exe": "game"}
        hub.refresh_mode()
        self.assertEqual(("rest", False), (hub._mode()["mode"], hub._mode()["ask"]))
        hub.on_text(json.dumps({"type": "wake"}))
        self.assertTrue(self.head.resting)
        hub.watch.active = {}
        hub.refresh_mode()
        self.assertEqual(("rest", True), (hub._mode()["mode"], hub._mode()["ask"]))
        hub.on_text(json.dumps({"type": "wake"}))
        self.assertEqual(("work", False), (hub._mode()["mode"], hub._mode()["ask"]))


if __name__ == "__main__":
    unittest.main()

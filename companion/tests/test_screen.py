"""TASK-33: looking at the screen the user shared (案A). No real LLM."""
import json
import os
import shutil
import sys
import tempfile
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


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def start(self, *replies):
        self.h = test_call_name.CallNameTest.head(self)
        self.small = FakeLLM(*replies)
        self.h.small = ("small-fake", self.small)
        self.hub, self.page = Hub(self.h, "unused"), Page()
        self.hub.add(self.page)

    def send(self, **msg):
        self.page.got = []
        self.hub.on_text(json.dumps(msg))
        return [e["text"] for e in self.page.got if e["type"] == "say"]

    def test_screen_goes_to_the_small_model_with_its_picture(self):
        self.start("ゲームの画面だね。")
        said = self.send(type="screen", image="data:image/jpeg;base64,AAAA")
        self.assertEqual(["ゲームの画面だね。"], said)
        self.assertEqual(["AAAA"], self.small.sent[0][-1]["images"])
        for name in os.listdir(os.path.join(self.dir, "logs_dir")):
            with open(os.path.join(self.dir, "logs_dir", name), encoding="utf-8") as f:
                self.assertNotIn("AAAA", f.read())

    def test_not_an_image_is_ignored(self):
        self.start("x")
        self.assertEqual([], self.send(type="screen", image="not-an-image"))
        self.assertEqual([], self.small.sent)

    def test_error_is_told(self):
        self.start(RuntimeError("boom"))
        said = self.send(type="screen", image="data:image/jpeg;base64,AAAA")
        self.assertEqual(1, len(said))
        self.assertIn("画面を見られ", said[0])


if __name__ == "__main__":
    unittest.main()

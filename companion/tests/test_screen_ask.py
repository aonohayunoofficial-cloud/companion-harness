"""TASK-33: the screen ask in stream and game modes, and the いいよ answer. No GPU and no LLM."""
import json
import os
import sys
import unittest

import yaml

CO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CO not in sys.path:
    sys.path.insert(0, CO)
from gpuwatch import Row, Watch  # noqa: E402
from head import Head  # noqa: E402
from server import Hub  # noqa: E402

with open(os.path.join(CO, "config", "gpuwatch.yaml"), encoding="utf-8") as f:
    CFG = yaml.safe_load(f)
PROCS = {1: ("explorer.exe", 0), 2: ("Client.exe", 1)}


class FakeReader:
    def read(self):
        return [Row(2, "Client.exe", 20, 1500, False)], PROCS


class FakeHead:
    model_name = "m"
    busy = False
    set_game_mode = Head.set_game_mode

    def __init__(self):
        self.cfg, self.state, self.saved, self.said = {}, {}, [], []

    def event(self, type_, **payload):
        return dict(payload, type=type_)

    def log_event(self, kind, **payload):
        return None

    def _save_state(self):
        self.saved.append(dict(self.state))

    def pending_events(self):
        return []

    def say(self, text, kind, **extra):
        self.said.append(text)
        return self.event("say", text=text, kind=kind)

    def handle_user_message(self, *a):
        return []


class FakeConn:
    def __init__(self):
        self.got = []

    def send_json(self, e):
        self.got.append(e)
        return True


class ScreenAskTest(unittest.TestCase):
    def start(self):
        self.head, self.conn = FakeHead(), FakeConn()
        self.hub = Hub(self.head, "unused")
        self.hub.watch = Watch(CFG, FakeReader())
        self.hub.add(self.conn)
        self.hub.initial(self.conn)
        self.hub.watch.active = {"client.exe": "game"}
        return self.hub

    def test_game_mode_asks_to_look_at_the_screen(self):
        hub = self.start()
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        self.assertIn("画面を見てもいい？", self.head.said)
        self.assertTrue(any(e["type"] == "screen_ask" for e in self.conn.got))
        self.assertEqual("game", self.conn.got[-1]["mode"])

    def test_work_mode_does_not_ask(self):
        hub = self.start()
        hub.refresh_mode()
        self.assertEqual([], self.head.said)

    def test_yes_by_text_sends_screen_go(self):
        hub = self.start()
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        before = len(self.conn.got)
        hub.on_text(json.dumps({"type": "user_message", "text": "いいよ"}))
        self.assertTrue(any(e["type"] == "screen_go" for e in self.conn.got[before:]))

    def test_other_words_do_not_send_screen_go(self):
        hub = self.start()
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        before = len(self.conn.got)
        hub.on_text(json.dumps({"type": "user_message", "text": "やめよう"}))
        self.assertFalse(any(e["type"] == "screen_go" for e in self.conn.got[before:]))

    def test_screen_ok_stops_asking_again(self):
        hub = self.start()
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        hub.on_text(json.dumps({"type": "screen_ok"}))
        n = len(self.head.said)
        hub.on_text(json.dumps({"type": "game_mode", "on": False}))
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        self.assertEqual(n, len(self.head.said))

    def test_screen_off_allows_asking_again(self):
        hub = self.start()
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        hub.on_text(json.dumps({"type": "screen_ok"}))
        hub.on_text(json.dumps({"type": "screen_off"}))
        n = len(self.head.said)
        hub.on_text(json.dumps({"type": "game_mode", "on": False}))
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        self.assertEqual(n + 1, len(self.head.said))


if __name__ == "__main__":
    unittest.main()

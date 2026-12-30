"""TASK-32: the mode on the screen. No GPU and no Windows calls are used."""
import json
import os
import sys
import unittest

import yaml

CO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CO not in sys.path:
    sys.path.insert(0, CO)
from gpuwatch import Row, Watch, find  # noqa: E402
from head import Head  # noqa: E402
from server import Hub  # noqa: E402

with open(os.path.join(CO, "config", "gpuwatch.yaml"), encoding="utf-8") as f:
    CFG = yaml.safe_load(f)
PROCS = {1: ("explorer.exe", 0), 2: ("Client.exe", 1)}


class FakeReader:
    def __init__(self):
        self.bad = False

    def read(self):
        if self.bad:
            raise OSError("x")
        return [Row(2, "Client.exe", 20, 1500, False)], PROCS


class FakeHead:
    model_name = "m"
    busy = False
    set_game_mode = Head.set_game_mode

    def __init__(self):
        self.cfg, self.state, self.saved = {}, {}, []

    def event(self, type_, **payload):
        return dict(payload, type=type_)

    def log_event(self, kind, **payload):
        return None

    def _save_state(self):
        self.saved.append(dict(self.state))

    def pending_events(self):
        return []


class FakeConn:
    def __init__(self):
        self.got = []

    def send_json(self, e):
        self.got.append(e)
        return True


class ModeTest(unittest.TestCase):
    def test_listed_game_needs_no_launcher(self):
        """Mabinogi is started by its own program, not by Steam."""
        self.assertEqual({"client.exe": "game"}, find([Row(2, "Client.exe", 20, 1500, False)], PROCS, CFG))
        self.assertEqual({}, find([Row(2, "Client.exe", 0, 100, False)], PROCS, CFG))

    def test_watch_survives_errors_and_reports_a_long_failure(self):
        reader = FakeReader()
        w = Watch(CFG, reader, lambda: 0)
        w.look()
        self.assertEqual({}, w.active)
        w.look()
        self.assertEqual({"client.exe": "game"}, w.active)
        reader.bad = True
        w.look()
        self.assertFalse(w.broken)
        w.look()
        w.look()
        self.assertTrue(w.broken)
        reader.bad = False
        w.look()
        self.assertFalse(w.broken)

    def test_mode_reaches_the_screen_once_and_the_button_changes_it(self):
        head, conn = FakeHead(), FakeConn()
        hub = Hub(head, "unused")
        hub.watch = Watch(CFG, FakeReader())
        hub.add(conn)
        hub.initial(conn)
        self.assertEqual(("work", False), (conn.got[-1]["mode"], conn.got[-1]["game_mode"]))
        hub.watch.active = {"client.exe": "game"}
        count = len(conn.got)
        hub.refresh_mode()
        hub.refresh_mode()
        self.assertEqual(count + 1, len(conn.got))
        self.assertEqual("rest", conn.got[-1]["mode"])
        hub.on_text(json.dumps({"type": "game_mode", "on": True}))
        self.assertEqual(("game", True), (conn.got[-1]["mode"], conn.got[-1]["game_mode"]))
        self.assertIs(True, head.saved[-1]["game_mode"])


if __name__ == "__main__":
    unittest.main()

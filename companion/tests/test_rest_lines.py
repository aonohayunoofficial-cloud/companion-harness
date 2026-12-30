"""TASK-31: lines of every personality and the time of the Windows notification."""
import os
import sys
import types
import unittest

import yaml

CO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CO not in sys.path:
    sys.path.insert(0, CO)
from gpuwatch import Row, Watch  # noqa: E402
from persona import Persona  # noqa: E402
from rest import SCENES, Lines  # noqa: E402
from server import Hub  # noqa: E402

with open(os.path.join(CO, "config", "gpuwatch.yaml"), encoding="utf-8") as f:
    CFG = yaml.safe_load(f)


class FakeReader:
    rows = [Row(2, "Client.exe", 20, 1500, False)]
    procs = {1: ("explorer.exe", 0), 2: ("Client.exe", 1)}

    def read(self):
        return self.rows, self.procs


class RestLinesTest(unittest.TestCase):
    def test_every_personality_has_fitting_lines(self):
        people = Lines().people
        names = set(Persona({"name": "優しい"}).people)
        self.assertEqual(names, set(people))
        for name in names:
            p = Persona({"name": name})
            for scene in SCENES:
                for text in people[name][scene]:
                    self.assertEqual([], p.problems(text, "", None), text)

    def test_waking_during_a_game_does_not_speak_as_if_it_ended(self):
        lines = Lines()
        for name in lines.people:
            for _ in range(40):
                self.assertNotIn("ゲーム", lines.pick(name, "back", "ゲーム"))

    def test_notification_waits_until_the_game_is_closed(self):
        """A game may be open but quiet; a notification would then cover the game."""
        reader = FakeReader()
        hub = Hub(types.SimpleNamespace(resting=True, asking=True), "unused")
        hub.watch = w = Watch(CFG, reader, lambda: 0)
        w.look()
        w.look()
        self.assertEqual({"client.exe": "game"}, w.active)
        reader.rows = []
        w.look()
        self.assertFalse(hub._mode()["notify"])
        reader.procs = {1: ("explorer.exe", 0)}
        w.look()
        self.assertTrue(hub._mode()["notify"])
        hub.head.asking = False
        self.assertFalse(hub._mode()["notify"])


if __name__ == "__main__":
    unittest.main()

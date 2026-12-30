"""TASK-31: who the companion yields the GPU to. No GPU and no Windows calls are used."""
import os
import sys
import unittest

import yaml

CO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CO not in sys.path:
    sys.path.insert(0, CO)
from gpuwatch import Judge, Row, find  # noqa: E402

with open(os.path.join(CO, "config", "gpuwatch.yaml"), encoding="utf-8") as f:
    CFG = yaml.safe_load(f)
PROCS = {1: ("explorer.exe", 0), 2: ("steam.exe", 1), 3: ("steamwebhelper.exe", 2),
         4: ("start.exe", 2), 5: ("Game.exe", 4), 6: ("render.exe", 1), 7: ("ollama.exe", 1)}


class FindTest(unittest.TestCase):
    def look(self, *rows, procs=PROCS, active=()):
        return find(rows, procs, CFG, active)

    def test_launcher_alone_is_not_a_game(self):
        self.assertEqual({}, self.look(Row(2, "steam.exe", 9, 300, False),
                                       Row(3, "steamwebhelper.exe", 9, 300, False)))

    def test_game_started_through_a_helper(self):
        self.assertEqual({"game.exe": "game"}, self.look(Row(5, "Game.exe", 10, 100, False)))

    def test_obs_counts_while_idle(self):
        self.assertEqual({"obs64.exe": "named"}, self.look(procs={9: ("obs64.exe", 1)}))

    def test_heavy_by_load_or_memory(self):
        self.assertEqual({"render.exe": "heavy"}, self.look(Row(6, "render.exe", 80, 100, False)))
        self.assertEqual({"render.exe": "heavy"}, self.look(Row(6, "render.exe", 0, 5000, False)))
        self.assertEqual({}, self.look(Row(6, "render.exe", 30, 2000, False)))

    def test_own_llm_is_ignored_but_not_another_users(self):
        self.assertEqual({}, self.look(Row(7, "ollama.exe", 99, 20000, True)))
        self.assertEqual({"ollama.exe": "heavy"}, self.look(Row(7, "ollama.exe", 99, 20000, False)))

    def test_yielded_program_uses_the_calm_lines(self):
        row = Row(6, "render.exe", 30, 100, False)
        self.assertEqual({"render.exe": "heavy"}, self.look(row, active={"render.exe"}))

    def test_parent_loop_ends(self):
        self.assertEqual({}, self.look(Row(1, "a.exe", 10, 200, False),
                                       procs={1: ("a.exe", 2), 2: ("b.exe", 1)}))

    def test_idle_game_is_not_counted(self):
        """Measured: an idle desktop game stays open all day with 719 MB and at most 1.5 %."""
        procs = {2: ("steam.exe", 0), 8: ("TaskBarHero.exe", 2)}
        self.assertEqual({}, self.look(Row(8, "TaskBarHero.exe", 1.5, 719, False), procs=procs))

    def test_game_is_remembered_after_its_starter_ends(self):
        """Measured: the program that started the game closed, which cut the link to Steam."""
        known = {}
        row = Row(5, "Game.exe", 16, 1741, False)
        self.assertEqual({"game.exe": "game"}, find([row], PROCS, CFG, (), known))
        cut = {k: v for k, v in PROCS.items() if k != 4}
        self.assertEqual({"game.exe": "game"}, find([row], cut, CFG, (), known))
        reused = {5: ("other.exe", 1)}
        self.assertEqual({}, find([Row(5, "other.exe", 16, 1741, False)], reused, CFG, (), known))
        self.assertEqual({}, known)

    def test_modes(self):
        """The user may be streaming during a game or OBS, so the companion stays awake then."""
        import gpuwatch
        for active, want in (({}, "agent"), ({"render.exe": "heavy"}, "rest"),
                             ({"game.exe": "game"}, "stream"), ({"obs64.exe": "named"}, "stream"),
                             ({"render.exe": "heavy", "obs64.exe": "named"}, "stream")):
            self.assertEqual(want, gpuwatch.mode_of(active))


class JudgeTest(unittest.TestCase):
    def test_yield_once_then_calm_after_five_minutes(self):
        j, game = Judge(CFG), {"game.exe": "game"}
        self.assertEqual([None, "yield", None], [j.feed(t, game) for t in (0, 5, 10)])
        self.assertEqual([None, None, "calm", None], [j.feed(t, {}) for t in (15, 314, 315, 320)])

    def test_a_return_restarts_the_wait(self):
        j, game = Judge(CFG), {"game.exe": "game"}
        for t in (0, 5):
            j.feed(t, game)
        self.assertEqual([None] * 4, [j.feed(10, {}), j.feed(200, game), j.feed(205, {}), j.feed(500, {})])
        self.assertEqual("calm", j.feed(505, {}))

    def test_short_peak_does_not_yield(self):
        j, heavy = Judge(CFG), {"render.exe": "heavy"}
        self.assertEqual([None] * 4, [j.feed(0, heavy), j.feed(5, heavy), j.feed(10, {}), j.feed(15, heavy)])


if __name__ == "__main__":
    unittest.main()
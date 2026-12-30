"""TASK-32: the three modes of DESIGN v0.30."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import gpuwatch


class ModesTest(unittest.TestCase):
    def test_mode_for_each_situation(self):
        """Only an unstreamed game with game mode off may put the companion to rest."""
        for active, game_mode, want in (
                ({}, False, "work"), ({"edit.exe": "heavy"}, False, "work"),
                ({"g.exe": "game"}, False, "rest"), ({"g.exe": "game"}, True, "game"),
                ({"g.exe": "game", "obs64.exe": "named"}, False, "stream"),
                ({"obs64.exe": "named"}, False, "stream")):
            with self.subTest(active=active, game_mode=game_mode):
                self.assertEqual(gpuwatch.mode_of(active, game_mode), want)

    def test_closing_obs_during_a_game_ends_the_stream_mode(self):
        """One program must leave even while another is still running."""
        j = gpuwatch.Judge({"heavy_count": 1, "game_count": 1, "calm_s": 100})
        game = {"g.exe": "game"}
        self.assertEqual(j.feed(0, dict(game, **{"obs64.exe": "named"})), "yield")
        j.feed(10, game)
        self.assertEqual(gpuwatch.mode_of(j.active), "stream")
        self.assertIsNone(j.feed(110, game))
        self.assertEqual(gpuwatch.mode_of(j.active), "rest")
        self.assertIsNone(j.feed(120, {}))
        self.assertEqual(j.feed(220, {}), "calm")
        self.assertEqual(gpuwatch.mode_of(j.active), "work")


if __name__ == "__main__":
    unittest.main()

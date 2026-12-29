"""test_talk.py - TASK-17: the answer fits the newest words and is never empty."""
import os
import sys
import tempfile
import unittest

import yaml

CO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CO)
import faces
from head import Head
from llm import MockLLM


class TalkTest(unittest.TestCase):
    def ask(self, *replies):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        with open(os.path.join(CO, "config", "head.yaml"), encoding="utf-8-sig") as f:
            cfg = yaml.safe_load(f)
        for key in ("state_dir", "logs_dir", "memory_dir"):
            cfg["paths"][key] = os.path.join(tmp.name, key)
            os.makedirs(cfg["paths"][key])
        llm = MockLLM([{"role": "assistant", "content": r} for r in replies])
        events = Head(cfg, llm, "mock", {}).handle_user_message("test")
        return [e for e in events if e["type"] == "say"], len(llm.calls)

    def test_empty_reply_is_asked_again(self):
        says, calls = self.ask("", "[face:smile] yes")
        self.assertEqual([e["text"] for e in says], ["yes"])
        self.assertEqual(calls, 2)

    def test_two_empty_replies_give_a_fixed_line(self):
        says, calls = self.ask("", "[face:normal] ")
        self.assertEqual(len(says), 1)
        self.assertTrue(says[0]["text"])
        self.assertEqual(says[0]["face"], "down")
        self.assertEqual(calls, 2)

    def test_note_points_to_the_newest_words(self):
        self.assertIn("newest words", faces.REMIND)


if __name__ == "__main__":
    unittest.main()

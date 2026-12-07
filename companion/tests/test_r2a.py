"""test_r2a.py - R2a: say text is logged; Japanese system prompt."""
import glob
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402

SYSTEM_MD = os.path.join(ROOT, "prompts", "system.md")


class R2aTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tmp_r2a_", dir=HERE)
        for d in ("state", "logs", "memory"):
            os.makedirs(os.path.join(self.tmp, d))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_head(self, script):
        cfg = {
            "paths": {"state_dir": os.path.join(self.tmp, "state"),
                      "logs_dir": os.path.join(self.tmp, "logs"),
                      "memory_dir": os.path.join(self.tmp, "memory"),
                      "project": None},
            "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
            "system_prompt_file": SYSTEM_MD,
            "approval": {"l1_timeout_s": 120},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 300},
        }
        return Head(cfg, MockLLM(script), "mock")

    def log_rows(self):
        rows = []
        for p in glob.glob(os.path.join(self.tmp, "logs", "*.jsonl")):
            with open(p, encoding="utf-8") as f:
                rows += [json.loads(line) for line in f if line.strip()]
        return rows

    def test_reply_text_logged(self):
        text = "\u30c6\u30b9\u30c8\u306e\u8fd4\u4e8b"
        head = self.make_head([{"role": "assistant", "content": text}])
        evs = head.handle_user_message("hello")
        says = [(e["text"], e["kind"]) for e in evs if e["type"] == "say"]
        self.assertEqual(says, [(text, "reply")])
        rows = [(r["text"], r["say_kind"]) for r in self.log_rows() if r["kind"] == "say"]
        self.assertEqual(rows, [(text, "reply")])

    def test_cannot_do_text_logged(self):
        reason = "\u3067\u304d\u307e\u305b\u3093"
        call = {"function": {"name": "cannot_do", "arguments": {"reason": reason}}}
        head = self.make_head([{"role": "assistant", "content": "", "tool_calls": [call]}])
        evs = head.handle_user_message("hello")
        says = [(e["text"], e["kind"]) for e in evs if e["type"] == "say"]
        self.assertEqual(says, [(reason, "cannot_do")])
        rows = [(r["text"], r["say_kind"]) for r in self.log_rows() if r["kind"] == "say"]
        self.assertEqual(rows, [(reason, "cannot_do")])

    def test_system_prompt_japanese(self):
        with open(SYSTEM_MD, encoding="utf-8") as f:
            s = f.read()
        self.assertIn("\u65e5\u672c\u8a9e", s)
        for w in ("cannot_do", "confirm_with_user", "<current_json>",
                  "<recent_failures>", "repeated_failure", "denied"):
            self.assertIn(w, s)
        self.assertNotIn("\ufffd", s)
        self.assertFalse(s.startswith("\ufeff"))


if __name__ == "__main__":
    unittest.main()
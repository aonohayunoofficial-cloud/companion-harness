"""Tests for R2e-6: the head loads facilities at start (head.yaml facilities_dir).

Intent:
- R2d (stay levels, BHV-066) needs the facility list in the head.
- Nothing about facilities is sent to the LLM yet (system prompt and messages stay
  the same until the R3 comparison, SPEC-AGENT-002 15.1).
- A broken facility file stops the head, like a broken current.json, so that a
  facility never disappears silently.
- Without facilities_dir the list is empty, so old configs still work.
These tests were placed before the head had facilities (first run: AssertionError).
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from head import Head, load_config  # noqa: E402
from llm import MockLLM  # noqa: E402

JST = timezone(timedelta(hours=9))
FAC = "id: zzroom\nname: Zz Room Name\ninstalled: true\nbackend: zzback\nzone: zzzone\n"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 7, 22, 0, 0, tzinfo=JST)

    def __call__(self):
        return self.t


class TestHeadFacilities(unittest.TestCase):
    def setUp(self):
        # under tests/ so that writes stay on A: (same as the other tests)
        self.tmp = tempfile.mkdtemp(prefix="hfac_", dir=HERE)
        for d in ("state", "logs", "memory", "fac"):
            os.mkdir(os.path.join(self.tmp, d))
        self.cfg = {
            "paths": {"state_dir": os.path.join(self.tmp, "state"),
                      "logs_dir": os.path.join(self.tmp, "logs"),
                      "memory_dir": os.path.join(self.tmp, "memory"), "project": None},
            "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
        }

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def put(self, name, text):
        with open(os.path.join(self.tmp, "fac", name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def test_loads_and_llm_does_not_see(self):
        self.put("zzroom.yaml", FAC)
        self.cfg["facilities_dir"] = os.path.join(self.tmp, "fac")
        llm = MockLLM([{"role": "assistant", "content": "ok"}])
        h = Head(self.cfg, llm, "mock", {}, Clock())
        got = getattr(h, "facilities", None)
        self.assertIsInstance(got, dict)
        self.assertEqual(sorted(got), ["zzroom"])
        self.assertEqual(got["zzroom"]["name"], "Zz Room Name")
        h.handle_user_message("hi")
        self.assertTrue(llm.calls)
        sent = json.dumps([c["messages"] for c in llm.calls], ensure_ascii=False, default=str)
        for word in ("zzroom", "Zz Room Name", "zzback", "zzzone"):
            self.assertNotIn(word, sent)

    def test_no_setting_means_empty(self):
        h = Head(self.cfg, MockLLM([]), "mock", {}, Clock())
        self.assertEqual(getattr(h, "facilities", None), {})

    def test_broken_file_stops_head(self):
        self.put("zzroom.yaml", "id: [zzroom\n")
        self.cfg["facilities_dir"] = os.path.join(self.tmp, "fac")
        with self.assertRaises(ValueError):
            Head(self.cfg, MockLLM([]), "mock", {}, Clock())

    def test_real_config_and_relative_dir(self):
        real = load_config(os.path.join(ROOT, "config", "head.yaml"))
        self.assertEqual(real.get("facilities_dir"), "facilities")
        self.cfg["facilities_dir"] = "facilities"  # relative to companion/, like workflow
        h = Head(self.cfg, MockLLM([]), "mock", {}, Clock())
        self.assertEqual(sorted(getattr(h, "facilities", None) or {}), ["library", "workshop"])


if __name__ == "__main__":
    unittest.main()

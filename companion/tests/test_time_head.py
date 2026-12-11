"""test_time_head.py - the head tells the LLM the current time and the elapsed time (2026-12-11).

Written before the code: on the old head these tests fail with AssertionError.
Expected strings are fixed by hand. Japanese is written as \\u escapes so this
file stays ASCII. 2026-12-07 is a Monday, 2026-12-08 a Tuesday, 2026-12-11 a Friday.
"""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402

JST = timezone(timedelta(hours=9))
NOW_L = "\u4eca: "                     # "ima: "
PREV_L = "\u524d\u306e\u4f1a\u8a71: "  # "mae no kaiwa: "
LAST_REC = " \u306e\u6700\u5f8c\u306e\u8a18\u9332: "  # " no saigo no kiroku: "
TODAY, YESTERDAY = "\u4eca\u65e5", "\u6628\u65e5"
L, R, SEP = "\uff08", "\uff09", "\u3001"
MON, TUE, FRI = "\u6708", "\u706b", "\u91d1"


def about_h(n):
    return "\u7d04%d\u6642\u9593\u524d" % n  # "yaku N jikan mae"


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += timedelta(seconds=s)


class TimeHeadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="timehead_", dir=HERE)
        for d in ("state", "logs", "memory"):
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

    def head(self, clock):
        self.llm = MockLLM()
        return Head(self.cfg, self.llm, "mock", {}, clock)

    def last_content(self):
        return self.llm.calls[-1]["messages"][-1]["content"]

    def test_t1_now_in_last_user_message_only(self):
        h = self.head(Clock(datetime(2026, 12, 7, 22, 0, 0, tzinfo=JST)))
        h.handle_user_message("hello")
        msgs = self.llm.calls[-1]["messages"]
        last = msgs[-1]["content"]
        self.assertIn("<now>\n" + NOW_L + "2026-12-07 22:00" + L + MON + R + "\n", last)
        self.assertTrue(last.index("<now>") < last.index("<current_json>") < last.index("hello"))
        self.assertTrue(last.endswith("hello"))
        self.assertNotIn(PREV_L, last)
        self.assertNotIn("<now>", msgs[0]["content"])

    def test_t2_not_in_history_and_system_stable(self):
        clock = Clock(datetime(2026, 12, 7, 22, 0, 0, tzinfo=JST))
        h = self.head(clock)
        h.handle_user_message("first")
        clock.advance(3600)
        h.handle_user_message("second")
        a, b = self.llm.calls[0]["messages"], self.llm.calls[1]["messages"]
        self.assertIn(PREV_L + "2026-12-07 22:00" + L + TODAY + SEP + about_h(1) + R, b[-1]["content"])
        self.assertIn(NOW_L + "2026-12-07 23:00" + L + MON + R, b[-1]["content"])
        self.assertEqual(a[0], b[0])
        for m in b[:-1]:
            self.assertNotIn("<now>", m.get("content") or "")
        self.assertEqual(b[1], {"role": "user", "content": "first"})

    def test_t3_previous_message_survives_restart(self):
        clock = Clock(datetime(2026, 12, 7, 22, 0, 0, tzinfo=JST))
        self.head(clock).handle_user_message("hello")
        clock.advance(86400 - 300)
        self.head(clock).handle_user_message("hi")
        last = self.last_content()
        self.assertIn(PREV_L + "2026-12-07 22:00" + L + YESTERDAY + SEP + about_h(24) + R, last)
        self.assertIn(NOW_L + "2026-12-08 21:55" + L + TUE + R, last)
        self.assertNotIn('"last_user_at"', last)

    def test_t4_old_download_is_yesterday(self):
        # the 2026-12-11 20:36 case: the install finished the day before
        h = self.head(Clock(datetime(2026, 12, 11, 20, 36, 18, tzinfo=JST)))
        h.state["download"] = {"status": "installed",
                               "started_at": "2026-12-10T20:39:36+09:00",
                               "finished_at": "2026-12-10T20:40:55+09:00",
                               "install_started_at": "2026-12-10T20:41:15+09:00",
                               "install_finished_at": "2026-12-10T20:41:30+09:00"}
        h.handle_user_message("hello")
        last = self.last_content()
        self.assertIn(NOW_L + "2026-12-11 20:36" + L + FRI + R, last)
        self.assertIn("download" + LAST_REC + "2026-12-10 20:41" + L + YESTERDAY + SEP + about_h(24) + R, last)

    def test_t5_bad_times_are_left_out(self):
        h = self.head(Clock(datetime(2026, 12, 7, 22, 0, 0, tzinfo=JST)))
        h.state["download"] = {"finished_at": "2026-12-08T09:00:00+09:00",
                               "started_at": "2026-12-07T21:00:00",
                               "error_at": "not a time", "x_at": 5}
        h.handle_user_message("hello")
        last = self.last_content()
        self.assertIn(NOW_L + "2026-12-07 22:00" + L + MON + R, last)
        self.assertNotIn(LAST_REC, last)


if __name__ == "__main__":
    unittest.main()

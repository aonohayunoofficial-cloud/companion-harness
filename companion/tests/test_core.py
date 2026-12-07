"""test_core.py - R1 head core tests with no LLM (SPEC-TEST-102 G3, G13, S1-S3)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from gate import Decision  # noqa: E402
from store import Approvals, JsonlLog, atomic_write_json, read_json  # noqa: E402
from turn import build_messages, strip_thinking  # noqa: E402


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 7, 22, 0, 0, tzinfo=timezone(timedelta(hours=9)))

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += timedelta(seconds=s)


def dec(level):
    return Decision("approve", level, "ok", "tools.update", "abc123abc123")


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="core_", dir=HERE)
        self.clock = Clock()
        self.ap_path = os.path.join(self.tmp, "approvals.json")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_g03_l1_timeout(self):
        ap = Approvals(self.ap_path, 60, self.clock)
        aid = ap.add(dec("L1"), {"path": "x"})
        self.clock.advance(59)
        self.assertEqual(ap.expire(), [])
        self.clock.advance(2)
        out = ap.expire()
        self.assertEqual([(r["id"], r["result"]) for r in out], [(aid, "timeout")])
        self.assertIsNone(ap.resolve(aid, True))
        self.assertEqual(Approvals(self.ap_path, 60, self.clock).pending, {})

    def test_g03_l2_no_timeout(self):
        ap = Approvals(self.ap_path, 60, self.clock)
        aid = ap.add(dec("L2"), {"path": "x"}, steps=["step 1"])
        self.clock.advance(10 ** 6)
        self.assertEqual(ap.expire(), [])
        self.assertEqual(ap.resolve(aid, True)["result"], "approved")

    def test_g13_restart_keeps_pending(self):
        aid = Approvals(self.ap_path, 60, self.clock).add(dec("L1"), {"path": "x"})
        ap2 = Approvals(self.ap_path, 60, self.clock)
        self.assertIn(aid, ap2.pending)
        self.assertEqual(ap2.resolve(aid, True)["result"], "approved")
        self.assertEqual(Approvals(self.ap_path, 60, self.clock).pending, {})

    def test_s1_turn_order(self):
        h = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
        a = build_messages("SYS", "PROFILE", "PROJECT", h, {"task": "a"}, [], "msg-x")
        b = build_messages("SYS", "PROFILE", "PROJECT", h, {"task": "b"}, [{"tool": "t"}], "msg-x")
        self.assertEqual(a[:-1], b[:-1])
        self.assertNotEqual(a[-1], b[-1])
        self.assertEqual([m["role"] for m in a].count("system"), 1)
        s = a[0]["content"]
        self.assertTrue(s.index("SYS") < s.index("PROFILE") < s.index("PROJECT"))
        self.assertNotIn("current_json", s)
        last = a[-1]["content"]
        self.assertTrue(last.index("current_json") < last.index("recent_failures") < last.index("msg-x"))
        self.assertTrue(last.endswith("msg-x"))

    def test_s2_thinking_dropped(self):
        m = {"role": "assistant", "content": "<think>long</think>\nAnswer", "thinking": "secret"}
        self.assertEqual(strip_thinking(m), {"role": "assistant", "content": "Answer"})
        tc = [{"function": {"name": "cannot_do", "arguments": {}}}]
        self.assertEqual(strip_thinking({"content": "", "tool_calls": tc})["tool_calls"], tc)

    def test_s3_log_append_only(self):
        log = JsonlLog(self.tmp, self.clock)
        ev = {"tool": "fs.write", "args_hash": "a", "result": "ok", "error": None, "attempt": 1}
        log.append(dict(ev, step=1))
        p = os.path.join(self.tmp, "2026-12-07.jsonl")
        with open(p, "rb") as f:
            first = f.read()
        log.append(dict(ev, step=2))
        with open(p, "rb") as f:
            both = f.read()
        self.assertTrue(both.startswith(first))
        rows = [json.loads(x) for x in both.decode("utf-8").splitlines()]
        self.assertEqual([r["step"] for r in rows], [1, 2])

    def test_s3_atomic_replace(self):
        p = os.path.join(self.tmp, "current.json")
        atomic_write_json(p, {"v": 1})
        atomic_write_json(p, {"v": 2})
        self.assertEqual(read_json(p, None), {"v": 2})
        with self.assertRaises(TypeError):
            atomic_write_json(p, {"bad": object()})
        self.assertEqual(read_json(p, None), {"v": 2})
        self.assertEqual([n for n in os.listdir(self.tmp) if ".tmp-" in n], [])

    def test_s3_broken_json_kept(self):
        p = os.path.join(self.tmp, "current.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{broken")
        with self.assertRaises(ValueError):
            read_json(p, {})
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{broken")


if __name__ == "__main__":
    unittest.main(verbosity=2)
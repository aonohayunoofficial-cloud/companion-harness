"""test_head.py - R1 head tests with mock LLM (SPEC-TEST-102 G1-G3, G13, S1, S2, S4 via head)."""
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
from llm import MockLLM, OllamaLLM, load_llm  # noqa: E402


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 7, 22, 0, 0, tzinfo=timezone(timedelta(hours=9)))

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += timedelta(seconds=s)


def call(name, args):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def path_schema():
    return {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}


class HeadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="head_", dir=HERE)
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
        self.clock = Clock()
        self.ran = []

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def tools(self):
        def ok(args):
            self.ran.append(args["path"])
            return {"result": "ok"}

        def fail(args):
            return {"result": "error", "error": "boom"}

        def t(name, level, writes, run):
            return {"decl": {"name": name, "level": level, "external": False,
                             "writes": writes, "path_args": {"path": "write"}},
                    "description": name, "parameters": path_schema(), "run": run}
        return {"fs.write": t("fs.write", "L0", ["WORKSPACE"], ok),
                "tools.update": t("tools.update", "L1", ["TOOLS"], ok),
                "fs.fail": t("fs.fail", "L0", ["WORKSPACE"], fail)}

    def head(self, script=None):
        self.llm = MockLLM(script)
        return Head(self.cfg, self.llm, "mock", self.tools(), self.clock)

    def logs(self):
        rows = []
        d = self.cfg["paths"]["logs_dir"]
        for n in sorted(os.listdir(d)):
            with open(os.path.join(d, n), encoding="utf-8") as f:
                rows += [json.loads(x) for x in f if x.strip()]
        return rows

    def state(self, name):
        with open(os.path.join(self.cfg["paths"]["state_dir"], name), encoding="utf-8") as f:
            return json.load(f)

    def test_h01_say_with_mock(self):
        evs = self.head().handle_user_message("hello")
        self.assertEqual([(e["type"], e["kind"], e["text"]) for e in evs],
                         [("say", "reply", "mock reply: hello")])
        self.assertEqual([r["kind"] for r in self.logs()], ["user_message", "llm", "say"])
        self.assertEqual(self.state("current.json")["schema"], "head/1")

    def test_h02_g1_l0_runs_and_logs(self):
        p = r"A:\workspace\h02.txt"
        h = self.head([call("fs.write", {"path": p}), {"role": "assistant", "content": "written"}])
        evs = h.handle_user_message("go")
        self.assertEqual([e["text"] for e in evs], ["written"])
        self.assertEqual(self.ran, [p])
        tool = [(r["tool"], r["verdict"], r["level"], r["result"]) for r in self.logs() if r["kind"] == "tool"]
        self.assertEqual(tool, [("fs.write", "allow", "L0", "ok")])
        self.assertEqual(self.state("current.json")["done_steps"][-1]["tool"], "fs.write")

    def test_h03_g2_l1_approval_button(self):
        p = r"A:\workspace\tools\h03.txt"
        h = self.head([call("tools.update", {"path": p})])
        evs = h.handle_user_message("update")
        self.assertEqual([(e["type"], e["level"]) for e in evs], [("approval_request", "L1")])
        self.assertEqual(self.ran, [])
        aid = evs[0]["id"]
        self.assertIn(aid, self.state("approvals.json")["pending"])
        out = h.handle_approval(aid, True)
        self.assertEqual([(e["type"], e.get("result")) for e in out],
                         [("approval_closed", "approved"), ("say", None)])
        self.assertEqual(self.ran, [p])
        self.assertEqual(self.state("approvals.json")["pending"], {})

    def test_h04_g13_restart_keeps_pending(self):
        p = r"A:\workspace\tools\h04.txt"
        aid = self.head([call("tools.update", {"path": p})]).handle_user_message("update")[0]["id"]
        h2 = self.head()
        self.assertEqual([(e["type"], e["id"]) for e in h2.pending_events()], [("approval_request", aid)])
        h2.handle_approval(aid, True)
        self.assertEqual(self.ran, [p])

    def test_h05_g3_timeout(self):
        h = self.head([call("tools.update", {"path": r"A:\workspace\tools\h05.txt"})])
        aid = h.handle_user_message("update")[0]["id"]
        self.clock.advance(61)
        evs = h.handle_user_message("next")
        self.assertEqual((evs[0]["type"], evs[0]["id"], evs[0]["result"]), ("approval_closed", aid, "timeout"))
        self.assertEqual(evs[-1]["type"], "say")
        self.assertEqual(self.ran, [])
        self.assertEqual([e["result"] for e in h.handle_approval(aid, True)], ["unknown"])

    def test_h06_unknown_tool_then_cannot_do(self):
        h = self.head([call("slack.notify", {"text": "x"}), call("cannot_do", {"reason": "no slack tool"})])
        evs = h.handle_user_message("notify slack")
        self.assertEqual([(e["type"], e["kind"], e["text"]) for e in evs],
                         [("say", "cannot_do", "no slack tool")])
        tool = [(r["tool"], r["result"], r["error"]) for r in self.logs() if r["kind"] == "tool"]
        self.assertEqual(tool, [("slack.notify", "denied", "unknown_tool"), ("cannot_do", "ok", None)])
        second = self.llm.calls[1]["messages"][-1]
        self.assertEqual(second["role"], "tool")
        self.assertIn("unknown_tool", second["content"])

    def test_h07_failure_blocked_and_kept(self):
        a = {"path": r"A:\workspace\h07.txt"}
        h = self.head([call("fs.fail", a), call("fs.fail", a), {"role": "assistant", "content": "gave up"}])
        evs = h.handle_user_message("try")
        self.assertEqual([e["text"] for e in evs], ["gave up"])
        tool = [(r["result"], r["error"], r["attempt"]) for r in self.logs() if r["kind"] == "tool"]
        self.assertEqual(tool, [("error", "boom", 1), ("denied", "repeated_failure", 2)])
        self.assertEqual(len(self.state("current.json")["recent_failures"]), 1)
        h2 = self.head()
        self.assertEqual(h2.gate.check("fs.fail", a).reason, "repeated_failure")

    def test_h08_s2_thinking_not_kept(self):
        h = self.head([{"role": "assistant", "content": "<think>x</think>hi", "thinking": "long"}])
        evs = h.handle_user_message("yo")
        self.assertEqual([e["text"] for e in evs], ["hi"])
        self.assertEqual(h.history[-1], {"role": "assistant", "content": "hi"})
        self.assertEqual([r["thinking_chars"] for r in self.logs() if r["kind"] == "llm"], [4])

    def test_h09_legacy_current_migrated(self):
        sd = self.cfg["paths"]["state_dir"]
        p = os.path.join(sd, "current.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"repo": "A:\\workspace"}, f)
        ts = datetime(2026, 12, 3, 23, 35).timestamp()
        os.utime(p, (ts, ts))
        self.head()
        with open(p + ".legacy-20261203-2335.bak", encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"repo": "A:\\workspace"})
        cur = self.state("current.json")
        self.assertEqual(cur, {"schema": "head/1", "task": None, "done_steps": [], "recent_failures": []})
        self.assertEqual([r["kind"] for r in self.logs()], ["state_migrated"])
        self.head()
        self.assertEqual([n for n in os.listdir(sd) if n.endswith(".bak")],
                         ["current.json.legacy-20261203-2335.bak"])

    def test_h10_broken_state_refuses_start(self):
        p = os.path.join(self.cfg["paths"]["state_dir"], "current.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{broken")
        with self.assertRaises(ValueError):
            self.head()
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{broken")

    def test_h11_queue_while_busy(self):
        h = self.head()
        h.begin_job("comfy")
        evs = h.handle_user_message("a")
        self.assertEqual((evs[-1]["type"], evs[-1]["queued"]), ("state", 1))
        self.assertEqual(self.llm.calls, [])
        self.assertEqual(h.end_job()[-1]["text"], "mock reply: a")

    def test_h12_s1_s4_via_head(self):
        h = self.head()
        h.handle_user_message("one")
        h.handle_user_message("two")
        c0, c1 = self.llm.calls
        self.assertEqual(c0["messages"][0], c1["messages"][0])
        self.assertEqual(c1["messages"][1:3], [{"role": "user", "content": "one"},
                                               {"role": "assistant", "content": "mock reply: one"}])
        names = {t["function"]["name"] for t in c0["tools"]}
        self.assertTrue({"confirm_with_user", "cannot_do"} <= names)

    def test_h13_config_and_models(self):
        cfg = load_config(os.path.join(ROOT, "config", "head.yaml"))
        self.assertEqual((cfg["port"], cfg["paths"]["state_dir"], cfg["paths"]["logs_dir"]),
                         (8770, "A:\\state", "A:\\logs"))
        name, llm = load_llm(os.path.join(ROOT, "config", "models.yaml"))
        self.assertEqual(name, "glm-4.7-flash")
        self.assertIsInstance(llm, OllamaLLM)
        m = os.path.join(self.tmp, "m.yaml")
        with open(m, "w", encoding="utf-8") as f:
            f.write("active: mock\nollama: {base_url: 'http://127.0.0.1:11435', num_ctx: 16384}\n"
                    "models:\n  mock: {provider: mock}\n")
        self.assertIsInstance(load_llm(m)[1], MockLLM)
        with open(m, "w", encoding="utf-8") as f:
            f.write("active: x\nollama: {base_url: 'http://127.0.0.1:11434', num_ctx: 16384}\n"
                    "models:\n  x: {provider: ollama, model: x}\n")
        with self.assertRaises(ValueError):
            load_llm(m)


if __name__ == "__main__":
    unittest.main(verbosity=2)
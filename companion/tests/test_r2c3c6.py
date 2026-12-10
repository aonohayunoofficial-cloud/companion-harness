"""Tests for R2c-3c-6: comfy_clean_quarantine (delete the leftover file in quarantine, L1). No real network."""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import tools_comfy as tc  # noqa: E402
from gate import Gate, PathTable  # noqa: E402
from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402

N = 1000
TOOL = "comfy_clean_quarantine"
QNAME = "civitai_11.safetensors"
NAME = "mine_v11.safetensors"


def call(name, args):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": name, "arguments": args}}]}


class Clock:
    def __call__(self):
        return datetime(2026, 12, 10, 23, 0, 0, tzinfo=timezone(timedelta(hours=9)))


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r3c6_", dir=HERE)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.q = os.path.join(self.tmp, "q")
        self.ck = os.path.join(self.tmp, "ck")
        os.mkdir(self.q)
        os.mkdir(self.ck)
        self.target = os.path.join(self.q, QNAME)
        self.keep = os.path.join(self.ck, NAME)
        self.other = os.path.join(self.q, "OllamaSetup.exe")
        Path(self.target).write_bytes(b"q" * N)
        Path(self.keep).write_bytes(b"k" * N)
        Path(self.other).write_bytes(b"o" * 10)
        self.args = {"q_dir": self.q, "ck_dir": self.ck}

    def dl(self, **kw):
        d = {"status": "installed", "name": NAME, "version_id": 11, "file": QNAME, "bytes": N,
             "path": self.keep, "sha256": "a" * 64}
        d.update(kw)
        return d


class TestCleanTool(Sandbox):
    def setUp(self):
        super().setUp()
        self.tool = tc.CleanTool({})

    def prep(self, **kw):
        return self.tool.prepare(self.args, {"download": self.dl(**kw)})

    def test_prepare_ok(self):
        p = self.prep()
        self.assertEqual(p["args"], {"target": self.target, "keep": self.keep, "size_bytes": N, "version_id": 11})
        c = p["card"]
        self.assertEqual((c["kind"], c["file"], c["keep"], c["size_gb"]), ("quarantine_clean", QNAME, NAME, 0.0))
        self.assertIn(QNAME, c["line"])
        self.assertIn(NAME, c["line"])

    def test_nothing_to_clean(self):
        self.assertEqual(self.tool.prepare(self.args, {}), {"error": "nothing_to_clean"})
        for st in ("downloaded", "install_failed", "running", "failed"):
            self.assertEqual(self.prep(status=st), {"error": "nothing_to_clean"}, st)
        os.remove(self.target)
        self.assertEqual(self.prep(), {"error": "nothing_to_clean"})

    def test_bad_state(self):
        for kw in ({"file": "civitai_12.safetensors"}, {"name": "../x.safetensors"}, {"bytes": 0},
                   {"bytes": "1000"}, {"path": os.path.join(self.q, NAME)}, {"path": None}):
            self.assertEqual(self.prep(**kw), {"error": "bad_download_state"}, kw)
        self.assertEqual(self.tool.prepare({"q_dir": None, "ck_dir": self.ck}, {"download": self.dl()}),
                         {"error": "no_dir"})

    def test_size_and_keep(self):
        Path(self.target).write_bytes(b"q" * (N + 1))
        self.assertEqual(self.prep(), {"error": "clean_size_mismatch"})
        Path(self.target).write_bytes(b"q" * N)
        Path(self.keep).write_bytes(b"k" * (N - 1))
        self.assertEqual(self.prep(), {"error": "keep_size_mismatch"})
        os.remove(self.keep)
        self.assertEqual(self.prep(), {"error": "keep_missing"})

    def test_target_is_folder(self):
        os.remove(self.target)
        os.mkdir(self.target)
        self.assertEqual(self.prep(), {"error": "clean_not_plain"})
        self.assertTrue(os.path.isdir(self.target))

    def test_run_ok(self):
        p = self.prep()
        r = self.tool.run(p["args"])
        self.assertEqual(r, {"result": "ok", "freed_bytes": N})
        self.assertFalse(os.path.lexists(self.target))
        self.assertTrue(os.path.isfile(self.keep))
        self.assertTrue(os.path.isfile(self.other))
        self.assertTrue(tc.CleanTool.done_line(r).startswith("隔離フォルダーを片付けたよ！"))

    def test_run_rechecks(self):
        p = self.prep()
        os.remove(self.keep)
        self.assertEqual(self.tool.run(p["args"]), {"result": "error", "error": "keep_missing"})
        self.assertTrue(os.path.isfile(self.target))

    def test_remove_failed(self):
        def bad(path):
            raise PermissionError(path)
        tool = tc.CleanTool({}, remove=bad)
        p = tool.prepare(self.args, {"download": self.dl()})
        r = tool.run(p["args"])
        self.assertEqual(r, {"result": "error", "error": "clean_remove_failed"})
        self.assertTrue(os.path.isfile(self.target))
        self.assertIn("clean_remove_failed", tc.CleanTool.done_line(r))

    def test_decl_and_gate(self):
        ck = "A:\\ComfyUI\\ComfyUI\\models\\checkpoints"
        t = tc.make_tools({"comfy": {"quarantine_dir": "B:\\quarantine", "checkpoints_dir": ck}})[TOOL]
        self.assertEqual((t["decl"]["level"], t["decl"]["writes"], t["decl"]["external"]),
                         ("L1", ["QUARANTINE"], False))
        self.assertEqual(t["decl"]["path_args"], {"target": "delete", "keep": "read"})
        self.assertEqual(t["parameters"]["properties"], {})
        self.assertEqual(t["fixed_args"], {"q_dir": "B:\\quarantine", "ck_dir": ck})
        self.assertTrue(t["prepare_state"] and t["single_pending"])
        self.assertFalse(t.get("background"))
        g = Gate(PathTable(os.path.join(ROOT, "config", "paths.yaml")), [t["decl"]])
        src = "B:\\quarantine\\civitai_1.safetensors"
        keep = ck + "\\x.safetensors"
        d = g.check(TOOL, {"target": src, "keep": keep})
        self.assertEqual((d.verdict, d.level), ("approve", "L1"))
        for a, why in (({"target": keep, "keep": keep}, "undeclared_write_target"),
                       ({"target": "C:\\x.safetensors", "keep": keep}, "outside_path_table"),
                       ({"target": "A:\\state\\x", "keep": keep}, "head_only")):
            self.assertEqual(g.check(TOOL, a).reason, why)


class TestHeadClean(Sandbox):
    def head(self):
        for d in ("state", "logs", "memory"):
            os.mkdir(os.path.join(self.tmp, d))
        table = os.path.join(self.tmp, "paths.yaml")
        Path(table).write_text("version: 1\nrules:\n  delete_min_level: L1\npaths:\n"
                               "  - {name: MODELS_COMFYUI, path: '%s\\', write: L1}\n"
                               "  - {name: QUARANTINE, path: '%s\\', write: L1}\n" % (self.ck, self.q),
                               encoding="utf-8")
        cfg = {
            "paths": {"state_dir": os.path.join(self.tmp, "state"), "logs_dir": os.path.join(self.tmp, "logs"),
                      "memory_dir": os.path.join(self.tmp, "memory"), "project": None},
            "paths_table": table,
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {"checkpoints_dir": self.ck, "quarantine_dir": self.q, "search_limit": 3,
                      "max_nsfw_level": None},
        }
        self.llm = MockLLM([])
        h = Head(cfg, self.llm, "mock", tc.make_tools(cfg), Clock())
        h.state["download"] = self.dl()
        return h

    def ask(self, h):
        self.llm.script = [call(TOOL, {})]
        evs = h.handle_user_message("隔離フォルダーを片付けて")
        reqs = [e for e in evs if e["type"] == "approval_request"]
        self.assertEqual(len(reqs), 1, [e.get("type") for e in evs])
        return reqs[0]

    def test_flow(self):
        h = self.head()
        req = self.ask(h)
        self.assertEqual((req["tool"], req["level"], req["card"]["kind"]), (TOOL, "L1", "quarantine_clean"))
        self.assertTrue(os.path.isfile(self.target))
        out = h.handle_approval(req["id"], True)
        says = [e["text"] for e in out if e["type"] == "say"]
        self.assertTrue(says and says[-1].startswith("隔離フォルダーを片付けたよ！"), says)
        self.assertFalse(os.path.lexists(self.target))
        self.assertTrue(os.path.isfile(self.keep))
        self.assertTrue(os.path.isfile(self.other))
        self.assertEqual(h.gate.failures.blocked, set())
        res, evs, ends = h._call_tool(TOOL, {})
        self.assertEqual(res, {"result": "error", "error": "nothing_to_clean"})

    def test_reject_keeps_file(self):
        h = self.head()
        req = self.ask(h)
        out = h.handle_approval(req["id"], False)
        self.assertTrue(os.path.isfile(self.target))
        self.assertEqual([e for e in out if e["type"] == "say"], [])


class TestConfigAndConsole(unittest.TestCase):
    def test_head_yaml(self):
        with open(os.path.join(ROOT, "config", "head.yaml"), encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertIn(TOOL, cfg["tools"])
        self.assertIn("comfy_install_model", cfg["tools"])

    def test_console(self):
        src = Path(ROOT, "console.html").read_text(encoding="utf-8")
        for s in ("function addCleanCard(e)", 'e.card.kind === "quarantine_clean"'):
            self.assertIn(s, src)
        for bad in (".innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
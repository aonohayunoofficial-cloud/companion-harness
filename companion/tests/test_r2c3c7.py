"""Tests for R2c-3c-7: comfy_discard_download (delete a downloaded model that was not installed, L1). No real network."""
import json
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
SLACK = 1 << 20
TOOL = "comfy_discard_download"
QNAME = "civitai_11.safetensors"
NAME = "mine_v11.safetensors"


class Clock:
    def __call__(self):
        return datetime(2026, 12, 11, 0, 30, 0, tzinfo=timezone(timedelta(hours=9)))


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r3c7_", dir=HERE)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.q = os.path.join(self.tmp, "q")
        self.ck = os.path.join(self.tmp, "ck")
        os.mkdir(self.q)
        os.mkdir(self.ck)
        self.target = os.path.join(self.q, QNAME)
        self.other = os.path.join(self.q, "OllamaSetup.exe")
        Path(self.target).write_bytes(b"q" * N)
        Path(self.other).write_bytes(b"o" * 10)

    def dl(self, **kw):
        d = {"status": "downloaded", "name": NAME, "version_id": 11, "file": QNAME, "bytes": N,
             "size_bytes": N, "sha256": "a" * 64}
        d.update(kw)
        return d

    def dl_verify(self, **kw):
        d = {"status": "failed", "error": "verify_bad_dtype", "name": NAME, "version_id": 11,
             "bytes": None, "size_bytes": N, "sha256": "a" * 64}
        d.update(kw)
        return d


class TestDiscardTool(Sandbox):
    def setUp(self):
        super().setUp()
        self.tool = tc.DiscardTool({})
        self.args = {"q_dir": self.q}

    def prep(self, dl):
        return self.tool.prepare(self.args, {"download": dl})

    def test_prepare_not_installed(self):
        p = self.prep(self.dl())
        self.assertEqual(p["args"], {"target": self.target, "lo": N, "hi": N, "version_id": 11})
        c = p["card"]
        self.assertEqual((c["kind"], c["file"], c["name"], c["why"]), ("download_discard", QNAME, NAME, "not_installed"))
        self.assertIn(NAME, c["line"])
        self.assertEqual(self.prep(self.dl(status="install_failed"))["args"]["lo"], N)

    def test_prepare_verify_failed(self):
        Path(self.target).write_bytes(b"q" * (N + 100))
        p = self.prep(self.dl_verify())
        self.assertEqual(p["args"], {"target": self.target, "lo": 1, "hi": N + SLACK, "version_id": 11})
        self.assertEqual(p["card"]["why"], "verify_failed")
        self.assertIn(QNAME, p["card"]["line"])

    def test_nothing_to_discard(self):
        self.assertEqual(self.tool.prepare(self.args, {}), {"error": "nothing_to_discard"})
        for st in ("installed", "running", "installing", "cancelled", "interrupted", "discarded"):
            self.assertEqual(self.prep(self.dl(status=st)), {"error": "nothing_to_discard"}, st)
        for err in ("fetch_not_found", None):
            self.assertEqual(self.prep(self.dl_verify(error=err)), {"error": "nothing_to_discard"}, err)
        os.remove(self.target)
        self.assertEqual(self.prep(self.dl()), {"error": "nothing_to_discard"})

    def test_bad_state(self):
        for d in (self.dl(file="civitai_12.safetensors"), self.dl(bytes=0), self.dl(bytes="1000"),
                  self.dl_verify(size_bytes=None)):
            self.assertEqual(self.prep(d), {"error": "bad_download_state"}, d)
        self.assertEqual(self.tool.prepare({"q_dir": None}, {"download": self.dl()}), {"error": "no_dir"})

    def test_size_mismatch(self):
        Path(self.target).write_bytes(b"q" * (N + 1))
        self.assertEqual(self.prep(self.dl()), {"error": "discard_size_mismatch"})
        Path(self.target).write_bytes(b"q" * (N + SLACK + 1))
        self.assertEqual(self.prep(self.dl_verify()), {"error": "discard_size_mismatch"})

    def test_target_is_folder(self):
        os.remove(self.target)
        os.mkdir(self.target)
        self.assertEqual(self.prep(self.dl()), {"error": "discard_not_plain"})
        self.assertTrue(os.path.isdir(self.target))

    def test_run_ok(self):
        p = self.prep(self.dl())
        r = self.tool.run(p["args"])
        self.assertEqual(r, {"result": "ok", "freed_bytes": N,
                             "download_update": {"status": "discarded", "version_id": 11}})
        self.assertFalse(os.path.lexists(self.target))
        self.assertTrue(os.path.isfile(self.other))
        self.assertTrue(tc.DiscardTool.done_line(r).startswith("ダウンロードしたファイルを消したよ！"))

    def test_run_rechecks(self):
        p = self.prep(self.dl())
        os.remove(self.target)
        self.assertEqual(self.tool.run(p["args"]), {"result": "error", "error": "nothing_to_discard"})
        Path(self.target).write_bytes(b"q" * (N + 1))
        self.assertEqual(self.tool.run(p["args"]), {"result": "error", "error": "discard_size_mismatch"})
        self.assertTrue(os.path.isfile(self.target))

    def test_remove_failed(self):
        def bad(path):
            raise PermissionError(path)
        tool = tc.DiscardTool({}, remove=bad)
        p = tool.prepare(self.args, {"download": self.dl()})
        r = tool.run(p["args"])
        self.assertEqual(r, {"result": "error", "error": "discard_remove_failed"})
        self.assertTrue(os.path.isfile(self.target))
        self.assertIn("discard_remove_failed", tc.DiscardTool.done_line(r))

    def test_decl_and_gate(self):
        ck = "A:\\ComfyUI\\ComfyUI\\models\\checkpoints"
        tools = tc.make_tools({"comfy": {"quarantine_dir": "B:\\quarantine", "checkpoints_dir": ck}})
        t = tools[TOOL]
        self.assertEqual((t["decl"]["level"], t["decl"]["writes"], t["decl"]["external"]),
                         ("L1", ["QUARANTINE"], False))
        self.assertEqual(t["decl"]["path_args"], {"target": "delete"})
        self.assertEqual(t["parameters"]["properties"], {})
        self.assertEqual(t["fixed_args"], {"q_dir": "B:\\quarantine"})
        self.assertTrue(t["prepare_state"] and t["single_pending"])
        self.assertFalse(t.get("background"))
        self.assertEqual(t["conflicts"], ("comfy_install_model",))
        self.assertEqual(t["download_update"], ("discarded",))
        self.assertEqual(tools["comfy_install_model"]["conflicts"], (TOOL,))
        g = Gate(PathTable(os.path.join(ROOT, "config", "paths.yaml")), [t["decl"]])
        a = {"target": "B:\\quarantine\\civitai_1.safetensors", "lo": 1, "hi": 1, "version_id": 1}
        d = g.check(TOOL, a)
        self.assertEqual((d.verdict, d.level), ("approve", "L1"))
        for target, why in ((ck + "\\x.safetensors", "undeclared_write_target"),
                            ("C:\\x.safetensors", "outside_path_table"),
                            ("A:\\state\\x", "head_only")):
            self.assertEqual(g.check(TOOL, dict(a, target=target)).reason, why)


class TestHeadDiscard(Sandbox):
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
        h = Head(cfg, MockLLM([]), "mock", tc.make_tools(cfg), Clock())
        h.state["download"] = self.dl()
        return h

    def card(self, h):
        res, evs, ends = h._call_tool(TOOL, {})
        self.assertEqual(res["result"], "pending_approval", res)
        req = [e for e in evs if e["type"] == "approval_request"][0]
        return res["approval_id"], req

    def test_flow(self):
        h = self.head()
        aid, req = self.card(h)
        self.assertEqual((req["level"], req["card"]["kind"], req["card"]["why"]), ("L1", "download_discard", "not_installed"))
        self.assertTrue(os.path.isfile(self.target))
        out = h.handle_approval(aid, True)
        says = [e["text"] for e in out if e["type"] == "say"]
        self.assertTrue(says and says[-1].startswith("ダウンロードしたファイルを消したよ！"), says)
        self.assertFalse(os.path.lexists(self.target))
        self.assertTrue(os.path.isfile(self.other))
        dl = h.state["download"]
        self.assertEqual(dl["status"], "discarded")
        self.assertIn("discarded_at", dl)
        saved = json.loads(Path(h.current.path).read_text(encoding="utf-8"))
        self.assertEqual(saved["download"]["status"], "discarded")
        self.assertEqual(h._call_tool(TOOL, {})[0], {"result": "error", "error": "nothing_to_discard"})
        self.assertEqual(h._call_tool("comfy_install_model", {})[0], {"result": "error", "error": "nothing_to_install"})
        self.assertEqual(h.gate.failures.blocked, set())

    def test_reject_keeps_file(self):
        h = self.head()
        aid, req = self.card(h)
        out = h.handle_approval(aid, False)
        self.assertTrue(os.path.isfile(self.target))
        self.assertEqual(h.state["download"]["status"], "downloaded")
        self.assertEqual([e for e in out if e["type"] == "say"], [])

    def test_other_version_not_marked(self):
        h = self.head()
        aid, req = self.card(h)
        h.state["download"] = self.dl(version_id=12, file="civitai_12.safetensors")
        h.handle_approval(aid, True)
        self.assertFalse(os.path.lexists(self.target))
        self.assertEqual((h.state["download"]["status"], h.state["download"]["version_id"]), ("downloaded", 12))

    def test_conflict_install_pending(self):
        h = self.head()
        r1 = h._call_tool("comfy_install_model", {})[0]
        self.assertEqual(r1["result"], "pending_approval", r1)
        self.assertEqual(h._call_tool(TOOL, {})[0], {"result": "error", "error": "other_pending"})

    def test_conflict_discard_pending(self):
        h = self.head()
        self.card(h)
        self.assertEqual(h._call_tool("comfy_install_model", {})[0], {"result": "error", "error": "other_pending"})


class TestConfigAndConsole(unittest.TestCase):
    def test_head_yaml(self):
        with open(os.path.join(ROOT, "config", "head.yaml"), encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertIn(TOOL, cfg["tools"])
        self.assertIn("comfy_clean_quarantine", cfg["tools"])

    def test_console(self):
        src = Path(ROOT, "console.html").read_text(encoding="utf-8")
        for s in ("function addDiscardCard(e)", 'e.card.kind === "download_discard"'):
            self.assertIn(s, src)
        for bad in (".innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
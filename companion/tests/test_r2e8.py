"""Tests for R2e-8: one image from the user's words to the report, with mock.

Intent:
- R2 is done when one image is made and reported both with mock and on the real PC
  (DESIGN section 7). The real PC passed on 2026-12-10. These tests are the mock half.
- The parts already have tests (test_r2c3b2: ComfyClient, GenerateTool, unload order
  with a fake tool). Here the real comfy_generate runs through the head, the gate, the
  real ComfyClient and a fake ComfyUI connection, so the joints between them are tested.
- Nothing new is added to the code, so these tests pass on the code as it is. To show
  that they can fail, the placing script also runs them with one part broken at a time
  in memory (results/r2e8_kill.py, not in git) and checks that each break fails a test.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import comfy_client as cc  # noqa: E402
import server  # noqa: E402
import tools_comfy as tc  # noqa: E402
from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402

PID = "abcdef01-2345-6789-abcd-ef0123456789"
PNG = cc.PNG_SIG + b"r2e8-image-bytes"
DONE = {PID: {"status": {"status_str": "success", "completed": True},
              "outputs": {"9": {"images": [{"filename": "companion_00001_.png",
                                            "subfolder": "", "type": "output"}]}}}}
MODEL = "mine_v1.safetensors"
REPLY = "Done. One cat picture."
JST = timezone(timedelta(hours=9))


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 12, 15, 0, 0, tzinfo=JST)

    def __call__(self):
        return self.t


class Resp:
    def __init__(self, status, ctype, body):
        self.status = status
        self._ct = ctype
        self._b = body

    def getheader(self, name, default=None):
        return self._ct if name.lower() == "content-type" else default

    def read(self, n=-1):
        return self._b if n is None or n < 0 else self._b[:n]


class Conn:
    def __init__(self, srv):
        self.srv = srv
        self.r = None

    def request(self, method, path, body=None, headers=None):
        self.srv.order.append(method + " " + path.split("?")[0])
        self.srv.calls.append((method, path, json.loads(body) if body else None))
        self.r = Resp(*self.srv.answer(path))

    def getresponse(self):
        return self.r

    def close(self):
        pass


class FakeComfy:
    """Answers like ComfyUI at the connection level. The real ComfyClient is used."""

    def __init__(self, order, view=None):
        self.order = order
        self.view = view or (200, "image/png", PNG)
        self.calls = []

    def answer(self, path):
        if path == "/prompt":
            return 200, "application/json", json.dumps({"prompt_id": PID, "number": 1, "node_errors": {}}).encode("utf-8")
        if path == "/history/" + PID:
            return 200, "application/json", json.dumps(DONE).encode("utf-8")
        if path.startswith("/view?"):
            return self.view
        if path in ("/interrupt", "/free"):
            return 200, "text/plain", b""
        return 404, "text/plain", b""

    def conn(self):
        return Conn(self)


class UnloadLLM(MockLLM):
    def __init__(self, script, order):
        super().__init__(script)
        self.order = order

    def unload(self):
        self.order.append("unload")
        return True


def call(name, args):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": name, "arguments": args}}]}


class TestOneImageMock(unittest.TestCase):
    def setUp(self):
        # under tests/ so that writes stay on A: (same as the other tests)
        self.tmp = tempfile.mkdtemp(prefix="r2e8_", dir=HERE)
        for d in ("state", "logs", "memory", "ck", "out"):
            os.mkdir(os.path.join(self.tmp, d))
        Path(self.tmp, "ck", MODEL).write_bytes(b"x")
        out = os.path.join(self.tmp, "out")
        self.images = os.path.join(out, "images")  # like B:\outputs\images under OUTPUTS
        table = os.path.join(self.tmp, "paths.yaml")
        Path(table).write_text("version: 1\nrules:\n  delete_min_level: L1\npaths:\n"
                               "  - {name: OUTPUTS, path: '%s\\', write: L0}\n" % out, encoding="utf-8")
        self.cfg = {
            "paths": {"state_dir": os.path.join(self.tmp, "state"),
                      "logs_dir": os.path.join(self.tmp, "logs"),
                      "memory_dir": os.path.join(self.tmp, "memory"), "project": None},
            "paths_table": table,
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {"checkpoints_dir": os.path.join(self.tmp, "ck"), "images_dir": self.images,
                      "search_limit": 3, "max_nsfw_level": None},
        }

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_head(self, view=None, images_dir=None):
        self.order = []
        self.srv = FakeComfy(self.order, view)
        if images_dir is not None:
            self.cfg["comfy"]["images_dir"] = images_dir
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=self.srv.conn)
        # the LLM also tries its own out_dir; the head's fixed value must win
        self.llm = UnloadLLM([call("comfy_generate", {"prompt": "a cat", "shape": "square", "out_dir": "C:\\evil"}),
                              {"role": "assistant", "content": REPLY}], self.order)
        self.h = Head(self.cfg, self.llm, "mock", tc.make_tools(self.cfg, client=client), Clock())
        self.events = self.h.handle_user_message("draw a cat")
        return self.h

    def tool_result(self):
        self.assertEqual(len(self.llm.calls), 2)
        msg = self.llm.calls[1]["messages"][-1]
        self.assertEqual(msg["role"], "tool")
        return json.loads(msg["content"])

    def records(self):
        d = self.cfg["paths"]["logs_dir"]
        out = []
        for n in sorted(os.listdir(d)):
            for line in Path(d, n).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    out.append(json.loads(line))
        return out

    def test_image_saved_and_shown(self):
        self.run_head()
        self.assertEqual([(e["type"], e.get("kind")) for e in self.events], [("screen", "image"), ("say", "reply")])
        name = self.events[0]["file"]
        self.assertTrue(server.IMAGE_PATH.fullmatch("/image/" + name))
        self.assertEqual(os.listdir(self.images), [name])
        self.assertEqual(Path(self.images, name).read_bytes(), PNG)
        self.assertEqual(self.events[1]["text"], REPLY)

    def test_llm_gets_result_without_screen(self):
        self.run_head()
        res = self.tool_result()
        self.assertEqual(res["result"], "ok")
        self.assertEqual(res["file"], self.events[0]["file"])
        self.assertEqual((res["shape"], res["model"]), ("square", MODEL))
        self.assertNotIn("screen", res)

    def test_log_and_state(self):
        h = self.run_head()
        recs = self.records()
        tools = [(r["tool"], r["result"], r["level"]) for r in recs if r.get("kind") == "tool"]
        self.assertEqual(tools, [("comfy_generate", "ok", "L0")])
        self.assertEqual([r["text"] for r in recs if r.get("kind") == "say"], [REPLY])
        self.assertEqual([r["ok"] for r in recs if r.get("kind") == "llm_unload"], [True])
        self.assertEqual(h.state["done_steps"][-1]["tool"], "comfy_generate")
        self.assertFalse([f for f in h.state["recent_failures"] if f.get("tool") == "comfy_generate"])
        saved = json.loads(Path(h.current.path).read_text(encoding="utf-8"))
        self.assertEqual(saved["done_steps"][-1]["tool"], "comfy_generate")

    def test_unload_then_comfy_then_free(self):
        self.run_head()
        self.assertEqual(self.order, ["unload", "POST /prompt", "GET /history/" + PID, "GET /view", "POST /free"])
        graph = self.srv.calls[0][2]["prompt"]
        self.assertEqual(graph["4"]["inputs"]["ckpt_name"], MODEL)
        self.assertEqual(graph["6"]["inputs"]["text"], "a cat")

    def test_comfy_failure_is_reported(self):
        h = self.run_head(view=(200, "image/png", b"GIF89a-not-a-png"))
        self.assertEqual(os.listdir(self.images), [])
        # 2026-12-15 (TASK-02, approved by a person): the 3-point failure report (say kind=report)
        # comes before the reply, so only the events other than the report are checked here.
        self.assertEqual([(e["type"], e.get("kind")) for e in self.events if e.get("kind") != "report"],
                         [("say", "reply")])
        self.assertEqual(self.tool_result(), {"result": "error", "error": "comfy_not_png"})
        self.assertEqual((h.state["recent_failures"][-1]["tool"], h.state["recent_failures"][-1]["error"]),
                         ("comfy_generate", "comfy_not_png"))
        self.assertEqual(self.order[-1], "POST /free")

    def test_gate_stops_outside_outputs(self):
        elsewhere = os.path.join(self.tmp, "elsewhere")
        self.run_head(images_dir=elsewhere)
        self.assertEqual(self.tool_result(), {"result": "denied", "reason": "outside_path_table"})
        self.assertEqual(self.order, [])
        self.assertFalse(os.path.exists(elsewhere))


if __name__ == "__main__":
    unittest.main()

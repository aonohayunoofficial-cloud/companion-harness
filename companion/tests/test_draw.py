"""test_draw.py - TASK-17: a picture needs no model name, and a failed one is never told as done."""
import os
import sys
import tempfile
import unittest

import yaml

CO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CO)
from head import Head
from llm import MockLLM
from tools_comfy import GenerateTool


def config():
    with open(os.path.join(CO, "config", "head.yaml"), encoding="utf-8-sig") as f:
        return yaml.safe_load(f)


def call(prompt):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": "draw", "arguments": {"prompt": prompt}}}]}


def reply(text):
    return {"role": "assistant", "content": text}


class FakeClient:
    def generate(self, graph, timeout):
        return b"png"

    def free(self):
        pass


class DrawTest(unittest.TestCase):
    def folder(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        return os.path.realpath(tmp.name)

    def talk(self, results, script):
        tmp, cfg = self.folder(), config()
        for key in ("state_dir", "logs_dir", "memory_dir"):
            cfg["paths"][key] = os.path.join(tmp, key)
            os.makedirs(cfg["paths"][key])
        results = list(results)
        tool = {"decl": {"name": "draw", "level": "L0", "writes": [], "external": False, "path_args": {}},
                "description": "draw", "gpu_job": True, "run": lambda args: dict(results.pop(0)),
                "parameters": {"type": "object", "properties": {"prompt": {"type": "string"}},
                               "required": ["prompt"]}}
        llm = MockLLM(script)
        events = Head(cfg, llm, "mock", {"draw": tool}).handle_user_message("test")
        return [e for e in events if e["type"] == "say"], llm

    def test_default_model_is_used_without_a_name(self):
        tmp = self.folder()
        ck = os.path.join(tmp, "ck")
        os.makedirs(ck)
        for name in ("mine_v1.safetensors", "other_v2.safetensors"):
            with open(os.path.join(ck, name), "wb") as f:
                f.write(b"x")
        tool = GenerateTool({"comfy": {"checkpoints_dir": ck, "default_model": "other_v2.safetensors"}},
                            client=FakeClient())
        args = {"prompt": "cat", "out_dir": os.path.join(tmp, "out")}
        res = tool.run(dict(args))
        self.assertEqual(res["result"], "ok")
        self.assertEqual(res["model"], "other_v2.safetensors")
        self.assertEqual(tool.run(dict(args, model="none.safetensors"))["error"], "unknown_model")

    def test_config_has_a_default_model(self):
        self.assertTrue(config()["comfy"].get("default_model"))

    def test_failed_picture_is_not_told_as_done(self):
        bad, good = {"result": "error", "error": "unknown_model"}, {"result": "ok"}
        says, _ = self.talk([bad], [call("a"), reply("[face:smile] done!")])
        self.assertNotIn("done!", [e["text"] for e in says])
        self.assertEqual(says[-1]["face"], "down")
        says, _ = self.talk([bad, good], [call("a"), call("b"), reply("[face:smile] done!")])
        self.assertEqual(says[-1]["text"], "done!")

    def test_the_llm_is_told_about_the_failure(self):
        bad = {"result": "error", "error": "unknown_model"}
        says, llm = self.talk([bad], [call("a"), reply("[face:down] sorry")])
        self.assertIn("NOT made", llm.calls[1]["messages"][-1]["content"])
        self.assertEqual(says[-1]["text"], "sorry")


if __name__ == "__main__":
    unittest.main()

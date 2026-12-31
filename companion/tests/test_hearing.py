"""TASK-32: the microphone and the smaller LLM for streams and games. No real model is used."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
CO = os.path.dirname(HERE)
for p in (CO, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
from head import Head  # noqa: E402
from hearing import MAX_PCM, Ears  # noqa: E402
from llm import load_small  # noqa: E402
from server import make_server  # noqa: E402
from test_settings import FakeHead  # noqa: E402

WORKER = """
import base64, json, sys
out = sys.stdout.buffer
def reply(head, data=b""):
    out.write(json.dumps(dict(head, size=len(data))).encode() + b"\\n" + data)
    out.flush()
sys.stdin.buffer.readline()
reply({"ready": True})
for line in sys.stdin.buffer:
    pcm = base64.b64decode(json.loads(line)["pcm"])
    if pcm == b"xx":
        reply({"error": "ValueError"})
    else:
        reply({}, ("\\u58f0 %d" % len(pcm)).encode("utf-8"))
"""


class FakeLLM:
    def __init__(self, ok=True):
        self.ok, self.did = ok, []

    def load(self):
        self.did.append("load")
        return True

    def unload(self):
        self.did.append("unload")
        return self.ok


def remove(path):
    """Windows keeps the worker's log open for a moment after the worker was stopped."""
    for _ in range(50):
        shutil.rmtree(path, True)
        if not os.path.exists(path):
            return
        time.sleep(0.1)


class HearingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(remove, self.dir)

    def ears(self):
        worker = os.path.join(self.dir, "worker.py")
        with open(worker, "w", encoding="utf-8") as f:
            f.write(WORKER)
        e = Ears({"python": sys.executable, "repo": self.dir, "log": os.path.join(self.dir, "w.log")}, worker)
        self.addCleanup(e.stop)
        return e

    def test_worker_goes_on_after_a_bad_utterance(self):
        e = self.ears()
        self.assertEqual("\u58f0 4", e.hear(b"abcd"))
        self.assertIsNone(e.hear(b"xx"))
        self.assertEqual("\u58f0 6", e.hear(b"abcdef"))

    def test_hear_address(self):
        srv = make_server(FakeHead(os.path.join(self.dir, "key.bin")), 0, tick_s=3600)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.hub.stop)
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]

        def post(body, origin="http://127.0.0.1:%d" % port):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            self.addCleanup(c.close)
            c.request("POST", "/hear", body, {"Origin": origin})
            r = c.getresponse()
            return r.status, r.read()

        srv.hub.ears = None
        self.assertEqual(404, post(b"abcd")[0])
        srv.hub.ears = self.ears()
        self.assertEqual(403, post(b"abcd", "http://example.com")[0])
        self.assertEqual(400, post(b"abc")[0])
        big = bytes(20000)  # longer than any other request may be
        self.assertLess(len(big), MAX_PCM)
        status, body = post(big)
        self.assertEqual((200, "\u58f0 20000"), (status, json.loads(body)["text"]))

    def head(self, main):
        with open(os.path.join(CO, "config", "head.yaml"), encoding="utf-8-sig") as f:
            cfg = yaml.safe_load(f)
        for key in ("state_dir", "logs_dir", "memory_dir"):
            cfg["paths"][key] = os.path.join(self.dir, key)
            os.makedirs(cfg["paths"][key])
        return Head(cfg, main, "main", {})

    def test_small_llm_during_a_stream_or_game_only(self):
        main, small = FakeLLM(), FakeLLM()
        h = self.head(main)
        self.assertEqual([], h.use_mode("stream"))  # no small one in the settings
        h.small = ("small", small)
        self.assertEqual("small", h.use_mode("stream")[0]["model"])
        h.llm_loading.join(5)
        self.assertEqual((["unload"], ["load"]), (main.did, small.did))
        for mode in ("game", "unknown"):
            self.assertEqual([], h.use_mode(mode))
        self.assertIs(small, h.llm)
        self.assertEqual("main", h.use_mode("rest")[0]["model"])
        self.assertEqual((["unload"], ["load", "unload"]), (main.did, small.did))

    def test_no_second_llm_while_the_first_is_still_loaded(self):
        main = FakeLLM(ok=False)
        h = self.head(main)
        h.small = ("small", FakeLLM())
        self.assertEqual([], h.use_mode("stream"))
        self.assertIs(main, h.llm)
        main.ok = True
        self.assertEqual("small", h.use_mode("stream")[0]["model"])

    def test_small_llm_in_the_settings_does_not_think_first(self):
        name, llm = load_small(os.path.join(CO, "config", "models.yaml"))
        self.assertEqual(("gemma4:12b-it-qat", False), (name, llm.think))


if __name__ == "__main__":
    unittest.main()

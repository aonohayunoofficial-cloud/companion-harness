"""test_server.py - R1 HTTP+WS tests with mock LLM (SPEC-EVT-001). Stdlib only."""
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402
from server import GUID, make_server  # noqa: E402

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(name, args):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": name, "arguments": args}}]}


class WSClient:
    def __init__(self, port, origin=None):
        if origin is None:
            origin = "http://127.0.0.1:%d" % port
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = ("GET /ws HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\n"
               "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n"
               % (port, self.key))
        if origin:
            req += "Origin: %s\r\n" % origin
        self.s.sendall((req + "\r\n").encode("ascii"))
        self.f = self.s.makefile("rb")
        self.status = self.f.readline().decode("ascii")
        self.headers = {}
        while True:
            h = self.f.readline().decode("ascii").strip()
            if not h:
                break
            k, v = h.split(":", 1)
            self.headers[k.strip().lower()] = v.strip()

    def send_frame(self, op, data):
        mask = os.urandom(4)
        n = len(data)
        hdr = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126
                                    else bytes([0x80 | 126]) + struct.pack("!H", n))
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def send(self, obj):
        self.send_frame(0x1, json.dumps(obj).encode("utf-8"))

    def recv(self):
        h = self.f.read(2)
        n = h[1] & 0x7F
        if n == 126:
            n = struct.unpack("!H", self.f.read(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self.f.read(8))[0]
        return h[0] & 0x0F, self.f.read(n)

    def recv_json(self):
        while True:
            op, d = self.recv()
            if op == 0x1:
                return json.loads(d.decode("utf-8"))

    def until(self, pred, limit=20):
        seen = []
        for _ in range(limit):
            e = self.recv_json()
            seen.append(e)
            if pred(e):
                return seen
        raise AssertionError(seen)

    def close(self):
        for x in (self.f, self.s):
            try:
                x.close()
            except OSError:
                pass


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srv_", dir=HERE)
        for d in ("state", "logs", "memory"):
            os.mkdir(os.path.join(self.tmp, d))
        self.ran = []
        self.clients = []
        self.srv = None

    def tearDown(self):
        for c in self.clients:
            c.close()
        if self.srv:
            self.srv.hub.stop()
            self.srv.shutdown()
            self.srv.server_close()
        shutil.rmtree(self.tmp)

    def start(self, script=None, timeout_s=60):
        cfg = {
            "paths": {"state_dir": os.path.join(self.tmp, "state"),
                      "logs_dir": os.path.join(self.tmp, "logs"),
                      "memory_dir": os.path.join(self.tmp, "memory"), "project": None},
            "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": timeout_s},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
        }

        def ok(args):
            self.ran.append(args["path"])
            return {"result": "ok"}
        tools = {"tools.update": {
            "decl": {"name": "tools.update", "level": "L1", "external": False,
                     "writes": ["TOOLS"], "path_args": {"path": "write"}},
            "description": "update",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            "run": ok}}
        self.head = Head(cfg, MockLLM(script), "mock", tools)
        self.srv = make_server(self.head, 0, tick_s=0.1)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def ws(self, origin=None):
        c = WSClient(self.port, origin)
        self.clients.append(c)
        return c

    def get(self, path):
        return OPENER.open("http://127.0.0.1:%d%s" % (self.port, path), timeout=5)

    def test_w01_http(self):
        self.start()
        with self.get("/health") as r:
            d = json.loads(r.read().decode("utf-8"))
        self.assertEqual((d["ok"], d["model"]), (True, "mock"))
        with self.get("/") as r:
            self.assertIn(b"new WebSocket(", r.read())
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get("/nope")
        self.assertEqual(cm.exception.code, 404)
        cm.exception.close()
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_w02_handshake_and_say(self):
        self.start()
        c = self.ws()
        self.assertIn(" 101 ", c.status)
        exp = base64.b64encode(hashlib.sha1((c.key + GUID).encode("ascii")).digest()).decode("ascii")
        self.assertEqual(c.headers.get("sec-websocket-accept"), exp)
        first = c.recv_json()
        self.assertEqual((first["type"], first["model"]), ("state", "mock"))
        c.send({"type": "user_message", "text": "hello"})
        seen = c.until(lambda e: e["type"] == "say")
        self.assertEqual([e["type"] for e in seen], ["user_message", "state", "say"])
        self.assertEqual(seen[-1]["text"], "mock reply: hello")
        end = c.recv_json()
        self.assertEqual((end["type"], end["thinking"]), ("state", False))

    def test_w03_origin_checked(self):
        self.start()
        self.assertIn(" 403 ", self.ws("http://evil.example").status)
        self.assertIn(" 403 ", self.ws("").status)

    def test_w04_approval_via_ws(self):
        p = r"A:\workspace\tools\w04.txt"
        self.start([call("tools.update", {"path": p})])
        c = self.ws()
        c.send({"type": "user_message", "text": "update"})
        req = c.until(lambda e: e["type"] == "approval_request")[-1]
        self.assertEqual(req["level"], "L1")
        self.assertEqual(self.ran, [])
        c.send({"type": "approval_response", "id": req["id"], "approved": True})
        seen = c.until(lambda e: e["type"] == "say" and e.get("kind") == "tool_result")
        self.assertIn(("approval_closed", "approved"), [(e["type"], e.get("result")) for e in seen])
        self.assertEqual(self.ran, [p])

    def test_w05_timeout_pushed_by_ticker(self):
        self.start([call("tools.update", {"path": r"A:\workspace\tools\w05.txt"})], timeout_s=1)
        c = self.ws()
        c.send({"type": "user_message", "text": "update"})
        req = c.until(lambda e: e["type"] == "approval_request")[-1]
        seen = c.until(lambda e: e["type"] == "approval_closed")
        self.assertEqual((seen[-1]["id"], seen[-1]["result"]), (req["id"], "timeout"))
        self.assertEqual(self.ran, [])

    def test_w06_reconnect_resends_pending(self):
        self.start([call("tools.update", {"path": r"A:\workspace\tools\w06.txt"})])
        c1 = self.ws()
        c1.send({"type": "user_message", "text": "update"})
        req = c1.until(lambda e: e["type"] == "approval_request")[-1]
        c1.close()
        c2 = self.ws()
        got = c2.until(lambda e: e["type"] == "approval_request")[-1]
        self.assertEqual(got["id"], req["id"])

    def test_w07_bad_json_then_ok(self):
        self.start()
        c = self.ws()
        c.send_frame(0x1, b"not json")
        self.assertEqual(c.until(lambda e: e["type"] == "say")[-1]["kind"], "error")
        c.send({"type": "user_message", "text": "ok"})
        self.assertEqual(c.until(lambda e: e["type"] == "say")[-1]["text"], "mock reply: ok")

    def test_w08_ping_pong(self):
        self.start()
        c = self.ws()
        c.send_frame(0x9, b"p")
        for _ in range(10):
            op, d = c.recv()
            if op == 0xA:
                self.assertEqual(d, b"p")
                return
        self.fail("no pong")


if __name__ == "__main__":
    unittest.main(verbosity=2)
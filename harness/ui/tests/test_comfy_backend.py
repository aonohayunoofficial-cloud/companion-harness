"""ComfyUI バックエンドの検査。実機なしで、同じ形のHTTPサーバに対して確かめる。

意図:
    実機（ComfyUI）が無い時間にも、投入→待機→取得の順序と、失敗の翻訳は検査できる。
    ここで固定したいのは「失敗したときに半端なファイルを残さない」こと。

See:
    IMPL-GEN-001 / SPEC-UI-068 / 069
"""

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from ui.adapters.comfy import ComfyBackend, ComfyConfig, ComfyError, WorkflowSpec

WF = Path(__file__).resolve().parents[1] / "workflows" / "sd15_txt2img.json"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class _Comfy(BaseHTTPRequestHandler):
    mode = ""
    submitted: list = []
    calls: list = []

    def log_message(self, *args):
        pass

    def _send(self, body: bytes, code=200, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        _Comfy.calls.append((self.path, body))
        if self.path == "/prompt":
            payload = json.loads(body)
            _Comfy.submitted.append(payload)
            if _Comfy.mode == "reject":
                self._send(json.dumps({"error": "bad"}, ).encode(), 400)
                return
            self._send(json.dumps({"prompt_id": "p1", "node_errors": {}}).encode())
        elif self.path == "/free":
            self._send(b"{}")
        elif self.path == "/interrupt":
            self._send(b"{}")
        else:
            self._send(b"{}", 404)

    def do_GET(self):
        if self.path.startswith("/history/p1"):
            if _Comfy.mode == "error":
                entry = {"p1": {"status": {"status_str": "error", "messages": ["boom"]},
                                "outputs": {}}}
            elif _Comfy.mode == "slow":
                entry = {}
            else:
                entry = {"p1": {"status": {"status_str": "success"},
                                "outputs": {"9": {"images": [
                                    {"filename": "companion_0001.png",
                                     "subfolder": "", "type": "output"}]}}}}
            self._send(json.dumps(entry).encode())
        elif self.path.startswith("/view?"):
            if _Comfy.mode == "empty":
                self._send(b"", 200, "image/png")
            else:
                self._send(PNG, 200, "image/png")
        else:
            self._send(b"{}", 404)


class ComfyBackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Comfy)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        _Comfy.mode = ""
        _Comfy.submitted = []
        _Comfy.calls = []
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = ComfyConfig(base_url=self.base, save_dir=self.tmp.name,
                               timeout=3, poll_interval=0.01, negative="blurry", seed=42)
        self.backend = ComfyBackend(WorkflowSpec(WF), self.cfg)

    def tearDown(self):
        self.tmp.cleanup()

    def test_generates_and_saves_file(self):
        """1枚生成すると、保存済みパスが返り、中身が実在する。"""
        path = self.backend.generate("女の子が机で絵を描く")
        self.assertTrue(Path(path).exists())
        self.assertEqual(Path(path).read_bytes(), PNG)
        self.assertTrue(path.endswith("companion_0001.png"))

    def test_prompt_and_seed_reach_the_workflow(self):
        """プロンプト・ネガティブ・シードがノードに入る。"""
        self.backend.generate("テスト")
        graph = _Comfy.submitted[0]["prompt"]
        self.assertEqual(graph["6"]["inputs"]["text"], "テスト")
        self.assertEqual(graph["7"]["inputs"]["text"], "blurry")
        self.assertEqual(graph["3"]["inputs"]["seed"], 42)
        self.assertEqual(_Comfy.submitted[0]["client_id"], self.backend.client_id)

    def test_workflow_file_is_not_mutated(self):
        """生成してもワークフローJSONは書き換わらない。"""
        before = WF.read_text(encoding="utf-8")
        self.backend.generate("テスト")
        self.assertEqual(WF.read_text(encoding="utf-8"), before)

    def test_timeout_raises_and_leaves_no_file(self):
        """終わらないときは ComfyError、保存先に半端なファイルを残さない。"""
        _Comfy.mode = "slow"
        self.cfg.timeout = 0.2
        with self.assertRaises(ComfyError) as ctx:
            self.backend.generate("テスト")
        self.assertIn("終わりません", str(ctx.exception))
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_node_error_is_reported(self):
        """ノードの失敗は、そのまま理由として返る。"""
        _Comfy.mode = "error"
        with self.assertRaises(ComfyError) as ctx:
            self.backend.generate("テスト")
        self.assertIn("失敗", str(ctx.exception))

    def test_rejected_submission_is_reported(self):
        """投入が 400 で断られたら、本文つきで止まる。"""
        _Comfy.mode = "reject"
        with self.assertRaises(ComfyError) as ctx:
            self.backend.generate("テスト")
        self.assertIn("400", str(ctx.exception))

    def test_empty_image_is_rejected(self):
        """画像が空なら、空ファイルを保存しない。"""
        _Comfy.mode = "empty"
        with self.assertRaises(ComfyError):
            self.backend.generate("テスト")
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_unload_posts_free_with_flags(self):
        """滞在に入るときは、解放フラグつきで /free を叩く。"""
        self.assertTrue(self.backend.unload())
        path, body = [c for c in _Comfy.calls if c[0] == "/free"][0]
        payload = json.loads(body)
        self.assertTrue(payload["unload_models"])
        self.assertTrue(payload["free_memory"])

    def test_unload_failure_does_not_raise(self):
        """解放に失敗しても例外にしない（会話を止めない）。"""
        dead = ComfyBackend(WorkflowSpec(WF), ComfyConfig(base_url="http://127.0.0.1:9",
                                                          save_dir=self.tmp.name, timeout=1))
        self.assertFalse(dead.unload())

    def test_interrupt_is_sent(self):
        """中断ボタンは /interrupt を叩く。"""
        self.assertTrue(self.backend.interrupt())
        self.assertIn("/interrupt", [c[0] for c in _Comfy.calls])

    def test_missing_workflow_is_reported_in_japanese(self):
        """ワークフローが無いとき、原因が分かる日本語で止まる。"""
        backend = ComfyBackend(WorkflowSpec("nope.json"), self.cfg)
        with self.assertRaises(ComfyError) as ctx:
            backend.generate("テスト")
        self.assertIn("nope.json", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

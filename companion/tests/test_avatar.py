"""test_avatar.py - TASK-17: コンパニオンの画面に VRM を出す。本物の通信はしない。"""
import base64
import hashlib
import http.client
import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from server import make_server  # noqa: E402


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class AvatarTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="avatar_", dir=HERE)
        self.vrm = os.path.join(self.tmp, "a.vrm")
        with open(self.vrm, "wb") as f:
            f.write(b"glTF" + b"\x02\x00\x00\x00test")
        self.cfg = {"avatar": {"vrm": self.vrm}}
        self.servers = []
        self.port = self.start(self.cfg)

    def tearDown(self):
        for s in self.servers:
            s.hub.stop()
            s.shutdown()
            s.server_close()
        shutil.rmtree(self.tmp)

    def start(self, cfg):
        head = SimpleNamespace(cfg=cfg, model_name="mock", busy=False, tools={},
                               approvals=SimpleNamespace(expire=lambda: []))
        srv = make_server(head, 0, tick_s=60)
        self.servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv.server_address[1]

    def get(self, path, headers=None, port=None):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        try:
            c.request("GET", path, headers=headers or {})
            r = c.getresponse()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
        finally:
            c.close()

    def test_page_csp(self):
        """体のページは、書いたとおりのスクリプトだけ動く。外から差し込まれた物を動かさないため。"""
        st, h, body = self.get("/avatar")
        self.assertEqual(st, 200)
        csp = h["content-security-policy"]
        text = body.decode("utf-8").replace("\r\n", "\n")
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, re.S)
        self.assertEqual(len(scripts), 2)
        for s in scripts:
            d = base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
            self.assertIn("'sha256-%s'" % d, csp)
        self.assertIn("default-src 'none'", csp)
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertIsNone(re.search(r"https?://", text + csp))

    def test_console_embeds_page(self):
        """会話の画面は自分の体のページだけを埋め込み、スクリプトの制限は緩めない。"""
        st, h, body = self.get("/")
        self.assertEqual(st, 200)
        self.assertIn(b'<iframe id="avatar" src="/avatar"', body)
        csp = h["content-security-policy"]
        self.assertIn("frame-src 'self';", csp)
        rule = [p for p in csp.split(";") if p.strip().startswith("script-src")][0]
        self.assertNotIn("'self'", rule)

    def test_model(self):
        """設定した VRM だけを返す。別サイト、設定なし、VRM でない中身には渡さない。"""
        st, h, body = self.get("/avatar/model.vrm")
        self.assertEqual((st, body[:4]), (200, b"glTF"))
        self.assertEqual(h["cross-origin-resource-policy"], "same-origin")
        self.assertEqual(self.get("/avatar/model.vrm", {"Sec-Fetch-Site": "cross-site"})[0], 403)
        with open(self.vrm, "wb") as f:
            f.write(b"secret")
        self.assertEqual(self.get("/avatar/model.vrm")[0], 404)
        self.assertEqual(self.get("/avatar/model.vrm", port=self.start({}))[0], 404)

    def test_vendor(self):
        """部品は一覧の物だけを手元から返す。読み込む先が全部そろい、ほかのファイルは出ない。"""
        text = read("avatar.html")
        imports = json.loads(re.search(r'<script type="importmap">(.*?)</script>', text, re.S).group(1))["imports"]
        todo = [imports["three"], imports["@pixiv/three-vrm"],
                imports["three/addons/"] + "loaders/GLTFLoader.js"]
        seen = set()
        while todo:
            url = todo.pop()
            if url in seen:
                continue
            seen.add(url)
            st, h, body = self.get(url)
            self.assertEqual(st, 200, url)
            self.assertTrue(h["content-type"].startswith("text/javascript"))
            for rel in re.findall(r"(?m)^(?:import|export|\})[^;]*?from '(\.[^']+)'", body.decode("utf-8")):
                todo.append(posixpath.normpath(posixpath.join(posixpath.dirname(url), rel)))
        self.assertEqual(len(seen), 6)
        for bad in ("/vendor/../server.py", "/vendor/%2e%2e/server.py", "/vendor/three/LICENSE"):
            self.assertEqual(self.get(bad)[0], 404)

    def test_config(self):
        """設定の VRM は avatars の中を指す。元の作業フォルダーを片付けても表示が消えないため。"""
        p = yaml.safe_load(read(os.path.join("config", "head.yaml")))["avatar"]["vrm"]
        self.assertTrue(p.startswith("A:\\workspace\\avatars\\"))
        self.assertTrue(p.endswith(".vrm"))


if __name__ == "__main__":
    unittest.main()

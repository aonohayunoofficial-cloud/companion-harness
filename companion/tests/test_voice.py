"""test_voice.py - TASK-17: 返事の読み上げ。本物の声のソフトは使わず、受け渡しだけを確かめる。"""
import http.client
import json
import os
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
from voice import Voice, speakable  # noqa: E402

FAKE = '''
import json, sys
i, o = sys.stdin.buffer, sys.stdout.buffer
i.readline()
o.write(b'{"ready": true}\\n')
o.flush()
for line in i:
    t = json.loads(line)["text"]
    if t == "die":
        sys.exit(1)
    d = b"RIFF" + t.encode("utf-8")
    o.write(json.dumps({"size": len(d)}).encode() + b"\\n" + d)
    o.flush()
'''


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VoiceTests(unittest.TestCase):
    def test_speakable(self):
        """記号・URL・声のソフトへの命令になる括弧は読まない。返事の文で声を操作されないため。"""
        self.assertEqual(speakable("- **うん**、[ここ](https://a.b/c)だよ"), "うん 、ここだよ")
        self.assertNotRegex(speakable("[angry]<whisper>ねえ</whisper>"), r"[\[\]<>]")
        self.assertEqual(speakable("https://a.b/c"), "")
        self.assertEqual(speakable("。。。"), "")

    def test_worker(self):
        """声のソフトが途中で落ちても例外にせず、空を返す。文字の返事を止めないため。"""
        tmp = tempfile.mkdtemp(prefix="voice_", dir=HERE)
        self.addCleanup(shutil.rmtree, tmp)
        fake = os.path.join(tmp, "fake.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write(FAKE)
        v = Voice({"python": sys.executable, "repo": tmp, "log": os.path.join(tmp, "log.txt")}, fake)
        try:
            self.assertEqual(v.make("うん"), b"RIFF" + "うん".encode("utf-8"))
            self.assertEqual(v.make("die"), b"")
            self.assertEqual(v.make("うん"), b"")
            self.assertIsNone(v.proc)
        finally:
            v.stop()

    def test_endpoint(self):
        """声は自分の画面からの頼みだけで作る。ほかのページに声を作らせないため。"""
        head = SimpleNamespace(cfg={}, model_name="mock", busy=False, tools={},
                               approvals=SimpleNamespace(expire=lambda: []))
        srv = make_server(head, 0, tick_s=60)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        own = "http://127.0.0.1:%d" % port

        def post(text, origin=own):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                c.request("POST", "/voice", json.dumps({"text": text}).encode("utf-8"),
                          {"Origin": origin} if origin else {})
                r = c.getresponse()
                return r.status, r.read()
            finally:
                c.close()
        try:
            self.assertEqual(post("うん")[0], 404)
            asked = []
            srv.hub.voice = SimpleNamespace(
                make=lambda t: asked.append(t) or (b"" if t == "bad" else b"RIFFx"), stop=lambda: None)
            self.assertEqual(post("うん"), (200, b"RIFFx"))
            self.assertEqual(post("bad")[0], 503)
            self.assertEqual(post("うん", "http://evil.example")[0], 403)
            self.assertEqual(post("うん", None)[0], 403)
            self.assertEqual(post("。"), (200, b""))
            self.assertEqual(asked, ["うん", "bad"])
        finally:
            srv.hub.stop()
            srv.shutdown()
            srv.server_close()

    def test_wiring(self):
        """話しかけたら前の声を止める。設定の見本は A の声を指す。"""
        self.assertIn('=== "user_message") { hush();', read("console.html"))
        cfg = yaml.safe_load(read(os.path.join("config", "head.yaml")))["voice"]
        self.assertTrue(cfg["ref"].endswith("noel_voice_A.wav"))


if __name__ == "__main__":
    unittest.main()

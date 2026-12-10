"""Tests for R2c-3c-4: Civitai token on the first request only, auth reason words. No real network."""
import collections
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import yaml  # noqa: E402
import model_download as md  # noqa: E402
import net_fetch as nf  # noqa: E402
import tools_comfy as tc  # noqa: E402

TOKEN = "ZZTOKENZZa1b2c3d4e5f6a7b8c9d0e1f2"
AUTH = ("civitai.com", "Bearer " + TOKEN)
U = "https://civitai.com/api/download/models/11"
CDN = "https://b2.civitai.com/file/x.safetensors?sig=1"
BODY = b"x" * 1000
SHA = hashlib.sha256(BODY).hexdigest()
NAME = "civitai_11.safetensors"
Usage = collections.namedtuple("Usage", "total used free")


class Resp:
    def __init__(self, status, headers, body=b""):
        self.status = status
        self.h = {k.lower(): v for k, v in headers.items()}
        self.body = body
        self.pos = 0

    def getheader(self, name, default=None):
        return self.h.get(name.lower(), default)

    def read(self, n=-1):
        if n is None or n < 0:
            n = len(self.body)
        d = self.body[self.pos:self.pos + n]
        self.pos += len(d)
        return d


class Net:
    def __init__(self, script):
        self.script = list(script)
        self.sent = []
        self.closed = 0

    def factory(self, host):
        net = self

        class Conn:
            def request(self, method, path, headers=None):
                net.sent.append((host, path, dict(headers or {})))

            def getresponse(self):
                h, r = net.script.pop(0)
                assert h == host, (h, host)
                return r

            def close(self):
                net.closed += 1
        return Conn()


def ok_resp():
    return Resp(200, {"Content-Type": "application/octet-stream", "Content-Length": str(len(BODY))}, BODY)


def redirect(loc):
    return Resp(302, {"Location": loc})


def any_host(url):
    return True


class TestAuthHeader(unittest.TestCase):
    def run_to(self, net, url=U, auth=AUTH):
        sink = io.BytesIO()
        r = nf.fetch_to(url, sink, host_ok=any_host, max_bytes=10 ** 6, expected_sha256=SHA,
                        conn_factory=net.factory, auth=auth)
        return r, sink.getvalue()

    def test_first_request_only(self):
        net = Net([("civitai.com", redirect(CDN)), ("b2.civitai.com", ok_resp())])
        r, body = self.run_to(net)
        self.assertEqual(body, BODY)
        self.assertEqual(net.sent[0][2].get("Authorization"), "Bearer " + TOKEN)
        self.assertNotIn("Authorization", net.sent[1][2])
        self.assertNotIn(TOKEN, json.dumps(net.sent[1]))
        self.assertNotIn(TOKEN, json.dumps(r))

    def test_redirect_to_same_host_no_token(self):
        net = Net([("civitai.com", redirect("https://civitai.com/api/x")), ("civitai.com", ok_resp())])
        self.run_to(net)
        self.assertIn("Authorization", net.sent[0][2])
        self.assertNotIn("Authorization", net.sent[1][2])

    def test_other_first_host_no_token(self):
        net = Net([("b2.civitai.com", ok_resp())])
        self.run_to(net, url=CDN)
        self.assertNotIn("Authorization", net.sent[0][2])

    def test_no_auth_no_header(self):
        net = Net([("civitai.com", ok_resp())])
        self.run_to(net, auth=None)
        self.assertNotIn("Authorization", net.sent[0][2])

    def test_bad_auth_refused_before_connect(self):
        bad = [("civitai.com", "Bearer short"), ("civitai.com", TOKEN),
               ("civitai.com", "Bearer " + TOKEN + "\r\nX: y"), ("Civitai.com", "Bearer " + TOKEN),
               ["civitai.com", "Bearer " + TOKEN], ("civitai.com", "Bearer " + "a" * 129),
               "Bearer " + TOKEN]
        for a in bad:
            net = Net([])
            with self.assertRaises(nf.FetchError) as cm:
                self.run_to(net, auth=a)
            self.assertEqual(cm.exception.reason, "bad_auth")
            self.assertEqual(net.sent, [])

    def test_401_error_has_no_token(self):
        net = Net([("civitai.com", Resp(401, {"Content-Type": "application/json"},
                                         b'{"error": "' + TOKEN.encode("ascii") + b'"}'))])
        with self.assertRaises(nf.FetchError) as cm:
            self.run_to(net)
        e = cm.exception
        self.assertEqual((e.reason, e.status), ("http_status", 401))
        self.assertNotIn(TOKEN, str(e) + repr(e))
        self.assertEqual(net.closed, 1)

    def test_plain_fetch_has_no_header(self):
        body = b'{"items": []}'
        net = Net([("civitai.com", Resp(200, {"Content-Type": "application/json",
                                              "Content-Length": str(len(body))}, body))])
        nf.fetch("https://civitai.com/api/v1/models", host_ok=any_host, accept=("application/json",),
                 max_bytes=1000, conn_factory=net.factory)
        self.assertNotIn("Authorization", net.sent[0][2])


class TestReasonWords(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r2c3c4_", dir=HERE)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def dl(self, fake, **kw):
        return md.download(U, self.tmp, NAME, SHA, len(BODY), fetch_to=fake,
                           disk_usage=lambda p: Usage(10 ** 12, 0, 10 ** 12), **kw)

    def test_status_words(self):
        cases = {401: "fetch_auth_required", 403: "fetch_auth_required",
                 404: "fetch_not_found", 500: "fetch_http_status"}
        for status, word in cases.items():
            def fake(url, fo, **kw):
                fo.write(b"part")
                raise nf.FetchError("http_status", status, "civitai.com")
            with self.assertRaises(md.DownloadError) as cm:
                self.dl(fake)
            self.assertEqual(cm.exception.reason, word)
            self.assertEqual(os.listdir(self.tmp), [])

    def test_other_reasons_unchanged(self):
        def fake(url, fo, **kw):
            raise nf.FetchError("too_slow")
        with self.assertRaises(md.DownloadError) as cm:
            self.dl(fake)
        self.assertEqual(cm.exception.reason, "fetch_too_slow")

    def test_auth_passed_through(self):
        seen = {}

        def fake(url, fo, **kw):
            seen.update(kw)
            fo.write(BODY)
            return {"bytes": len(BODY), "host": "civitai.com"}
        r = self.dl(fake, auth=AUTH)
        self.assertEqual(seen.get("auth"), AUTH)
        self.assertEqual(r["bytes"], len(BODY))


class Rec:
    def __init__(self):
        self.kw = None

    def __call__(self, url, dest_dir, name, sha, size, cancel=None, on_progress=None, **kw):
        self.kw = kw
        return {"path": os.path.join(dest_dir, name), "bytes": size, "size_diff": 0, "host": "civitai.com"}


def fake_verify(path):
    return {"tensors": 3, "dtypes": {"F16": 3}, "header_bytes": 10, "data_bytes": 6}


class TestToken(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r2c3c4t_", dir=HERE)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tf = os.path.join(self.tmp, "token.txt")
        self.args = {"version_id": 11, "url": U, "sha256": SHA, "size_bytes": len(BODY),
                     "dest_dir": self.tmp}

    def tool(self, comfy):
        rec = Rec()
        return tc.DownloadTool({"comfy": comfy}, None, rec, fake_verify), rec

    def write(self, data):
        with open(self.tf, "wb") as f:
            f.write(data)

    def test_token_sent(self):
        self.write(TOKEN.encode("ascii") + b"\r\n")
        t, rec = self.tool({"civitai_token_file": self.tf})
        res = t.run(dict(self.args))
        self.assertEqual(res["result"], "ok")
        self.assertEqual(rec.kw, {"auth": AUTH})
        self.assertNotIn(TOKEN, json.dumps(res))

    def test_no_token_file(self):
        t, rec = self.tool({"civitai_token_file": self.tf})
        self.assertEqual(t.run(dict(self.args)), {"result": "error", "error": "no_token"})
        self.assertIsNone(rec.kw)

    def test_bad_token(self):
        t, rec = self.tool({"civitai_token_file": self.tf})
        for data in (b"short", b"has space " + TOKEN.encode("ascii"),
                     ("\u3042" * 30).encode("utf-8"), b"a" * 2000):
            self.write(data)
            self.assertEqual(t.run(dict(self.args)), {"result": "error", "error": "token_bad"})
        os.remove(self.tf)
        os.mkdir(self.tf)
        self.assertEqual(t.run(dict(self.args)), {"result": "error", "error": "token_bad"})
        self.assertIsNone(rec.kw)

    def test_no_config_no_auth(self):
        t, rec = self.tool({})
        self.assertEqual(t.run(dict(self.args))["result"], "ok")
        self.assertEqual(rec.kw, {})

    def test_finish_lines(self):
        self.assertTrue({"fetch_auth_required", "fetch_not_found", "no_token", "token_bad"}
                        <= set(tc.FAIL_LINES))
        for err, line in tc.FAIL_LINES.items():
            self.assertEqual(tc.DownloadTool.finish_line("failed", {"error": err}), line)
        self.assertIn("fetch_too_slow", tc.DownloadTool.finish_line("failed", {"error": "fetch_too_slow"}))


class TestConfig(unittest.TestCase):
    def test_token_file_outside_gate_table(self):
        with open(os.path.join(ROOT, "config", "head.yaml"), encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        with open(os.path.join(ROOT, "config", "paths.yaml"), encoding="utf-8") as f:
            table = yaml.safe_load(f)
        tf = cfg["comfy"]["civitai_token_file"].lower()
        self.assertTrue(tf.startswith("a:\\secrets\\"))
        for p in table["paths"]:
            self.assertFalse(tf.startswith(p["path"].lower()), p["name"])


if __name__ == "__main__":
    unittest.main()
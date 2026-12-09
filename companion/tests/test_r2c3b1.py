"""Tests for R2c-3b-1: readable license keys, Ollama without proxies, safe markdown on the console."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import llm  # noqa: E402
import model_search as ms  # noqa: E402
import tools_comfy as tc  # noqa: E402


def model(**kw):
    m = {"id": 1, "name": "n", "type": "Checkpoint", "nsfwLevel": 1, "availability": "Public",
         "allowCommercialUse": ["Image"], "minor": False, "poi": False,
         "stats": {"downloadCount": 1, "thumbsUpCount": 1},
         "modelVersions": [{
             "id": 7, "baseModel": "SDXL 1.0", "availability": "Public",
             "files": [{"name": "x.safetensors", "type": "Model", "sizeKB": 1024.0,
                        "metadata": {"format": "SafeTensor", "fp": "fp16"},
                        "pickleScanResult": "Success", "virusScanResult": "Success",
                        "hashes": {"SHA256": "b" * 64},
                        "downloadUrl": "https://civitai.com/api/download/models/7"}],
             "images": []}]}
    m.update(kw)
    return m


def llm_view(**kw):
    return ms.normalize_civitai({"items": [model(**kw)]})["llm"][0]


class TestLicenseKeys(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(tuple(llm_view()), ms.LLM_KEYS)
        for old in ("no_credit", "derivatives"):
            self.assertNotIn(old, ms.LLM_KEYS)

    def test_credit_required(self):
        self.assertFalse(llm_view(allowNoCredit=True)["credit_required"])
        self.assertTrue(llm_view(allowNoCredit=False)["credit_required"])
        self.assertTrue(llm_view()["credit_required"])
        self.assertTrue(llm_view(allowNoCredit="true")["credit_required"])

    def test_modify_ok(self):
        self.assertTrue(llm_view(allowDerivatives=True)["modify_ok"])
        self.assertFalse(llm_view(allowDerivatives=False)["modify_ok"])
        self.assertFalse(llm_view()["modify_ok"])

    def test_description_explains_flags(self):
        d = tc.make_tools({"comfy": {}})["comfy_search_models"]["description"]
        for k in ("commercial", "credit_required", "modify_ok"):
            self.assertIn(k, d)


class FakeResp:
    def __init__(self, code, data=None):
        self.status_code = code
        self._d = data or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


class TestOllamaNoProxy(unittest.TestCase):
    def make(self):
        return llm.OllamaLLM("http://127.0.0.1:11435", "m", 1024, 5)

    def test_session_ignores_env(self):
        self.assertFalse(self.make().session.trust_env)

    def test_no_redirect_and_status(self):
        o = self.make()
        seen = {}

        def post(url, **kw):
            seen.update(kw)
            seen["url"] = url
            return FakeResp(200, {"message": {"role": "assistant", "content": "hi"}})
        o.session.post = post
        self.assertEqual(o.chat([{"role": "user", "content": "x"}], [])["content"], "hi")
        self.assertIs(seen["allow_redirects"], False)
        self.assertEqual(seen["url"], "http://127.0.0.1:11435/api/chat")
        o.session.post = lambda url, **kw: FakeResp(307)
        with self.assertRaises(RuntimeError):
            o.chat([], [])

    def test_loopback_only(self):
        tmp = tempfile.mkdtemp(prefix="r3b_", dir=HERE)
        try:
            cases = (("http://127.0.0.1:11435", True), ("http://localhost:11435/", True),
                     ("http://127.0.0.1:11434", False), ("http://192.168.0.5:11435", False),
                     ("http://127.0.0.1.evil.example:11435", False), ("https://127.0.0.1:11435", False))
            for base, ok in cases:
                p = Path(tmp, "m.yaml")
                p.write_text("active: a\nollama:\n  base_url: '%s'\n  num_ctx: 1024\n"
                             "models:\n  a: {provider: ollama, model: 'a'}\n" % base, encoding="utf-8")
                if ok:
                    self.assertEqual(llm.load_llm(str(p))[0], "a")
                else:
                    with self.assertRaises(ValueError):
                        llm.load_llm(str(p))
        finally:
            shutil.rmtree(tmp)


class TestConsole(unittest.TestCase):
    def test_no_html_sinks(self):
        src = Path(ROOT, "console.html").read_text(encoding="utf-8")
        for bad in (".innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(bad, src)
        self.assertIn("function rich(text)", src)


if __name__ == "__main__":
    unittest.main()

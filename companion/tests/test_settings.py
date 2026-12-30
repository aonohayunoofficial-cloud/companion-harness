"""TASK-32: the settings screen. Made-up keys only; nothing goes to the network."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CO = os.path.dirname(HERE)
if CO not in sys.path:
    sys.path.insert(0, CO)
import keybox  # noqa: E402
import persona  # noqa: E402
from head import Head  # noqa: E402
from net_fetch import FetchError  # noqa: E402
from server import make_server  # noqa: E402

KEY = "AIza" + "x" * 35


class FakeHead:
    model_name = "m"
    busy = False
    settings = Head.settings
    change_settings = Head.change_settings
    _choices = Head._choices

    def __init__(self, key_file):
        self.cfg = {"voice": {"on": True}, "youtube": {"key_file": key_file}}
        self.persona = persona.Persona({"name": list(persona.load())[0]})
        self.state, self.saves, self.logged = {}, 0, []

    def event(self, type_, **payload):
        return dict(payload, type=type_)

    def log_event(self, kind, **payload):
        self.logged.append((kind, payload))

    def _save_state(self):
        self.saves += 1

    def pending_events(self):
        return []


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "key.bin")
        self.head = FakeHead(self.path)
        self.srv = make_server(self.head, 0, tick_s=3600)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.hub.stop)
        self.addCleanup(self.srv.shutdown)

    def call(self, body=None, origin=None):
        port = self.srv.server_address[1]
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.addCleanup(c.close)
        if body is None:
            c.request("GET", "/settings")
        else:
            c.request("POST", "/settings", json.dumps(body),
                      {"Origin": origin or "http://127.0.0.1:%d" % port})
        r = c.getresponse()
        text = r.read().decode("utf-8")
        self.assertNotIn(KEY, text)
        return r.status, json.loads(text) if r.status == 200 else None

    def test_key_is_stored_encrypted_and_never_returned(self):
        self.assertFalse(self.call()[1]["youtube"])
        got = self.call({"youtube": "save", "key": " " + KEY + " "})[1]
        self.assertEqual(("saved", True), (got["result"], got["youtube"]))
        self.assertEqual(KEY, keybox.load(self.path))
        with open(self.path, "rb") as f:
            self.assertNotIn(KEY.encode("ascii"), f.read())
        self.assertNotIn(KEY, repr((self.head.state, self.head.logged)))
        self.assertEqual("bad_format", self.call({"youtube": "save", "key": "a b"})[1]["result"])
        self.assertEqual(KEY, keybox.load(self.path))
        self.assertFalse(self.call({"youtube": "remove"})[1]["youtube"])
        self.assertFalse(os.path.exists(self.path))

    def test_check_gives_only_a_word(self):
        self.assertEqual("no_key", self.call({"youtube": "check"})[1]["result"])
        self.call({"youtube": "save", "key": KEY})
        for status, want in ((400, "bad_key"), (403, "refused"), (None, "no_connection")):
            with mock.patch.object(keybox.net_fetch, "fetch", side_effect=FetchError("x", status)):
                self.assertEqual(want, self.call({"youtube": "check"})[1]["result"])
        with mock.patch.object(keybox.net_fetch, "fetch", return_value={}):
            self.assertEqual("connected", self.call({"youtube": "check"})[1]["result"])
        with open(self.path, "wb") as f:
            f.write(b"damaged")
        self.assertEqual("unreadable", self.call({"youtube": "check"})[1]["result"])

    def test_personality_and_voice_are_saved(self):
        name = self.call()[1]["choices"]["persona"]["name"][3]
        self.assertEqual("ok", self.call({"persona": {"name": name}})[1]["result"])
        got = self.call({"voice": {"speed": "slow"}})[1]
        self.assertEqual((name, "slow", "normal"),
                         (got["persona"]["name"], got["voice"]["speed"], got["voice"]["pitch"]))
        self.assertEqual({"speed": "slow"}, self.head.state["voice"])
        self.assertEqual(2, self.head.saves)

    def test_unknown_values_change_nothing(self):
        for bad in ({}, {"x": {}}, {"voice": {"speed": "warp"}}, {"voice": {"x": "normal"}},
                    {"persona": []}, {"persona": {"name": ["a"]}}):
            with self.subTest(bad=bad):
                self.assertEqual("bad_setting", self.call(bad)[1]["result"])
        self.assertEqual(({}, 0), (self.head.state, self.head.saves))

    def test_other_pages_are_refused(self):
        self.assertEqual(403, self.call({"youtube": "remove"}, "http://example.com")[0])


if __name__ == "__main__":
    unittest.main()

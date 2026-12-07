"""HTTP アダプタの検査。実エンジンを使わず、同じ形の HTTP を立てて確かめる。

意図:
    実機（VOICEVOX / AivisSpeech）が無くても、API の形と読み方の写像は検査できる。
    接続できないときに黙って別の声で作らないこと（最重要）もここで固定する。

See:
    SPEC-UI-081 / IMPL-VOICE-002
"""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from ui.adapters.http_tts import HttpTtsAdapter, TtsEndpoint
from ui.voice_registry import AudioStore, VoiceError, VoiceProfile

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"


class _Engine(BaseHTTPRequestHandler):
    """VOICEVOX の API 形を真似た最小のサーバ。"""

    queries: list[dict] = []
    fail_mode = ""

    def log_message(self, *args):
        pass

    def _json(self, payload, code=200):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/speakers"):
            self._json([{"name": "テスト", "styles": [{"name": "ノーマル", "id": 3}]}])
        else:
            self._json({}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        url = urlparse(self.path)
        if url.path == "/audio_query":
            q = parse_qs(url.query)
            speaker = int(q.get("speaker", ["0"])[0])
            self.queries.append({"text": q.get("text", [""])[0], "speaker": speaker})
            if self.fail_mode == "http":
                self._json({"error": "no speaker"}, 422)
                return
            self._json({"speaker": speaker, "accent_phrases": [], "speedScale": 1.0})
        elif url.path == "/synthesis":
            self.queries.append({"synthesis_body": json.loads(body or b"{}")})
            if self.fail_mode == "notwav":
                self._json({"error": "audio is gone"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(WAV)))
            self.end_headers()
            self.wfile.write(WAV)
        else:
            self._json({}, 404)


class HttpAdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Engine)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        _Engine.queries = []
        _Engine.fail_mode = ""
        self.adapter = HttpTtsAdapter(TtsEndpoint(base_url=self.base, speaker=3))

    def test_returns_wav(self):
        """合成結果が WAV として返る。"""
        out = self.adapter.synthesize("ちょっと準備するね", VoiceProfile(voice_id="v", engine="voicevox"))
        self.assertTrue(out.startswith(b"RIFF"))
        self.assertEqual(out, WAV)

    def test_reading_speed_is_mapped_to_scale(self):
        """速度・音高・抑揚が audio_query のスケールに写る。"""
        p = VoiceProfile(voice_id="v", engine="voicevox", speed=1.15, pitch=0.05, intonation=0.9)
        self.adapter.synthesize("影はこの向きで", p)
        body = [q for q in _Engine.queries if "synthesis_body" in q][0]["synthesis_body"]
        self.assertAlmostEqual(body["speedScale"], 1.15)
        self.assertAlmostEqual(body["pitchScale"], 0.05)
        self.assertAlmostEqual(body["intonationScale"], 0.9)

    def test_profile_speaker_wins_over_endpoint(self):
        """話者がプロファイルにあれば、そちらを使う。"""
        self.adapter.synthesize("1枚できた", VoiceProfile(voice_id="v", engine="voicevox", speaker="8"))
        self.assertEqual(_Engine.queries[0]["speaker"], 8)

    def test_non_numeric_speaker_is_rejected(self):
        """話者が数値でないとき、既定の話者に落とさず止める。"""
        with self.assertRaises(VoiceError) as ctx:
            self.adapter.synthesize("あ", VoiceProfile(voice_id="v", engine="voicevox", speaker="ノーマル"))
        self.assertIn("/speakers", ctx.exception.report()[2])

    def test_http_error_is_reported_in_three_points(self):
        """4xx は再試行せず、3点つきで報告する。"""
        _Engine.fail_mode = "http"
        with self.assertRaises(VoiceError) as ctx:
            self.adapter.synthesize("あ", VoiceProfile(voice_id="v", engine="voicevox"))
        self.assertIn("422", ctx.exception.report()[1])
        self.assertEqual(len(_Engine.queries), 1)

    def test_non_wav_response_is_rejected(self):
        """JSON が返ってきたとき、音声として扱わない。"""
        _Engine.fail_mode = "notwav"
        with self.assertRaises(VoiceError) as ctx:
            self.adapter.synthesize("あ", VoiceProfile(voice_id="v", engine="voicevox"))
        self.assertIn("WAV", ctx.exception.report()[1])

    def test_connection_refused_retries_once_then_reports(self):
        """接続できないとき、1回だけ試してから理由つきで止まる。"""
        dead = HttpTtsAdapter(TtsEndpoint(base_url="http://127.0.0.1:9", retries=1, timeout=2))
        with self.assertRaises(VoiceError) as ctx:
            dead.synthesize("あ", VoiceProfile(voice_id="v", engine="voicevox"))
        self.assertIn("接続できません", ctx.exception.report()[0])

    def test_empty_text_is_not_sent(self):
        """空行はエンジンに投げない。"""
        with self.assertRaises(VoiceError):
            self.adapter.synthesize("   ", VoiceProfile(voice_id="v", engine="voicevox"))
        self.assertEqual(_Engine.queries, [])

    def test_speakers_are_read(self):
        """話者一覧をそのまま返す。"""
        speakers = self.adapter.list_speakers()
        self.assertEqual(speakers[0]["styles"][0]["id"], 3)


class StoreWithHttpAdapterTest(unittest.TestCase):
    """アダプタを差し込んで、世代ビルドまで通ることを見る。"""

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Engine)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_build_with_real_adapter_creates_generation(self):
        """実アダプタで build すると、行ごとの音声と manifest ができる。"""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            store = AudioStore(Path(tmp))
            store.register("voicevox", HttpTtsAdapter(TtsEndpoint(base_url=self.base, speaker=3)))
            p = VoiceProfile(voice_id="v1", engine="voicevox", speaker="3", commercial_ok=True)
            m = store.build(p, {"done-01": "1枚できた", "fail-02": "ごめん、やり直すね"})
            self.assertEqual(len(m.files), 2)
            for line_id, rel in m.files.items():
                path = Path(tmp) / m.generation / rel
                self.assertTrue(path.exists())
                self.assertEqual(path.read_bytes(), WAV)


if __name__ == "__main__":
    unittest.main()

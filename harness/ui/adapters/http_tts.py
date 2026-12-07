"""VOICEVOX 系 HTTP エンジンのアダプタ。

目的:
    別プロセスで起動した音声エンジンに HTTP で話しかけ、WAV のバイト列を受け取る。

意図:
    VOICEVOX と AivisSpeech は同じ形の HTTP API（`POST /audio_query` →
    `POST /synthesis`）を持つので、アダプタを1本で兼ねる。エンジンごとに
    別実装を書くと、片方だけ直して片方を忘れる。
    失敗は握りつぶさず、VoiceError の3点（何が／なぜ／次にどうする）で返す。
    85本を一括生成するとき、どの行で何が起きたか分からないと回収できない。

前提:
    エンジンは別プロセスで起動済み（既定 `http://127.0.0.1:50021`）。
    本モジュールはエンジンの起動・停止をしない。

参照:
    SPEC-UI-081「3層に分ける」「1行再生成」
    VOICEVOX ENGINE の HTTP API（/audio_query, /synthesis）
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from ..voice_registry import VoiceError, VoiceProfile

DEFAULT_BASE_URL = "http://127.0.0.1:50021"


@dataclass(frozen=True)
class TtsEndpoint:
    """どこに、どの話者で、どれくらい待つか。

    意図:
        接続先と待ち時間を、声（VoiceProfile）から分ける。同じ声を別のPCの
        エンジンで出したいときに、声の定義を書き換えずに済む。

    See:
        SPEC-UI-081「エンジン／声／読み方の3層」
    """

    base_url: str = DEFAULT_BASE_URL
    speaker: int = 0            # VOICEVOX のスタイルID／AivisSpeech の話者ID
    timeout: float = 60.0       # 1行の合成。長い文でも切れない程度に取る
    retries: int = 1            # 失敗した1行だけ、もう一度だけ試す


class HttpTtsAdapter:
    """VOICEVOX 系の HTTP API を叩くアダプタ。

    意図:
        「読み方」（速度・抑揚・音高）を audio_query の数値に写す場所を1つにする。
        エンジン側の設定画面とこちらの値が二重管理になると、どちらが効いているか
        分からなくなる。ここが唯一の写像。

    See:
        SPEC-UI-081「読み方はプロファイルに持つ」
    """

    def __init__(self, endpoint: TtsEndpoint | None = None):
        """接続先を決める。

        Args:
            endpoint: 接続先。省略時は localhost:50021 の話者0。

        See:
            TtsEndpoint
        """
        self.endpoint = endpoint or TtsEndpoint()

    def synthesize(self, text: str, profile: VoiceProfile) -> bytes:
        """1行を合成して WAV を返す。

        Args:
            text: 読み上げる文言。
            profile: 声と読み方。

        Returns:
            WAV のバイト列。

        Raises:
            VoiceError: 接続できない／HTTPが失敗した／WAVが返らなかった。

        意図:
            retries は「通信の瞬断」だけを吸収する。内容のNG（抑揚が合わない等）は
            ここでは直せないので、再試行で隠さない。

        See:
            SPEC-UI-081「1行再生成」
        """
        if not text.strip():
            raise VoiceError("読む文言が空です", "text='' では合成できません",
                             "空行は生成対象から外してください")
        last: Exception | None = None
        for attempt in range(self.endpoint.retries + 1):
            try:
                query = self._audio_query(text, profile)
                return self._synthesis(query)
            except _Retryable as exc:
                last = exc
                if attempt < self.endpoint.retries:
                    time.sleep(0.4 * (attempt + 1))
        assert last is not None
        raise last.error

    def list_speakers(self) -> list[dict]:
        """エンジンが持つ話者の一覧を返す。

        Returns:
            `/speakers` の JSON（話者名とスタイルの配列）。

        意図:
            話者IDを手で書くと必ず間違える。UIの選択肢はここから作る。

        See:
            SPEC-UI-081「声の選択」
        """
        raw = self._request("GET", "/speakers")
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VoiceError("話者一覧を読めませんでした",
                             f"/speakers が JSON ではない（{exc}）",
                             "エンジンの版と接続先を確認してください") from exc

    def _audio_query(self, text: str, profile: VoiceProfile) -> dict:
        """文言と読み方から audio_query を作る。

        意図:
            プロファイルの値（speed/pitch/intonation）を、そのままエンジンの
            スケールに写す。既定はどれも 1.0 / 0.0 なので、指定しなければ素の声。

        See:
            SPEC-UI-081
        """
        speaker = self._speaker_id(profile)
        raw = self._request("POST", "/audio_query",
                            params={"text": text, "speaker": str(speaker)})
        try:
            query = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VoiceError("読み方の設計図を作れませんでした",
                             f"/audio_query が JSON ではない（{exc}）",
                             "文言に制御文字が混ざっていないか確認してください") from exc
        query["speedScale"] = float(profile.speed)
        query["pitchScale"] = float(profile.pitch)
        query["intonationScale"] = float(profile.intonation)
        return query

    def _synthesis(self, query: dict) -> bytes:
        """audio_query を音声に変える。

        Raises:
            VoiceError: WAV が返らなかった。
        """
        body = json.dumps(query, ensure_ascii=False).encode("utf-8")
        raw = self._request("POST", "/synthesis", params={"speaker": str(query["speaker"])}
                            if "speaker" in query else None, body=body)
        if not _looks_like_wav(raw):
            raise VoiceError("音声が返りませんでした",
                             f"{len(raw)} バイトの応答が WAV ではない",
                             "エンジンのログにエラーが出ていないか確認してください")
        return raw

    def _speaker_id(self, profile: VoiceProfile) -> int:
        """プロファイルの話者を数値IDにする。

        意図:
            話者は文字列で持たせておき、数値にできないときだけ接続先の既定を使う。
            誤った文字列を黙って 0 番に落とすと、別の声で85本作ってしまう。
        """
        if not profile.speaker:
            return self.endpoint.speaker
        try:
            return int(profile.speaker)
        except ValueError as exc:
            raise VoiceError("話者IDが数値ではありません",
                             f"speaker={profile.speaker!r}",
                             "話者一覧（/speakers）のスタイルIDを入れてください") from exc

    def _request(self, method: str, path: str, params: dict | None = None,
                 body: bytes | None = None) -> bytes:
        """HTTP を1回投げる。失敗は VoiceError に翻訳する。

        Raises:
            _Retryable: 接続拒否・タイムアウト（呼び出し側が再試行してよい）。
            VoiceError: 4xx/5xx など、投げ直しても直らない失敗。
        """
        url = self.endpoint.base_url.rstrip("/") + path
        if params:
            from urllib.parse import urlencode
            url += "?" + urlencode(params)
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Content-Type": "application/json"}
                                     if body else {})
        try:
            with urllib.request.urlopen(req, timeout=self.endpoint.timeout) as res:
                return res.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:200].decode("utf-8", "replace")
            raise VoiceError("音声エンジンが要求を断りました",
                             f"{method} {path} → HTTP {exc.code}（{detail}）",
                             "話者IDと文言を確認してください") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            err = VoiceError("音声エンジンに接続できません",
                             f"{self.endpoint.base_url} が応答しません（{exc}）",
                             "エンジンを起動するか、接続先を確認してください")
            raise _Retryable(err) from exc


class _Retryable(Exception):
    """再試行してよい失敗であることを示す内部の印。

    意図:
        「投げ直せば直る失敗」と「投げ直しても無駄な失敗」を型で分ける。
        HTTPの4xxを再試行すると、待ち時間だけ増えて同じエラーが返る。

    See:
        HttpTtsAdapter.synthesize
    """

    def __init__(self, error: VoiceError):
        super().__init__(str(error))
        self.error = error


def _looks_like_wav(data: bytes) -> bool:
    """RIFF の WAVE かを先頭12バイトで見る。"""
    return len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WAVE"

"""voice.py - TASK-17: turn a reply into speech with a local worker process.

Intent: the speech libraries live in their own Python environment, so they run in a child
process joined by pipes. No port is opened, and a voice failure never stops the text reply.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_TEXT = 200
MAX_WAV = 50_000_000


# TASK-17: what the user may ask for in the chat. The ends are the values the user listened to
# and accepted as voice A (2026-12-29). Do not widen them without listening again.
SPEEDS = {"slowest": 1.2, "slow": 1.1, "normal": 1.0, "fast": 0.92, "fastest": 0.85}  # length of the speech
PITCHES = {"lowest": -1.5, "low": -0.75, "normal": 0.0, "high": 0.75, "highest": 1.5}  # semitones
STYLES = {  # normal = the tag and style in head.yaml
    "normal": {},
    "calm": {"tag": "calm, gentle", "style": "落ち着いた、静かでやさしい会話。抑揚は控えめで、明瞭に話す。"},
    "cheerful": {"tag": "cheerful, animated", "style": "明るく元気な会話。弾むようなリズムで、はきはきと話す。"},
    "whisper": {"tag": "gentle, hushed", "style": "すぐ近くの相手に、ささやくように静かに話す。", "whisper": True},
    "playful": {"tag": "playful, teasing", "style": "親しい相手を軽くからかう、遊び心のある会話。明瞭に話す。"},
}


def tune(settings) -> dict:
    """Setting words -> values for the worker. An unknown word means normal, so a damaged state
    file cannot stop the voice."""
    s = settings if isinstance(settings, dict) else {}
    return dict(STYLES.get(str(s.get("style")), {}), duration=SPEEDS.get(str(s.get("speed")), 1.0),
                semitones=PITCHES.get(str(s.get("pitch")), 0.0))


def speakable(text: str) -> str:
    """Only what should be read aloud. Intent: [..] and <..> are commands for the speech
    model, so text from a reply must not carry them."""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", str(text))
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"^\s*(?:[-*]|#{1,6}|\d+[.)])\s+", "", s)
    s = re.sub(r"[\[\]<>*`#|_]", " ", s)
    s = "".join(c for c in s if unicodedata.category(c) not in ("So", "Cs", "Cc", "Cf"))
    s = re.sub(r"\s+", " ", s).strip()[:MAX_TEXT]
    return s if any(c.isalnum() for c in s) else ""


class Voice:
    def __init__(self, cfg: dict, worker: str | None = None, retry_s: float = 30.0, settings=None):
        self.cfg = cfg
        self.worker = worker or os.path.join(HERE, "voice_worker.py")
        self.retry_s = retry_s
        self.settings = settings or (lambda: None)  # TASK-17: gives the present setting words
        self.lock = threading.Lock()  # one sentence at a time
        self.proc = None
        self.retry_at = 0.0
        self.closed = False
        self.failure = None  # type name only

    def _start(self):
        c = self.cfg
        env = dict(os.environ, PYTHONPATH=c["repo"], PYTHONUTF8="1", HF_HUB_OFFLINE="1",
                   HF_HOME=c.get("hf_home") or "")
        if not env["HF_HOME"]:
            del env["HF_HOME"]
        os.makedirs(os.path.dirname(c["log"]), exist_ok=True)
        with open(c["log"], "wb") as log:
            self.proc = subprocess.Popen(
                [c["python"], self.worker], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=log, cwd=c["repo"], env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if self.closed:
            raise ValueError("closed")
        if self._ask(c, 180).get("ready") is not True:
            raise ValueError("not ready")

    def _ask(self, obj: dict, timeout_s: float) -> dict:
        """Send one line and read one header line. A stuck worker is killed, which ends the read."""
        p = self.proc
        timer = threading.Timer(timeout_s, p.kill)
        timer.daemon = True
        timer.start()
        try:
            p.stdin.write(json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n")
            p.stdin.flush()
            head = json.loads(p.stdout.readline(4096))
            n = int(head.get("size", 0))
            if not 0 <= n <= MAX_WAV:
                raise ValueError("bad size")
            head["data"] = p.stdout.read(n) if n else b""
            if len(head["data"]) != n:
                raise ValueError("short data")
            return head
        finally:
            timer.cancel()

    def make(self, text: str) -> bytes:
        """WAV bytes, or b"" when no voice could be made."""
        with self.lock:
            if self.closed or time.monotonic() < self.retry_at:
                return b""
            try:
                if self.proc is None:
                    self._start()
                data = self._ask(dict(tune(self.settings()), text=text), 60)["data"]
                return data if data.startswith(b"RIFF") else b""
            except (OSError, ValueError, KeyError) as e:
                self.failure = type(e).__name__
                self.retry_at = time.monotonic() + self.retry_s
                self._kill()
                return b""

    def warm(self) -> None:
        """Load the model in the background so the first reply does not wait for it."""
        threading.Thread(target=self.make, args=("うん、わかった。",), daemon=True).start()

    def _kill(self) -> None:
        p, self.proc = self.proc, None
        if p is None:
            return
        p.kill()
        p.wait(10)
        for f in (p.stdin, p.stdout):
            try:
                f.close()
            except OSError as e:
                self.failure = type(e).__name__

    def stop(self) -> None:
        self.closed = True
        p = self.proc
        if p is not None:
            p.kill()  # ends a read in progress, so the lock is released
        with self.lock:
            self._kill()

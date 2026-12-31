"""hearing.py - TASK-32: turns the user's speech into text with a local worker process.

Intent: the speech library lives in its own Python environment, so it is run the same way as
the voice (voice.py). The sound stays in memory and is never written to a file.
"""
from __future__ import annotations

import base64
import os
import time

from voice import HERE, Voice

MAX_PCM = 1_000_000  # about 31 seconds of 16 kHz 16 bit mono


class Ears(Voice):
    def __init__(self, cfg: dict, worker: str | None = None, retry_s: float = 30.0):
        super().__init__(cfg, worker or os.path.join(HERE, "stt_worker.py"), retry_s)

    def hear(self, pcm: bytes):
        """The words, "" when nothing was said, or None when it could not be done."""
        with self.lock:
            if self.closed or time.monotonic() < self.retry_at:
                return None
            try:
                if self.proc is None:
                    self._start()
                got = self._ask({"pcm": base64.b64encode(pcm).decode("ascii")}, 60)
                return None if got.get("error") else got["data"].decode("utf-8").strip()
            except (OSError, ValueError, KeyError) as e:
                self.failure = type(e).__name__
                self.retry_at = time.monotonic() + self.retry_s
                self._kill()
                return None

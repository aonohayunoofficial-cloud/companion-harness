"""stt_worker.py - TASK-32: runs inside the speech-to-text environment, started by hearing.py.

Input: one JSON line of settings, then one JSON line per utterance (16 kHz 16 bit mono, base64).
Output: one JSON header line, followed by "size" bytes of UTF-8 text. It ends when stdin closes.
"""
import base64
import json
import os
import sys

# Libraries may print. Keep the real stdout for the protocol and send prints to the log.
OUT = os.fdopen(os.dup(1), "wb")
os.dup2(2, 1)


# TASK-32: short questions were heard as other common phrases, so the model gets examples.
HINT = "配信中の会話です。コメント来てる？コメント読んで。リスナーさん、何て言ってる？今何時？よし、回復しよう。敵が来てる。ちょっと休憩しよう。この動画、あとで編集しよう。"


def reply(head, data=b""):
    OUT.write(json.dumps(dict(head, size=len(data))).encode("ascii") + b"\n" + data)
    OUT.flush()


def main():
    cfg = json.loads(sys.stdin.buffer.readline())
    import numpy as np
    from faster_whisper import WhisperModel
    model = WhisperModel(cfg["model"], device="cpu", compute_type="int8",
                         cpu_threads=int(cfg.get("threads", 8)))

    def hear(pcm, vad=True):
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
        found = model.transcribe(audio, language="ja", beam_size=5, condition_on_previous_text=False,
                                 vad_filter=vad, initial_prompt=HINT)[0]  # vad: silence and noise give no text
        return "".join(s.text for s in found).strip()

    for vad in (False, True):  # the first call is slow
        hear(bytes(32000), vad)
    reply({"ready": True})
    for line in sys.stdin.buffer:
        try:
            data = hear(base64.b64decode(json.loads(line)["pcm"])).encode("utf-8")
        except Exception as e:  # one bad utterance must not end the hearing
            print("failed:", type(e).__name__, file=sys.stderr, flush=True)
            reply({"error": type(e).__name__})
            continue
        reply({}, data)


if __name__ == "__main__":
    main()

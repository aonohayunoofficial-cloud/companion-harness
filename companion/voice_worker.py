"""voice_worker.py - TASK-17: runs inside the Irodori-TTS environment, started by voice.py.

Input: one JSON line of settings, then one JSON line per sentence.
Output: one JSON header line, followed by "size" bytes of WAV. It ends when stdin closes.
"""
import io
import json
import os
import sys
import wave

# Libraries may print. Keep the real stdout for the protocol and send prints to the log.
OUT = os.fdopen(os.dup(1), "wb")
os.dup2(2, 1)


def reply(head, data=b""):
    OUT.write(json.dumps(dict(head, size=len(data))).encode("ascii") + b"\n" + data)
    OUT.flush()


def main():
    cfg = json.loads(sys.stdin.buffer.readline())
    from irodori_tts.inference_runtime import (
        InferenceRuntime, RuntimeKey, SamplingRequest, download_hf_checkpoint)
    rt = InferenceRuntime.from_key(RuntimeKey(
        checkpoint=str(download_hf_checkpoint(cfg["model"])), model_device="cpu",
        codec_device="cpu", model_precision="fp32", codec_precision="fp32"))

    def make(text):
        r = rt.synthesize(SamplingRequest(
            text="[%s]%s" % (cfg["tag"], text), ref_wav=cfg["ref"],
            style_caption=cfg["style"], seed=1234))
        a = r.audio.detach().cpu().float().clamp(-1, 1).reshape(-1)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(int(r.sample_rate))
            w.writeframes((a * 32767).short().numpy().tobytes())
        return buf.getvalue()

    reply({"ready": True})
    for line in sys.stdin.buffer:
        try:
            data = make(json.loads(line)["text"])
        except Exception as e:  # one bad sentence must not end the voice
            print("failed:", type(e).__name__, file=sys.stderr, flush=True)
            reply({"error": type(e).__name__})
            continue
        reply({}, data)


if __name__ == "__main__":
    main()

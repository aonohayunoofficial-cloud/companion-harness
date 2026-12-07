# batch_cosyvoice.py — §1 の10本を CosyVoice(B) で一括生成する
# 呼び出し: powershell -ExecutionPolicy Bypass -File A:\workspace\make-audition.ps1
#           （このファイルは make-audition.ps1 が %TEMP% に書き出して実行する）
# 出力: A:\workspace\voices\B_01.wav ... B_10.wav
import os, sys, json, time, traceback, logging

outdir, model_dir = sys.argv[1], sys.argv[2]
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
for n in ("transformers", "modelscope", "urllib3", "matplotlib", "cosyvoice"):
    logging.getLogger(n).setLevel(logging.ERROR)

root = r"A:\workspace\tools\CosyVoice"
sys.path.insert(0, os.path.join(root, "third_party", "Matcha-TTS"))
sys.path.insert(0, root)
os.chdir(root)

import builtins
_p = builtins.print
def quiet(*a, **kw):
    s = " ".join(str(x) for x in a)
    if s.startswith("min value is") or s.startswith("max value is"):
        return
    _p(*a, **kw)
builtins.print = quiet

import torch, torchaudio
from cosyvoice.cli.cosyvoice import CosyVoice3

TEXTS = [
    "ちょっと準備するね",
    "プロンプト、これで合ってる？",
    "まず構図から",
    "線、引いてくね",
    "色を載せてる",
    "髪の色むずかしいな",
    "仕上げに入るね",
    "1枚できた",
    "わわっ、見られてる…！",
    "あ、ここで詰まった",
]
PREFIX = "You are a helpful assistant.<|endofprompt|>"
REF = os.path.join(root, "asset", "cross_lingual_prompt.wav")

t0 = time.time()
m = CosyVoice3(model_dir=model_dir, fp16=False)
fe = m.frontend
print("load %.1fs text_frontend=%r" % (time.time() - t0, getattr(fe, "text_frontend", "")), flush=True)

ok, fail = [], []
for i, body in enumerate(TEXTS, 1):
    dst = os.path.join(outdir, "B_%02d.wav" % i)
    # 短い文は mel が足りず落ちることがあるので、2回繰り返して長さを確保する
    for attempt, text in ((1, PREFIX + body), (2, PREFIX + body + "。" + body)):
        try:
            t = time.time()
            chunks = [o["tts_speech"].detach().cpu()
                      for o in m.inference_cross_lingual(text, REF, stream=False)]
            wav = torch.cat(chunks, dim=1).float()
            if wav.shape[1] / m.sample_rate < 0.30:
                raise RuntimeError("too short %.2fs" % (wav.shape[1] / m.sample_rate))
            torchaudio.save(dst, wav, m.sample_rate)
            ok.append((i, round(wav.shape[1] / m.sample_rate, 2), round(time.time() - t, 1), attempt))
            print("B_%02d %.2fs (%.1fs, try%d) %s" % (i, wav.shape[1] / m.sample_rate,
                                                     time.time() - t, attempt, body), flush=True)
            break
        except Exception as e:
            if attempt == 2:
                fail.append((i, repr(e)))
                print("B_%02d FAIL %r" % (i, e), flush=True)

print("done ok=%d fail=%d total=%.0fs" % (len(ok), len(fail), time.time() - t0), flush=True)
sys.exit(0 if not fail else 2)

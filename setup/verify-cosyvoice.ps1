# verify-cosyvoice.ps1 — 公式 example.py と同じ書式で鳴らす（v17・決定版）
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\verify-cosyvoice.ps1
#
# 決定的な発見（上流 example.py の実物）:
#   cosyvoice.inference_cross_lingual(
#       'You are a helpful assistant.<|endofprompt|>レキシ テキ セカイ ニ オイ テ ワ、...'
#       , prompt_wav)
#   → **本文の前に "You are a helpful assistant.<|endofprompt|>" を付ける**のが公式の書式。
#   CosyVoice3LM.inference の `assert 151646 in text` は、この接頭辞がある前提。
#   これが無いと assert がジェネレータ起動時に落ち、tts() の別スレッド内で
#   無音死し、llm_end_dict が立たず while True で永久待機＝tokens=0 / chunks=0。
$ErrorActionPreference = 'Stop'

$Root    = 'A:\workspace\tools\CosyVoice'
$EnvPy   = 'C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe'
$ModelDir= Join-Path $Root 'pretrained_models\Fun-CosyVoice3-0.5B'
$OutWav  = 'A:\workspace\voices\cosy_test_01.wav'
$ProbePy = Join-Path $env:TEMP 'cosy_probe.py'
$ResJson = Join-Path $env:TEMP 'cosy_probe_result.json'
$ErrTxt  = Join-Path $env:TEMP 'cosy_probe.err.txt'

function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  python   : " + $EnvPy)
W ("  モデル   : " + $ModelDir)
W ("  出力WAV  : " + $OutWav)
W ("  結果JSON : " + $ResJson)
if (-not (Test-Path $EnvPy))    { W "[NG] python がありません" Red; exit 1 }
if (-not (Test-Path $ModelDir)) { W "[NG] モデルがありません" Red; exit 1 }

W '' ; W '=== 2. 実行（公式書式 / 150秒で強制終了） ===' Cyan
W ''

$py = @'
import os, sys, json, time, traceback, threading, logging
out, model_dir, res = sys.argv[1], sys.argv[2], sys.argv[3]

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
for n in ("transformers","modelscope","urllib3","matplotlib","cosyvoice"):
    logging.getLogger(n).setLevel(logging.ERROR)

root = r"A:\workspace\tools\CosyVoice"
sys.path.insert(0, os.path.join(root, "third_party", "Matcha-TTS"))
sys.path.insert(0, root)
os.chdir(root)

T0 = time.time()
def ts():
    return "%02d:%02d" % divmod(int(time.time() - T0), 60)
def say(m):
    print("[%s] %s" % (ts(), m), flush=True)

import builtins
_p = builtins.print
def quiet(*a, **kw):
    s = " ".join(str(x) for x in a)
    if s.startswith("min value is") or s.startswith("max value is"):
        return
    _p(*a, **kw)
builtins.print = quiet

info = {"ok": False, "diag": {}, "tokens": 0}
def dump():
    with open(res, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)

LIMIT = 150
def watchdog():
    time.sleep(LIMIT)
    say("!! %d 秒超過で打ち切り" % LIMIT)
    info["error"] = "timeout %ds" % LIMIT
    dump(); os._exit(9)
threading.Thread(target=watchdog, daemon=True).start()

import torch, torchaudio
say("import 完了")
from cosyvoice.cli.cosyvoice import CosyVoice3

m = CosyVoice3(model_dir=model_dir, fp16=False)
say("読込完了 sr=%d text_frontend=%r" % (m.sample_rate, getattr(m.frontend, "text_frontend", "")))
fe = m.frontend

# ============ 公式書式の候補を作り、151646 を含む物を採用 ============
PREFIX = "You are a helpful assistant.<|endofprompt|>"
body_ja = "こんにちは。今日はいい天気ですね。少しだけ話してみます。"
body_zh = "你好，今天天气不错，我们来聊一会儿吧。"

cands = [
    ("ja_prefix", PREFIX + body_ja),
    ("zh_prefix", PREFIX + body_zh),
    ("ja_append", body_ja + "<|endofprompt|>"),
]
chosen = None
for name, txt in cands:
    try:
        ids = fe.tokenizer.encode(txt, allowed_special="all")
        ids = ids if isinstance(ids, list) else list(ids)
        has = 151646 in ids
        say("候補 %-9s : %d トークン / 151646=%s / 末尾=%s" % (name, len(ids), has, ids[:6]))
        if has and chosen is None:
            chosen = (name, txt)
    except Exception as e:
        say("候補 %-9s : encode 失敗 %r" % (name, e))

if chosen is None:
    say("[NG] どの候補にも 151646 が入りません。トークナイザの特殊トークン登録を確認します。")
    try:
        say("special_tokens 一覧の一部: %s" % [t for t in fe.tokenizer.special_tokens_map.items()][:8])
    except Exception:
        pass
    info["error"] = "151646 not produced by tokenizer"
    dump(); sys.exit(5)

name, text = chosen
info["diag"]["chosen"] = name
info["diag"]["text"] = text
say("採用: %s" % name)

# ============ LLM をメインスレッドで直接回す ============
mi = fe.frontend_cross_lingual(text, os.path.join(root, "asset", "cross_lingual_prompt.wav"), m.sample_rate, "")
say("frontend OK keys=%s" % sorted(mi.keys()))
tid = mi["text"][0].tolist()
info["diag"]["text_len"] = len(tid)
info["diag"]["has151646"] = 151646 in tid
say("frontend text %d トークン / 151646=%s" % (len(tid), 151646 in tid))

def run_llm(mi, cap=400):
    dev = m.model.device
    kw = {}
    kw["text"] = mi["text"].to(dev)
    kw["text_len"] = torch.tensor([kw["text"].shape[1]], dtype=torch.int32).to(dev)
    kw["prompt_text"] = mi.get("prompt_text", torch.zeros(1, 0, dtype=torch.int32)).to(dev)
    kw["prompt_text_len"] = torch.tensor([kw["prompt_text"].shape[1]], dtype=torch.int32).to(dev)
    pst = mi.get("llm_prompt_speech_token")
    if pst is None:
        pst = torch.zeros(1, 0, dtype=torch.int32)
    kw["prompt_speech_token"] = pst.to(dev)
    kw["prompt_speech_token_len"] = torch.tensor([kw["prompt_speech_token"].shape[1]], dtype=torch.int32).to(dev)
    kw["embedding"] = mi["llm_embedding"].to(dev)
    got = []
    t = time.time()
    for i, tk in enumerate(m.model.llm.inference(sampling=m.model.llm.sampling, uuid="probe", **kw)):
        if not got:
            info["first_token_s"] = round(time.time() - t, 2)
            say("LLM 1個目まで %.2f 秒 / id=%s" % (info["first_token_s"], int(tk)))
        got.append(int(tk))
        if (i + 1) % 10 == 0:
            say("LLM %d 個 (%.1f 秒)" % (i + 1, time.time() - t))
        if len(got) >= cap:
            say("上限 %d で打ち切り" % cap)
            break
    info["llm_sec"] = round(time.time() - t, 1)
    return got

try:
    toks = run_llm(mi)
    info["tokens"] = len(toks)
    say("LLM 完了 %d トークン / %.1f 秒" % (len(toks), info["llm_sec"]))
    if len(toks) <= 2:
        say("[注意] トークンが2個以下。テキストが短すぎる可能性（本文を長くする）")
except Exception as e:
    info["error"] = repr(e)
    info["trace"] = traceback.format_exc()
    say("LLM で例外: %r" % (e,)); _p("", flush=True); _p(traceback.format_exc())
    dump(); sys.exit(4)

# ============ 本番（ラッパ・非ストリーム）で WAV ============
chunks = []
orig_t2w = m.model.token2wav
def t2w(*a, **kw):
    s = orig_t2w(*a, **kw)
    chunks.append(s.detach().cpu())   # CUDA のまま保持すると保存時に numpy 変換で落ちる
    return s
m.model.token2wav = t2w
t = time.time()
try:
    for _o in m.inference_cross_lingual(text, os.path.join(root, "asset", "cross_lingual_prompt.wav"), stream=False):
        sp = _o.get("tts_speech")
        if sp is not None:
            sp = sp.detach().cpu()
            if not chunks:
                chunks.append(sp)
    say("tts 完了 chunks=%d (%.1f 秒)" % (len(chunks), time.time() - t))
except Exception as e:
    info["error"] = repr(e)
    info["trace"] = traceback.format_exc()
    say("tts で例外: %r" % (e,)); _p("", flush=True); _p(traceback.format_exc())

if chunks:
    wav = torch.cat(chunks, dim=1).detach().cpu().float()
    torchaudio.save(out, wav, m.sample_rate)
    info.update(ok=True, seconds=round(float(wav.shape[1]) / m.sample_rate, 2),
                peak=round(float(wav.abs().max()), 4))
    say("保存 %.2f 秒 / peak %.3f" % (info["seconds"], info["peak"]))

dump()
print("PROBE_DONE ok=%s" % info["ok"], flush=True)
sys.exit(0 if info["ok"] else 2)
'@
Set-Content -Path $ProbePy -Value $py -Encoding UTF8
if (Test-Path $ResJson) { Remove-Item $ResJson -Force }
if (Test-Path $OutWav)  { Remove-Item $OutWav -Force }

Push-Location $Root
try {
  $ErrorActionPreference = 'Continue'
  & $EnvPy -u $ProbePy $OutWav $ModelDir $ResJson 2> $ErrTxt
  $code = $LASTEXITCODE
} finally {
  $ErrorActionPreference = 'Stop'
  Pop-Location
}

W '' ; W '=== 3. 結果 ===' Cyan
if (Test-Path $ResJson) {
  $info = Get-Content $ResJson -Raw -Encoding UTF8 | ConvertFrom-Json
  W ("  採用した書式 : " + $info.diag.chosen)
  W ("  text 長      : " + $info.diag.text_len + " / 151646 = " + $info.diag.has151646)
  W ("  LLM 1個目    : " + $info.first_token_s + " 秒")
  W ("  LLM 総数     : " + $info.tokens + " 個 / " + $info.llm_sec + " 秒")
  W ("  秒数         : " + $info.seconds)
  W ("  peak         : " + $info.peak)
  if ($info.error) { W ("  error        : " + $info.error) Red }
  if ($info.trace) { W '  --- traceback ---' DarkGray
                     ($info.trace -split "`n") | Select-Object -Last 14 | ForEach-Object { W ("  | " + $_) DarkGray } }
} else {
  W '  結果JSONなし。標準エラー末尾:' Red
  Get-Content $ErrTxt -Tail 12 | ForEach-Object { W ("  | " + $_) DarkGray }
}
if (-not (Test-Path $OutWav)) {
  W '' ; W ("[NG] WAV なし (exit={0})。上の『結果』をそのまま貼ってください。" -f $code) Red
  exit 1
}
$w = Get-Item $OutWav
W '' ; W ("  WAV: {0}  ({1} KB)" -f $w.FullName, [math]::Round($w.Length/1KB,1)) Green
W '' ; W '  → 聴いて声が出ていれば CosyVoice 合格。' Green

Add-Content -Path 'A:\workspace\SETUP-LOG.md' -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  verify-cosyvoice.ps1 (v17)
- out: $OutWav ($([math]::Round($w.Length/1KB,1)) KB) / sec: $($info.seconds)
- chosen: $($info.diag.chosen) / tokens: $($info.tokens) / first: $($info.first_token_s)s
- exit: $code
"@
W "  記録: A:\workspace\SETUP-LOG.md" Gray

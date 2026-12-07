# setup-cosyvoice.ps1 -- CosyVoice 3 を「指定した場所」へ入れて、GPU とモデルまで確認する
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\setup-cosyvoice.ps1
[CmdletBinding()]
param(
  [string]$Root      = 'A:\workspace\tools\CosyVoice',
  [string]$Downloads = 'A:\workspace\downloads',
  [string]$Log       = 'A:\workspace\SETUP-LOG.md',
  [string]$EnvName   = 'cosyvoice',
  [string]$Models    = '',          # 既定: $Root\pretrained_models\Fun-CosyVoice3-0.5B
  [switch]$SkipModel
)
$ErrorActionPreference = 'Stop'
function W($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }
function GB($b) { [math]::Round($b / 1GB, 2) }

if (-not $Models) { $Models = Join-Path $Root 'pretrained_models\Fun-CosyVoice3-0.5B' }

W ''
W '== setup-cosyvoice.ps1 ==' Cyan
W ''
W 'リポジトリ（git clone 先）' Yellow
W "  $Root"
W 'モデル（snapshot_download 先）' Yellow
W "  $Models"
W 'Conda 環境（Python 3.10）' Yellow
W "  $EnvName  /  Miniconda: $(if ($env:CONDA_EXE) { Split-Path (Split-Path $env:CONDA_EXE) } else { Join-Path $env:USERPROFILE 'miniconda3' })"
W 'ログ' Yellow
W "  $Log"

foreach ($d in @($Downloads, (Split-Path $Log))) {
  if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
}

# --- 0. 容量。モデル 9.08GB は A:、conda 環境（torch cu121 等）約 8GB は C:
$aFree = GB (Get-PSDrive (Split-Path $Root -Qualifier).TrimEnd(':')).Free
$cFree = GB (Get-PSDrive C).Free
W ''
W ("A: 空き {0} GB（必要 約 12 GB: リポジトリ＋モデル 9.08GB）" -f $aFree) $(if ($aFree -lt 12) { 'Yellow' } else { 'Gray' })
W ("C: 空き {0} GB（必要 約 10 GB: Miniconda＋環境）" -f $cFree) $(if ($cFree -lt 10) { 'Yellow' } else { 'Gray' })
if ($aFree -lt 12 -or $cFree -lt 10) {
  W '[NG] 空きが不足しています。上の数字を見て、消してから再実行してください。' Red
  exit 1
}

# --- 1. git
$git = (Get-Command git.exe -ErrorAction SilentlyContinue).Source
if (-not $git) {
  W 'git がありません。winget で入れます...' Yellow
  $wg = (Get-Command winget.exe -ErrorAction SilentlyContinue).Source
  if (-not $wg) { W '[NG] winget もありません。Git for Windows を手動で入れてください: https://git-scm.com/download/win' Red; exit 1 }
  $ErrorActionPreference = 'Continue'
  & $wg install --id Git.Git -e --source winget --silent --accept-package-agreements --accept-source-agreements
  $ErrorActionPreference = 'Stop'
  $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
  $git = (Get-Command git.exe -ErrorAction SilentlyContinue).Source
  if (-not $git) { W '[NG] git の導入後に見つかりません。PowerShell を開き直して再実行してください。' Red; exit 1 }
}
W "git: $git" Green

# --- 2. clone（再実行時は submodule 更新だけ）
if (Test-Path (Join-Path $Root '.git')) {
  W "既に clone 済み: $Root → submodule を更新" Cyan
  & $git -C $Root submodule update --init --recursive
} else {
  if (-not (Test-Path $Root)) { New-Item -ItemType Directory -Force -Path $Root | Out-Null }
  W "clone: $Root" Cyan
  & $git clone --recursive https://github.com/FunAudioLLM/CosyVoice.git $Root
  if ($LASTEXITCODE -ne 0) { W "[NG] clone 失敗 (exit=$LASTEXITCODE)。ネットワークを確認して再実行してください。" Red; exit 1 }
}
W ("リポジトリ OK: {0}" -f (Test-Path (Join-Path $Root 'requirements.txt'))) Green

# --- 3. Miniconda
function Find-Conda {
  foreach ($p in @(
      (Join-Path $env:USERPROFILE 'miniconda3\Scripts\conda.exe'),
      (Join-Path $env:USERPROFILE 'anaconda3\Scripts\conda.exe'),
      'C:\ProgramData\miniconda3\Scripts\conda.exe',
      'C:\ProgramData\anaconda3\Scripts\conda.exe')) {
    if (Test-Path $p) { return $p }
  }
  $c = Get-Command conda.exe -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  if ($env:CONDA_EXE -and (Test-Path $env:CONDA_EXE)) { return $env:CONDA_EXE }
  return $null
}
$conda = Find-Conda
if (-not $conda) {
  $mName = 'Miniconda3-latest-Windows-x86_64.exe'
  $mExe  = Join-Path $Downloads $mName
  $mUrl  = "https://repo.anaconda.com/miniconda/$mName"
  if (-not (Test-Path $mExe)) {
    W "Miniconda を取得 → $mExe" Cyan
    $ErrorActionPreference = 'Continue'
    & curl.exe -sS -L --retry 3 -o $mExe $mUrl
    $ErrorActionPreference = 'Stop'
  }
  if (-not (Test-Path $mExe) -or (Get-Item $mExe).Length -lt 50MB) {
    W '[NG] Miniconda を取得できませんでした。手動で入れてください: https://docs.conda.io/en/latest/miniconda.html' Red
    exit 1
  }
  $mDir = Join-Path $env:USERPROFILE 'miniconda3'
  W "サイレント導入 → $mDir" Cyan
  $p = Start-Process -FilePath $mExe -ArgumentList '/S', "/D=$mDir" -PassThru
  $p.WaitForExit()
  $conda = Find-Conda
  if (-not $conda) { W '[NG] Miniconda の導入後に conda.exe が見つかりません。' Red; exit 1 }
}
W "conda: $conda" Green

# --- 4. 環境
# conda 24.9+ は既定チャネルの利用規約への同意を要求し、非対話だと CondaToSNonInteractiveError で止まる。
# 先に tos accept を流し、それでも駄目なら conda-forge のみで作る（規約同意が要らない）。
function Accept-CondaTos([string]$condaExe) {
  $chans = @(
    'https://repo.anaconda.com/pkgs/main',
    'https://repo.anaconda.com/pkgs/r',
    'https://repo.anaconda.com/pkgs/msys2'
  )
  foreach ($ch in $chans) {
    $out = & $condaExe tos accept --override-channels --channel $ch 2>&1
    $ok = ($LASTEXITCODE -eq 0) -or (($out -join ' ') -match 'already|accepted')
    W ("  tos {0} -> {1}" -f ($ch -replace 'https://repo.anaconda.com/pkgs/', ''), $(if ($ok) { 'ok' } else { 'skip' })) DarkGray
  }
}

$envs = (& $conda env list 2>&1) -join "`n"
if ($envs -notmatch "(^|\s)$EnvName(\s|$)") {
  W "環境を作成: $EnvName (python=3.10)" Cyan
  Accept-CondaTos $conda

  & $conda create -n $EnvName -y python=3.10
  $code = $LASTEXITCODE
  if ($code -ne 0) {
    W "既定チャネルで失敗 (exit=$code)。conda-forge のみで作り直します。" Yellow
    # 途中まで作られた環境を消してから、規約同意が不要なチャネルで作る
    & $conda env remove -n $EnvName -y 2>&1 | Out-Null
    & $conda create -n $EnvName -y python=3.10 --override-channels -c conda-forge
    $code = $LASTEXITCODE
  }
  if ($code -ne 0) {
    W "[NG] 環境作成に失敗 (exit=$code)" Red
    W '  手動で試す場合:'
    W "    & '$conda' tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main"
    W "    & '$conda' create -n $EnvName -y python=3.10 --override-channels -c conda-forge"
    exit 1
  }
} else {
  W "環境は既にあります: $EnvName" DarkGray
}

# 環境の python.exe を直接叩く（conda run を挟まない）。
# 注意: 関数の引数名に $Args を使うと PowerShell の自動変数と衝突し、
#       引数が python に渡らず REPL が開いたまま止まる（2026-12-06 02:40 の実害）。
function Resolve-EnvPy([string]$condaExe, [string]$name) {
  $root = Split-Path (Split-Path $condaExe -Parent) -Parent
  $cand = Join-Path $root "envs\$name\python.exe"
  if (Test-Path $cand) { return $cand }
  $alt = Join-Path $env:USERPROFILE "miniconda3\envs\$name\python.exe"
  if (Test-Path $alt) { return $alt }
  $out = (& $condaExe run -n $name python -c "import sys;print(sys.executable)" 2>&1)
  foreach ($ln in $out) { if ($ln -match 'python\.exe$' -and (Test-Path $ln.Trim())) { return $ln.Trim() } }
  return $null
}
$EnvPy = Resolve-EnvPy $conda $EnvName
if (-not $EnvPy) { W "[NG] 環境 $EnvName の python.exe が見つかりません。" Red; exit 1 }
W "env python: $EnvPy" Green

# --- 5. pip
# openai-whisper 20231117 の setup.py は先頭で `import pkg_resources` する。
# setuptools 81 以降は pkg_resources を同梱しないため、build isolation 下で
#   ModuleNotFoundError: No module named 'pkg_resources'
#   → ERROR: Failed to build 'openai-whisper' when getting requirements to build wheel
# になる。よって「setuptools<81 を入れる」＋「--no-build-isolation」で入れる。
# pyworld は「学習用だから不要」ではない。cosyvoice/dataset/processor.py が
# モジュール先頭で import pyworld し、モデルYAML の hyperpyyaml 解決時に
# pydoc が cosyvoice.dataset.processor を読み込むため、推論でも必須。
# ただし PyPI に cp310-win_amd64 のホイールがある（0.3.4 / 0.3.5）ので MSVC は不要。
$ErrorActionPreference = 'Continue'
$req  = Join-Path $Root 'requirements.txt'
$req2 = Join-Path $env:TEMP 'cosy_requirements_nobuild.txt'

W 'ビルド用の下ごしらえ（setuptools<81 / wheel）...' Cyan
& $EnvPy -m pip install --upgrade pip wheel
& $EnvPy -m pip install "setuptools<81"
W ("setuptools: " + ((& $EnvPy -c "import setuptools;print(setuptools.__version__)") -join '')) Green

# openai-whisper と pyworld を外した requirements を作る（この2つだけ別扱い）
Get-Content $req | Where-Object { $_ -notmatch '^\s*openai-whisper' } |
  Set-Content -Encoding ASCII $req2

W 'pip install（torch cu121 を含むため 10〜25分）...' Cyan
& $EnvPy -m pip install --prefer-binary -r $req2
$code = $LASTEXITCODE
if ($code -ne 0) {
  W "1回目失敗 (exit=$code)。ビルド系を諦めて再試行します。" Yellow
  Get-Content $req2 | Where-Object { $_ -notmatch '^\s*(grpcio-tools|pyarrow|deepspeed|tensorboard)' } |
    Set-Content -Encoding ASCII $req2
  & $EnvPy -m pip install --prefer-binary -r $req2
  $code = $LASTEXITCODE
}

if ($code -eq 0) {
  # whisper（CosyVoice が frontend.py で import whisper するため必須）
  W 'pyworld（cp310 ホイールあり・推論でも必須）...' Cyan
  & $EnvPy -m pip install --prefer-binary "pyworld==0.3.4"
  if ($LASTEXITCODE -ne 0) { & $EnvPy -m pip install --prefer-binary "pyworld==0.3.5" }
  & $EnvPy -c "import pyworld as pw;print('pyworld ok', all(hasattr(pw,n) for n in ('harvest','dio','stonemask')))"
  W 'openai-whisper を --no-build-isolation で導入...' Cyan
  & $EnvPy -m pip install --no-build-isolation --no-deps "openai-whisper==20231117"
  if ($LASTEXITCODE -ne 0) {
    W '  失敗。setuptools を 69.5.1 に下げて再試行...' Yellow
    & $EnvPy -m pip install "setuptools==69.5.1"
    & $EnvPy -m pip install --no-build-isolation --no-deps "openai-whisper==20231117"
  }
  if ($LASTEXITCODE -ne 0) {
    W '  失敗。GitHub から直接（--no-build-isolation）...' Yellow
    & $EnvPy -m pip install --no-build-isolation --no-deps "git+https://github.com/openai/whisper.git@v20231117"
  }
  # whisper の依存（tiktoken など）は通常ホイールで入る
  & $EnvPy -m pip install --prefer-binary tiktoken more-itertools tqdm
  $code = $LASTEXITCODE
}
$ErrorActionPreference = 'Stop'

if ($code -ne 0) {
  W "[NG] pip が失敗しました (exit=$code)。切り分け用に次を実行してください:" Red
  W "  & '$EnvPy' -m pip install -r $req2"
  W "  & '$EnvPy' -m pip install --no-build-isolation --no-deps openai-whisper==20231117"
  W '  詰まったパッケージ名とエラー文（ERROR: の行）だけ貼ってください。'
  exit 1
}

# 必須 import の確認（whisper は frontend.py が import するので落とせない）
W 'import 確認:' Cyan
& $EnvPy -c "import whisper;print('whisper', whisper.__version__ if hasattr(whisper,'__version__') else 'ok');print('log_mel', hasattr(whisper,'log_mel_spectrogram'))"
& $EnvPy -c "import torch,torchaudio,onnxruntime,transformers,gradio,modelscope,hyperpyyaml,conformer,librosa,soundfile,diffusers,lightning,hydra,omegaconf,x_transformers,inflect,wetext;print('deps ok')"
if ($LASTEXITCODE -ne 0) {
  W '[NG] import に失敗したものがあります。上のトレースの最終行を貼ってください。' Red
  exit 1
}
W 'pip OK' Green

# --- 6. GPU と依存の確認
W ''
W '確認:' Cyan
& $EnvPy -c "import torch;print('torch',torch.__version__,'cuda',torch.version.cuda,'available',torch.cuda.is_available());print('gpu',torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none')"
& $EnvPy -c "import torchaudio, onnxruntime, transformers, gradio, modelscope;print('deps ok')"

# --- 7. モデル（9.08GB）
$modelOK = $false
if (-not $SkipModel) {
  $need = @('llm.pt','flow.pt','hift.pt','campplus.onnx')
  $have = @($need | Where-Object { Test-Path (Join-Path $Models $_) })
  if ($have.Count -eq $need.Count) {
    W "モデルは既にあります: $Models" DarkGray
    $modelOK = $true
  } else {
    New-Item -ItemType Directory -Force -Path $Models | Out-Null
    $py = Join-Path $env:TEMP 'cv_dl.py'
    @'
import sys
local = sys.argv[1]
repo = 'FunAudioLLM/Fun-CosyVoice3-0.5B-2512'
try:
    from modelscope import snapshot_download
    snapshot_download(repo, local_dir=local)
    print('MODEL_OK modelscope')
except Exception as e:
    print('modelscope failed:', e)
    from huggingface_hub import snapshot_download as hf
    hf(repo_id=repo, local_dir=local)
    print('MODEL_OK huggingface')
'@ | Set-Content -Encoding UTF8 $py
    W "モデル取得（9.08GB・10〜30分）→ $Models" Cyan
    $ErrorActionPreference = 'Continue'
    & $EnvPy $py $Models
    $ErrorActionPreference = 'Stop'
    $have = @($need | Where-Object { Test-Path (Join-Path $Models $_) })
    $modelOK = ($have.Count -eq $need.Count)
    if (-not $modelOK) {
      W "[NG] 必須ファイルが揃っていません（$($have.Count)/$($need.Count)）: $($need -join ', ')" Red
      W "  保存先: $Models"
      W '  再実行すると続きから取り直します。'
    }
  }
}
if ($modelOK) {
  $sz = (Get-ChildItem $Models -Recurse -File | Measure-Object Length -Sum).Sum
  W ("モデル OK: {0} GB / {1}" -f (GB $sz), $Models) Green
}

# --- 8. 起動コマンド（リポジトリの README から実物を引く。推測で書かない）
$startLines = @()
$rd = Join-Path $Root 'README.md'
if (Test-Path $rd) {
  $startLines = @(Select-String -Path $rd -Pattern 'webui\.py|--model_dir' -SimpleMatch:$false |
                  Select-Object -First 4 | ForEach-Object { $_.Line.Trim() })
}

# --- 9. 記録
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm'
$block = @()
$block += ""
$block += "## $stamp CosyVoice 導入"
$block += ""
$block += "- **リポジトリ: $Root**"
$block += "- **モデル: $Models**（Fun-CosyVoice3-0.5B-2512 / 9.08GB）"
$block += "- **Conda 環境: $EnvName (python 3.10)** / conda: $conda"
$block += "- git: $git"
$block += "- モデル取得: $modelOK"
$block += "- 参照音声: A:\workspace\refaudio\（5秒以上・1人・雑音なし）"
if ($startLines.Count -gt 0) { $block += ("- README の起動例: " + ($startLines -join ' / ')) }
Add-Content -Path $Log -Value $block -Encoding UTF8

W ''
W '== 完了 ==' Cyan
if ($startLines.Count -gt 0) {
  W ''
  W 'README に書かれている起動例:' Yellow
  $startLines | ForEach-Object { W "  $_" }
}
W ''
W 'PASTE START' Yellow
W ("CosyVoice repo {0}" -f (Test-Path (Join-Path $Root 'requirements.txt')))
W ("model {0} / {1}" -f $modelOK, $Models)
W ("conda env {0} / {1}" -f $EnvName, $conda)
W ("A:空き {0} GB / C:空き {1} GB" -f $aFree, $cFree)
W 'PASTE END' Yellow

# fix-pyworld.ps1 — CosyVoice の pyworld 欠落を直し、そのまま推論検証まで走らせる
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\fix-pyworld.ps1
#
# なぜ必要か:
#   cosyvoice/dataset/processor.py は先頭で `import pyworld as pw` する。
#   モデルYAML（cosyvoice3.yaml）の hyperpyyaml 解決時に pydoc が
#   cosyvoice.dataset.processor を import するため、推論だけでも pyworld が要る。
#   PyPI には pyworld の cp310-win_amd64 ホイールがあるので MSVC は不要。
$ErrorActionPreference = 'Stop'

$EnvPy  = 'C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe'
$Verify = 'A:\workspace\verify-cosyvoice.ps1'

function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

W '' ; W '=== 置き場所 ===' Cyan
W ("  python : " + $EnvPy)
W ("  検証   : " + $Verify)
W ("  環境   : cosyvoice (Python 3.10) / site-packages : C:\Users\AgentUser\miniconda3\envs\cosyvoice\Lib\site-packages")

if (-not (Test-Path $EnvPy)) { W "[NG] python がありません: $EnvPy" Red; exit 1 }

W '' ; W '=== 1. pyworld を入れる（ホイール優先・ビルドしない） ===' Cyan
$ErrorActionPreference = 'Continue'
& $EnvPy -m pip install --prefer-binary --only-binary=:all: "pyworld==0.3.4" 1> (Join-Path $env:TEMP 'pyworld.out.txt') 2> (Join-Path $env:TEMP 'pyworld.err.txt')
$code = $LASTEXITCODE
if ($code -ne 0) {
  W '  0.3.4 のホイールで失敗。0.3.5 を試します...' Yellow
  & $EnvPy -m pip install --prefer-binary --only-binary=:all: "pyworld==0.3.5" 1> (Join-Path $env:TEMP 'pyworld.out.txt') 2> (Join-Path $env:TEMP 'pyworld.err.txt')
  $code = $LASTEXITCODE
}
if ($code -ne 0) {
  W '  --only-binary で駄目。通常インストール（sdist ビルド）を試します...' Yellow
  & $EnvPy -m pip install --prefer-binary "pyworld" 1> (Join-Path $env:TEMP 'pyworld.out.txt') 2> (Join-Path $env:TEMP 'pyworld.err.txt')
  $code = $LASTEXITCODE
}
$ErrorActionPreference = 'Stop'

if ($code -ne 0) {
  W "[NG] pyworld の導入に失敗 (exit=$code)。次を貼ってください:" Red
  W ("  " + (Join-Path $env:TEMP 'pyworld.err.txt'))
  Get-Content (Join-Path $env:TEMP 'pyworld.err.txt') -Tail 15 | ForEach-Object { W ("  | " + $_) DarkGray }
  exit 1
}
W '  インストール OK' Green

W '' ; W '=== 2. import と関数の確認 ===' Cyan
& $EnvPy -c "import pyworld as pw; print('pyworld', pw.__version__ if hasattr(pw,'__version__') else '', [n for n in ('harvest','dio','stonemask') if hasattr(pw,n)])"
if ($LASTEXITCODE -ne 0) { W '[NG] import できません。' Red; exit 1 }

& $EnvPy -c "import sys; sys.path.insert(0,r'A:\workspace\tools\CosyVoice'); import cosyvoice.dataset.processor as pr; print('processor import OK')"
if ($LASTEXITCODE -ne 0) { W '[NG] cosyvoice.dataset.processor がまだ import できません。上のエラーを貼ってください。' Red; exit 1 }

W '' ; W '=== 3. そのまま推論検証へ ===' Cyan
& $Verify
exit $LASTEXITCODE

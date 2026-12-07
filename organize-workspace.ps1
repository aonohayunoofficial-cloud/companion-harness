# organize-workspace.ps1 — A:\workspace 直下に散らばったファイルを用途別のフォルダに移す
#   使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\organize-workspace.ps1 -DryRun
#           （まず -DryRun で確認 → 問題なければ -DryRun を外して実行）
#
#   -DryRun      … 移動せずに「どこへ行くか」だけ表示
#   -SkipDocs    … .md（仕様・議事録・TODO）は動かさない
#
# 移動先
#   setup\      … 一度きりの導入・検証スクリプト（setup-* / verify-* / fix-* / get-* / measure_* / inspect-*）
#   scripts\    … これから何度も使うスクリプト（voice_service / make-lines / listen-lines / make-audition …）
#   scripts\py\ … python 本体と、そこで開く html（tts_svc.py / make_lines.py / batch_cosyvoice.py / listen.html）
#   docs\       … 仕様・実装メモ・議事録・TODO（.md）
#   data\       … 入力データ（lines.json / audition_*.xlsx）
#   results\    … 計測結果（*.csv）
#   tools\ voices\ refaudio\ downloads\ … 既存のまま（触らない）
#
# 移動後、スクリプト内部の絶対パス既定値も書き換える（BOM 付き UTF-8 で保存し直す）
[CmdletBinding()]
param(
  [string]$Root = 'A:\workspace',
  [switch]$DryRun,
  [switch]$SkipDocs
)
$ErrorActionPreference = 'Stop'
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

$Dirs = @('scripts', 'scripts\py', 'docs', 'data', 'results', 'setup')
W '' ; W '=== 0. 作るフォルダ ===' Cyan
foreach ($d in $Dirs) {
  $p = Join-Path $Root $d
  if (Test-Path $p) { W ("  ある  " + $p) DarkGray }
  else { W ("  作る  " + $p) Green; if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $p | Out-Null } }
}

# ---- 振り分け表 ----
$plan = @()
$mapSetup = @('setup-*.ps1','verify-*.ps1','fix-*.ps1','get-*.ps1','GET-*.ps1','inspect-*.ps1','measure_*.ps1','record-setup.ps1','go-webui-ja.bat')
$mapScripts = @('voice_service.ps1','make-lines.ps1','listen-lines.ps1','make-audition.ps1','make-audition-gptsovits.ps1','probe-aivis.ps1','make-refaudio.ps1','START-UI.bat')
$mapPy = @('tts_svc.py','make_lines.py','batch_cosyvoice.py','listen.html')

foreach ($pat in $mapSetup) {
  Get-ChildItem -Path $Root -Filter $pat -File -ErrorAction SilentlyContinue | ForEach-Object {
    $plan += [pscustomobject]@{ Src = $_.Name; Dst = 'setup'; Size = $_.Length }
  }
}
foreach ($n in $mapScripts) {
  $p = Join-Path $Root $n
  if (Test-Path $p) { $plan += [pscustomobject]@{ Src = $n; Dst = 'scripts'; Size = (Get-Item $p).Length } }
}
foreach ($n in $mapPy) {
  $p = Join-Path $Root $n
  if (Test-Path $p) { $plan += [pscustomobject]@{ Src = $n; Dst = 'scripts\py'; Size = (Get-Item $p).Length } }
}
Get-ChildItem -Path $Root -Filter '*.json' -File -ErrorAction SilentlyContinue | ForEach-Object {
  $plan += [pscustomobject]@{ Src = $_.Name; Dst = 'data'; Size = $_.Length }
}
Get-ChildItem -Path $Root -Filter '*.xlsx' -File -ErrorAction SilentlyContinue | ForEach-Object {
  $plan += [pscustomobject]@{ Src = $_.Name; Dst = 'data'; Size = $_.Length }
}
Get-ChildItem -Path $Root -Filter '*.csv' -File -ErrorAction SilentlyContinue | ForEach-Object {
  $plan += [pscustomobject]@{ Src = $_.Name; Dst = 'results'; Size = $_.Length }
}
if (-not $SkipDocs) {
  Get-ChildItem -Path $Root -Filter '*.md' -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne 'SETUP-LOG.md' -and $_.Name -ne 'README.md' } | ForEach-Object {
      $plan += [pscustomobject]@{ Src = $_.Name; Dst = 'docs'; Size = $_.Length }
    }
}

W '' ; W ("=== 1. 移動するもの " + $plan.Count + " 件 ===") Cyan
$plan | Sort-Object Dst, Src | ForEach-Object {
  W ("  {0,-10} <- {1,-42} {2,8} B" -f $_.Dst, $_.Src, $_.Size)
}

if ($DryRun) {
  W '' ; W '  -DryRun のため何も動かしていません。' Yellow
  W '  問題なければ -DryRun を外して再実行してください。'
  exit 0
}

# ---- 移動 ----
W '' ; W '=== 2. 移動 ===' Cyan
$done = @()
foreach ($it in $plan) {
  $src = Join-Path $Root $it.Src
  $dstDir = Join-Path $Root $it.Dst
  $dst = Join-Path $dstDir $it.Src
  if (-not (Test-Path $src)) { continue }
  if (Test-Path $dst) {
    $a = (Get-Item $src).Length; $b = (Get-Item $dst).Length
    if ($a -eq $b) { W ("  同じ内容が既にあるので削除: " + $it.Src) DarkGray; Remove-Item $src -Force; continue }
    $bak = $dst + '.old-' + (Get-Date -Format 'HHmmss')
    Move-Item $dst $bak -Force
    W ("  既存を退避: " + (Split-Path $bak -Leaf)) Yellow
  }
  Move-Item $src $dst -Force
  $done += $it.Src
  W ("  {0,-10} <- {1}" -f $it.Dst, $it.Src) Green
}

# ---- スクリプト内部のパス既定値を書き換える ----
W '' ; W '=== 3. スクリプト内の絶対パスを書き換え ===' Cyan
$pairs = @(
  @('A:\workspace\tts_svc.py',        'A:\workspace\scripts\py\tts_svc.py'),
  @('A:\workspace\make_lines.py',     'A:\workspace\scripts\py\make_lines.py'),
  @('A:\workspace\batch_cosyvoice.py','A:\workspace\scripts\py\batch_cosyvoice.py'),
  @('A:\workspace\lines.json',        'A:\workspace\data\lines.json'),
  @('A:\workspace\listen.html',       'A:\workspace\scripts\py\listen.html')
)
$targets = Get-ChildItem -Path (Join-Path $Root 'scripts') -Filter '*.ps1' -File -ErrorAction SilentlyContinue
foreach ($f in $targets) {
  $text = [IO.File]::ReadAllText($f.FullName, [Text.Encoding]::UTF8)
  $orig = $text
  foreach ($pr in $pairs) { $text = $text.Replace($pr[0], $pr[1]) }
  if ($text -ne $orig) {
    [IO.File]::WriteAllText($f.FullName, $text, (New-Object System.Text.UTF8Encoding $true))
    W ("  書換 " + $f.Name) Green
  } else {
    W ("  変更なし " + $f.Name) DarkGray
  }
}

# ---- 確認 ----
W '' ; W '=== 4. できあがり ===' Cyan
Get-ChildItem $Root -Directory | Sort-Object Name | ForEach-Object {
  $n = @(Get-ChildItem $_.FullName -File -ErrorAction SilentlyContinue).Count
  W ("  {0,-12} {1,3} ファイル" -f ($_.Name + '\'), $n)
}
W ''
W '  ルート直下に残ったファイル:' Gray
Get-ChildItem $Root -File | Sort-Object Name | ForEach-Object { W ("    " + $_.Name) }

Add-Content -Path (Join-Path $Root 'SETUP-LOG.md') -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  organize-workspace.ps1
- moved: $($done.Count) 件
- 移動先: setup\ scripts\ scripts\py\ docs\ data\ results\
"@
W ("  記録: " + (Join-Path $Root 'SETUP-LOG.md')) Gray

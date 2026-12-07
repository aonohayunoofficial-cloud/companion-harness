# listen-lines.ps1 — できた31本を通しで聴くためのローカル再生ページ（§1-K）
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\listen-lines.ps1
#         ... -Stop で止める
#
# 置き場所
#   ページ : A:\workspace\voices\lines\listen.html  （WAV と同じフォルダに置く）
#   台帳   : A:\workspace\voices\lines\manifest.csv
#   URL    : http://127.0.0.1:10103/listen.html
#   ログ   : A:\workspace\SETUP-LOG.md
[CmdletBinding()]
param(
  [string]$Dir     = 'A:\workspace\voices\lines',
  [string]$HtmlSrc = '',
  [string]$Python  = 'C:\Users\AgentUser\miniconda3\python.exe',
  [string]$AltPython='C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe',
  [int]$Port       = 10103,
  [string]$Log     = 'A:\workspace\SETUP-LOG.md',
  [switch]$Stop
)
$ErrorActionPreference = 'Stop'
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }
$Url = "http://127.0.0.1:$Port/listen.html"

if ($Stop) {
  Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*http.server*$Port*" } | ForEach-Object {
      W ("  http.server pid=" + $_.ProcessId + " を停止"); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  exit 0
}

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  ページ : " + (Join-Path $Dir 'listen.html'))
W ("  WAV    : " + $Dir)
W ("  台帳   : " + (Join-Path $Dir 'manifest.csv'))
W ("  URL    : " + $Url)
W ("  ログ   : " + $Log)

if (-not (Test-Path $Dir)) { W ("  [NG] ありません: " + $Dir + "  → 先に make-lines.ps1") Red; exit 1 }

# listen.html を探す: 明示指定 → 出力先に既にある → よくある置き場所 → 一番新しいもの
function Find-Html([string]$name) {
  if ($HtmlSrc -and (Test-Path $HtmlSrc)) { return (Resolve-Path $HtmlSrc).Path }
  $cand = @(
    (Join-Path $Dir 'listen.html'),
    (Join-Path $PSScriptRoot 'listen.html'),
    'A:\workspace\scripts\py\listen.html',
    'A:\workspace\downloads\listen.html',
    (Join-Path $env:USERPROFILE 'Downloads\listen.html'),
    (Join-Path $env:USERPROFILE 'Desktop\listen.html')
  )
  foreach ($c in $cand) { if ($c -and (Test-Path $c)) { return (Resolve-Path $c).Path } }
  $hit = Get-ChildItem -Path @('A:\workspace','A:\workspace\downloads',(Join-Path $env:USERPROFILE 'Downloads')) `
           -Filter 'listen*.html' -Recurse -ErrorAction SilentlyContinue -Depth 2 |
         Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if ($hit) { return $hit.FullName }
  return $null
}

$found = Find-Html 'listen.html'
if ($found) {
  if ($found -ne (Join-Path $Dir 'listen.html')) {
    Copy-Item $found (Join-Path $Dir 'listen.html') -Force
    W ("  listen.html を配置: " + $found + "  ->  " + $Dir) Green
  } else {
    W ("  listen.html は既に配置済み: " + $found) Green
  }
} else {
  W '  [注意] listen.html が見つかりません。ページは開けますが、先に置いてください。' Yellow
  W '         置き場所の候補: A:\workspace\ か A:\workspace\downloads\ か Downloads'
}

$wavs = @(Get-ChildItem $Dir -Filter '*.wav')
$man  = Join-Path $Dir 'manifest.csv'
W '' ; W '=== 2. 中身 ===' Cyan
W ("  WAV  " + $wavs.Count + " 本")
if (-not (Test-Path $man)) { W ("  [注意] manifest.csv がありません。ページは内蔵リストで動きます（波形・長さは出ません）") Yellow }
else { W ("  manifest  " + [math]::Round((Get-Item $man).Length/1KB,1) + " KB") }

if (-not (Test-Path $Python)) { if (Test-Path $AltPython) { $Python = $AltPython } else { W ("  [NG] python が見つかりません") Red; exit 1 } }

W '' ; W '=== 3. サーバ ===' Cyan
$o = Join-Path $env:TEMP 'listen_lines.out.txt'; $e = Join-Path $env:TEMP 'listen_lines.err.txt'
Start-Process -FilePath $Python -ArgumentList @('-m','http.server',"$Port",'--bind','127.0.0.1','--directory',$Dir) `
  -WindowStyle Hidden -RedirectStandardOutput $o -RedirectStandardError $e | Out-Null
$up = $false
for ($i = 0; $i -lt 25; $i++) { Start-Sleep -Milliseconds 300
  try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1',$Port); $c.Close(); $up = $true; break } catch {} }
if (-not $up) { W '[NG] 起動しません。ログ:' Red; if (Test-Path $e) { Get-Content $e -Tail 10 | % { W ("  ! " + $_) Red } }; exit 1 }
W ("  起動OK " + $Url) Green
Start-Process $Url | Out-Null

W '' ; W '=== 4. 聴き方 ===' Cyan
W '  Space 再生/停止 ／ N でNG ／ ↓↑ で次へ前へ ／ 行クリックでも再生'
W '  最後に「NGをコピー」→ チャットに貼る'
W '  止める : listen-lines.ps1 -Stop'

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  listen-lines.ps1
- url: $Url
- dir: $Dir ($($wavs.Count) wav)
"@
W ("  記録: " + $Log) Gray

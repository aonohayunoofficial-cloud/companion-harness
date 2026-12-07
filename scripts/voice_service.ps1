# voice_service.ps1 — 音声を「常駐」で使えるようにする（§1-F）
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\voice_service.ps1
#         ... -Restart   … サービスを作り直す（tts_svc.py を更新したとき）
#         ... -Stop      … 止める
#
# 置き場所
#   AivisSpeech アプリ : C:\Users\AgentUser\AppData\Local\Programs\AivisSpeech\AivisSpeech.exe
#   エンジン           : http://127.0.0.1:10101
#   サービス           : http://127.0.0.1:10102  (/say?text=...&spk=888753760)
#   キャッシュ         : A:\workspace\voices\cache
#   計測               : A:\workspace\results\tts_latency.csv
#   ログ               : A:\workspace\SETUP-LOG.md
#
# 注意: chcp 65001 は使わない。PowerShell 5.1 の Write-Host は UTF-16 で直接書き込むので、
#       コンソールを 65001 にすると日本語の折り返し幅がずれて文字が二重に描画される。
[CmdletBinding()]
param(
  [int]$EnginePort = 10101,
  [int]$SvcPort    = 10102,
  [string]$SvcPy   = 'A:\workspace\scripts\py\tts_svc.py',
  [string]$Python  = 'C:\Users\AgentUser\miniconda3\python.exe',
  [string]$AltPython = 'C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe',
  [string]$AppExe  = 'C:\Users\AgentUser\AppData\Local\Programs\AivisSpeech\AivisSpeech.exe',
  [string]$Log     = 'A:\workspace\SETUP-LOG.md',
  [string]$Cache   = 'A:\workspace\voices\cache',
  [int]$Spk        = 888753760,
  [switch]$Stop,
  [switch]$Restart
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

$SvcVerExpected = 3
$Base = "http://127.0.0.1:$EnginePort"
$Svc  = "http://127.0.0.1:$SvcPort"

function PortOpen([int]$port) {
  try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $port); $c.Close(); return $true } catch { return $false }
}
function Get-EngineVersion {
  try { return ((Invoke-WebRequest -Uri "$Base/version" -TimeoutSec 5 -UseBasicParsing).Content).Trim().Trim('"') } catch { return $null }
}
function Stop-Svc {
  $killed = 0
  Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*tts_svc.py*' } | ForEach-Object {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $killed++
    }
  if ($killed -gt 0) { Start-Sleep -Milliseconds 800 }
  return $killed
}
function Get-Health {
  try {
    $j = (Invoke-WebRequest -Uri "$Svc/health" -TimeoutSec 5 -UseBasicParsing).Content
    return ($j | ConvertFrom-Json)
  } catch { return $null }
}

if ($Stop) {
  W '' ; W '=== 停止 ===' Cyan
  $n = Stop-Svc
  W ("  tts_svc.py を " + $n + " 個停止しました")
  W '  エンジン(AivisSpeech)は残します。アプリから閉じてください。' Yellow
  exit 0
}

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  AivisSpeech : " + $AppExe)
W ("  エンジン    : " + $Base)
W ("  サービス    : " + $Svc)
W ("  キャッシュ  : " + $Cache)
W ("  計測CSV     : A:\workspace\results\tts_latency.csv")
W ("  ログ        : " + $Log)
if (-not (Test-Path $Cache)) { New-Item -ItemType Directory -Force -Path $Cache | Out-Null }

# ---- 2. エンジン ----
W '' ; W '=== 2. エンジン（AivisSpeech） ===' Cyan
$ver = Get-EngineVersion
if ($ver) {
  W ("  既に起動 version=" + $ver) Green
} else {
  if (-not (Test-Path $AppExe)) { W ("  [NG] アプリが見つかりません: " + $AppExe) Red; exit 1 }
  W '  起動します（モデル読込で最大20秒）'
  Start-Process -FilePath $AppExe | Out-Null
  $swEng = [Diagnostics.Stopwatch]::StartNew()
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    $ver = Get-EngineVersion
    if ($ver) { break }
  }
  $swEng.Stop()
  if (-not $ver) { W '[NG] エンジンが応答しません。アプリを手で起動して再実行してください。' Red; exit 1 }
  W ("  起動OK version=" + $ver + "  " + [math]::Round($swEng.Elapsed.TotalSeconds,1) + "秒") Green
}

# ---- 3. サービス（版が古ければ自動で入れ替える） ----
W '' ; W '=== 3. 常駐サービス（tts_svc.py） ===' Cyan
$needStart = $true
if (PortOpen $SvcPort) {
  $h = Get-Health
  $running = if ($h) { [int]$h.svc } else { 0 }
  if ($running -eq $SvcVerExpected -and -not $Restart) {
    W ("  既に起動（svc=" + $running + "）") Green
    $needStart = $false
  } else {
    W ("  古いプロセスが動いています（svc=" + $running + " / 期待 " + $SvcVerExpected + "）。入れ替えます。") Yellow
    Stop-Svc | Out-Null
    for ($i = 0; $i -lt 20; $i++) { Start-Sleep -Milliseconds 200; if (-not (PortOpen $SvcPort)) { break } }
  }
}
if ($needStart) {
  if (-not (Test-Path $SvcPy)) { W ("  [NG] ありません: " + $SvcPy) Red; exit 1 }
  if (-not (Test-Path $Python)) { if (Test-Path $AltPython) { $Python = $AltPython } else { W ("  [NG] python が見つかりません: " + $Python) Red; exit 1 } }
  $o = Join-Path $env:TEMP 'tts_svc.out.txt'; $e = Join-Path $env:TEMP 'tts_svc.err.txt'
  $env:AIVIS_URL = $Base
  $env:TTS_PORT  = "$SvcPort"
  Start-Process -FilePath $Python -ArgumentList @('-u', $SvcPy) -WindowStyle Hidden `
    -RedirectStandardOutput $o -RedirectStandardError $e | Out-Null
  $up = $false
  for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Milliseconds 400; if (PortOpen $SvcPort) { $up = $true; break } }
  if (-not $up) {
    W '[NG] サービスが起動しません。ログ:' Red
    if (Test-Path $e) { Get-Content $e -Tail 15 | ForEach-Object { W ("  ! " + $_) Red } }
    exit 1
  }
  W ("  起動OK " + $Svc + "  (ログ " + $o + ")") Green
}
$h2 = Get-Health
if ($h2) { W ("  health: ok=" + $h2.ok + " svc=" + $h2.svc + " version=" + $h2.version + " files=" + $h2.files) }

# ---- 4. 温め（合成3回＋キャッシュ1回） ----
W '' ; W '=== 4. 温め（合成3回＋キャッシュ1回） ===' Cyan
$sentence = 'ちょっと準備するね。プロンプト、これで合ってる？'
$enc = [uri]::EscapeDataString($sentence)
$synthSec = @()
for ($k = 1; $k -le 3; $k++) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try {
    $r = Invoke-WebRequest -Uri "$Svc/say?text=$enc&spk=$Spk&speed=0.95&inton=1.0&nocache=1" -TimeoutSec 120 -UseBasicParsing
    $sw.Stop()
    $sec = [math]::Round($sw.Elapsed.TotalSeconds, 2)
    $synthSec += $sec
    W ("  合成" + $k + "回目  " + $sec + "s  cache=" + $r.Headers['X-Cache'] + "  " + [math]::Round($r.RawContentStream.Length/1KB,1) + " KB")
  } catch {
    $sw.Stop(); W ("  合成" + $k + "回目 [NG] " + $_.Exception.Message) Red
  }
}
$hitSec = 0
$swC = [Diagnostics.Stopwatch]::StartNew()
try {
  $r2 = Invoke-WebRequest -Uri "$Svc/say?text=$enc&spk=$Spk&speed=0.95&inton=1.0" -TimeoutSec 60 -UseBasicParsing
  $swC.Stop(); $hitSec = [math]::Round($swC.Elapsed.TotalSeconds, 3)
  W ("  キャッシュ  " + $hitSec + "s  cache=" + $r2.Headers['X-Cache'])
} catch { $swC.Stop(); W ("  キャッシュ [NG] " + $_.Exception.Message) Red }

if ($synthSec.Count -ge 2) {
  $coldSec = $synthSec[0]
  $warmAvg = [math]::Round((($synthSec | Select-Object -Skip 1) | Measure-Object -Average).Average, 2)
  W ''
  W ("  コールド " + $coldSec + "s / 常駐avg " + $warmAvg + "s（基準 3.5s）/ キャッシュ " + $hitSec + "s") Cyan
  if ($warmAvg -le 3.5) { W '  → 基準内。85本をまとめて作ってよい。' Green }
  else { W '  → 3.5s 超。文を短く割るか、1文ずつ合成して連結する。' Yellow }
}

W '' ; W '=== 5. 使い方 ===' Cyan
W ('  PowerShell:  Invoke-WebRequest "http://127.0.0.1:10102/say?text=' + [uri]::EscapeDataString('おかえりなさい') + '" -OutFile A:\workspace\voices\say.wav')
W ('  ブラウザ  :  http://127.0.0.1:10102/health')
W ('  入れ替え  :  voice_service.ps1 -Restart   /  止める: -Stop')

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  voice_service.ps1
- engine: $Base version=$ver
- svc: $Svc (ver $SvcVerExpected)
- cache: $Cache
- synth: $($synthSec -join ' / ')  hit: $hitSec
"@
W ("  記録: " + $Log) Gray

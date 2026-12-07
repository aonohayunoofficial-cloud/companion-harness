# verify-aivis.ps1 — AivisSpeech の話者一覧と1行WAVを確認する
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\verify-aivis.ps1
#
# 置き場所（先に確認）
#   アプリ本体 : C:\Users\AgentUser\AppData\Local\Programs\AivisSpeech
#   モデル     : C:\Users\AgentUser\AppData\Roaming\AivisSpeech-Engine\Models   ← 公式仕様で変更不可
#   出力WAV    : A:\workspace\voices\aivis_test_id<ID>.wav
#   ログ       : A:\workspace\SETUP-LOG.md
#
# エンジンは既定で http://127.0.0.1:10101 （VOICEVOX 互換 API）
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Port    = 10101
$Base    = "http://127.0.0.1:$Port"
$OutDir  = 'A:\workspace\voices'
$AppDir  = Join-Path $env:LOCALAPPDATA 'Programs\AivisSpeech'
$ModelDir= Join-Path $env:APPDATA 'AivisSpeech-Engine\Models'
$Log     = 'A:\workspace\SETUP-LOG.md'

function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  アプリ本体 : " + $AppDir + "  (" + (Test-Path $AppDir) + ")")
W ("  モデル     : " + $ModelDir + "  (" + (Test-Path $ModelDir) + ")")
W ("  出力WAV    : " + $OutDir)
W ("  エンジン   : http://127.0.0.1:$Port")
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }

if (Test-Path $ModelDir) {
  $m = Get-ChildItem $ModelDir -Recurse -Filter *.aivmx -ErrorAction SilentlyContinue
  W ("  モデル数   : " + $m.Count + " 個 (.aivmx)")
  foreach ($x in $m | Select-Object -First 5) { W ("    - " + $x.Name + " (" + [math]::Round($x.Length/1MB,1) + " MB)") }
}

W '' ; W '=== 2. エンジンの応答 ===' Cyan
function Test-Engine {
  try { $r = Invoke-RestMethod -Uri "$Base/version" -TimeoutSec 3; return $true } catch { return $false }
}

if (-not (Test-Engine)) {
  W '  起動していません。エンジンを探して起動を試みます...' Yellow
  $exe = Get-ChildItem $AppDir -Recurse -Filter '*ngine*.exe' -ErrorAction SilentlyContinue |
         Select-Object -First 1
  if (-not $exe) {
    $exe = Get-ChildItem (Join-Path $AppDir 'resources') -Recurse -Filter '*.exe' -ErrorAction SilentlyContinue |
           Where-Object { $_.Name -match 'engine|run' } | Select-Object -First 1
  }
  if ($exe) {
    W ("  起動: " + $exe.FullName)
    Start-Process -FilePath $exe.FullName -ArgumentList "--port $Port" -WindowStyle Minimized
  } else {
    W '[NG] エンジンの exe が見つかりません。AivisSpeech のアプリを一度起動してください（GUI がエンジンを立てます）。' Red
    W '     起動後にこのスクリプトを再実行すれば続きから進みます。'
    exit 1
  }
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 2
    if (Test-Engine) { break }
    if ($i % 5 -eq 0) { W ("  ... 待機中 " + (($i+1)*2) + " 秒") }
  }
}
if (-not (Test-Engine)) { W "[NG] $Base が応答しません。GUI を起動してから再実行してください。" Red; exit 1 }
W ("  応答 OK: " + (Invoke-RestMethod -Uri "$Base/version" -TimeoutSec 5)) Green

W '' ; W '=== 3. 話者一覧（/speakers） ===' Cyan
$sp = Invoke-RestMethod -Uri "$Base/speakers" -TimeoutSec 20
if (-not $sp -or $sp.Count -eq 0) {
  W '[NG] 話者が0件です。AivisHub からモデルを追加してください:' Red
  W ("     " + $ModelDir)
  W '     追加後に再実行。'
  exit 1
}
$rows = @()
foreach ($s in $sp) {
  foreach ($st in $s.styles) {
    $rows += [pscustomobject]@{ Id = $st.id; Name = $s.name; Style = $st.name }
  }
}
W ("  話者 " + $sp.Count + " 件 / スタイル " + $rows.Count + " 件")
$rows | Sort-Object Id | Format-Table -AutoSize | Out-String -Width 200 | Write-Host

W '' ; W '=== 4. 1行WAVを作る ===' Cyan
$first = $rows | Sort-Object Id | Select-Object -First 1
$text  = 'こんにちは。今日はいい天気ですね。'
W ("  使う話者 : " + $first.Name + " / " + $first.Style + " (id=" + $first.Id + ")")
W ("  文       : " + $text)
$enc = [uri]::EscapeDataString($text)
$query = Invoke-RestMethod -Uri "$Base/audio_query?text=$enc&speaker=$($first.Id)" -Method Post -TimeoutSec 60
$json  = $query | ConvertTo-Json -Depth 20 -Compress
$bytes = Invoke-WebRequest -Uri "$Base/synthesis?speaker=$($first.Id)" -Method Post -Body $json `
           -ContentType 'application/json' -TimeoutSec 180 -UseBasicParsing
$outWav = Join-Path $OutDir ("aivis_test_id" + $first.Id + ".wav")
[IO.File]::WriteAllBytes($outWav, $bytes.Content)
$w = Get-Item $outWav
W '' ; W ("  WAV: {0}  ({1} KB)" -f $w.FullName, [math]::Round($w.Length/1KB,1)) Green
W '  → 聴いて声が出ていれば AivisSpeech 合格。' Green

W '' ; W '=== 5. 全スタイルのID（試聴で使う） ===' Cyan
$rows | Sort-Object Id | ForEach-Object { W ("  {0,12}  {1} / {2}" -f $_.Id, $_.Name, $_.Style) }

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  verify-aivis.ps1
- engine: $Base version=$((Invoke-RestMethod -Uri "$Base/version" -TimeoutSec 5))
- speakers: $($sp.Count) / styles: $($rows.Count)
- out: $outWav ($([math]::Round($w.Length/1KB,1)) KB) speaker=$($first.Id)
"@
W ("  記録: " + $Log) Gray

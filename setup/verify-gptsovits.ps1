# verify-gptsovits.ps1 — GPT-SoVITS の WebUI を起動し、実際のURLを特定する
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\verify-gptsovits.ps1
#
# 置き場所（先に確認）
#   本体       : A:\workspace\tools\GPT-SoVITS
#   起動bat    : A:\workspace\tools\GPT-SoVITS\go-webui.bat
#   runtime    : A:\workspace\tools\GPT-SoVITS\runtime\python.exe
#   参照音声   : A:\workspace\refaudio
#   ログ       : A:\workspace\SETUP-LOG.md
#
# ポートは webui.py の webui_port_main（環境により変わる）ので、
# 起動前後の「待ち受けポートの差分」で実物を特定する。推測しない。
$ErrorActionPreference = 'Stop'

$Root   = 'A:\workspace\tools\GPT-SoVITS'
$Bat    = Join-Path $Root 'go-webui.bat'
$Log    = 'A:\workspace\SETUP-LOG.md'
$RefDir = 'A:\workspace\refaudio'

function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }
function Listen-Ports {
  try {
    (Get-NetTCPConnection -State Listen -ErrorAction Stop |
      Select-Object -ExpandProperty LocalPort | Sort-Object -Unique)
  } catch { @() }
}

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  本体    : " + $Root + "  (" + (Test-Path $Root) + ")")
W ("  起動bat : " + $Bat + "  (" + (Test-Path $Bat) + ")")
W ("  runtime : " + (Join-Path $Root 'runtime\python.exe') + "  (" + (Test-Path (Join-Path $Root 'runtime\python.exe')) + ")")
W ("  参照音声: " + $RefDir + "  (" + (Test-Path $RefDir) + ")")

if (-not (Test-Path $Bat)) { W "[NG] go-webui.bat がありません: $Bat" Red; exit 1 }

W '' ; W '=== 2. 起動 ===' Cyan
$before = Listen-Ports
W ("  起動前の待ち受け: " + ($before -join ','))

$already = $false
foreach ($p in @(9874, 9873, 9872, 9880, 7860)) {
  try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$p/" -TimeoutSec 2 -UseBasicParsing
    if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) {
      W ("  既に起動しています: http://127.0.0.1:" + $p) Green
      $already = $true; $found = $p; break
    }
  } catch { }
}

if (-not $already) {
  W '  go-webui.bat を新しいウィンドウで起動します（初回は依存の展開で数分かかることがあります）'
  Start-Process -FilePath 'cmd.exe' -ArgumentList "/c `"$Bat`"" -WorkingDirectory $Root
  $found = $null
  for ($i = 1; $i -le 90; $i++) {
    Start-Sleep -Seconds 2
    $after = Listen-Ports
    $new = @($after | Where-Object { $before -notcontains $_ })
    if ($new.Count -gt 0) {
      W ("  新しい待ち受けポート: " + ($new -join ',')) Yellow
      foreach ($p in $new) {
        try {
          $r = Invoke-WebRequest -Uri "http://127.0.0.1:$p/" -TimeoutSec 3 -UseBasicParsing
          if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { $found = $p; break }
        } catch { }
      }
    }
    if ($found) { break }
    if ($i % 10 -eq 0) { W ("  ... 待機中 " + ($i*2) + " 秒（ウィンドウのログも見てください）") }
  }
}

W '' ; W '=== 3. 結果 ===' Cyan
if (-not $found) {
  W '[NG] WebUI のポートを特定できませんでした。' Red
  W '  go-webui.bat のウィンドウに表示された "Running on local URL: ..." の1行を貼ってください。'
  W '  （初回は ffmpeg / モデルの展開で時間がかかる場合があります）'
  exit 1
}
$url = "http://127.0.0.1:$found"
W ("  WebUI: " + $url) Green
W '' ; W '  → ブラウザで開き、次の3つを画面で確認してください:' Cyan
W '     1) 上部のモデル選択が「GPT_SoVITS/pretrained_models/s1v3.ckpt」等になっている'
W '     2) 参照音声に A:\workspace\refaudio\ の1本が選べる'
W '     3) 参照テキスト欄に、その音声の書き起こしを入れて「1-B 参照音声のASR」で自動入力できる'
W ''
W '  参照音声を置く場所:'
W ("     " + $RefDir)
if (Test-Path $RefDir) {
  $wav = Get-ChildItem $RefDir -Filter *.wav -ErrorAction SilentlyContinue
  W ("  いま置かれている WAV: " + $wav.Count + " 本")
  foreach ($x in $wav | Select-Object -First 5) { W ("    - " + $x.Name + " (" + [math]::Round($x.Length/1KB,1) + " KB)") }
} else {
  New-Item -ItemType Directory -Force -Path $RefDir | Out-Null
  W ("  作成しました: " + $RefDir)
}

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  verify-gptsovits.ps1
- root: $Root
- webui: $url
- new_ports: $($new -join ',')
"@
W ("  記録: " + $Log) Gray

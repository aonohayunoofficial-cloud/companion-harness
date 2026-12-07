# make-refaudio.ps1 — GPT-SoVITS 用の「参照音声」を AivisSpeech で作る（v2）
# 使い方:
#   powershell -ExecutionPolicy Bypass -File A:\workspace\make-refaudio.ps1
#   powershell -ExecutionPolicy Bypass -File A:\workspace\make-refaudio.ps1 -Speaker 888753761
#
# v1 の失敗:
#   1) param($Speaker) をスクリプト途中に書いた → param は先頭のみ
#   2) 話者名が「ã¾ã」と化けた → コンソールとJSON読み取りが UTF-8 でなかった
#
# 作るもの（2つで1組）
#   A:\workspace\refaudio\ref_ja_aivis_<ID>.wav   3〜10秒の日本語音声
#   A:\workspace\refaudio\ref_ja_aivis_<ID>.txt   その書き起こし
[CmdletBinding()]
param(
  [int]$Speaker = 0,
  [string]$OutDir = 'A:\workspace\refaudio',
  [int]$Port = 10101,
  [string]$Log = 'A:\workspace\SETUP-LOG.md'
)
$ErrorActionPreference = 'Stop'

# --- 文字化け対策（これが無いと日本語が ã¾ã になる）
try { chcp 65001 > $null } catch { }
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
[Console]::InputEncoding  = $utf8
$OutputEncoding           = $utf8
try { $PSDefaultParameterValues['Out-File:Encoding'] = 'utf8' } catch { }

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Web

$Base   = "http://127.0.0.1:$Port"
$MaxSec = 9.5

function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

# JSON を必ず UTF-8 として読む（Invoke-RestMethod の既定は環境依存）
function Get-JsonUtf8([string]$url) {
  $r = Invoke-WebRequest -Uri $url -TimeoutSec 30 -UseBasicParsing
  $txt = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray())
  return ($txt | ConvertFrom-Json)
}
function Post-JsonUtf8([string]$url, [string]$body) {
  $bytes = [Text.Encoding]::UTF8.GetBytes($body)
  $r = Invoke-WebRequest -Uri $url -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' -TimeoutSec 180 -UseBasicParsing
  return $r
}

$text = 'こんにちは。今日はいい天気ですね。少しだけ、あなたと話してみたいなと思っています。'

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  エンジン : " + $Base)
W ("  出力先   : " + $OutDir)
W ("  最大長   : " + $MaxSec + " 秒")
W ("  ログ     : " + $Log)
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }

W '' ; W '=== 2. エンジン確認 ===' Cyan
try {
  $ver = (Invoke-WebRequest -Uri "$Base/version" -TimeoutSec 5 -UseBasicParsing).Content
  W ("  応答 OK: version=" + $ver) Green
} catch {
  W '[NG] エンジンが応答しません。AivisSpeech を起動してから再実行してください。' Red
  exit 1
}

W '' ; W '=== 3. 話者を選ぶ ===' Cyan
$sp = Get-JsonUtf8 "$Base/speakers"
$rows = @()
foreach ($s in $sp) {
  foreach ($st in $s.styles) {
    $rows += [pscustomobject]@{
      Id    = [int]$st.id
      Name  = [string]$s.name
      Style = [string]$st.name
    }
  }
}
if ($rows.Count -eq 0) { W '[NG] 話者が0件です。AivisHub からモデルを追加してください。' Red; exit 1 }
W ("  話者 " + $sp.Count + " 人 / スタイル " + $rows.Count + " 件")
$rows | Sort-Object Id | Format-Table -AutoSize | Out-String -Width 200 | Write-Host

$pick = if ($Speaker -gt 0) { $rows | Where-Object { $_.Id -eq $Speaker } | Select-Object -First 1 } else { $rows | Sort-Object Id | Select-Object -First 1 }
if (-not $pick) {
  W ("[NG] 話者ID " + $Speaker + " が一覧にありません。上の表から選んで -Speaker <ID> で指定してください。") Red
  exit 1
}
W ("  使用: " + $pick.Name + " / " + $pick.Style + " (id=" + $pick.Id + ")") Green

W '' ; W '=== 4. 合成 ===' Cyan
W ("  文: " + $text)
$enc = [uri]::EscapeDataString($text)
# /audio_query は POST（VOICEVOX 互換）。GET だと 405 Method Not Allowed。
function Post-QueryJson([string]$url) {
  $r = Invoke-WebRequest -Uri $url -Method Post -TimeoutSec 90 -UseBasicParsing
  return ([Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
}
$query = Post-QueryJson "$Base/audio_query?text=$enc&speaker=$($pick.Id)"
$query.speedScale      = 0.95
$query.pitchScale      = 0.0
$query.intonationScale = 1.0
$json = $query | ConvertTo-Json -Depth 20 -Compress

$resp   = Post-JsonUtf8 "$Base/synthesis?speaker=$($pick.Id)" $json
$bytes  = $resp.RawContentStream.ToArray()
$outWav = Join-Path $OutDir ("ref_ja_aivis_" + $pick.Id + ".wav")
[IO.File]::WriteAllBytes($outWav, $bytes)

function Get-WavSeconds([string]$path) {
  $fs = [IO.File]::OpenRead($path)
  try {
    $br = New-Object IO.BinaryReader($fs)
    $fs.Position = 22; $ch = $br.ReadInt16(); $sr = $br.ReadInt32()
    $fs.Position = 40; $dataLen = $br.ReadInt32()
    if ($sr -le 0 -or $ch -le 0) { return 0 }
    return [math]::Round($dataLen / ($sr * [math]::Abs($ch) * 2), 2)
  } finally { $fs.Close() }
}
$sec = Get-WavSeconds $outWav
W ("  合成結果: " + $sec + " 秒 / " + [math]::Round((Get-Item $outWav).Length/1KB,1) + " KB")

if ($sec -gt $MaxSec) {
  $ff = Join-Path 'A:\workspace\tools\GPT-SoVITS\runtime' 'ffmpeg.exe'
  if (-not (Test-Path $ff)) { $c = Get-Command ffmpeg -ErrorAction SilentlyContinue; if ($c) { $ff = $c.Source } }
  if ($ff) {
    $tmp = $outWav + '.cut.wav'
    & $ff -y -i $outWav -t $MaxSec -ac 1 -ar 44100 $tmp 2> (Join-Path $env:TEMP 'ff_trim.log')
    if (Test-Path $tmp) {
      Move-Item -Force $tmp $outWav
      $sec = Get-WavSeconds $outWav
      W ("  " + $MaxSec + " 秒に切り詰め: " + $sec + " 秒")
    }
  } else {
    W '  ffmpeg が見つからないため切り詰めていません（10秒超は GPT-SoVITS で警告が出ます）' Yellow
  }
}
if ($sec -lt 2.5) { W '[注意] 2.5秒未満です。文を長くして再実行してください。' Yellow }

$outTxt = [IO.Path]::ChangeExtension($outWav, '.txt')
[IO.File]::WriteAllText($outTxt, $text + "`r`n", (New-Object Text.UTF8Encoding $true))

W '' ; W '=== 5. できあがり ===' Cyan
$w = Get-Item $outWav
W ("  音声      : {0}  ({1} KB / {2} 秒)" -f $w.FullName, [math]::Round($w.Length/1KB,1), $sec) Green
W ("  書き起こし: {0}" -f $outTxt) Green
W ''
W '  GPT-SoVITS 1C（推論）タブ:'
W ('   参考音频       -> ' + $w.FullName)
W ('   参考音频的文本 -> ' + $text)
W '   参考音频的语种 -> ja'
W '   合成文本的语种 -> ja'

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  make-refaudio.ps1 (v2)
- speaker: $($pick.Id) / $($pick.Name) / $($pick.Style)
- out: $outWav ($([math]::Round($w.Length/1KB,1)) KB / $sec 秒)
- txt: $outTxt
"@
W ("  記録: " + $Log) Gray

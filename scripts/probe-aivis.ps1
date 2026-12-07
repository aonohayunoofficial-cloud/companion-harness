# probe-aivis.ps1 — C(AivisSpeech) の声を作り直す。話者10種＋速度/抑揚の振り。
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\probe-aivis.ps1
#
# 出力: A:\workspace\voices\probe\
#   C_spk_<ID>_<style>.wav      … 10話者×スタイル（speed1.0 / intonation1.0）
#   C_tune_<ID>_s<speed>_i<int>.wav … 速度・抑揚の振り（まお/コハクのノーマル）
# ログ: A:\workspace\SETUP-LOG.md
[CmdletBinding()]
param(
  [int]$Port = 10101,
  [string]$OutDir = 'A:\workspace\voices\probe',
  [string]$Log = 'A:\workspace\SETUP-LOG.md',
  [string]$Text = 'ちょっと準備するね。プロンプト、これで合ってる？'
)
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
try { chcp 65001 > $null } catch { }
Add-Type -AssemblyName System.Web
$Base = "http://127.0.0.1:$Port"
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

W '' ; W '=== 置き場所 ===' Cyan
W ("  出力 : " + $OutDir)
W ("  エンジン : " + $Base)
W ("  ログ : " + $Log)
W ("  読み上げ文 : " + $Text)
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }

try { $ver = (Invoke-WebRequest -Uri "$Base/version" -TimeoutSec 5 -UseBasicParsing).Content }
catch { W '[NG] AivisSpeech が応答しません。アプリを起動してください。' Red; exit 1 }
W ("  version = " + $ver) Green

function Get-Json([string]$url) {
  $r = Invoke-WebRequest -Uri $url -TimeoutSec 30 -UseBasicParsing
  return ([Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
}
$all = @(Get-Json "$Base/speakers")

# スタイル一覧を実機から引く（IDを決め打ちしない）
$styles = @()
foreach ($s in $all) {
  foreach ($st in $s.styles) {
    $styles += [pscustomobject]@{
      Speaker = $s.name
      Style   = $st.name
      Id      = [int]$st.id
    }
  }
}
W '' ; W ("=== 話者 " + $styles.Count + " 件 ===") Cyan
$styles | Sort-Object Id | ForEach-Object { W ("  {0,10}  {1,-8}  {2}" -f $_.Id, $_.Style, $_.Speaker) }

function Synth([string]$text, [int]$id, [double]$speed, [double]$inton, [string]$dst) {
  $enc = [uri]::EscapeDataString($text)
  $q = Invoke-WebRequest -Uri "$Base/audio_query?text=$enc&speaker=$id" -Method Post -TimeoutSec 60 -UseBasicParsing
  $query = [Text.Encoding]::UTF8.GetString($q.RawContentStream.ToArray()) | ConvertFrom-Json
  $query.speedScale = $speed
  $query.intonationScale = $inton
  $query.volumeScale = 1.0
  $body = $query | ConvertTo-Json -Depth 20 -Compress
  $t = Get-Date
  $r = Invoke-WebRequest -Uri "$Base/synthesis?speaker=$id" -Method Post `
         -Body ([Text.Encoding]::UTF8.GetBytes($body)) `
         -ContentType 'application/json; charset=utf-8' -TimeoutSec 180 -UseBasicParsing
  [IO.File]::WriteAllBytes($dst, $r.RawContentStream.ToArray())
  return [pscustomobject]@{ File = (Split-Path $dst -Leaf); KB = [math]::Round((Get-Item $dst).Length/1KB,1); Sec = [math]::Round(((Get-Date)-$t).TotalSeconds,1) }
}

# ---- 1. 10話者×スタイル ----
W '' ; W '=== 1. 話者10種（speed 1.0 / intonation 1.0） ===' Cyan
$made = @()
foreach ($s in ($styles | Sort-Object Id)) {
  $name = "C_spk_{0}_{1}.wav" -f $s.Id, $s.Style
  $dst = Join-Path $OutDir $name
  try {
    $m = Synth $Text $s.Id 1.0 1.0 $dst
    $made += [pscustomobject]@{ File = $m.File; KB = $m.KB; Sec = $m.Sec; Note = ($s.Speaker + ' / ' + $s.Style) }
    W ("  " + $m.File + "  " + $m.KB + " KB  (" + $m.Sec + "s)  " + $s.Speaker + " / " + $s.Style)
  } catch { W ("  [NG] " + $name + " : " + $_.Exception.Message) Red }
}

# ---- 2. 速度・抑揚の振り ----
W '' ; W '=== 2. 速度と抑揚（まお/コハク のノーマル） ===' Cyan
$tune = @(
  @{ Id = 888753760; Tag = 'mao';  Speed = 0.90; Inton = 1.00 },
  @{ Id = 888753760; Tag = 'mao';  Speed = 0.95; Inton = 1.00 },
  @{ Id = 888753760; Tag = 'mao';  Speed = 0.95; Inton = 1.20 },
  @{ Id = 888753760; Tag = 'mao';  Speed = 1.00; Inton = 1.20 },
  @{ Id = 1878365376; Tag = 'kohaku'; Speed = 0.95; Inton = 1.00 },
  @{ Id = 1878365376; Tag = 'kohaku'; Speed = 0.95; Inton = 1.20 }
)
foreach ($t in $tune) {
  $name = "C_tune_{0}_{1}_s{2}_i{3}.wav" -f $t.Id, $t.Tag, $t.Speed, $t.Inton
  $dst = Join-Path $OutDir $name
  try {
    $m = Synth $Text $t.Id $t.Speed $t.Inton $dst
    $made += [pscustomobject]@{ File = $m.File; KB = $m.KB; Sec = $m.Sec; Note = ($t.Tag + " speed=" + $t.Speed + " inton=" + $t.Inton) }
    W ("  " + $m.File + "  " + $m.KB + " KB  (" + $m.Sec + "s)")
  } catch { W ("  [NG] " + $name + " : " + $_.Exception.Message) Red }
}

W '' ; W ("=== できあがり " + $made.Count + " 本 -> " + $OutDir + " ===") Cyan
W '  聞き方: フォルダを開いて上から順に。残したいものの番号をメモしてください。'

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  probe-aivis.ps1
- out: $OutDir
- made: $($made.Count) 本
- text: $Text
"@
W ("  記録: " + $Log) Gray

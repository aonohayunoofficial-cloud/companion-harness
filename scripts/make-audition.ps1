# make-audition.ps1 — §1 の10本を B(CosyVoice) と C(AivisSpeech) で一括生成する
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\make-audition.ps1
# 使い方(一部だけ): ... -Only aivis   /  -Only cosy
#
# 置き場所
#   出力WAV : A:\workspace\voices\   (B_01..B_10 = CosyVoice / C_01..C_10 = AivisSpeech)
#   CosyVoice: A:\workspace\tools\CosyVoice
#   AivisSpeech: http://127.0.0.1:10101
#   ログ     : A:\workspace\SETUP-LOG.md
[CmdletBinding()]
param(
  [ValidateSet('both','cosy','aivis')][string]$Only = 'both',
  [int]$Speaker = 888753760,
  [int]$Port = 10101,
  [string]$OutDir = 'A:\workspace\voices',
  [string]$Log = 'A:\workspace\SETUP-LOG.md'
)
$ErrorActionPreference = 'Stop'
try { chcp 65001 > $null } catch { }
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Web

$EnvPy   = 'C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe'
$ModelDir= 'A:\workspace\tools\CosyVoice\pretrained_models\Fun-CosyVoice3-0.5B'
$Root    = 'A:\workspace\tools\CosyVoice'
$Base    = "http://127.0.0.1:$Port"

function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

# 10本の文言（01_試聴 の C列と完全一致させる）
$TEXTS = @(
  'ちょっと準備するね',
  'プロンプト、これで合ってる？',
  'まず構図から',
  '線、引いてくね',
  '色を載せてる',
  '髪の色むずかしいな',
  '仕上げに入るね',
  '1枚できた',
  'わわっ、見られてる…！',
  'あ、ここで詰まった'
)

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  出力WAV   : " + $OutDir)
W ("  CosyVoice : " + $Root)
W ("  Aivis     : " + $Base + "  speaker=" + $Speaker)
W ("  ログ      : " + $Log)
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }
W ("  文言 " + $TEXTS.Count + " 本")

function Get-JsonUtf8([string]$url) {
  $r = Invoke-WebRequest -Uri $url -TimeoutSec 30 -UseBasicParsing
  return ([Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
}

# ---------------- C: AivisSpeech ----------------
if ($Only -in @('both','aivis')) {
  W '' ; W '=== 2. C: AivisSpeech（10本） ===' Cyan
  try { $v = (Invoke-WebRequest -Uri "$Base/version" -TimeoutSec 5 -UseBasicParsing).Content; W ("  engine version=" + $v) Green }
  catch { W '[NG] AivisSpeech が応答しません。GUI かエンジンを起動してから再実行。' Red; if ($Only -eq 'aivis') { exit 1 } }
  if ($v) {
    $spk = (Get-JsonUtf8 "$Base/speakers" | ForEach-Object { $_.styles } | Where-Object { $_.id -eq $Speaker })
    if (-not $spk) { W ("[NG] speaker " + $Speaker + " がありません。") Red; exit 1 }
    for ($i = 0; $i -lt $TEXTS.Count; $i++) {
      $n = '{0:D2}' -f ($i + 1)
      $dst = Join-Path $OutDir ("C_" + $n + ".wav")
      $enc = [uri]::EscapeDataString($TEXTS[$i])
      $t = Get-Date
      $q = Invoke-WebRequest -Uri "$Base/audio_query?text=$enc&speaker=$Speaker" -Method Post -TimeoutSec 60 -UseBasicParsing
      $query = [Text.Encoding]::UTF8.GetString($q.RawContentStream.ToArray()) | ConvertFrom-Json
      $query.speedScale = 1.0
      $body  = $query | ConvertTo-Json -Depth 20 -Compress
      $bytes = [Text.Encoding]::UTF8.GetBytes($body)
      $r = Invoke-WebRequest -Uri "$Base/synthesis?speaker=$Speaker" -Method Post -Body $bytes `
             -ContentType 'application/json; charset=utf-8' -TimeoutSec 180 -UseBasicParsing
      [IO.File]::WriteAllBytes($dst, $r.RawContentStream.ToArray())
      $kb = [math]::Round((Get-Item $dst).Length/1KB, 1)
      W ("  C_" + $n + "  " + $kb + " KB  " + $TEXTS[$i] + "  (" + [math]::Round(((Get-Date)-$t).TotalSeconds,1) + "s)")
    }
    W '  C 完了' Green
  }
}

# ---------------- B: CosyVoice ----------------
if ($Only -in @('both','cosy')) {
  W '' ; W '=== 3. B: CosyVoice（10本・モデル読込は1回だけ） ===' Cyan
  if (-not (Test-Path $EnvPy)) { W '[NG] python がありません' Red; exit 1 }
  $py = Join-Path 'A:\workspace' 'batch_cosyvoice.py'
  if (-not (Test-Path $py)) { W ("[NG] 同梱の batch_cosyvoice.py がありません: " + $py) Red; exit 1 }
  Push-Location $Root
  try {
    $ErrorActionPreference = 'Continue'
    & $EnvPy -u $py $OutDir $ModelDir 2> (Join-Path $env:TEMP 'batch_cosy.err.txt')
    $code = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = 'Stop'
    Pop-Location
  }
  if ($code -ne 0) {
    W ("[注意] CosyVoice で失敗した本があります (exit=" + $code + ")。標準エラー: " + (Join-Path $env:TEMP 'batch_cosy.err.txt')) Yellow
    Get-Content (Join-Path $env:TEMP 'batch_cosy.err.txt') -Tail 8 | ForEach-Object { W ("  | " + $_) DarkGray }
  }
}

# ---------------- 一覧 ----------------
W '' ; W '=== 4. できあがり ===' Cyan
$rows = Get-ChildItem $OutDir -Filter '*.wav' | Where-Object { $_.Name -match '^[BC]_\d\d\.wav$' } | Sort-Object Name
foreach ($f in $rows) {
  W ("  {0,-12} {1,8} KB" -f $f.Name, [math]::Round($f.Length/1KB,1))
}
W ("  合計 " + $rows.Count + " 本（B=" + (@($rows | Where-Object Name -like 'B_*').Count) + " / C=" + (@($rows | Where-Object Name -like 'C_*').Count) + "）")
W ''
W '  次: GPT-SoVITS の 1C タブで同じ10本を生成し、A_01..A_10.wav として保存'
W ('      参照音声 : A:\workspace\refaudio\ の WAV')
W ('      書き起こし: 同名の .txt の中身をそのまま貼る')

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  make-audition.ps1
- only: $Only / speaker: $Speaker
- out: $OutDir -> $($rows.Count) 本 (B=$(@($rows | Where-Object Name -like 'B_*').Count) C=$(@($rows | Where-Object Name -like 'C_*').Count))
"@
W ("  記録: " + $Log) Gray

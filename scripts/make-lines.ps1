# make-lines.ps1 — 台本の全行を AivisSpeech で一括生成（§1-I）
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\make-lines.ps1
#         ... -Restart   … 先に常駐サービスを作り直す
#
# 置き場所
#   台本(json) : A:\workspace\data\lines.json        （lines_narrate.yaml を変換したもの・31行）
#   出力WAV    : A:\workspace\voices\lines\<id>.wav   （prep-01 / draft-03 / color-02 …）
#   台帳       : A:\workspace\voices\lines\manifest.csv
#   サービス   : http://127.0.0.1:10102
#   ログ       : A:\workspace\SETUP-LOG.md
[CmdletBinding()]
param(
  [string]$JsonOut  = 'A:\workspace\data\lines.json',
  [string]$OutDir   = 'A:\workspace\voices\lines',
  [string]$PyFile   = 'A:\workspace\scripts\py\make_lines.py',
  [string]$Python   = 'C:\Users\AgentUser\miniconda3\python.exe',
  [string]$AltPython= 'C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe',
  [string]$Svc      = 'http://127.0.0.1:10102',
  [string]$Engine   = 'http://127.0.0.1:10101',
  [string]$Log      = 'A:\workspace\SETUP-LOG.md',
  [int]$Spk         = 888753760,
  [double]$Speed    = 0.95,
  [double]$Inton    = 1.0,
  [switch]$Restart
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

if ($Restart) {
  & powershell -ExecutionPolicy Bypass -File 'A:\workspace\voice_service.ps1' -Restart
}

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  台本(json) : " + $JsonOut)
W ("  出力WAV    : " + $OutDir)
W ("  台帳       : " + (Join-Path $OutDir 'manifest.csv'))
W ("  サービス   : " + $Svc)
W ("  声         : speaker=" + $Spk + " speed=" + $Speed + " inton=" + $Inton)
W ("  ログ       : " + $Log)

foreach ($p in @($JsonOut, $PyFile)) {
  if (-not (Test-Path $p)) { W ("  [NG] ありません: " + $p) Red; exit 1 }
}
if (-not (Test-Path $Python)) { if (Test-Path $AltPython) { $Python = $AltPython } else { W ("  [NG] python が見つかりません: " + $Python) Red; exit 1 } }
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }

W '' ; W '=== 2. 台本の行数 ===' Cyan
try {
  $rows = [IO.File]::ReadAllText($JsonOut, [Text.Encoding]::UTF8) | ConvertFrom-Json
  W ("  " + $rows.Count + " 行")
  $rows | Group-Object cat | ForEach-Object { W ("    {0,-8} {1}" -f $_.Name, $_.Count) }
} catch { W ("  [NG] lines.json を読めません: " + $_.Exception.Message) Red; exit 1 }

W '' ; W '=== 3. サービス確認 ===' Cyan
try {
  $h = ([Text.Encoding]::UTF8.GetString((Invoke-WebRequest -Uri "$Svc/health" -TimeoutSec 5 -UseBasicParsing).RawContentStream.ToArray()) | ConvertFrom-Json)
  W ("  ok=" + $h.ok + " svc=" + $h.svc + " version=" + $h.version) Green
} catch {
  W ("  [注意] サービスが応答しません: " + $_.Exception.Message) Yellow
  W '  → エンジン直叩きに切り替わります（キャッシュ無し・遅い）'
}

W '' ; W '=== 4. 生成 ===' Cyan
$sw = [Diagnostics.Stopwatch]::StartNew()
$ErrorActionPreference = 'Continue'
& $Python -u $PyFile $JsonOut $OutDir --spk $Spk --speed $Speed --inton $Inton --svc $Svc --engine $Engine
$code = $LASTEXITCODE
$sw.Stop()
$ErrorActionPreference = 'Stop'
W ''
W ("  " + $rows.Count + " 行を " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " 秒（1行あたり " + [math]::Round($sw.Elapsed.TotalSeconds/[math]::Max(1,$rows.Count),2) + " 秒）") Cyan

W '' ; W '=== 5. できあがり ===' Cyan
$wavs = @(Get-ChildItem $OutDir -Filter '*.wav' -ErrorAction SilentlyContinue | Sort-Object Name)
$total = ($wavs | Measure-Object Length -Sum).Sum
W ("  " + $wavs.Count + " 本 / 合計 " + [math]::Round($total/1MB,1) + " MB")
$short = $wavs | Where-Object { $_.Length -lt 20KB }
if ($short) { W ("  [注意] 20KB 未満（短すぎ／失敗の疑い）: " + (($short | ForEach-Object Name) -join ', ')) Yellow }

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  make-lines.ps1
- json: $JsonOut ($($rows.Count) 行) / out: $OutDir
- spk=$Spk speed=$Speed inton=$Inton
- wav: $($wavs.Count) 本 / $([math]::Round($total/1MB,1)) MB / $([math]::Round($sw.Elapsed.TotalSeconds,1)) 秒
- exit: $code
"@
W ("  記録: " + $Log) Gray

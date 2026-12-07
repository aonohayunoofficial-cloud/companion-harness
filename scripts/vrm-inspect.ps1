# vrm-inspect.ps1 — 置いた VRM を実測し、ブラウザから見える所へコピーする
#   使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\scripts\vrm-inspect.ps1
#           ... -File "A:\workspace\assets\vrm\xxx.vrm"
#
# 置き場所
#   探す   : A:\workspace 配下の *.vrm（一番新しいもの）
#   公開先 : <harness>\harness\ui\screens\assets\vrm\
#   結果   : A:\workspace\results\vrm_report_<name>.json
#   ログ   : A:\workspace\SETUP-LOG.md
[CmdletBinding()]
param(
  [string]$File,
  [string]$Harness = 'A:\workspace\harness',
  [string]$Python  = 'python',
  [string]$Log     = 'A:\workspace\SETUP-LOG.md'
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

$report = Get-ChildItem -Path $Harness -Filter 'vrm_report.py' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $report) { W ("[NG] vrm_report.py が見つかりません: " + $Harness) Red; exit 1 }

if (-not $File) {
  $File = Get-ChildItem 'A:\workspace' -Filter '*.vrm' -Recurse -File -ErrorAction SilentlyContinue |
          Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object { $_.FullName }
}
if (-not $File -or -not (Test-Path $File)) { W '[NG] .vrm が見つかりません。-File で指定してください。' Red; exit 1 }
$f = Get-Item $File

$screens = Get-ChildItem -Path $Harness -Recurse -Directory -Filter 'screens' -ErrorAction SilentlyContinue | Select-Object -First 1
$pubDir  = Join-Path $screens.FullName 'assets\vrm'
$resDir  = 'A:\workspace\results'

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  入力VRM : " + $f.FullName + "  " + [math]::Round($f.Length/1MB,1) + " MB")
W ("  実測     : " + $report.FullName)
W ("  公開先   : " + $pubDir)
W ("  結果     : " + (Join-Path $resDir ("vrm_report_" + $f.BaseName + ".json")))

$cands = @($Python,'C:\Users\AgentUser\miniconda3\python.exe','C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe')
$py = ($cands | Where-Object { $_ -eq 'python' -or (Test-Path $_) } | Select-Object -First 1)

W '' ; W '=== 2. 実測 ===' Cyan
$o = Join-Path $env:TEMP 'vrm_report.json'
$e = Join-Path $env:TEMP 'vrm_report.err.txt'
$ErrorActionPreference = 'Continue'
& $py $report.FullName $f.FullName 2> $e | Out-File -FilePath $o -Encoding UTF8
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) {
  W ("[NG] 実測に失敗 exit=" + $code) Red
  if (Test-Path $e) { Get-Content $e -Tail 10 | ForEach-Object { W ("  ! " + $_) DarkGray } }
  exit $code
}
New-Item -ItemType Directory -Force -Path $resDir | Out-Null
Copy-Item $o (Join-Path $resDir ("vrm_report_" + $f.BaseName + ".json")) -Force
try {
  $j = [IO.File]::ReadAllText($o, [Text.Encoding]::UTF8) | ConvertFrom-Json
  W ("  version    : " + $j.version)
  W ("  bones      : " + @($j.bones).Count + " 本")
  W ("  expressions: " + (@($j.expressions) -join ', '))
  W ("  polygons   : " + [string]$j.polygons)
  W ("  materials  : " + $j.materials + " / textures " + $j.textures)
  W ("  height     : " + $j.height_m + " m")
  foreach ($k in @('title','author','licenseName','commercialUssageName','avatarPermission')) {
    $v = $j.meta.$k
    if ($v) { W ("  meta." + $k + " : " + $v) }
  }
  if ($j.warnings) { W ("  warnings: " + (@($j.warnings) -join ' / ')) Yellow }
  $have = @($j.expressions)
  $miss = @('blink','aa','joy') | Where-Object { $have -notcontains $_ }
  if ($miss) { W ("  [注意] 必須表情が無い: " + ($miss -join ', ')) Yellow } else { W '  必須表情(blink/aa/joy) あり' Green }
} catch { W ("  [注意] JSONを読めません: " + $_.Exception.Message) Yellow }

W '' ; W '=== 3. ブラウザから見える所へコピー ===' Cyan
if (-not (Test-Path $pubDir)) { New-Item -ItemType Directory -Force -Path $pubDir | Out-Null }
Copy-Item $f.FullName (Join-Path $pubDir $f.Name) -Force
W ("  " + (Join-Path $pubDir $f.Name)) Green

W '' ; W '=== 4. 次 ===' Cyan
W ("  powershell -ExecutionPolicy Bypass -File A:\workspace\scripts\rebuild-shell.ps1 -Avatar """ + (Join-Path $pubDir $f.Name) + """")
W '  ブラウザで shell_v3.html を開き直すと VRM が座ります（T=40秒固定）'

Add-Content -Path $Log -Encoding UTF8 -Value "`n## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  vrm-inspect.ps1`n- file: $($f.FullName)`n- public: $(Join-Path $pubDir $f.Name)`n- exit: $code`n"
W ("  記録: " + $Log) Gray

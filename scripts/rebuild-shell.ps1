# rebuild-shell.ps1 — 何も決め打ちしないビルド（v4）
#   使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\scripts\rebuild-shell.ps1
#           ... -Avatar "..."  -Preset 13  -Find
#
# 置き場所（実行時に builder から実測。推測しない）
#   探す : -Avatar → <Workspace> 配下の *.vrm → ダウンロード → デスクトップ（新しい順）
#   置く : builder が読む画面フォルダ（html と同じ所）＋ assets\vrm\ の両方
#   結果 : <画面フォルダ>\shell_v3.html
#   ログ : <Workspace>\SETUP-LOG.md
[CmdletBinding()]
param(
  [string]$Avatar,
  [double]$Preset,
  [string]$Workspace = 'A:\workspace',
  [string]$Harness,
  [string]$Python    = 'python',
  [string]$LogFile,
  [switch]$Find
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }
if (-not $Harness) { $Harness = Join-Path $Workspace 'harness' }
if (-not $LogFile) { $LogFile = Join-Path $Workspace 'SETUP-LOG.md' }

# ---- 1. builder を探す（import しない。ファイルとして実行する） ----
$builder = Get-ChildItem -Path $Harness -Filter 'gen_shell_v3.py' -Recurse -File -ErrorAction SilentlyContinue |
           Sort-Object FullName | Select-Object -First 1
if (-not $builder) {
  W ("[NG] gen_shell_v3.py が見つかりません: " + $Harness) Red
  W '   -Harness で harness の場所を指定してください。' Gray
  exit 1
}
$cands = @($Python,'C:\Users\AgentUser\miniconda3\python.exe','C:\Users\AgentUser\miniconda3\envs\cosyvoice\python.exe')
$py = ($cands | Where-Object { $_ -eq 'python' -or (Test-Path $_) } | Select-Object -First 1)

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  workspace : " + $Workspace)
W ("  harness   : " + $Harness)
W ("  python    : " + $py)
W ("  ログ      : " + $LogFile)
W ("  builder   : " + $builder.FullName)

# ---- 2. builder に「どこを読むか」を聞く（__main__ にしないのでビルドは走らない） ----
$probe = @'
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("genshell_probe", sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
print(json.dumps({"root": str(m.ROOT), "screens": str(m.SCREENS), "surfaces": str(m.SURFACE_ROOT)}, ensure_ascii=False))
'@
$probeFile = Join-Path ([IO.Path]::GetTempPath()) 'probe_paths.py'
[IO.File]::WriteAllText($probeFile, $probe, (New-Object Text.UTF8Encoding($false)))
$errFile = Join-Path ([IO.Path]::GetTempPath()) 'probe.err.txt'
$ErrorActionPreference = 'Continue'
$pj = & $py $probeFile $builder.FullName 2> $errFile
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0 -or -not $pj) {
  W ('[NG] builder からパスを聞けませんでした exit=' + $code) Red
  if (Test-Path $errFile) { Get-Content $errFile -Tail 8 | ForEach-Object { W ('  ! ' + $_) DarkGray } }
  exit 1
}
$P = ([string]$pj | ConvertFrom-Json)
$screens  = $P.screens
$surfaces = $P.surfaces
$vrmDirs  = @((Join-Path $screens 'assets\vrm'), $screens) | Select-Object -Unique

W '' ; W '=== 2. builder が実際に読む場所（実測） ===' Cyan
W ("  root        : " + $P.root)
W ("  画面        : " + $screens)
W ("  面素材      : " + $surfaces)
$sf = @()
if (Test-Path $surfaces) { $sf = @(Get-ChildItem $surfaces -File -ErrorAction SilentlyContinue) }
if ($sf.Count -eq 0) {
  W '  面素材数    : 0 ファイル  ← 床・壁は無地のまま' Yellow
  W '  直すには    : powershell -ExecutionPolicy Bypass -File "A:\workspace\scripts\get-surfaces.ps1" -Preset room' Yellow
} else {
  W ("  面素材数    : " + $sf.Count + " ファイル") Green
  foreach ($g in ($sf | Group-Object { ($_.BaseName -split '_')[0] } | Sort-Object Name)) { W ("    " + $g.Name + " : " + $g.Count) DarkGray }
  $need = @('floor_albedo','wall_back_albedo','ceiling_albedo')
  $miss = $need | Where-Object { -not ($sf.Name -contains ($_ + '.jpg')) }
  if ($miss) { W ("  [注意] 欠け: " + ($miss -join ', ')) Yellow }
}
W ("  VRM置き場   : " + ($vrmDirs -join '  /  '))

if ($Find) {
  W '' ; W '=== 構成（-Find） ===' Cyan
  Get-ChildItem -Path $P.root -Directory -ErrorAction SilentlyContinue | ForEach-Object { W ('  ' + $_.Name + '\') DarkGray }
  exit 0
}

# ---- 3. VRM を探す ----
W '' ; W '=== 3. VRM ===' Cyan
$src = $null
if ($Avatar) {
  if (Test-Path $Avatar) { $src = Get-Item $Avatar; W ('  指定      : ' + $src.FullName) }
  else { W ('  [注意] 指定パスが無いので探します: ' + $Avatar) Yellow }
}
if (-not $src) {
  $searchDirs = @($Workspace)
  if ($env:USERPROFILE) {
    $searchDirs += (Join-Path $env:USERPROFILE 'Downloads')
    $searchDirs += (Join-Path $env:USERPROFILE 'Desktop')
  }
  $found = @()
  foreach ($d in $searchDirs) {
    if (Test-Path $d) { $found += @(Get-ChildItem $d -Filter '*.vrm' -Recurse -File -ErrorAction SilentlyContinue) }
  }
  $found = @($found | Sort-Object LastWriteTime -Descending)
  if ($found.Count -eq 0) {
    W '[NG] .vrm が見つかりません。' Red
    W ('   探した場所: ' + ($searchDirs -join ' / ')) Gray
    W '   -Avatar "フルパス" で指定してください。' Gray
    exit 1
  }
  $src = $found[0]
  W ('  自動選択  : ' + $src.FullName + '  (' + [math]::Round($src.Length/1MB,1) + ' MB)')
  if ($found.Count -gt 1) {
    W ('  他候補    : ' + ($found.Count - 1) + ' 件') DarkGray
    $found | Select-Object -Skip 1 -First 5 | ForEach-Object { W ('    - ' + $_.FullName) DarkGray }
  }
}

# ---- 4. builder が読む場所へ配置（同じ所ならコピーしない） ----
W '' ; W '=== 4. 配置 ===' Cyan
$srcDir  = [IO.Path]::GetFullPath($src.DirectoryName).TrimEnd('\','/')
$srcName = $src.Name
foreach ($d in $vrmDirs) {
  if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
  $dstDir = [IO.Path]::GetFullPath((Resolve-Path -LiteralPath $d).Path).TrimEnd('\','/')
  $dst = Join-Path $dstDir $srcName
  if ($srcDir -eq $dstDir -or ([IO.Path]::GetFullPath($src.FullName) -eq [IO.Path]::GetFullPath($dst))) {
    W ('  既にここ : ' + $dst + '  (コピー不要)') DarkGray
  } else {
    Copy-Item -LiteralPath $src.FullName -Destination $dst -Force
    W ('  複製     : ' + $dst + '  ' + [math]::Round((Get-Item $dst).Length/1MB,1) + ' MB') Green
  }
}

# ---- 5. ビルド ----
W '' ; W '=== 5. ビルド ===' Cyan
if ($PSBoundParameters.ContainsKey('Preset')) {
  & $py $builder.FullName --avatar $srcName --preset $Preset
} else {
  & $py $builder.FullName --avatar $srcName
}
if ($LASTEXITCODE -ne 0) { W ('[NG] ビルド失敗 exit=' + $LASTEXITCODE) Red; exit $LASTEXITCODE }

$html = Join-Path $screens 'shell_v3.html'
if (-not (Test-Path $html)) { W '[NG] shell_v3.html が出ていません' Red; exit 1 }
$h   = Get-Item $html
$txt = [IO.File]::ReadAllText($h, [Text.Encoding]::UTF8)
W '' ; W '=== 6. 確認 ===' Cyan
W ('  ' + $h.FullName + '  ' + [math]::Round($h.Length/1KB,1) + ' KB') Green
$okAv = $txt.Contains('"' + $srcName + '"')
$okSf = [regex]::IsMatch($txt, '"floor"\s*:\s*\{\s*"repeat"')
W ('  VRM名の埋め込み  : ' + $(if ($okAv) { 'OK  ' + $srcName } else { 'NG 入っていません' })) $(if ($okAv) { 'Green' } else { 'Red' })
W ('  面素材の埋め込み : ' + $(if ($okSf) { 'OK（floor が入っています）' } else { '空（床・壁は無地）' })) $(if ($okSf) { 'Green' } else { 'Yellow' })

if (-not $okAv -or -not $okSf) { W '' ; W '  [NG] 未達の項目があります。上の 2. と 4. を見てください。' Red }

$logDir = Split-Path -Parent $LogFile
if ($logDir -and -not (Test-Path $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
Add-Content -Path $LogFile -Encoding UTF8 -Value ("`n## " + (Get-Date).ToString('yyyy-MM-dd HH:mm') + "  rebuild-shell v4`n- builder: " + $builder.FullName + "`n- screens: " + $screens + "`n- surfaces: " + $surfaces + " (" + $sf.Count + " files)`n- vrm: " + $src.FullName + "`n- html: " + $h.FullName + " (" + $h.Length + " bytes)`n- checks: avatar=" + $okAv + " floor=" + $okSf + "`n")
W '' ; W ('  ログ: ' + $LogFile) Gray
W '  ブラウザで shell_v3.html を開き直してください（T=40秒で VRM が座ります）' Cyan

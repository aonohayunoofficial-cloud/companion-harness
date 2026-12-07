# get-surfaces.ps1 — 床・壁・天井・机のテクスチャを取得し、受け口の命名で置く
#   取得元: ambientCG（CC0 1.0 / クレジット不要・商用可）
#
# 使い方
#   powershell -ExecutionPolicy Bypass -File A:\workspace\scripts\get-surfaces.ps1 -List
#   powershell ... -Slot floor -Asset WoodFloor051
#   powershell ... -Preset room        … 床・奥壁・左壁・天井・机をまとめて
#
# 置き場所
#   出力 : builder が読む assets\surfaces\（template の隣。実測して決める。floor_albedo.jpg 等）
#   作業 : A:\workspace\downloads\surfaces\  （落とした zip と展開先）
#   ログ : A:\workspace\SETUP-LOG.md
#
# 受け口の命名（surface_slots.py が読む名前）
#   floor_albedo / floor_normal / floor_roughness / floor_ao
#   wall_back_* / wall_left_* / ceiling_* / desk_*
[CmdletBinding()]
param(
  [string]$Slot,
  [string]$Asset,
  [ValidateSet('1K','2K','4K')][string]$Res = '2K',
  [ValidateSet('room','floor','none')][string]$Preset = 'none',
  [switch]$List,
  [string]$Workspace = 'A:\workspace',
  [string]$OutDir,
  [string]$MirrorDir,
  [string]$WorkDir,
  [string]$Log
)
$ErrorActionPreference = 'Stop'
# 出力先は決め打ちしない。builder が読むテンプレートの隣（assets\surfaces）を実測して決める
if (-not $OutDir) {
  $tpl = Get-ChildItem -Path $Workspace -Filter 'shell_v3.template.html' -Recurse -File -ErrorAction SilentlyContinue |
         Select-Object -First 1
  if ($tpl) { $OutDir = Join-Path $tpl.DirectoryName 'assets\surfaces' }
  else { $OutDir = Join-Path $Workspace 'harness\ui\screens\assets\surfaces' }
}
if (-not $MirrorDir) { $MirrorDir = Join-Path $Workspace 'assets\surfaces' }
if (-not $WorkDir)   { $WorkDir   = Join-Path $Workspace 'downloads\surfaces' }
if (-not $Log)       { $Log       = Join-Path $Workspace 'SETUP-LOG.md' }
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if ($List) {
  W '' ; W '=== ambientCG の床材（CC0） ===' Cyan
  $j = Invoke-RestMethod -Uri 'https://ambientcg.com/api/v2/full_json?type=Material&category=WoodFloor&limit=40'
  $j.foundAssets | ForEach-Object { W ("  {0,-16} {1}" -f $_.assetId, $_.displayName) }
  W ''
  W '  例: -Slot floor -Asset WoodFloor051'
  exit 0
}

W '' ; W '=== 置き場所 ===' Cyan
W ("  出力 : " + $OutDir)
W ("  控え : " + $MirrorDir)
W ("  作業 : " + $WorkDir)
W ("  ログ : " + $Log)
foreach ($d in @($OutDir,$WorkDir)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null; W ("  作成 " + $d) Green } }

# まとめて入れる組み合わせ（見た目の基準: 明るい木の床＋生成りの壁）
$jobs = @()
if ($Preset -eq 'room') {
  $jobs = @(
    @{ Slot='floor';      Asset='WoodFloor051' },
    @{ Slot='desk';       Asset='WoodFloor064' },
    @{ Slot='wall_back';  Asset='PaintedPlaster017' },
    @{ Slot='wall_left';  Asset='PaintedPlaster017' },
    @{ Slot='ceiling';    Asset='PaintedPlaster017' }
  )
} elseif ($Slot -and $Asset) {
  $jobs = @(@{ Slot=$Slot; Asset=$Asset })
} else {
  W '[NG] -Slot と -Asset を両方指定するか、-Preset room を使うか、-List で候補を見てください。' Red
  exit 1
}

$kindMap = [ordered]@{
  'albedo'    = @('_Color','_Albedo','_Diffuse')
  'normal'    = @('_NormalGL','_Normal')
  'roughness' = @('_Roughness')
  'ao'        = @('_AmbientOcclusion','_AO')
}

$all = @()
foreach ($job in $jobs) {
  $s = $job.Slot; $a = $job.Asset
  $zipName = "${a}_${Res}-JPG.zip"
  $zip = Join-Path $WorkDir $zipName
  W '' ; W ("=== {0} <- {1} ({2}) ===" -f $s, $a, $Res) Cyan
  if (-not (Test-Path $zip)) {
    $url = "https://ambientcg.com/get?file=$zipName"
    W ("  取得 " + $url)
    try { Invoke-WebRequest -Uri $url -OutFile $zip -TimeoutSec 300 -UseBasicParsing }
    catch { W ("  [NG] 取得できません: " + $_.Exception.Message) Red; continue }
  } else { W ("  既にあり " + $zip) DarkGray }
  $sz = [math]::Round((Get-Item $zip).Length/1MB,1)
  W ("  " + $sz + " MB")

  $ex = Join-Path $WorkDir ($a + '_' + $Res)
  if (-not (Test-Path $ex)) { Expand-Archive -Path $zip -DestinationPath $ex -Force }
  $files = Get-ChildItem $ex -File -Filter '*.jpg'
  W ("  中のJPG " + $files.Count + " 枚")

  foreach ($k in $kindMap.Keys) {
    $hit = $null
    foreach ($pat in $kindMap[$k]) {
      $hit = $files | Where-Object { $_.Name -like ("*" + $pat + "*") } | Select-Object -First 1
      if ($hit) { break }
    }
    $dst = Join-Path $OutDir ("{0}_{1}.jpg" -f $s, $k)
    if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }
    if ($MirrorDir -and -not (Test-Path $MirrorDir)) { New-Item -ItemType Directory -Force -Path $MirrorDir | Out-Null }
    if ($hit) {
      Copy-Item $hit.FullName $dst -Force
      if ($MirrorDir) { Copy-Item $hit.FullName (Join-Path $MirrorDir ("{0}_{1}.jpg" -f $s, $k)) -Force }
      W ("  {0,-10} <- {1}" -f $k, $hit.Name) Green
      $all += $dst
    } elseif ($k -ne 'ao') {
      W ("  {0,-10} 見つからず（この面は albedo のみでも動く）" -f $k) Yellow
    }
  }
}

W '' ; W '=== できあがり ===' Cyan
Get-ChildItem $OutDir -File | Sort-Object Name | ForEach-Object { W ("  {0,-26} {1,8} KB" -f $_.Name, [math]::Round($_.Length/1KB,1)) }
$need = @('floor','desk','wall_back','wall_left','ceiling')
$missing = $need | Where-Object { -not (Test-Path (Join-Path $OutDir ($_ + '_albedo.jpg'))) }
if ($missing) { W ("  未設定の面: " + ($missing -join ', ')) Yellow } else { W '  5面すべて albedo あり' Green }
W ''
W '  次: shell を作り直す（テクスチャはビルド時に読み込まれる）'
W '      powershell -ExecutionPolicy Bypass -File A:\workspace\scripts\rebuild-shell.ps1'

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  get-surfaces.ps1
- preset: $Preset / slot: $Slot / asset: $Asset / res: $Res
- out: $OutDir ($($all.Count) 枚)
"@
W ("  記録: " + $Log) Gray

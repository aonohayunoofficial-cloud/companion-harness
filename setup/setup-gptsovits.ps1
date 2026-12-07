# setup-gptsovits.ps1 -- GPT-SoVITS 統合パッケージを「指定した場所」へ入れて、起動確認まで
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\setup-gptsovits.ps1
[CmdletBinding()]
param(
  [string]$Dest      = 'A:\workspace\tools\GPT-SoVITS',
  [string]$Downloads = 'A:\workspace\downloads',
  [string]$Log       = 'A:\workspace\SETUP-LOG.md',
  [string]$Name      = 'GPT-SoVITS-v5-20261005.7z',
  [long]  $Size      = 10869111823,
  [string]$Base      = 'https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main',
  [switch]$NoExtract
)
$ErrorActionPreference = 'Stop'
function W($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }
function GB($b) { [math]::Round($b / 1GB, 2) }

W ''
W '== setup-gptsovits.ps1 ==' Cyan
W ''
W 'インストール先（展開先）' Yellow
W "  $Dest"
W 'ダウンロードの一時置き場' Yellow
W "  $Downloads\$Name"
W 'ログ' Yellow
W "  $Log"

foreach ($d in @($Downloads, (Split-Path $Dest), (Split-Path $Log))) {
  if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
}

# --- 空き容量: 取得 10.1GB + 展開 11GB を同時に必要とする
$drive = (Split-Path $Dest -Qualifier).TrimEnd(':')
$freeGB = GB (Get-PSDrive $drive).Free
$needGB = [math]::Round((GB $Size) * 1.06 + (GB $Size) * 1.10, 1)
W ''
W ("{0}: 空き {1} GB / 必要 約 {2} GB（取得＋展開）" -f $drive, $freeGB, $needGB) $(if ($freeGB -lt $needGB) { 'Yellow' } else { 'Gray' })
if (-not $NoExtract -and $freeGB -lt $needGB) {
  W "[NG] 空きが足りません。{0} GB 必要、{1} GB しかありません。" Red -f $needGB, $freeGB
  W '  取得だけするなら -NoExtract を付けてください（展開は後日）。'
  exit 1
}

# --- 取得（再開可能）
$skipExtract = $false
$arc = Join-Path $Downloads $Name
$url = "$Base/$Name" + '?download=true'
if ((Test-Path $arc) -and (Get-Item $arc).Length -gt $Size) {
  W '既存ファイルが期待より大きいので削除して取り直します' Yellow
  Remove-Item $arc -Force
}
if (-not (Test-Path $arc) -or (Get-Item $arc).Length -ne $Size) {
  if (Test-Path $arc) { W ("続きから取得: {0} バイト済み" -f (Get-Item $arc).Length) Cyan }
  else { W "取得開始: $Name（10.1GB・回線次第で20〜60分）" Cyan }
  $ErrorActionPreference = 'Continue'
  & curl.exe -sS -L -C - --retry 5 --retry-all-errors --speed-limit 10240 --speed-time 120 -o $arc $url
  $ErrorActionPreference = 'Stop'
}
if (-not (Test-Path $arc)) { W '[NG] 取得できませんでした。' Red; exit 1 }
$got = (Get-Item $arc).Length
if ($got -ne $Size) {
  W ("[NG] サイズ不一致: {0} バイト（期待 {1} / 差 {2}）" -f $got, $Size, ($Size - $got)) Red
  W '  もう一度実行すると続きから取ります。'
  exit 1
}
W ("アーカイブ OK: {0} バイト ({1} GB)" -f $got, (GB $got)) Green

if ($NoExtract) { W 'NoExtract のため展開せず終了します。' Yellow; exit 0 }

# --- 7-Zip
$sevenZip = @("$env:ProgramFiles\7-Zip\7z.exe", "${env:ProgramFiles(x86)}\7-Zip\7z.exe") |
            Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $sevenZip) {
  $c = Get-Command 7z.exe -ErrorAction SilentlyContinue
  if ($c) { $sevenZip = $c.Source }
}
if (-not $sevenZip) {
  W '[NG] 7z.exe が見つかりません。7-Zip を入れてから再実行してください。' Red
  W '  入手: https://www.7-zip.org/'
  exit 1
}
W "7-Zip: $sevenZip" Gray

# --- 展開（既存があれば上書きしない）
$alreadyThere = (Test-Path $Dest) -and
                (@(Get-ChildItem $Dest -Force -ErrorAction SilentlyContinue).Count -gt 0)
if ($alreadyThere) {
  # 展開済みかどうかだけ判定して、済んでいれば展開を飛ばす（再実行を安全にする）
  $pre = @(Get-ChildItem $Dest -Filter *.bat -Depth 0 -ErrorAction SilentlyContinue)
  if ($pre.Count -gt 0 -or (Test-Path (Join-Path $Dest 'GPT_SoVITS'))) {
    W "[SKIP] 展開済みと判断しました（$Dest）。展開は行いません。" Yellow
    $skipExtract = $true
  } else {
    W "[NG] $Dest に中身がありますが、GPT-SoVITS の構成ではありません。" Red
    W '  中身を別へ移すか、-Dest で別の場所を指定してください。'
    exit 1
  }
} else {
  New-Item -ItemType Directory -Force -Path $Dest | Out-Null
}
if (-not $skipExtract) {
  W '展開中（10GB・5〜15分）...' Cyan
  & $sevenZip x $arc "-o$Dest" -y | Out-Null
  if ($LASTEXITCODE -ne 0) { W "[NG] 7-Zip が失敗しました (exit=$LASTEXITCODE)" Red; exit 1 }
}

# --- 入れ子を1段ずつ直す（bat と GPT_SoVITS が同居するまで・最大3回）
$batNames = @('go-webui.bat', '_go-webui.bat', 'webui.bat', '启动-webui.bat')
function Find-Bat([string]$root) {
  foreach ($n in $batNames) {
    $h = Get-ChildItem $root -Filter $n -Recurse -Depth 2 -ErrorAction SilentlyContinue |
         Select-Object -First 1
    if ($h) { return $h.FullName }
  }
  return $null
}
for ($k = 1; $k -le 3; $k++) {
  $b = Find-Bat $Dest
  if (-not $b) { break }
  $dir = Split-Path $b
  if ($dir.TrimEnd('\') -ieq $Dest.TrimEnd('\')) { break }
  W ("入れ子を修正: {0} → {1}" -f $dir, $Dest) Yellow
  Get-ChildItem $dir -Force | ForEach-Object { Move-Item $_.FullName $Dest -Force }
  Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
}

# --- 判定
$bat   = Find-Bat $Dest
$gsv   = Test-Path (Join-Path $Dest 'GPT_SoVITS')
$rt    = Test-Path (Join-Path $Dest 'runtime')
W ''
W ("go-webui.bat : {0}" -f [bool]$bat) $(if ($bat) { 'Green' } else { 'Red' })
W ("GPT_SoVITS   : {0}" -f $gsv)     $(if ($gsv) { 'Green' } else { 'Red' })
W ("runtime      : {0}" -f $rt)      $(if ($rt)  { 'Green' } else { 'Yellow' })
if ($bat) { W ("  {0}" -f $bat) }

# --- ffmpeg / ffprobe（GPT-SoVITS のルートに必要）
$ffBase = 'https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main'
$ErrorActionPreference = 'Continue'   # curl の標準エラーで止まらないようにする
foreach ($exe in @('ffmpeg.exe', 'ffprobe.exe')) {
  $t = Join-Path $Dest $exe
  if ((Test-Path $t) -and (Get-Item $t).Length -gt 100000) { W ("{0}: 既にあり ({1} バイト)" -f $exe, (Get-Item $t).Length) DarkGray; continue }
  if (Test-Path $t) { Remove-Item $t -Force -ErrorAction SilentlyContinue }  # 0バイトの残骸を消す
  W ("{0} を取得 → {1}" -f $exe, $t) Cyan
  & curl.exe -sS -L --retry 3 --retry-all-errors -o $t "$ffBase/$exe"
  if ((Test-Path $t) -and (Get-Item $t).Length -gt 100000) {
    W ("  OK {0} バイト" -f (Get-Item $t).Length) Green
  } else {
    W ("  [NG] {0} を取得できませんでした。手動で置いてください:" -f $exe) Yellow
    W ("    {0}/{1}" -f $ffBase, $exe)
    W ("    保存先: {0}" -f $t)
  }
}
$ErrorActionPreference = 'Stop'
$ffOK = (Test-Path (Join-Path $Dest 'ffmpeg.exe')) -and (Test-Path (Join-Path $Dest 'ffprobe.exe'))
W ("ffmpeg/ffprobe : {0}" -f $ffOK) $(if ($ffOK) { 'Green' } else { 'Yellow' })

# --- 記録
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm'
$block = @()
$block += ""
$block += "## $stamp GPT-SoVITS 導入"
$block += ""
$block += "- **展開先: $Dest**"
$block += "- アーカイブ: $Name ($got バイト / $(GB $got) GB) → $arc"
$block += "- 7-Zip: $sevenZip"
$block += "- go-webui.bat: $([bool]$bat) / GPT_SoVITS: $gsv / runtime: $rt / ffmpeg: $ffOK"
$block += "- 起動: $bat"
$block += "- WebUI: http://127.0.0.1:9880 （起動後に表示されるURLを使う）"
$block += "- 参照音声の置き場: A:\workspace\refaudio\（5秒で zero-shot）"
Add-Content -Path $Log -Value $block -Encoding UTF8

W ''
W '== 完了 ==' Cyan
W ''
if ($bat) {
  W '次にやること:' Yellow
  W "  1. $bat をダブルクリック"
  W '  2. ブラウザの URL を控える（多くは http://127.0.0.1:9880）'
  W '  3. 参照音声を A:\workspace\refaudio\ に置く（5秒以上・1人・雑音なし）'
}
W ''
W 'PASTE START' Yellow
W ("GPT-SoVITS: {0}" -f $Dest)
W ("archive {0} バイト / bat {1} / GPT_SoVITS {2} / runtime {3} / ffmpeg {4}" -f $got, [bool]$bat, $gsv, $rt, $ffOK)
if ($bat) { W ("bat: {0}" -f $bat) }
W 'PASTE END' Yellow

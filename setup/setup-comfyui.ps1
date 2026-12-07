# setup-comfyui.ps1 --- ComfyUI を A:\ComfyUI に展開し、起動できる状態にして、記録まで残す
#
# 置き場所（これ以外に置かない）: A:\workspace\setup-comfyui.ps1
# 実行:
#   powershell -ExecutionPolicy Bypass -File A:\workspace\setup-comfyui.ps1
#
# 前提: A:\workspace\downloads\ に ComfyUI の .7z（または .zip）が入っていること
# やること: サイズ照合 -> 7-Zip 確認 -> 展開 -> ネスト修正 -> 起動判定 -> SETUP-LOG.md へ記録
# 消すもの: 空になった入れ子フォルダのみ。checkpoint とアーカイブは消さない。
param(
    [string]$Archive = '',
    [string]$Target  = 'A:\ComfyUI',
    [string]$Log     = 'A:\workspace\SETUP-LOG.md'
)
$ErrorActionPreference = 'Continue'
$Root = 'A:\workspace'
$dl   = Join-Path $Root 'downloads'
$EXPECT = 2107960067   # ComfyUI_windows_portable_nvidia.7z (v0.47.0) の実測バイト数

Write-Host "== setup-comfyui.ps1 ==" -ForegroundColor Cyan
Write-Host "スクリプト: $PSCommandPath"
Write-Host "展開先    : $Target"
Write-Host "記録先    : $Log"
Write-Host ""

# --- 1. アーカイブを決める ---
Write-Host "== 1. アーカイブ ==" -ForegroundColor Cyan
if (-not $Archive) {
    if (-not (Test-Path $dl)) {
        Write-Host "[NG] $dl がありません。先に downloads フォルダを作り、そこへ .7z を置いてください。" -ForegroundColor Red
        exit 1
    }
    $cands = @(Get-ChildItem $dl -File | Where-Object { $_.Extension -in '.7z', '.zip' -and $_.Name -match 'comfyui' })
    if ($cands.Count -eq 0) {
        Write-Host "[NG] $dl に ComfyUI の .7z / .zip がありません。中身:" -ForegroundColor Red
        Get-ChildItem $dl -File | ForEach-Object { Write-Host ("   {0}  ({1:N0} B)" -f $_.Name, $_.Length) }
        exit 1
    }
    if ($cands.Count -gt 1) {
        Write-Host "[注意] 候補が $($cands.Count) 個。大きい方を使います:" -ForegroundColor Yellow
        $cands | Sort-Object Length -Descending | ForEach-Object { Write-Host ("   {0}  ({1:N0} B / {2:N1} MB)" -f $_.Name, $_.Length, ($_.Length / 1MB)) }
    }
    $Archive = ($cands | Sort-Object Length -Descending | Select-Object -First 1).FullName
}
$arc = Get-Item $Archive
Write-Host ("対象  : {0}" -f $arc.FullName)
Write-Host ("サイズ: {0:N0} バイト ({1:N1} MB)" -f $arc.Length, ($arc.Length / 1MB))

$sizeOk = $false
if ($arc.Extension -eq '.7z' -and $arc.Name -match 'nvidia' -and $arc.Name -notmatch 'cu126' -and $arc.Name -notmatch 'arm64') {
    if ($arc.Length -eq $EXPECT) {
        $sizeOk = $true
        Write-Host "サイズ一致（完全に落ちています）" -ForegroundColor Green
    } else {
        Write-Host ("[NG] 期待 {0:N0} バイトに対し {1:N0} バイト。{2:N0} バイト足りません。" -f $EXPECT, $arc.Length, ($EXPECT - $arc.Length)) -ForegroundColor Red
        Write-Host "     GET-COMFYUI.ps1 で続きを取ってから、もう一度これを実行してください。"
        exit 2
    }
} else {
    Write-Host "[情報] 標準NVIDIA版(.7z)以外なのでサイズ照合は省略して続行します。" -ForegroundColor Yellow
}

# --- 2. 7-Zip ---
Write-Host ""
Write-Host "== 2. 7-Zip ==" -ForegroundColor Cyan
$sevenZip = $null
foreach ($p in @('C:\Program Files\7-Zip\7z.exe', 'C:\Program Files (x86)\7-Zip\7z.exe')) {
    if (Test-Path $p) { $sevenZip = $p; break }
}
if (-not $sevenZip) {
    $c = Get-Command 7z.exe -ErrorAction SilentlyContinue
    if ($c) { $sevenZip = $c.Source }
}
if (-not $sevenZip) {
    Write-Host "[NG] 7-Zip が見つかりません。https://7-zip.org/ から入れてから再実行してください。" -ForegroundColor Red
    exit 3
}
Write-Host "7-Zip: $sevenZip"

# --- 3. 展開 ---
Write-Host ""
Write-Host "== 3. 展開 ==" -ForegroundColor Cyan
if (Test-Path $Target) {
    $n = @(Get-ChildItem $Target -Force -ErrorAction SilentlyContinue).Count
    if ($n -gt 0) {
        Write-Host "[止めました] $Target に既に $n 個の中身があります。上書きしません。" -ForegroundColor Red
        Write-Host "  別名で展開したい場合: これを -Target A:\ComfyUI2 のように指定して再実行。"
        Write-Host "  中身を捨ててよいと確認できた場合だけ、手で空にしてから再実行してください。"
        exit 4
    }
} else {
    New-Item -ItemType Directory -Force -Path $Target | Out-Null
}
Write-Host "展開先: $Target"
$sw = [Diagnostics.Stopwatch]::StartNew()
& $sevenZip x $arc.FullName "-o$Target" -y -bso0 -bsp0
$code = $LASTEXITCODE
$sw.Stop()
Write-Host ("7z 終了コード {0} / {1:N0} 秒" -f $code, $sw.Elapsed.TotalSeconds)
if ($code -ne 0) {
    Write-Host "[NG] 展開に失敗しました（コード $code）。空き容量とアーカイブの破損を確認してください。" -ForegroundColor Red
    exit 5
}

# --- 4. ネスト修正 ---
Write-Host ""
Write-Host "== 4. 位置の正規化 ==" -ForegroundColor Cyan
$round = 0
while ($round -lt 3) {
    $round++
    $bat = @(Get-ChildItem $Target -Filter 'run_nvidia_gpu.bat' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($bat.Count -eq 0) {
        Write-Host "[NG] run_nvidia_gpu.bat が $Target の下に見つかりません。" -ForegroundColor Red
        break
    }
    $inner = $bat[0].Directory.FullName
    if ($inner -eq $Target) {
        Write-Host "位置は正しい（入れ子なし）"
        break
    }
    Write-Host "入れ子を検出: $inner"
    Write-Host "  → 中身を $Target へ移します（$round 回目）"
    Get-ChildItem $inner -Force | Move-Item -Destination $Target -Force -ErrorAction Continue
    Remove-Item $inner -Recurse -Force -ErrorAction SilentlyContinue
}

# --- 5. 判定 ---
Write-Host ""
Write-Host "== 5. 起動できるか ==" -ForegroundColor Cyan
$okBat = Test-Path (Join-Path $Target 'run_nvidia_gpu.bat')
$okPy  = Test-Path (Join-Path $Target 'python_embeded\python.exe')
Write-Host ("run_nvidia_gpu.bat       : {0}" -f $okBat)
Write-Host ("python_embeded\python.exe: {0}" -f $okPy)

$ckDir = Join-Path $Target 'models\checkpoints'
$ckN = 0
$ckGB = 0
if (Test-Path $ckDir) {
    $ckf = @(Get-ChildItem $ckDir -File -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne 'put_checkpoints_here' })
    $ckN = $ckf.Count
    if ($ckN -gt 0) { $ckGB = [math]::Round((($ckf | Measure-Object -Property Length -Sum).Sum / 1GB), 2) }
}
Write-Host ("checkpoint               : {0} 個 ({1} GB)" -f $ckN, $ckGB)

# --- 6. 記録 ---
Write-Host ""
Write-Host "== 6. 記録（SETUP-LOG.md） ==" -ForegroundColor Cyan
if (-not (Test-Path (Split-Path $Log -Parent))) { New-Item -ItemType Directory -Force -Path (Split-Path $Log -Parent) | Out-Null }
if (-not (Test-Path $Log)) {
    @('# SETUP-LOG --- 受領物と準備物の記録', '', 'setup-comfyui.ps1 / record-setup.ps1 が追記する。手で書き換えない。', '') |
        Out-File $Log -Encoding UTF8
}
$hash = ''
try { $hash = (Get-FileHash $arc.FullName -Algorithm SHA256).Hash } catch { $hash = '(取得失敗)' }
$rec = @(
    "## 記録 $(Get-Date -Format 'yyyy-MM-dd HH:mm')  setup-comfyui",
    '',
    "- アーカイブ: $($arc.Name)",
    "- サイズ: $($arc.Length) バイト / 期待値一致: $sizeOk",
    "- SHA256: $hash",
    "- 展開先: $Target",
    "- run_nvidia_gpu.bat: $okBat / python_embeded: $okPy",
    "- checkpoint: $ckN 個 ($ckGB GB)",
    "- 7-Zip: $sevenZip",
    ''
)
$rec | Out-File $Log -Append -Encoding UTF8
Write-Host "追記しました: $Log"

# --- 7. 結論 ---
Write-Host ""
if ($okBat -and $okPy) {
    Write-Host "== 完了: 起動できます ==" -ForegroundColor Green
    Write-Host "  1) $Target\run_nvidia_gpu.bat をダブルクリック"
    Write-Host "  2) ブラウザで http://127.0.0.1:8188 が開く"
    Write-Host "  3) 次は checkpoint を $Target\models\checkpoints\ へ"
    exit 0
} else {
    Write-Host "== 未完成 ==" -ForegroundColor Red
    Write-Host "  次で本体の位置を探してください:"
    Write-Host "  Get-ChildItem A:\ -Filter run_nvidia_gpu.bat -Recurse -ErrorAction SilentlyContinue | Select-Object FullName"
    exit 6
}

# record-setup.ps1 --- 受領物・準備物を1か所に記録する
# 使い方: powershell -ExecutionPolicy Bypass -File .\record-setup.ps1
# 結果: A:\workspace\SETUP-LOG.md に追記 + 画面に「貼り付け用」ブロックを表示

$ErrorActionPreference = 'Continue'
$Root = 'A:\workspace'
$Log  = Join-Path $Root 'SETUP-LOG.md'

if (-not (Test-Path $Root)) { New-Item -ItemType Directory -Path $Root | Out-Null }

$lines = New-Object System.Collections.Generic.List[string]
$now = Get-Date -Format 'yyyy-MM-dd HH:mm'
$lines.Add("")
$lines.Add("## 記録 $now")
$lines.Add("")

# --- 1. 環境 ---
$lines.Add("### 環境")
$gpu = & nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>$null
if ($gpu) { $lines.Add("- GPU: $gpu") } else { $lines.Add("- GPU: (nvidia-smi が応答しない)") }
$py = (& python --version 2>&1) -join ' '
$lines.Add("- Python: $py")
$where = (& where.exe python 2>&1) -join ' / '
$lines.Add("- Python の場所: $where")
foreach ($d in @('A','B','C')) {
    $dr = Get-PSDrive $d -ErrorAction SilentlyContinue
    if ($dr) {
        $free = [math]::Round($dr.Free / 1GB, 1)
        $used = [math]::Round($dr.Used / 1GB, 1)
        $lines.Add("- ${d}: 空き ${free} GB / 使用 ${used} GB")
    }
}
$olv = (& ollama --version 2>&1) -join ' '
$lines.Add("- Ollama: $olv")
$lines.Add("")
$lines.Add("ollama list:")
$lines.Add('```')
(& ollama list 2>&1) | ForEach-Object { $lines.Add($_) }
$lines.Add('```')
$lines.Add("")

# --- 2. ダウンロード（展開前のまま置いたもの） ---
$lines.Add("### downloads\ に置いたファイル")
$dl = Join-Path $Root 'downloads'
if (Test-Path $dl) {
    $fs = Get-ChildItem $dl -File | Sort-Object Name
    if ($fs.Count -eq 0) { $lines.Add("- (空)") }
    foreach ($f in $fs) {
        $mb = [math]::Round($f.Length / 1MB, 1)
        $lines.Add("- **$($f.Name)** / $($f.Length) バイト ($mb MB) / $($f.LastWriteTime.ToString('yyyy-MM-dd HH:mm'))")
        $lines.Add("  - SHA256: $((Get-FileHash $f.FullName -Algorithm SHA256).Hash)")
    }
} else {
    $lines.Add("- (downloads フォルダが無い)")
}
$lines.Add("")

# --- 3. 展開済み・導入済み ---
$lines.Add("### 導入の状態")
$comfy = 'A:\ComfyUI'   # §0-F-6: A:\comfyui と同一。ここだけルート直下
if (Test-Path $comfy) {
    $lines.Add("- ComfyUI: あり ($comfy)")
    $bat = Get-ChildItem $comfy -Filter 'run_*.bat' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name
    $lines.Add("  - 起動bat: $($bat -join ', ')")
    $ckptDir = Join-Path $comfy 'models\checkpoints'
    if (Test-Path $ckptDir) {
        $ck = Get-ChildItem $ckptDir -File -ErrorAction SilentlyContinue
        if ($ck.Count -eq 0) { $lines.Add("  - checkpoint: (空)") }
        foreach ($c in $ck) {
            $gb = [math]::Round($c.Length / 1GB, 2)
            $lines.Add("  - checkpoint: **$($c.Name)** / $($c.Length) バイト ($gb GB)")
            $lines.Add("    - SHA256: $((Get-FileHash $c.FullName -Algorithm SHA256).Hash)")
        }
    }
    $cnDir = Join-Path $comfy 'custom_nodes'
    if (Test-Path $cnDir) {
        $cn = Get-ChildItem $cnDir -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name
        $lines.Add("  - custom_nodes: $($cn -join ', ')")
    }
} else {
    $lines.Add("- ComfyUI: なし")
}
$tools = @(
    @{n='7-Zip';        p='C:\Program Files\7-Zip\7z.exe'},
    @{n='aria2';        p='aria2c.exe'},
    @{n='ffmpeg';       p='ffmpeg.exe'},
    @{n='Blender';      p='C:\Program Files\Blender Foundation'}
)
foreach ($t in $tools) {
    $hit = $null
    if ($t.p -like '*\*') { if (Test-Path $t.p) { $hit = $t.p } }
    else { $c = Get-Command $t.p -ErrorAction SilentlyContinue; if ($c) { $hit = $c.Source } }
    if ($hit) { $lines.Add("- $($t.n): あり ($hit)") } else { $lines.Add("- $($t.n): 見つからない") }
}
foreach ($g in @('AivisSpeech','GPT-SoVITS','CosyVoice')) {
    $found = Get-ChildItem $Root -Directory -Recurse -Depth 2 -ErrorAction SilentlyContinue |
             Where-Object { $_.Name -like "*$g*" } | Select-Object -First 1
    if ($found) { $lines.Add("- $g: あり ($($found.FullName))") } else { $lines.Add("- $g: 見つからない") }
}
$lines.Add("")

# --- 3b. ComfyUI の重複検出（大文字小文字を無視） ---
$lines.Add("### ComfyUI の候補（重複していないか）")
$cands = @()
foreach ($parent in @($Root, 'A:\')) {
    if (Test-Path $parent) {
        Get-ChildItem $parent -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name.ToLower() -like '*comfyui*' } |
            ForEach-Object { $cands += $_.FullName }
    }
}
$cands = $cands | Select-Object -Unique
if ($cands.Count -eq 0) { $lines.Add("- (候補なし)") }
foreach ($cd in $cands) {
    $hasBat = @(Get-ChildItem $cd -Filter 'run_*.bat' -File -ErrorAction SilentlyContinue).Count
    $hasPy  = Test-Path (Join-Path $cd 'python_embeded\python.exe')
    $ckPath = Join-Path $cd 'models\checkpoints'
    $ckN = 0; $ckGB = 0
    if (Test-Path $ckPath) {
        $ckFiles = @(Get-ChildItem $ckPath -File -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne 'put_checkpoints_here' })
        $ckN = $ckFiles.Count
        if ($ckN -gt 0) { $ckGB = [math]::Round((($ckFiles | Measure-Object -Property Length -Sum).Sum / 1GB), 2) }
    }
    $pyFlag = 'なし'
    if ($hasPy) { $pyFlag = 'あり' }
    $tag = '未完成'
    if ($hasBat -gt 0 -and $hasPy) { $tag = 'portable完成' }
    elseif ($hasBat -eq 0 -and $hasPy) { $tag = '変則' }
    $lines.Add("- **$cd** [$tag] / 起動bat $hasBat 個 / 同梱Python $pyFlag / checkpoint $ckN 個 ($ckGB GB)")
}

# --- 4. 素材（未着でも状態を残す） ---
$lines.Add("### 素材")
$av = Join-Path $Root 'avatars'
$vrm = @()
if (Test-Path $av) { $vrm = Get-ChildItem $av -Filter '*.vrm' -Recurse -ErrorAction SilentlyContinue }
if ($vrm.Count -eq 0) { $lines.Add("- VRM: (なし)") }
foreach ($v in $vrm) { $lines.Add("- VRM: $($v.Name) / $($v.Length) バイト / SHA256 $((Get-FileHash $v.FullName -Algorithm SHA256).Hash)") }
$surf = Join-Path $Root 'harness\ui\screens\assets\surfaces'
if (Test-Path $surf) {
    $imgs = Get-ChildItem $surf -File -ErrorAction SilentlyContinue
    if ($imgs.Count -eq 0) { $lines.Add("- 面テクスチャ: (空)") }
    foreach ($i in $imgs) { $lines.Add("- 面: $($i.Name) / $($i.Length) バイト") }
} else { $lines.Add("- 面テクスチャ: (フォルダが無い → harness 未展開？)") }
$props = Join-Path $Root 'harness\ui\screens\assets\props'
if (Test-Path $props) {
    $pf = Get-ChildItem $props -File -ErrorAction SilentlyContinue
    if ($pf.Count -eq 0) { $lines.Add("- 家財: (空)") }
    foreach ($x in $pf) { $lines.Add("- 家財: $($x.Name) / $($x.Length) バイト") }
}
$ra = Join-Path $Root 'refaudio'
if (Test-Path $ra) {
    $w = Get-ChildItem $ra -File -ErrorAction SilentlyContinue
    foreach ($x in $w) { $lines.Add("- 参照音声: $($x.Name) / $([math]::Round($x.Length/1KB,0)) KB") }
}
$lines.Add("")

if (-not (Test-Path $Log)) {
    $head = @(
        '# SETUP-LOG --- 受領物と準備物の記録',
        '',
        'このファイルは `record-setup.ps1` が自動で追記する。手で書き換えない（追記のみ）。',
        '判断に使う値だけを残す: サイズ / SHA256 / 版 / 置き場所。',
        ''
    )
    Set-Content -Path $Log -Value $head -Encoding UTF8
}
Add-Content -Path $Log -Value $lines -Encoding UTF8

Write-Host ""
Write-Host "== 記録しました: $Log" -ForegroundColor Green
Write-Host ""
Write-Host "== これをチャットに貼ってください（この範囲だけで十分） ==" -ForegroundColor Yellow
Write-Host "----- PASTE START -----"
$brief = @()
$brief += "記録 $now"
$brief += "GPU: $gpu"
$brief += "Python: $py"
$brief += "空き: " + ((@('A','B','C') | ForEach-Object { $d = Get-PSDrive $_ -ErrorAction SilentlyContinue; if ($d) { "$_=$([math]::Round($d.Free/1GB,1))GB" } }) -join ' ')
if (Test-Path $dl) { $brief += "downloads: " + ((Get-ChildItem $dl -File | ForEach-Object { "$($_.Name)=$($_.Length)" }) -join ' / ') }
$comfyFlag = 'なし'
if (Test-Path $comfy) { $comfyFlag = 'あり' }
$brief += "ComfyUI: $comfyFlag"
$brief | ForEach-Object { Write-Host $_ }
Write-Host "----- PASTE END -----"
Write-Host ""
Write-Host "SHA256 などの詳細は SETUP-LOG.md 側に全部入っています。" -ForegroundColor Cyan

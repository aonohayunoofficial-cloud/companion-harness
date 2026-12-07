# get-checkpoint.ps1 --- checkpoint を A:\ComfyUI\models\checkpoints へ落とす（再開可・検証つき）
#
# 置き場所（これ以外に置かない）: A:\workspace\get-checkpoint.ps1
# 実行:
#   powershell -ExecutionPolicy Bypass -File A:\workspace\get-checkpoint.ps1
#
# 既定: SDXL base 1.0（6,938,078,334 バイト / ライセンス同意不要）
# 別のモデルを使うとき:
#   ... -File A:\workspace\get-checkpoint.ps1 -Url "<URL>" -Name "<ファイル名>" -Size <バイト>
param(
    [string]$Url  = 'https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors',
    [string]$Name = 'sd_xl_base_1.0.safetensors',
    [int64]$Size  = 6938078334,
    [string]$Dest = 'A:\ComfyUI\models\checkpoints',
    [string]$Log  = 'A:\workspace\SETUP-LOG.md'
)
$ErrorActionPreference = 'Continue'

Write-Host "== get-checkpoint.ps1 ==" -ForegroundColor Cyan
Write-Host "保存先: $Dest\$Name"
Write-Host "期待サイズ: $Size バイト ($([math]::Round($Size/1GB,2)) GB)"
Write-Host ""

if (-not (Test-Path $Dest)) {
    # 実際の位置を探して、候補を示す（決め打ちで失敗させない）
    Write-Host "[NG] $Dest がありません。models\\checkpoints を探します。" -ForegroundColor Red
    $hits = @(Get-ChildItem 'A:\' -Directory -Recurse -Depth 4 -Filter 'checkpoints' -ErrorAction SilentlyContinue |
              Where-Object { $_.Parent.Name -eq 'models' })
    if ($hits.Count -eq 0) {
        # 最後の手段: ComfyUI 本体があり、models\checkpoints だけ欠けているなら作る
        $bats = @(Get-ChildItem 'A:\' -Filter 'run_nvidia_gpu.bat' -Recurse -Depth 3 -ErrorAction SilentlyContinue)
        if ($bats.Count -gt 0 -and (Test-Path (Join-Path $bats[0].Directory.FullName 'python_embeded\python.exe'))) {
            $auto = Join-Path $bats[0].Directory.FullName 'models\checkpoints'
            New-Item -ItemType Directory -Force -Path $auto | Out-Null
            Write-Host "  本体は $($bats[0].Directory.FullName) にありました。models\checkpoints を作成: $auto" -ForegroundColor Green
            $Dest = $auto
            $hits = @()
            continue_marker = $true
        }
    }
    if ($hits.Count -eq 0 -and -not (Test-Path $Dest)) {
        Write-Host "  A:\ の下に models\checkpoints が見つかりません。ComfyUI の展開を確認してください。" -ForegroundColor Red
        Write-Host "  確認: Get-ChildItem A:\ -Filter run_nvidia_gpu.bat -Recurse -ErrorAction SilentlyContinue | Select-Object FullName"
        exit 1
    }
    Write-Host "  見つかった候補:" -ForegroundColor Yellow
    foreach ($h in $hits) { Write-Host "    $($h.FullName)" }
    $pick = ($hits | Sort-Object { $_.FullName.Length } | Select-Object -First 1).FullName
    Write-Host ""
    Write-Host "  この保存先を使います: $pick" -ForegroundColor Green
    $Dest = $pick
}
if (-not (Test-Path $Dest)) { exit 1 }
$out = Join-Path $Dest $Name
Write-Host "実際の保存先: $out"
Write-Host ""

if (Test-Path $out) {
    $have = (Get-Item $out).Length
    Write-Host ("既にあります: {0:N0} バイト" -f $have)
    if ($have -eq $Size) {
        Write-Host "サイズ一致。ダウンロードは不要です。" -ForegroundColor Green
    } else {
        Write-Host ("差分 {0:N0} バイトを続きから取得します。" -f ($Size - $have)) -ForegroundColor Yellow
    }
}

if (-not (Test-Path $out) -or (Get-Item $out).Length -ne $Size) {
    # curl.exe は Windows 10 1803 以降に標準搭載。-C - で続きから
    & curl.exe -L -C - --retry 5 --retry-delay 3 --retry-all-errors `
        --connect-timeout 30 --speed-time 60 --speed-limit 10240 `
        -o "$out" "$Url"
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        Write-Host "curl 終了コード $code（もう一度実行すると続きから落とします）" -ForegroundColor Yellow
    }
}

if (-not (Test-Path $out)) {
    Write-Host "[NG] ファイルが作られませんでした。URL か通信を確認してください。" -ForegroundColor Red
    exit 2
}

$got = (Get-Item $out).Length
Write-Host ("取得: {0:N0} バイト" -f $got)
if ($got -ne $Size) {
    Write-Host ("[NG] {0:N0} バイト足りません。もう一度このスクリプトを実行してください。" -f ($Size - $got)) -ForegroundColor Red
    exit 3
}
Write-Host "サイズ一致 OK" -ForegroundColor Green

Write-Host ""
Write-Host "== ファイル名と拡張子を確認 ==" -ForegroundColor Cyan
if ($Name -notmatch '\.(safetensors|ckpt)$') {
    Write-Host "[NG] 拡張子が .safetensors / .ckpt ではありません: $Name" -ForegroundColor Red
    Write-Host "     ComfyUI は models\checkpoints 直下の .safetensors しか一覧に出しません。"
    exit 4
}
Write-Host "OK: $Name"

Write-Host ""
Write-Host "== SHA256（記録用・数分かかります） ==" -ForegroundColor Cyan
$hash = (Get-FileHash $out -Algorithm SHA256).Hash
Write-Host $hash

if (-not (Test-Path (Split-Path $Log -Parent))) { New-Item -ItemType Directory -Force -Path (Split-Path $Log -Parent) | Out-Null }
$rec = @(
    "## 記録 $(Get-Date -Format 'yyyy-MM-dd HH:mm')  checkpoint",
    '',
    "- ファイル: $Name",
    "- 置き場所: $out",
    "- サイズ: $got バイト ($([math]::Round($got/1GB,2)) GB)",
    "- SHA256: $hash",
    "- 取得元: $Url",
    ''
)
$rec | Out-File $Log -Append -Encoding UTF8
Write-Host "追記しました: $Log"

Write-Host ""
Write-Host "== 次 ==" -ForegroundColor Green
Write-Host "  1) ComfyUI を再起動（run_nvidia_gpu.bat を閉じて起動し直す）"
Write-Host "  2) 左のメニュー > Load Default（既定ワークフロー）"
Write-Host "  3) Load Checkpoint の欄に $Name が出ることを確認"
Write-Host "  4) Queue を押して1枚生成し、B:\ に保存されることを確認"

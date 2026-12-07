# measure_comfy.ps1 -- ComfyUI の Cold/Warm を実測して CSV に残す
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\measure_comfy.ps1
[CmdletBinding()]
param(
  [string]$Root = '',
  [int]$Port    = 8199,
  [string]$OutDir = 'B:\comfy-output',
  [string]$Csv  = 'A:\workspace\results\comfy_cold_warm.csv',
  [string]$Log  = 'A:\workspace\SETUP-LOG.md',
  [string]$Checkpoint = 'sd_xl_base_1.0.safetensors',
  [int]$Runs = 3
)
$ErrorActionPreference = 'Stop'
function W($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }

W ''
W '== measure_comfy.ps1 ==' Cyan

# --- 1. ComfyUI の場所（決め打ちしない）
if (-not $Root) {
  $bat = Get-ChildItem 'A:\' -Filter 'run_nvidia_gpu.bat' -Recurse -Depth 3 -ErrorAction SilentlyContinue |
         Select-Object -First 1
  if ($bat) { $Root = $bat.Directory.FullName }
}
if (-not $Root -or -not (Test-Path (Join-Path $Root 'python_embeded\python.exe'))) {
  W '[NG] python_embeded\python.exe が見つかりません。-Root で指定してください。' Red
  exit 1
}
$py   = Join-Path $Root 'python_embeded\python.exe'
$main = Join-Path $Root 'ComfyUI\main.py'
if (-not (Test-Path $main)) { W "[NG] $main がありません。" Red; exit 1 }
W "ComfyUI : $Root" Green

# --- 2. checkpoint
$ckDir = Join-Path $Root 'models\checkpoints'
if (-not (Test-Path $ckDir)) {
  $c = Get-ChildItem 'A:\' -Directory -Recurse -Depth 4 -Filter 'checkpoints' -ErrorAction SilentlyContinue |
       Where-Object { $_.Parent.Name -eq 'models' } | Select-Object -First 1
  if ($c) { $ckDir = $c.FullName }
}
if (-not (Test-Path $ckDir)) { W '[NG] models\checkpoints が見つかりません。' Red; exit 1 }
$ck = Join-Path $ckDir $Checkpoint
if (-not (Test-Path $ck)) {
  W "[NG] $Checkpoint がありません。このフォルダにあるもの:" Red
  Get-ChildItem $ckDir -Filter *.safetensors -ErrorAction SilentlyContinue |
    ForEach-Object { W "    $($_.Name)  ($([math]::Round($_.Length/1GB,2)) GB)" Yellow }
  exit 1
}
W ("checkpoint: {0}  ({1} バイト)" -f $Checkpoint, (Get-Item $ck).Length) Green

# --- 3. ポートの空き確認（他の ComfyUI が VRAM を握っていると冷間測定が壊れる）
function Test-Comfy([int]$p) {
  try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$p/system_stats" -TimeoutSec 2 -UseBasicParsing
    return ($r.StatusCode -eq 200)
  } catch { return $false }
}
if (Test-Comfy $Port) { W "[NG] ポート $Port が既に使用中です。別の ComfyUI を閉じてください。" Red; exit 1 }
if (Test-Comfy 8188)  { W '[NG] 8188 で ComfyUI が動いています。VRAM を空けるため閉じてから実行してください。' Red; exit 1 }

# --- 4. ワークフロー（API 形式・SDXL 標準）
function New-Body([string]$ckpt, [int]$seed) {
  $wf = [ordered]@{
    '1' = @{ class_type = 'CheckpointLoaderSimple'; inputs = @{ ckpt_name = $ckpt } }
    '2' = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = 'a quiet japanese room at dusk, warm lamplight, wooden desk, books, soft shadows, cinematic, highly detailed'; clip = @('1', 1) } }
    '3' = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = 'text, watermark, logo, lowres, blurry, deformed hands, extra limbs'; clip = @('1', 1) } }
    '4' = @{ class_type = 'EmptyLatentImage'; inputs = @{ width = 1024; height = 1024; batch_size = 1 } }
    '5' = @{ class_type = 'KSampler'; inputs = @{ seed = $seed; steps = 25; cfg = 7.0; sampler_name = 'dpmpp_2m'; scheduler = 'karras'; denoise = 1.0; model = @('1', 0); positive = @('2', 0); negative = @('3', 0); latent_image = @('4', 0) } }
    '6' = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('5', 0); vae = @('1', 2) } }
    '7' = @{ class_type = 'SaveImage'; inputs = @{ images = @('6', 0); filename_prefix = "s3a_$seed" } }
  }
  return (@{ prompt = $wf; client_id = 'measure_comfy' } | ConvertTo-Json -Depth 12 -Compress)
}

# --- 5. 起動 / 1回生成
function Start-Comfy {
  $log = Join-Path $env:TEMP "comfy_$Port.log"
  $p = Start-Process -FilePath $py -PassThru -WindowStyle Hidden `
        -ArgumentList @('-s', $main, '--port', "$Port", '--disable-auto-launch', '--output-directory', $OutDir) `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"
  $t0 = Get-Date
  while (-not (Test-Comfy $Port)) {
    if ($p.HasExited) {
      W '[NG] ComfyUI が起動直後に終了しました。ログ末尾:' Red
      Get-Content $log -Tail 20 -ErrorAction SilentlyContinue
      exit 1
    }
    if (((Get-Date) - $t0).TotalSeconds -gt 240) { W "[NG] 起動待ちタイムアウト。ログ: $log" Red; exit 1 }
    Start-Sleep -Milliseconds 500
  }
  return [pscustomobject]@{ proc = $p; sec = [math]::Round(((Get-Date) - $t0).TotalSeconds, 2); log = $log }
}

function Invoke-Gen([int]$seed) {
  $t0 = Get-Date
  $res = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/prompt" -Method Post `
           -ContentType 'application/json' -Body (New-Body $Checkpoint $seed)
  $id = $res.prompt_id
  while ($true) {
    Start-Sleep -Milliseconds 500
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/history/$id"
    if ($h.PSObject.Properties.Name -contains $id) { break }
    if (((Get-Date) - $t0).TotalSeconds -gt 300) { throw '生成が300秒を超えました' }
  }
  $names = @()
  $outs = $h.$id.outputs
  foreach ($k in $outs.PSObject.Properties.Name) {
    foreach ($im in $outs.$k.images) { $names += $im.filename }
  }
  return [pscustomobject]@{ sec = [math]::Round(((Get-Date) - $t0).TotalSeconds, 2); image = ($names -join ';') }
}

# --- 6. 実行
New-Item -ItemType Directory -Force -Path (Split-Path $Csv) | Out-Null
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$rows = @()

for ($i = 1; $i -le $Runs; $i++) {
  W ''
  W "--- Cold $i/$Runs （起動から） ---" Cyan
  $s = Start-Comfy
  $r = Invoke-Gen (20261204 + $i)
  W ("  起動 {0}s / 生成 {1}s" -f $s.sec, $r.sec) Green
  $rows += [pscustomobject]@{ run = $i; type = 'cold'; ready_s = $s.sec; gen_s = $r.sec; image = $r.image }
  Stop-Process -Id $s.proc.Id -Force -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 8
}

W ''
W '--- Warm 用に起動 ---' Cyan
$s = Start-Comfy
W '  1回目は捨て（モデルを VRAM に載せる）' DarkGray
$null = Invoke-Gen 20261299
for ($i = 1; $i -le $Runs; $i++) {
  W "--- Warm $i/$Runs ---" Cyan
  $r = Invoke-Gen (20261204 + 100 + $i)
  W ("  生成 {0}s" -f $r.sec) Green
  $rows += [pscustomobject]@{ run = $i; type = 'warm'; ready_s = 0; gen_s = $r.sec; image = $r.image }
}
Stop-Process -Id $s.proc.Id -Force -ErrorAction SilentlyContinue

# --- 7. 記録
$rows | Export-Csv -Path $Csv -NoTypeInformation -Encoding UTF8
$cold = @($rows | Where-Object { $_.type -eq 'cold' })
$warm = @($rows | Where-Object { $_.type -eq 'warm' })
$cAvg = [math]::Round((($cold | Measure-Object gen_s -Average).Average), 2)
$cMin = [math]::Round((($cold | Measure-Object gen_s -Minimum).Minimum), 2)
$cMax = [math]::Round((($cold | Measure-Object gen_s -Maximum).Maximum), 2)
$wAvg = [math]::Round((($warm | Measure-Object gen_s -Average).Average), 2)
$wMin = [math]::Round((($warm | Measure-Object gen_s -Minimum).Minimum), 2)
$wMax = [math]::Round((($warm | Measure-Object gen_s -Maximum).Maximum), 2)

$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm'
$block = @()

$block += ""
$block += "## $stamp S3a ComfyUI Cold/Warm 実測"
$block += ""
$block += "checkpoint: $Checkpoint ($((Get-Item $ck).Length) バイト)"
$block += "解像度 1024x1024 / steps 25 / cfg 7.0 / dpmpp_2m karras / SDXL base"
$block += ""
$block += "| 種別 | 生成秒 平均 | 最小 | 最大 | 件数 |"
$block += "|---|---|---|---|---|"
$block += "| Cold（起動直後・モデル読込込み） | $cAvg | $cMin | $cMax | $($cold.Count) |"
$block += "| Warm（載った後） | $wAvg | $wMin | $wMax | $($warm.Count) |"
$block += ""
$block += "CSV: $Csv"
$block += "画像: $OutDir"
Add-Content -Path $Log -Value $block -Encoding UTF8

W ''
W '== 完了 ==' Cyan
W "CSV  : $Csv" Green
W "画像 : $OutDir" Green
W ''
W 'PASTE START' Yellow
W ("Cold 平均 {0}s (min {1} / max {2}) / Warm 平均 {3}s (min {4} / max {5})" -f $cAvg, $cMin, $cMax, $wAvg, $wMin, $wMax)
$rows | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
W 'PASTE END' Yellow

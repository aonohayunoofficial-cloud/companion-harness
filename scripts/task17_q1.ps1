& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
$Self = $MyInvocation.MyCommand.ScriptBlock
$ts     = Get-Date -Format 'yyyyMMdd-HHmmss'
$Root   = 'A:\workspace'
$Base   = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$OutDir = "B:\outputs\3d\q1_$ts"
$Out    = "$Root\results\task17_q1_$ts.txt"
$SelfPath = "$Root\scripts\task17_q1.ps1"
$SdxlModel = 'sdxl_animagine-xl-v3-1_v403131.safetensors'
$QUnet = 'qwen_image_edit_2511_fp8mixed.safetensors'
$QClip = 'qwen_2.5_vl_7b_fp8_scaled.safetensors'
$QVae  = 'qwen_image_vae.safetensors'
$QLora = 'Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors'
$BaseSeed = 1001
$QSeeds = @(1001, 2002)
$Limit = 3600
$SdxlPos = '1girl, solo, light brown hair, medium hair, side ponytail, red hair ribbon, green eyes, white blouse, short sleeves, navy pleated skirt, black kneehighs, brown loafers, full body, standing, front view, arms at sides, looking at viewer, closed mouth, expressionless, simple background, white background, masterpiece, best quality, very aesthetic, absurdres'
$SdxlNeg = 'nsfw, lowres, bad anatomy, bad hands, text, watermark, signature, multiple girls, 2girls, cropped, out of frame, close-up, upper body, shadow, gradient background, scenery, worst quality, low quality, jpeg artifacts'
$Tail = ' Plain pure white background, flat even lighting, no shadow, clean anime style.'
$P = @{
  body_front = 'Picture 1 shows an anime character. Draw the same character with the same face, hair, ribbon and outfit, standing in a T-pose: both arms stretched straight out to the sides at shoulder height, palms facing down, legs slightly apart. Front view facing the viewer, full body from the top of the head to the feet, centered, not cropped.' + $Tail
  body_turn  = 'Picture 1 shows an anime character in a T-pose seen from the front. Picture 2 is the same character. Draw the exact same character in the exact same T-pose, seen from {DIR}. Same face, hair, ribbon and outfit, full body from the top of the head to the feet, centered, same size, not cropped.' + $Tail
  head_front = 'Picture 1 shows an anime character. Draw only the head and neck of this character, front view, as a completely bald head with all of the hair and the ribbon removed, keeping exactly the same face, eyes, eyebrows, ears and skin color. Neutral expression, eyes open, mouth closed. Centered.' + $Tail
  head_turn  = 'Picture 1 shows the bald head of an anime character from the front. Picture 2 is the same character. Draw the exact same bald head and neck, with no hair, seen from {DIR}. Same face and skin color, same size, centered.' + $Tail
  hair_front = 'Picture 1 shows an anime character. Draw only the hairstyle of this character as a separate wig, front view, including the side ponytail and the red ribbon, with no face, no head, no skin and no body inside. Same hair color and shape. Centered.' + $Tail
  hair_turn  = 'Picture 1 shows the hairstyle of an anime character as a separate wig seen from the front. Picture 2 is the character wearing it. Draw the exact same wig, with no face, no head and no body inside, seen from {DIR}. Same hair color, shape, side ponytail and ribbon, same size, centered.' + $Tail
  face       = 'Picture 1 shows an anime character. Draw a close-up of this character''s face seen exactly from the front, symmetric, neutral expression, eyes open, mouth closed, with the hair pulled back so that the forehead, eyebrows and ears are fully visible. Same face, eye color and skin color.' + $Tail
}
$Dirs = @{
  left  = 'her left side (left profile view, the camera is on her left)'
  back  = 'directly behind (back view, the face is not visible)'
  right = 'her right side (right profile view, the camera is on her right)'
}
$utf8 = New-Object System.Text.UTF8Encoding($false)
$log = New-Object System.Collections.Generic.List[string]
$Files = @{}
$Start = Get-Date
function L([string]$s) { $log.Add($s); Write-Host $s }
function Vram { [int]("$(& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)".Trim()) }
function PostJson([string]$path, $obj) {
  $body = [System.Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 30 -Compress))
  Invoke-RestMethod -Method Post -Uri "$Base$path" -ContentType 'application/json; charset=utf-8' -Body $body
}
function Names([string]$kind) { return ,@(Invoke-RestMethod "$Base/models/$kind" | ForEach-Object { $_ }) }
function Upload([string]$path, [string]$name) {
  $j = & curl.exe -s -F "image=@$path;filename=$name" -F 'overwrite=true' "$Base/upload/image"
  if ($LASTEXITCODE -ne 0) { throw "T17: アップロード失敗 $name" }
  $o = "$j" | ConvertFrom-Json
  if ($o.subfolder) { return ('{0}/{1}' -f $o.subfolder, $o.name) }
  return $o.name
}
function RunPrompt($wf, [string]$tag) {
  $t0 = Get-Date
  $r = PostJson '/prompt' @{ prompt = $wf; client_id = 't17q1' }
  $id = $r.prompt_id
  if (-not $id) { throw ('T17: {0} を送れない' -f $tag) }
  $peak = 0
  while ($true) {
    Start-Sleep -Milliseconds 1000
    $v = Vram; if ($v -gt $peak) { $peak = $v }
    $h = Invoke-RestMethod "$Base/history/$id"
    $e = $h.$id
    if ($e) {
      if ($e.status.status_str -eq 'error') {
        $nid = '?'; $et = '?'
        foreach ($m in @($e.status.messages)) { if ($m[0] -eq 'execution_error') { $nid = $m[1].node_id; $et = $m[1].exception_type } }
        throw ('T17: {0} 生成エラー（ノード {1}、{2}）' -f $tag, $nid, $et)
      }
      $img = $e.outputs.'9'.images | Select-Object -First 1
      if (-not $img) { throw ('T17: {0} 画像が出ない' -f $tag) }
      return @{ img = $img; sec = ((Get-Date) - $t0).TotalSeconds; peak = $peak }
    }
    if (((Get-Date) - $t0).TotalSeconds -gt 600 -or ((Get-Date) - $Start).TotalSeconds -gt $Limit) {
      try { PostJson '/interrupt' @{} | Out-Null } catch {}
      throw ('T17: {0} 時間切れ' -f $tag)
    }
  }
}
function SaveOut($img, [string]$dst) {
  $q = 'filename={0}&subfolder={1}&type={2}' -f [uri]::EscapeDataString($img.filename), [uri]::EscapeDataString("$($img.subfolder)"), $img.type
  Invoke-WebRequest -UseBasicParsing "$Base/view?$q" -OutFile $dst
}
function QwenWf([string]$prompt, [string[]]$imgs, [int]$w, [int]$h, [int]$seed) {
  $wf = @{
    '1'  = @{ class_type = 'UNETLoader'; inputs = @{ unet_name = $QUnet; weight_dtype = 'default' } }
    '2'  = @{ class_type = 'CLIPLoader'; inputs = @{ clip_name = $QClip; type = 'qwen_image' } }
    '3'  = @{ class_type = 'VAELoader'; inputs = @{ vae_name = $QVae } }
    '4'  = @{ class_type = 'LoraLoaderModelOnly'; inputs = @{ model = @('1', 0); lora_name = $QLora; strength_model = 1.0 } }
    '5'  = @{ class_type = 'ModelSamplingAuraFlow'; inputs = @{ model = @('4', 0); shift = 3.1 } }
    '6'  = @{ class_type = 'TextEncodeQwenImageEditPlus'; inputs = @{ clip = @('2', 0); vae = @('3', 0); prompt = $prompt } }
    '7'  = @{ class_type = 'TextEncodeQwenImageEditPlus'; inputs = @{ clip = @('2', 0); vae = @('3', 0); prompt = '' } }
    '8'  = @{ class_type = 'EmptySD3LatentImage'; inputs = @{ width = $w; height = $h; batch_size = 1 } }
    '10' = @{ class_type = 'KSampler'; inputs = @{ model = @('5', 0); positive = @('6', 0); negative = @('7', 0); latent_image = @('8', 0); seed = $seed; steps = 4; cfg = 1.0; sampler_name = 'euler'; scheduler = 'simple'; denoise = 1.0 } }
    '11' = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('10', 0); vae = @('3', 0) } }
    '9'  = @{ class_type = 'SaveImage'; inputs = @{ images = @('11', 0); filename_prefix = 't17q1/q' } }
  }
  for ($i = 0; $i -lt $imgs.Count; $i++) {
    $nid = [string](20 + $i)
    $wf[$nid] = @{ class_type = 'LoadImage'; inputs = @{ image = $imgs[$i] } }
    $wf['6'].inputs["image$($i + 1)"] = @($nid, 0)
    $wf['7'].inputs["image$($i + 1)"] = @($nid, 0)
  }
  return $wf
}
function Fit($g, [string]$p, [int]$x, [int]$y, [int]$w, [int]$h) {
  $im = [System.Drawing.Image]::FromFile($p)
  try {
    $s = [Math]::Min($w / $im.Width, $h / $im.Height)
    $dw = [int]($im.Width * $s); $dh = [int]($im.Height * $s)
    $g.DrawImage($im, $x + [int](($w - $dw) / 2), $y + [int](($h - $dh) / 2), $dw, $dh)
  } finally { $im.Dispose() }
}
$Jobs = New-Object System.Collections.Generic.List[object]
foreach ($part in 'body', 'head', 'hair') {
  $w = 1024; $h = 1024; if ($part -eq 'body') { $w = 768; $h = 1344 }
  $Jobs.Add(@{ k = "$part|front"; p = $P["${part}_front"]; inp = @('base'); w = $w; h = $h })
  foreach ($d in 'left', 'back', 'right') { $Jobs.Add(@{ k = "$part|$d"; p = $P["${part}_turn"].Replace('{DIR}', $Dirs[$d]); inp = @("$part|front", 'base'); w = $w; h = $h }) }
}
$Jobs.Add(@{ k = 'head|face'; p = $P['face']; inp = @('base'); w = 1024; h = 1024 })

L "# TASK-17 試験Q1（Qwen-Image-Edit-2511 でパーツを描き分ける） $ts"
try {
  New-Item -ItemType Directory -Force $OutDir, (Split-Path $Out) | Out-Null
  try {
    $ps = Invoke-RestMethod "$Ollama/api/ps" -TimeoutSec 5
    foreach ($m in @($ps.models | ForEach-Object { $_ } | Where-Object { $_ })) {
      Invoke-RestMethod -Method Post "$Ollama/api/generate" -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) | Out-Null
      L "LLM を降ろした（11435）: $($m.name)"
    }
  } catch { L '11435: 応答なし（降ろすものなし）' }
  PostJson '/free' @{ unload_models = $true; free_memory = $true } | Out-Null
  Start-Sleep -Seconds 3
  $v0 = Vram
  L "VRAM 使用中（始める前）: $v0 MiB"
  if ($v0 -gt 6000) { throw 'T17: GPU が使われている（頭の LLM などを降ろしてから貼り直す）' }
  L "ComfyUI $((Invoke-RestMethod "$Base/system_stats").system.comfyui_version)"
  foreach ($n in 'CheckpointLoaderSimple', 'CLIPTextEncode', 'EmptyLatentImage', 'KSampler', 'VAEDecode', 'SaveImage', 'LoadImage', 'UNETLoader', 'CLIPLoader', 'VAELoader', 'LoraLoaderModelOnly', 'ModelSamplingAuraFlow', 'TextEncodeQwenImageEditPlus', 'EmptySD3LatentImage') {
    $oi = $null; try { $oi = Invoke-RestMethod "$Base/object_info/$n" } catch {}
    if (-not $oi -or -not $oi.$n) { throw "T17: ノードがない $n" }
  }
  L 'ノード 14 種 OK'
  foreach ($pair in @(@('checkpoints', $SdxlModel), @('diffusion_models', $QUnet), @('text_encoders', $QClip), @('vae', $QVae), @('loras', $QLora))) {
    if ((Names $pair[0]) -notcontains $pair[1]) { throw ('T17: {0} に {1} がない' -f $pair[0], $pair[1]) }
  }
  L 'モデル 5 つ OK'
  [IO.File]::WriteAllLines("$OutDir\prompts.txt", [string[]](@("SDXL+ $SdxlPos", "SDXL- $SdxlNeg") + @($Jobs | ForEach-Object { '{0}: {1}' -f $_.k, $_.p })), $utf8)

  $wfS = @{
    '1' = @{ class_type = 'CheckpointLoaderSimple'; inputs = @{ ckpt_name = $SdxlModel } }
    '2' = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $SdxlPos; clip = @('1', 1) } }
    '3' = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $SdxlNeg; clip = @('1', 1) } }
    '4' = @{ class_type = 'EmptyLatentImage'; inputs = @{ width = 832; height = 1216; batch_size = 1 } }
    '5' = @{ class_type = 'KSampler'; inputs = @{ model = @('1', 0); positive = @('2', 0); negative = @('3', 0); latent_image = @('4', 0); seed = $BaseSeed; steps = 28; cfg = 6.0; sampler_name = 'euler_ancestral'; scheduler = 'normal'; denoise = 1.0 } }
    '6' = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('5', 0); vae = @('1', 2) } }
    '9' = @{ class_type = 'SaveImage'; inputs = @{ images = @('6', 0); filename_prefix = 't17q1/base' } }
  }
  $r = RunPrompt $wfS 'base'
  $basePath = "$OutDir\base.png"
  SaveOut $r.img $basePath
  $UpBase = Upload $basePath "t17q1_${ts}_base.png"
  L ("元の絵（SDXL）{0,6:N1} 秒  VRAM 最大 {1} MiB" -f $r.sec, $r.peak)
  PostJson '/free' @{ unload_models = $true; free_memory = $true } | Out-Null
  Start-Sleep -Seconds 2

  foreach ($seed in $QSeeds) {
    $Up = @{ base = $UpBase }
    foreach ($j in $Jobs) {
      $names = [string[]]@($j.inp | ForEach-Object { $Up[$_] })
      $res = RunPrompt (QwenWf $j.p $names $j.w $j.h $seed) ('s{0} {1}' -f $seed, $j.k)
      $fn = 's{0}_{1}.png' -f $seed, ($j.k -replace '\|', '_')
      $dst = Join-Path $OutDir $fn
      SaveOut $res.img $dst
      $Files[('{0}|{1}' -f $seed, $j.k)] = $dst
      $Up[$j.k] = Upload $dst ('t17q1_{0}_{1}' -f $ts, $fn)
      L ("s{0} {1,-11} {2,6:N1} 秒  VRAM 最大 {3} MiB" -f $seed, $j.k, $res.sec, $res.peak)
    }
  }
  L ("全体 {0:N0} 秒" -f ((Get-Date) - $Start).TotalSeconds)
  L 'Q1 OK'
} catch {
  L "止めた: $($_.Exception.Message)"
} finally {
  try { PostJson '/free' @{ unload_models = $true; free_memory = $true } | Out-Null; Start-Sleep -Seconds 3; L "VRAM 使用中（/free のあと）: $(Vram) MiB" } catch { L '/free を送れなかった' }
  if ($Files.Count -gt 0 -or (Test-Path "$OutDir\base.png")) {
    try {
      $cw = 240; $ch = 300; $lh = 22; $cols = @('base', 'front', 'left', 'back', 'right', 'face')
      $rows = New-Object System.Collections.Generic.List[object]
      foreach ($seed in $QSeeds) { foreach ($part in 'body', 'head', 'hair') { $rows.Add(@($seed, $part)) } }
      $bmp = New-Object System.Drawing.Bitmap -ArgumentList ($cw * 6), (($ch + $lh) * $rows.Count)
      $g = [System.Drawing.Graphics]::FromImage($bmp)
      $g.Clear([System.Drawing.Color]::FromArgb(190, 190, 190))
      $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
      $font = New-Object System.Drawing.Font('Meiryo', 10)
      for ($ri = 0; $ri -lt $rows.Count; $ri++) {
        $seed = $rows[$ri][0]; $part = $rows[$ri][1]; $y = $ri * ($ch + $lh)
        for ($ci = 0; $ci -lt 6; $ci++) {
          $c = $cols[$ci]; $x = $ci * $cw; $p = $null
          if ($c -eq 'base') { if ($part -eq 'body') { $p = "$OutDir\base.png" } }
          elseif ($c -eq 'face') { if ($part -eq 'head') { $p = $Files[('{0}|head|face' -f $seed)] } }
          else { $p = $Files[('{0}|{1}|{2}' -f $seed, $part, $c)] }
          $g.DrawString(('s{0} {1} {2}' -f $seed, $part, $c), $font, [System.Drawing.Brushes]::Black, $x + 4, $y + 2)
          if ($p -and (Test-Path $p)) { Fit $g $p ($x + 2) ($y + $lh) ($cw - 4) ($ch - 4) }
        }
      }
      $bmp.Save("$OutDir\contact.png", [System.Drawing.Imaging.ImageFormat]::Png)
      $g.Dispose(); $bmp.Dispose()
      L "一覧: $OutDir\contact.png"
    } catch { L "一覧を作れなかった: $($_.Exception.GetType().Name)" }
  }
  if ($Self) { [IO.File]::WriteAllText($SelfPath, ('& {' + $Self.ToString() + '}'), (New-Object System.Text.UTF8Encoding($true))) }
  [IO.File]::WriteAllLines($Out, $log, $utf8)
  Write-Host "保存: $Out"
}
}
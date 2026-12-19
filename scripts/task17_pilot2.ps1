& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_pilot2_$ts.txt"
$OutDir = "B:\outputs\3d\pilot2_$ts"
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$CropDir = 'B:\outputs\3d\sheet_test4_20261219-161710\crops'
$SheetTag = '01_c06_s1001'
$HyName = 'hunyuan3d-dit-v2-mv_fp16.safetensors'
$Repo = 'tencent/Hunyuan3D-2mv'
$Rev = '3a761b539b29fe4ff64714813aa9560fd66f5de0'
$Url = "https://huggingface.co/$Repo/resolve/$Rev/hunyuan3d-dit-v2-mv/model.fp16.safetensors"
$Size = [int64]4928151562
$Sha = 'd36f5881bcdc56726b73e517cd444c13c60732431622da7268145355c8d38e9c'
$Seed = 12345; $Steps = 20; $Cfg = 7.5; $Octree = 256; $Thr = 0.6
$Variants = @(
  @{ name = 'v1_side_as_left';  views = [ordered]@{ front = 'front'; left = 'side'; back = 'back' } },
  @{ name = 'v2_side_as_right'; views = [ordered]@{ front = 'front'; right = 'side'; back = 'back' } },
  @{ name = 'v3_front_only';    views = [ordered]@{ front = 'front' } }
)
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function Vram { try { (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1).Trim() } catch { '?' } }
function Names([string]$u) { @(Invoke-RestMethod $u -TimeoutSec 10 | ForEach-Object { $_ } | ForEach-Object { [string]$_ }) }
$t0 = Get-Date
$genStarted = $false; $freed = $false; $placed = $false
$InCk = $null; $InHold = $null; $Hold = $null
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_pilot2.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  Add-Type -AssemblyName System.Drawing
  Add-Type -AssemblyName System.Net.Http
  L "# TASK-17 ピロット2 Hunyuan3D-2mv で形を作る $ts"
  L "入力: $CropDir\${SheetTag}_{front,side,back}.png / seed=$Seed steps=$Steps cfg=$Cfg euler/normal octree=$Octree surface net threshold=$Thr"
  L "nvidia-smi 使用中（始める前）: $(Vram) MiB"
  $ss = Invoke-RestMethod "$Base/system_stats" -TimeoutSec 10
  L ("ComfyUI {0} / VRAM 空き {1:N0} MiB" -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB))
  foreach ($cls in 'ImageOnlyCheckpointLoader','ModelSamplingAuraFlow','CLIPVisionEncode','Hunyuan3Dv2ConditioningMultiView','EmptyLatentHunyuan3Dv2','VAEDecodeHunyuan3D','VoxelToMesh','SaveGLB','LoadImage','KSampler') {
    $oi = Invoke-RestMethod "$Base/object_info/$cls" -TimeoutSec 10
    if (-not $oi.$cls) { throw "T17: ComfyUI にノード $cls がない" }
  }
  L 'ノード 10 種類: あり'
  foreach ($v in 'front','side','back') { if (-not (Test-Path "$CropDir\${SheetTag}_$v.png")) { throw "T17: 入力がない: ${SheetTag}_$v.png" } }
  if (-not (Test-Path $Blender)) { throw "T17: Blender がない: $Blender" }

  # ---- 1. モデル ----
  $fp = Invoke-RestMethod "$Base/internal/folder_paths" -TimeoutSec 10
  $CkDir = @($fp.checkpoints | ForEach-Object { $_ } | ForEach-Object { $_ })[0]
  if (-not $CkDir -or -not (Test-Path $CkDir)) { throw "T17: checkpoints のフォルダーが分からない（得た値: $CkDir）" }
  $Hold = Join-Path (Split-Path $CkDir -Parent) '_hold'
  $InCk = Join-Path $CkDir $HyName; $InHold = Join-Path $Hold $HyName
  L "checkpoints: $CkDir / ふだんの置き場所: $Hold"
  function Test-St($path) {
    $fs = [IO.File]::OpenRead($path)
    try {
      $b = New-Object byte[] 8; [void]$fs.Read($b, 0, 8); $hl = [BitConverter]::ToUInt64($b, 0)
      if ($hl -le 0 -or $hl -gt 100MB) { throw "T17: safetensors の頭の長さが変 ($hl)" }
      $hb = New-Object byte[] ([int]$hl); $r = 0
      while ($r -lt $hl) { $n = $fs.Read($hb, $r, [int]$hl - $r); if ($n -le 0) { break }; $r += $n }
      $o = [Text.Encoding]::UTF8.GetString($hb) | ConvertFrom-Json
    } finally { $fs.Close() }
    $max = [int64]0; $cnt = 0; $dt = @{}
    foreach ($p in $o.PSObject.Properties) { if ($p.Name -eq '__metadata__') { continue }; $cnt++; $dt[[string]$p.Value.dtype] = 1; $e = [int64]$p.Value.data_offsets[1]; if ($e -gt $max) { $max = $e } }
    $expect = (Get-Item $path).Length - 8 - [int64]$hl
    L ("safetensors: テンソル {0} 個、型 {1}、データの末尾 {2} / 期待 {3}" -f $cnt, (($dt.Keys | Sort-Object) -join ','), $max, $expect)
    if ($cnt -lt 1 -or $max -ne $expect) { throw 'T17: safetensors の中身の長さが合わない' }
  }
  function Check-Have($path) {
    if ((Get-Item $path).Length -ne $Size) { throw "T17: 同じ名前で大きさの違うファイルがある: $path" }
    L "置いてある: $path。sha256 を確かめる（30秒ほど）"
    if ((Get-FileHash $path -Algorithm SHA256).Hash.ToLower() -ne $Sha) { throw "T17: sha256 が違う: $path（手で確認）" }
    L 'sha256 一致'
  }
  if (Test-Path $InCk) { Check-Have $InCk; $placed = $true }
  elseif (Test-Path $InHold) { Check-Have $InHold }
  else {
    $inc = Join-Path $Hold '_incoming'
    $part = Join-Path $inc ($HyName + '.part')
    $have = 0; if (Test-Path $part) { $have = (Get-Item $part).Length }
    $free = (Get-PSDrive ((Split-Path $CkDir -Qualifier).TrimEnd(':'))).Free
    if ($free -lt ($Size - $have) * 1.1) { throw ("T17: 空きが足りない（空き {0:N1} GB）" -f ($free / 1GB)) }
    Write-Host ''
    Write-Host '---- ダウンロードの確認 ----'
    Write-Host "配布元: $Repo（版 $Rev）hunyuan3d-dit-v2-mv/model.fp16.safetensors"
    Write-Host ("大きさ: {0:N0} バイト（途中まであるもの {1:N0}）" -f $Size, $have)
    Write-Host "sha256: $Sha"
    Write-Host "ふだんの置き場所: $InHold（試験の間だけ checkpoints に移す）"
    Write-Host 'ライセンス: Tencent Hunyuan 3D 2.0 Community License（本文確認日 2026-12-19）'
    Write-Host '  - 使えるのは EU・英国・韓国を除く地域だけ。作った物もその外では使えない（日本は使える地域）'
    Write-Host '  - 作った物の権利は Tencent が主張しない。作った物を他の AI の学習・改良に使わない'
    Write-Host '  - 月 100 万人を超える利用者がいる場合は別の許諾が要る'
    Write-Host '  - 作った物を公開するときは機械で作ったことを示す（利用規定）'
    $ans = Read-Host 'ダウンロードしてよければ y'
    if ($ans -ne 'y') { throw 'T17: y 以外なのでダウンロードせず終了' }
    L 'ダウンロード承認: y（ライセンスの要点を表示した）'
    New-Item -ItemType Directory -Force $inc | Out-Null
    & curl.exe -L --fail --retry 3 --retry-delay 5 --connect-timeout 30 -C - -o $part $Url
    if ($LASTEXITCODE -ne 0) { throw "T17: curl の終了コード $LASTEXITCODE（もう一度貼れば続きから落とす）" }
    $len = (Get-Item $part).Length
    if ($len -ne $Size) { throw "T17: 大きさが違う ($len)。もう一度貼れば続きから" }
    $h = (Get-FileHash $part -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $Sha) { Remove-Item $part -Force; throw "T17: sha256 不一致のため消した ($h)" }
    L 'sha256 一致'
    Test-St $part
    Move-Item $part $InHold
    if (-not (Get-ChildItem $inc -Force)) { Remove-Item $inc }
    L "置いた: $InHold"
  }
  if (-not $placed) { Move-Item $InHold $InCk; $placed = $true; L 'checkpoints に移した（試験の間だけ）' }
  $ck = Names "$Base/models/checkpoints"
  if ($ck -notcontains $HyName) { throw "T17: checkpoints の一覧に出ない（$($ck.Count) 件）" }
  L 'checkpoints の一覧に出た'

  # ---- 2. 入力 ----
  New-Item -ItemType Directory -Force $OutDir | Out-Null
  $Up = @{}
  foreach ($v in 'front','side','back') {
    $src = New-Object Drawing.Bitmap "$CropDir\${SheetTag}_$v.png"
    $bg = $src.GetPixel(3, 3); $s = [math]::Max($src.Width, $src.Height)
    $b = New-Object Drawing.Bitmap $s, $s
    $g = [Drawing.Graphics]::FromImage($b); $g.Clear($bg)
    $g.DrawImage($src, [int](($s - $src.Width) / 2), [int](($s - $src.Height) / 2), $src.Width, $src.Height)
    $g.Dispose(); $src.Dispose()
    $dst = Join-Path $OutDir "in_$v.png"; $b.Save($dst, [Drawing.Imaging.ImageFormat]::Png); $b.Dispose()
    $hc = New-Object System.Net.Http.HttpClient
    $mp = New-Object System.Net.Http.MultipartFormDataContent
    $fc = New-Object System.Net.Http.ByteArrayContent -ArgumentList (,[IO.File]::ReadAllBytes($dst))
    $fc.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse('image/png')
    $mp.Add($fc, 'image', "task17_p2_$v.png")
    $mp.Add((New-Object System.Net.Http.StringContent 'task17'), 'subfolder')
    $mp.Add((New-Object System.Net.Http.StringContent 'true'), 'overwrite')
    $resp = $hc.PostAsync("$Base/upload/image", $mp).Result
    if (-not $resp.IsSuccessStatusCode) { throw "T17: 入力 $v を送れない 状態=$([int]$resp.StatusCode)" }
    $u = $resp.Content.ReadAsStringAsync().Result | ConvertFrom-Json
    $hc.Dispose()
    if ($u.subfolder) { $Up[$v] = "$($u.subfolder)/$($u.name)" } else { $Up[$v] = $u.name }
  }
  L "入力（背景色で ${s}x$s の正方形に広げた）: $($Up['front']), $($Up['side']), $($Up['back'])"

  # ---- 3. 形を作る ----
  try {
    $ps = Invoke-RestMethod "$Ollama/api/ps" -TimeoutSec 5; $ms = @($ps.models)
    if ($ms.Count -gt 0) { foreach ($m in $ms) { Invoke-RestMethod "$Ollama/api/generate" -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 60 | Out-Null }; L "Ollama 11435 から降ろした: $(($ms | ForEach-Object { $_.name }) -join ',')" }
    else { L 'Ollama 11435 に載っているモデル: なし' }
  } catch { L 'Ollama 11435 に繋がらない（動いていなければ問題なし）' }
  function PostPrompt($wf) {
    $body = @{ prompt = $wf; client_id = "task17-$ts" } | ConvertTo-Json -Depth 12 -Compress
    $hc = New-Object System.Net.Http.HttpClient
    try {
      $ct = New-Object System.Net.Http.StringContent($body, [Text.Encoding]::UTF8, 'application/json')
      $r = $hc.PostAsync("$Base/prompt", $ct).Result
      $txt = $r.Content.ReadAsStringAsync().Result
      if (-not $r.IsSuccessStatusCode) {
        $info = ''
        try { $j = $txt | ConvertFrom-Json; $info = 'type=' + $j.error.type; foreach ($p in $j.node_errors.PSObject.Properties) { foreach ($er in @($p.Value.errors)) { $info += " node=$($p.Name):$($er.type):$($er.extra_info.input_name)" } } } catch { }
        throw "T17: /prompt が 状態=$([int]$r.StatusCode) $info"
      }
      ($txt | ConvertFrom-Json).prompt_id
    } finally { $hc.Dispose() }
  }
  function FindGlb($outputs) {
    foreach ($p in $outputs.PSObject.Properties) { foreach ($q in $p.Value.PSObject.Properties) { foreach ($it in @($q.Value)) {
      if ($it -and $it.PSObject -and $it.PSObject.Properties['filename'] -and ([string]$it.filename) -like '*.glb') { return $it } } } }
    return $null
  }
  L ''
  L '## 形（秒、GLB の大きさ）'
  $done = @(); $genStarted = $true
  foreach ($v in $Variants) {
    if (((Get-Date) - $t0).TotalSeconds -gt 5400) { throw 'T17: 全体の時間を超えた' }
    $cond = @{}
    $wf = @{
      '1'  = @{ class_type = 'ImageOnlyCheckpointLoader'; inputs = @{ ckpt_name = $HyName } }
      '2'  = @{ class_type = 'ModelSamplingAuraFlow'; inputs = @{ model = @('1', 0); shift = 1.0 } }
      '5'  = @{ class_type = 'EmptyLatentHunyuan3Dv2'; inputs = @{ resolution = 3072; batch_size = 1 } }
      '6'  = @{ class_type = 'Hunyuan3Dv2ConditioningMultiView'; inputs = $cond }
      '7'  = @{ class_type = 'KSampler'; inputs = @{ seed = $Seed; steps = $Steps; cfg = $Cfg; sampler_name = 'euler'; scheduler = 'normal'; denoise = 1.0; model = @('2', 0); positive = @('6', 0); negative = @('6', 1); latent_image = @('5', 0) } }
      '8'  = @{ class_type = 'VAEDecodeHunyuan3D'; inputs = @{ samples = @('7', 0); vae = @('1', 2); num_chunks = 8000; octree_resolution = $Octree } }
      '9'  = @{ class_type = 'VoxelToMesh'; inputs = @{ voxel = @('8', 0); algorithm = 'surface net'; threshold = $Thr } }
      '10' = @{ class_type = 'SaveGLB'; inputs = @{ mesh = @('9', 0); filename_prefix = "mesh/task17_p2_$($v.name)" } }
    }
    $k = 20
    foreach ($slot in $v.views.Keys) {
      $wf["$k"] = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$v.views[$slot]] } }
      $wf["$($k + 1)"] = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @("$k", 0); crop = 'none' } }
      $cond[$slot] = @("$($k + 1)", 0); $k += 2
    }
    $t1 = Get-Date
    $id = PostPrompt $wf
    Write-Host "  $($v.name) を送った。待つ…"
    $lastTick = 0
    while ($true) {
      $el = ((Get-Date) - $t1).TotalSeconds
      if ($el -gt 1500) { try { Invoke-RestMethod "$Base/interrupt" -Method Post -TimeoutSec 10 | Out-Null } catch { }; throw "T17: $($v.name) が 1500 秒を超えた" }
      if ($el - $lastTick -ge 30) { $lastTick = $el; Write-Host ("  … {0:N0} 秒" -f $el) }
      Start-Sleep -Seconds 2
      $e = (Invoke-RestMethod "$Base/history/$id" -TimeoutSec 10).$id
      if ($e) {
        if ($e.status.status_str -eq 'error') {
          $info = ''
          foreach ($mm in @($e.status.messages)) { if ($mm[0] -eq 'execution_error') { $info = "node=$($mm[1].node_id):$($mm[1].node_type) $($mm[1].exception_type)" } }
          throw "T17: $($v.name) で ComfyUI が error $info"
        }
        if ($e.status.completed) { break }
      }
    }
    $sec = ((Get-Date) - $t1).TotalSeconds
    $it = FindGlb $e.outputs
    if (-not $it) { throw "T17: $($v.name) の出力に GLB が見つからない（出力のノード: $(($e.outputs.PSObject.Properties | ForEach-Object { $_.Name }) -join ','))" }
    $glb = Join-Path $OutDir "$($v.name).glb"
    Invoke-WebRequest ("$Base/view?filename=" + [uri]::EscapeDataString($it.filename) + "&subfolder=" + [uri]::EscapeDataString([string]$it.subfolder) + "&type=" + $it.type) -OutFile $glb -UseBasicParsing -TimeoutSec 120
    L ('{0} {1:N0}s GLB={2:N1} MB 入力={3}' -f $v.name, $sec, ((Get-Item $glb).Length / 1MB), (($v.views.Keys | ForEach-Object { "$_=$($v.views[$_])" }) -join ','))
    $done += ,([pscustomobject]@{ name = $v.name; glb = $glb })
  }
  Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  $freed = $true; L '/free を送った'
  Start-Sleep 2; L "/free の 2 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 3; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 5; L "/free の 10 秒後 nvidia-smi 使用中: $(Vram) MiB"

  # ---- 4. Blender で 4 方向から描く ----
  $py = Join-Path $Root 'scripts\task17_glb_preview.py'
  $pyText = @'
import bpy, sys, math, json
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
glb, prefix = a[0], a[1]
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
size = mx - mn
ctr = (mn + mx) / 2
print('T17STAT ' + json.dumps({'objects': len(objs), 'verts': sum(len(o.data.vertices) for o in objs), 'faces': sum(len(o.data.polygons) for o in objs), 'size_xyz': [round(v, 4) for v in size]}))
sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = 512
sc.render.resolution_y = 512
sc.display.shading.light = 'STUDIO'
sc.display.shading.color_type = 'SINGLE'
if sc.world is None:
    sc.world = bpy.data.worlds.new('t17')
sc.world.color = (1, 1, 1)
cd = bpy.data.cameras.new('t17')
cd.type = 'ORTHO'
cd.ortho_scale = max(size) * 1.1
cam = bpy.data.objects.new('t17', cd)
sc.collection.objects.link(cam)
sc.camera = cam
d = max(size) * 3 + 1
cd.clip_end = d * 3
for ang in (0, 90, 180, 270):
    r = math.radians(ang)
    cam.location = ctr + Vector((math.sin(r) * d, -math.cos(r) * d, 0))
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = '%s_%03d.png' % (prefix, ang)
    bpy.ops.render.render(write_still=True)
print('T17DONE')
'@
  [IO.File]::WriteAllText($py, $pyText, (New-Object Text.UTF8Encoding($false)))
  L ''
  L '## Blender で見た形（頂点、面、大きさ x,y,z。Blender の向き: z が上）'
  foreach ($d in $done) {
    $prefix = Join-Path $OutDir $d.name
    $so = Join-Path $OutDir "$($d.name)_blender_out.txt"; $se = Join-Path $OutDir "$($d.name)_blender_err.txt"
    $p = Start-Process -FilePath $Blender -ArgumentList @('-b', '--factory-startup', '-P', $py, '--', $d.glb, $prefix) -RedirectStandardOutput $so -RedirectStandardError $se -NoNewWindow -PassThru
    if (-not $p.WaitForExit(300000)) { try { $p.Kill() } catch { }; L "$($d.name): Blender が 300 秒で終わらない"; continue }
    $outTxt = Get-Content $so -Raw -ErrorAction SilentlyContinue
    $stat = ([regex]::Match([string]$outTxt, 'T17STAT (\{.*\})')).Groups[1].Value
    $ok = ([string]$outTxt).Contains('T17DONE')
    if ($stat) { $j = $stat | ConvertFrom-Json; L ('{0}: 部品 {1}、頂点 {2:N0}、面 {3:N0}、大きさ {4}' -f $d.name, $j.objects, $j.verts, $j.faces, ($j.size_xyz -join ' x ')) }
    else { L "$($d.name): Blender から数字が取れない（exit=$($p.ExitCode)、$so を見る）" }
    if (-not $ok) { L "$($d.name): 描き終わりの印がない" }
  }
  # ---- 5. 一覧 ----
  $cell = 256; $lab = 18; $rowsN = 1 + $done.Count
  $cb = New-Object Drawing.Bitmap ($cell * 4), ($rowsN * ($cell + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $g.DrawString("入力（$SheetTag）: front / side / back", $font, $wb, 2, 1)
  $c = 0; foreach ($v in 'front','side','back') { $im = [Drawing.Image]::FromFile((Join-Path $OutDir "in_$v.png")); $g.DrawImage($im, $c * $cell, $lab, $cell, $cell); $im.Dispose(); $c++ }
  $r = 1
  foreach ($d in $done) {
    $oy = $r * ($cell + $lab)
    $g.DrawString("$($d.name): 0 / 90 / 180 / 270 度", $font, $wb, 2, $oy + 1)
    $c = 0
    foreach ($ang in 0, 90, 180, 270) {
      $f = Join-Path $OutDir ('{0}_{1:000}.png' -f $d.name, $ang)
      if (Test-Path $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $c * $cell, $oy + $lab, $cell, $cell); $im.Dispose() }
      $c++
    }
    $r++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'preview.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  L ''
  L "一覧: $OutDir\preview.png（GLB は同じフォルダー）"
} catch {
  $err = $_; $m = $err.Exception.Message
  if ($m -like 'T17:*') { L ('止めた: ' + $m.Substring(4).Trim()) }
  else { $code = ''; try { $code = [int]$err.Exception.Response.StatusCode } catch { }; L ('失敗: ' + $err.Exception.GetType().FullName + ' 状態=' + $code + ' 行=' + $err.InvocationInfo.ScriptLineNumber) }
} finally {
  if ($genStarted -and -not $freed) {
    try { Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null; L '/free を送った'; Start-Sleep 5; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB" } catch { L '/free 送れなかった' }
  }
  if ($placed -and $InCk -and (Test-Path $InCk)) {
    try { New-Item -ItemType Directory -Force $Hold | Out-Null; Start-Sleep 2; Move-Item $InCk $InHold; L "モデルを checkpoints から戻した: $InHold" }
    catch { L "モデルを戻せなかった。ComfyUI を止めてから $InCk を $Hold へ手で移す" }
  }
  L ('全体 {0:N0} 秒' -f ((Get-Date) - $t0).TotalSeconds)
  New-Item -ItemType Directory -Force (Split-Path $OutFile) | Out-Null
  [IO.File]::WriteAllLines($OutFile, $Log, (New-Object Text.UTF8Encoding($false)))
  Write-Host "保存: $OutFile"
}
}
& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Net.Http
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root ('results\task17_s51_' + $ts + '.txt')
$OutDir = 'B:\outputs\3d\s51_' + $ts
$Cells = Join-Path $OutDir 'cells'
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$P5 = 'B:\outputs\3d\pilot5_20261219-221344'
$PyV = Join-Path $Root 'scripts\task17_s51_view.py'
$HyName = 'hunyuan3d-dit-v2-mv_fp16.safetensors'
$HySize = [int64]4928151562
$HySeed = 12345; $HySteps = 20; $HyCfg = 7.5; $Thr = 0.6
$Octs = @(384, 512)
$Tags = 'a_s1001','a_s2002','a_s3003','a_s4004','a_s5005','b_s1001','b_s2002','b_s3003','b_s4004','b_s5005'
$Views = 'front','side','back'
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function Vram { try { [int](((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits) | Select-Object -First 1).Trim()) } catch { -1 } }
function Names([string]$u) { @(Invoke-RestMethod $u -TimeoutSec 10 | ForEach-Object { $_ } | ForEach-Object { [string]$_ }) }
try { $self = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_s51.ps1'), ('& {' + $self + '}'), (New-Object Text.UTF8Encoding $true)) } catch { }

$PyCode = @'
import bpy, sys, os, json, math
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]
jobs = json.load(open(argv[0], encoding='utf-8'))
out = argv[1]
os.makedirs(out, exist_ok=True)
def P(s):
    print('T17V ' + s, flush=True)
VIEWS = [('full', 0.0, 0.50, 1.10), ('up35', 35.0, 0.78, 0.46), ('back', 180.0, 0.78, 0.46)]
for job in jobs:
    key = job['key']
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=job['glb'])
        ms = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        if not ms:
            P(key + ' ERR nomesh')
            continue
        nv = sum(len(o.data.vertices) for o in ms)
        nf = sum(len(o.data.polygons) for o in ms)
        for o in ms:
            try:
                o.data.shade_smooth()
            except Exception:
                for p in o.data.polygons:
                    p.use_smooth = True
        pts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        h = mx.z - mn.z
        P('%s verts=%d faces=%d w=%.3f d=%.3f h=%.3f' % (key, nv, nf, mx.x - mn.x, mx.y - mn.y, h))
        sc = bpy.context.scene
        sc.render.engine = 'BLENDER_WORKBENCH'
        sc.display.shading.light = 'STUDIO'
        sc.display.shading.color_type = 'SINGLE'
        sc.display.shading.single_color = (0.8, 0.8, 0.8)
        sc.view_settings.view_transform = 'Standard'
        w = bpy.data.worlds.new('W')
        w.color = (1.0, 1.0, 1.0)
        sc.world = w
        sc.render.resolution_x = 300
        sc.render.resolution_y = 300
        cd = bpy.data.cameras.new('C')
        cd.type = 'ORTHO'
        cd.clip_end = 100.0
        cam = bpy.data.objects.new('C', cd)
        sc.collection.objects.link(cam)
        sc.camera = cam
        cx = (mn.x + mx.x) / 2
        cy = (mn.y + mx.y) / 2
        for name, yaw, zr, sr in VIEWS:
            t = Vector((cx, cy, mn.z + zr * h))
            a = math.radians(yaw)
            d = Vector((-math.sin(a), math.cos(a), 0.0))
            cam.location = t - d * 10.0
            cam.rotation_euler = (math.pi / 2, 0.0, a)
            cd.ortho_scale = sr * h
            sc.render.filepath = os.path.join(out, '%s_%s.png' % (key, name))
            bpy.ops.render.render(write_still=True)
        P(key + ' OK')
    except Exception as e:
        P('%s ERR %s' % (key, type(e).__name__))
P('DONE')
'@

function Upload([string]$path, [string]$name) {
  $hc = New-Object System.Net.Http.HttpClient
  try {
    $mp = New-Object System.Net.Http.MultipartFormDataContent
    $fc = New-Object System.Net.Http.ByteArrayContent -ArgumentList (,[IO.File]::ReadAllBytes($path))
    $fc.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse('image/png')
    $mp.Add($fc, 'image', $name)
    $mp.Add((New-Object System.Net.Http.StringContent 'task17'), 'subfolder')
    $mp.Add((New-Object System.Net.Http.StringContent 'true'), 'overwrite')
    $resp = $hc.PostAsync($Base + '/upload/image', $mp).Result
    if (-not $resp.IsSuccessStatusCode) { throw ('T17: {0} を送れない 状態={1}' -f $name, [int]$resp.StatusCode) }
    $u = $resp.Content.ReadAsStringAsync().Result | ConvertFrom-Json
    if ($u.subfolder) { '{0}/{1}' -f $u.subfolder, $u.name } else { [string]$u.name }
  } finally { $hc.Dispose() }
}
function PostPrompt($wf) {
  $body = @{ prompt = $wf; client_id = ('task17-' + $ts) } | ConvertTo-Json -Depth 12 -Compress
  $hc = New-Object System.Net.Http.HttpClient
  try {
    $ct = New-Object System.Net.Http.StringContent($body, [Text.Encoding]::UTF8, 'application/json')
    $r = $hc.PostAsync($Base + '/prompt', $ct).Result
    $txt = $r.Content.ReadAsStringAsync().Result
    if (-not $r.IsSuccessStatusCode) {
      $info = ''
      try { $j = $txt | ConvertFrom-Json; $info = 'type=' + $j.error.type; foreach ($p in $j.node_errors.PSObject.Properties) { foreach ($er in @($p.Value.errors)) { $info += (' node={0}={1}/{2}' -f $p.Name, $er.type, $er.extra_info.input_name) } } } catch { }
      throw ('T17: /prompt が 状態={0} {1}' -f [int]$r.StatusCode, $info)
    }
    ($txt | ConvertFrom-Json).prompt_id
  } finally { $hc.Dispose() }
}
$Pk = @{ v = 0 }
function WaitDone([string]$id, [int]$limit, [string]$tag) {
  $t1 = Get-Date; $tick = 0
  while ($true) {
    $el = ((Get-Date) - $t1).TotalSeconds
    if ($el -gt $limit) { try { Invoke-RestMethod ($Base + '/interrupt') -Method Post -TimeoutSec 10 | Out-Null } catch { }; throw ('T17: {0} が {1} 秒を超えた' -f $tag, $limit) }
    if ($el - $tick -ge 30) { $tick = $el; Write-Host ('  … {0} {1:N0} 秒' -f $tag, $el) }
    Start-Sleep -Milliseconds 800
    $v = Vram; if ($v -gt $Pk.v) { $Pk.v = $v }
    $e = (Invoke-RestMethod ($Base + '/history/' + $id) -TimeoutSec 10).$id
    if ($e) {
      if ($e.status.status_str -eq 'error') {
        $info = ''
        foreach ($mm in @($e.status.messages)) { if ($mm[0] -eq 'execution_error') { $info = ('node={0}/{1} {2}' -f $mm[1].node_id, $mm[1].node_type, $mm[1].exception_type) } }
        throw ('T17: {0} で ComfyUI が error {1}' -f $tag, $info)
      }
      if ($e.status.completed) { return $e }
    }
  }
}
function Fetch($it, [string]$dst) {
  Invoke-WebRequest ($Base + '/view?filename=' + [uri]::EscapeDataString($it.filename) + '&subfolder=' + [uri]::EscapeDataString([string]$it.subfolder) + '&type=' + $it.type) -OutFile $dst -UseBasicParsing -TimeoutSec 300
}
function FindGlb($outputs) {
  foreach ($p in $outputs.PSObject.Properties) { foreach ($q in $p.Value.PSObject.Properties) { foreach ($it in @($q.Value)) {
    if ($it -and $it.PSObject -and $it.PSObject.Properties['filename'] -and ([string]$it.filename) -like '*.glb') { return $it } } } }
  return $null
}
function Sheet([string[]]$tg5, [string]$dst, [string]$title) {
  $CS = 300; $LW = 110; $HH = 60
  $vers = @('o256', 'o384', 'o512'); $vws = @('full', 'up35', 'back')
  $vn = @{ full = '正面'; up35 = '斜め35度'; back = '背中' }
  $bw = $LW + $CS * 9; $bh = $HH + $CS * $tg5.Count
  $bmp = New-Object Drawing.Bitmap $bw, $bh
  $g = [Drawing.Graphics]::FromImage($bmp)
  $g.Clear([Drawing.Color]::White)
  $f1 = New-Object Drawing.Font ('Yu Gothic UI', 12)
  $f2 = New-Object Drawing.Font ('Yu Gothic UI', 14, [Drawing.FontStyle]::Bold)
  $bk = [Drawing.Brushes]::Black
  $pen = New-Object Drawing.Pen ([Drawing.Color]::Gray, 3)
  $g.DrawString($title, $f2, $bk, 6, 4)
  for ($a = 0; $a -lt 3; $a++) { for ($b = 0; $b -lt 3; $b++) {
    $x = $LW + $CS * ($a * 3 + $b)
    $g.DrawString(('{0} {1}' -f $vers[$a], $vn[$vws[$b]]), $f1, $bk, ($x + 6), 32) } }
  for ($r = 0; $r -lt $tg5.Count; $r++) {
    $y = $HH + $CS * $r
    $g.DrawString($tg5[$r], $f2, $bk, 6, ($y + 140))
    for ($a = 0; $a -lt 3; $a++) { for ($b = 0; $b -lt 3; $b++) {
      $x = $LW + $CS * ($a * 3 + $b)
      $p = Join-Path $Cells ('{0}_{1}_{2}.png' -f $tg5[$r], $vers[$a], $vws[$b])
      if (Test-Path -LiteralPath $p) { $im = [Drawing.Image]::FromFile($p); $g.DrawImage($im, $x, $y, $CS, $CS); $im.Dispose() }
      else { $g.DrawString('なし', $f1, $bk, ($x + 130), ($y + 140)) } } }
  }
  for ($a = 1; $a -lt 3; $a++) { $x = $LW + $CS * 3 * $a; $g.DrawLine($pen, $x, 30, $x, $bh) }
  $g.Dispose(); $bmp.Save($dst, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
}

$placed = $false; $InCk = $null; $InHold = $null; $Hold = $null; $t0 = Get-Date
$Res = @{}
try {
  L ('# TASK-17 試験5-1 Hunyuan3D-2mv の octree を上げる ' + $ts)
  L ('入力: ' + $P5 + ' の in\（ピロット5 の白塗り済み、10 体）。seed ' + $HySeed + ' steps ' + $HySteps + ' cfg ' + $HyCfg + ' surface net ' + $Thr + '。octree 256 はピロット5 の GLB を使う')
  New-Item -ItemType Directory -Force $OutDir, $Cells, (Join-Path $OutDir 'glb') | Out-Null
  $miss = @()
  foreach ($tg in $Tags) { foreach ($vw in $Views) { $p = Join-Path $P5 ('in\{0}_{1}.png' -f $tg, $vw); if (-not (Test-Path -LiteralPath $p)) { $miss += $p } } }
  if ($miss.Count -gt 0) { $miss | ForEach-Object { L ('  ない: ' + $_) }; throw 'T17: ピロット5 の入力の絵が足りない' }
  $old = @($Tags | Where-Object { Test-Path -LiteralPath (Join-Path $P5 ($_ + '.glb')) })
  L ('octree 256 の GLB（ピロット5）: ' + $old.Count + ' / 10')
  $ss = Invoke-RestMethod ($Base + '/system_stats') -TimeoutSec 10
  L ('ComfyUI ' + $ss.system.comfyui_version + ' / VRAM 使用中 ' + (Vram) + ' MiB')
  $vd = (Invoke-RestMethod ($Base + '/object_info/VAEDecodeHunyuan3D') -TimeoutSec 20).VAEDecodeHunyuan3D
  $omax = [int]$vd.input.required.octree_resolution[1].max
  L ('octree_resolution の上限: ' + $omax)
  if ($omax -lt 512) { throw 'T17: octree 512 を受け付けない' }
  $fp = Invoke-RestMethod ($Base + '/internal/folder_paths') -TimeoutSec 10
  $ck = @($fp.checkpoints | ForEach-Object { $_ })[0]; if ($ck -is [array]) { $ck = $ck[0] }
  $CkDir = [string]$ck
  if (-not (Test-Path -LiteralPath $CkDir)) { throw ('T17: checkpoints の場所が分からない: ' + $CkDir) }
  $Hold = Join-Path (Split-Path $CkDir -Parent) '_hold'
  $InCk = Join-Path $CkDir $HyName; $InHold = Join-Path $Hold $HyName
  if (Test-Path -LiteralPath $InCk) { $placed = $true; L '注意: Hunyuan3D のモデルが checkpoints に残っていた（終わりに _hold へ戻す）' }
  elseif (-not (Test-Path -LiteralPath $InHold)) { throw ('T17: Hunyuan3D のモデルがない: ' + $InHold) }
  $now = $InHold; if ($placed) { $now = $InCk }
  if ((Get-Item -LiteralPath $now).Length -ne $HySize) { throw 'T17: Hunyuan3D のモデルの大きさが違う' }
  try {
    $ps = Invoke-RestMethod ($Ollama + '/api/ps') -TimeoutSec 5; $ms = @($ps.models)
    if ($ms.Count -gt 0) { foreach ($m in $ms) { Invoke-RestMethod ($Ollama + '/api/generate') -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 60 | Out-Null }; L ('Ollama 11435 から降ろした: ' + (($ms | ForEach-Object { $_.name }) -join ',')) }
    else { L 'Ollama 11435 に載っているモデル: なし' }
  } catch { L 'Ollama 11435 に繋がらない（動いていなければ問題なし）' }
  Invoke-RestMethod ($Base + '/free') -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  Start-Sleep 2
  L ('/free のあと VRAM 使用中 ' + (Vram) + ' MiB')
  if (-not $placed) { Move-Item -LiteralPath $InHold -Destination $InCk; $placed = $true; L 'Hunyuan3D のモデルを checkpoints に移した（形を作る間だけ）' }
  if ((Names ($Base + '/models/checkpoints')) -notcontains $HyName) { throw 'T17: checkpoints の一覧に Hunyuan3D が出ない' }
  $Up = @{}
  foreach ($tg in $Tags) { $Up[$tg] = @{}; foreach ($vw in $Views) { $Up[$tg][$vw] = Upload (Join-Path $P5 ('in\{0}_{1}.png' -f $tg, $vw)) ('task17_s51_{0}_{1}.png' -f $tg, $vw) } }
  L '入力の絵 30 枚を送った'

  L '== 形を作る'
  foreach ($tg in $Tags) {
    foreach ($oc in $Octs) {
      $key = '{0}_o{1}' -f $tg, $oc
      if (((Get-Date) - $t0).TotalSeconds -gt 4800) { throw 'T17: 全体の時間（80 分）を超えた' }
      $wf = @{
        '1'  = @{ class_type = 'ImageOnlyCheckpointLoader'; inputs = @{ ckpt_name = $HyName } }
        '2'  = @{ class_type = 'ModelSamplingAuraFlow'; inputs = @{ model = @('1', 0); shift = 1.0 } }
        '5'  = @{ class_type = 'EmptyLatentHunyuan3Dv2'; inputs = @{ resolution = 3072; batch_size = 1 } }
        '6'  = @{ class_type = 'Hunyuan3Dv2ConditioningMultiView'; inputs = @{ front = @('21', 0); left = @('23', 0); back = @('25', 0) } }
        '7'  = @{ class_type = 'KSampler'; inputs = @{ seed = $HySeed; steps = $HySteps; cfg = $HyCfg; sampler_name = 'euler'; scheduler = 'normal'; denoise = 1.0; model = @('2', 0); positive = @('6', 0); negative = @('6', 1); latent_image = @('5', 0) } }
        '8'  = @{ class_type = 'VAEDecodeHunyuan3D'; inputs = @{ samples = @('7', 0); vae = @('1', 2); num_chunks = 8000; octree_resolution = $oc } }
        '9'  = @{ class_type = 'VoxelToMesh'; inputs = @{ voxel = @('8', 0); algorithm = 'surface net'; threshold = $Thr } }
        '10' = @{ class_type = 'SaveGLB'; inputs = @{ mesh = @('9', 0); filename_prefix = ('mesh/task17_s51_' + $key) } }
        '20' = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$tg]['front'] } }
        '21' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('20', 0); crop = 'none' } }
        '22' = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$tg]['side'] } }
        '23' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('22', 0); crop = 'none' } }
        '24' = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$tg]['back'] } }
        '25' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('24', 0); crop = 'none' } }
      }
      $Pk.v = 0; $t1 = Get-Date
      try {
        $e = WaitDone (PostPrompt $wf) 900 $key
        $sec = ((Get-Date) - $t1).TotalSeconds
        $it = FindGlb $e.outputs
        if (-not $it) { throw ('T17: ' + $key + ' の出力に GLB がない') }
        $glb = Join-Path $OutDir ('glb\' + $key + '.glb')
        Fetch $it $glb
        $mb = (Get-Item -LiteralPath $glb).Length / 1MB
        $Res[$key] = @{ glb = $glb; sec = $sec; mb = $mb; peak = $Pk.v }
        L ('{0}: {1:N0} 秒、GLB {2:N1} MB、VRAM 最大 {3} MiB' -f $key, $sec, $mb, $Pk.v)
      } catch {
        L ('{0}: 失敗 {1}' -f $key, $_.Exception.Message)
      }
    }
  }
  Invoke-RestMethod ($Base + '/free') -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  Start-Sleep 3
  L ('/free のあと VRAM 使用中 ' + (Vram) + ' MiB')
  try { Move-Item -LiteralPath $InCk -Destination $InHold; $placed = $false; L 'Hunyuan3D のモデルを _hold に戻した' } catch { L 'モデルをまだ戻せない（終わりにもう一度試す）' }

  L '== Blender で描く（灰色・なめらか表示、正面全身・斜め35度上半身・背中上半身）'
  $jobs = @()
  foreach ($tg in $Tags) {
    $og = Join-Path $P5 ($tg + '.glb')
    if (Test-Path -LiteralPath $og) { $jobs += [pscustomobject]@{ key = ($tg + '_o256'); glb = $og } }
    foreach ($oc in $Octs) { $k2 = '{0}_o{1}' -f $tg, $oc; if ($Res.ContainsKey($k2)) { $jobs += [pscustomobject]@{ key = $k2; glb = $Res[$k2].glb } } }
  }
  $jf = Join-Path $OutDir 'jobs.json'
  [IO.File]::WriteAllText($jf, (ConvertTo-Json -InputObject @($jobs) -Depth 3), (New-Object Text.UTF8Encoding $false))
  [IO.File]::WriteAllText($PyV, $PyCode, (New-Object Text.UTF8Encoding $false))
  $lo = Join-Path $OutDir 'blender_out.txt'
  $bp = Start-Process -FilePath $Blender -ArgumentList @('-b', '--factory-startup', '--python', $PyV, '--', $jf, $Cells) -NoNewWindow -PassThru -RedirectStandardOutput $lo -RedirectStandardError ($lo + '.err')
  if (-not $bp.WaitForExit(1800000)) { try { $bp.Kill() } catch { }; L '  Blender が時間切れ（1800 秒）' }
  $Stat = @{}
  foreach ($ln in (Get-Content -LiteralPath $lo -Encoding UTF8)) {
    $m = [regex]::Match($ln, '^T17V (\S+) verts=(\d+) faces=(\d+) w=([\d.]+) d=([\d.]+) h=([\d.]+)')
    if ($m.Success) { $Stat[$m.Groups[1].Value] = $m }
    elseif ($ln -match '^T17V .* ERR ') { L ('  ' + $ln) }
  }
  L ('描けた形: ' + $Stat.Count + ' / ' + $jobs.Count)

  L '== まとめ（頂点 / 面 / 前後の厚み d）'
  foreach ($tg in $Tags) {
    $parts = @()
    foreach ($ver in @('o256', 'o384', 'o512')) {
      $k3 = $tg + '_' + $ver
      if ($Stat.ContainsKey($k3)) { $m = $Stat[$k3]; $parts += ('{0} {1:N0}頂点/{2:N0}面 d={3}' -f $ver, [int]$m.Groups[2].Value, [int]$m.Groups[3].Value, $m.Groups[5].Value) }
      else { $parts += ($ver + ' なし') }
    }
    L ('  ' + $tg + ': ' + ($parts -join ' | '))
  }
  Sheet $Tags[0..4] (Join-Path $OutDir 'sheet_1.png') 'c 半袖 T シャツ（a_）: octree 256 / 384 / 512'
  Sheet $Tags[5..9] (Join-Path $OutDir 'sheet_2.png') 'd 体に沿った長袖（b_）: octree 256 / 384 / 512'
  L ('一覧: ' + (Join-Path $OutDir 'sheet_1.png') + '、sheet_2.png')
} catch {
  L ('止めた: ' + $_.Exception.Message)
} finally {
  if ($placed -and $InCk -and (Test-Path -LiteralPath $InCk)) {
    try {
      try { Invoke-RestMethod ($Base + '/free') -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null } catch { }
      Start-Sleep 2; New-Item -ItemType Directory -Force $Hold | Out-Null
      Move-Item -LiteralPath $InCk -Destination $InHold; L ('Hunyuan3D のモデルを _hold に戻した: ' + $InHold)
    } catch { L ('モデルを戻せなかった。ComfyUI を止めてから ' + $InCk + ' を ' + $Hold + ' へ手で移す') }
  }
  L ('VRAM 使用中（終わり） ' + (Vram) + ' MiB')
  L ('全体 {0:N0} 秒' -f ((Get-Date) - $t0).TotalSeconds)
  $Log | Set-Content -LiteralPath $OutFile -Encoding UTF8
  Write-Host ('保存: ' + $OutFile)
}
}
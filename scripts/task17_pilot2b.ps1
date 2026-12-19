& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_pilot2b_$ts.txt"
$OutDir = "B:\outputs\3d\pilot2b_$ts"
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$Model = 'sdxl_animagine-xl-v3-1_v403131.safetensors'
$CnName = 'sdxl_controlnet_openpose_xinsir.safetensors'
$HyName = 'hunyuan3d-dit-v2-mv_fp16.safetensors'
$HySize = [int64]4928151562
$Seeds = 1001,2002,3003,4004,5005
$CnStr = 0.6; $CnEnd = 0.8
$W1 = 1536; $H1 = 640; $Scale = 1.5; $Steps2 = 20; $Denoise2 = 0.45
$HySeed = 12345; $HySteps = 20; $HyCfg = 7.5; $Octree = 256; $Thr = 0.6
$Char = '1girl, short silver hair, blue eyes, plain white hoodie, white drawstrings, plain black shorts, plain white sneakers'
$Pos = "$Char, a-pose, arms slightly spread, arms at sides, legs slightly apart, multiple views, three views, front view, side view, back view, full body, standing, simple background, grey background, closed mouth, expressionless, masterpiece, best quality, very aesthetic, absurdres"
$Neg = 'nsfw, lowres, bad anatomy, bad hands, text, watermark, signature, username, color guide, multiple girls, 2girls, cropped, out of frame, close-up, portrait, upper body, head only, disembodied limb, extra arms, open mouth, smile, closed eyes, shadow, gradient background, scenery, logo, emblem, stripes, print, worst quality, low quality, jpeg artifacts, hands in pockets, hand in pocket'
$Variants = @(
  @{ name = 'v1'; views = [ordered]@{ front = 'front'; left = 'side'; back = 'back' } },
  @{ name = 'v4'; views = [ordered]@{ front = 'front'; back = 'back' } }
)
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function Vram { try { (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1).Trim() } catch { '?' } }
function Names([string]$u) { @(Invoke-RestMethod $u -TimeoutSec 10 | ForEach-Object { $_ } | ForEach-Object { [string]$_ }) }
$t0 = Get-Date
$genStarted = $false; $freed = $false; $placed = $false
$InCk = $null; $InHold = $null; $Hold = $null
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_pilot2b.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  if ($Pos.Length -gt 1000 -or $Neg.Length -gt 500) { throw 'T17: prompt か negative が上限超え' }
  Add-Type -AssemblyName System.Drawing
  Add-Type -AssemblyName System.Net.Http
  L "# TASK-17 ピロット2-2 横の腕を直したシートで形を作り直す $ts"
  L "シート: モデル=$Model ControlNet=$CnName 強さ=$CnStr end=$CnEnd 1段目=${W1}x$H1 2段目=x$Scale（steps=$Steps2 denoise=$Denoise2） シード=$($Seeds -join ',')"
  L "形: $HyName seed=$HySeed steps=$HySteps cfg=$HyCfg euler/normal octree=$Octree surface net threshold=$Thr / v1=front,left(side),back  v4=front,back"
  L "negative（$($Neg.Length) 文字）: $Neg"
  L "prompt（$($Pos.Length) 文字）: $Pos"
  L "nvidia-smi 使用中（始める前）: $(Vram) MiB"
  $ss = Invoke-RestMethod "$Base/system_stats" -TimeoutSec 10
  L ("ComfyUI {0} / VRAM 空き {1:N0} MiB" -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB))
  $ck = Names "$Base/models/checkpoints"
  if ($ck -notcontains $Model) { throw "T17: checkpoints に $Model がない（$($ck.Count) 件）" }
  $cl = Names "$Base/models/controlnet"
  if ($cl -notcontains $CnName) { throw "T17: controlnet に $CnName がない" }
  if (-not (Test-Path $Blender)) { throw "T17: Blender がない: $Blender" }
  $fp = Invoke-RestMethod "$Base/internal/folder_paths" -TimeoutSec 10
  $CkDir = @($fp.checkpoints | ForEach-Object { $_ } | ForEach-Object { $_ })[0]
  if (-not $CkDir -or -not (Test-Path $CkDir)) { throw "T17: checkpoints のフォルダーが分からない（得た値: $CkDir）" }
  $Hold = Join-Path (Split-Path $CkDir -Parent) '_hold'
  $InCk = Join-Path $CkDir $HyName; $InHold = Join-Path $Hold $HyName
  if (Test-Path $InCk) { $placed = $true; L "注意: Hunyuan3D のモデルが checkpoints に残っていた（終わりに _hold へ戻す）" }
  elseif (-not (Test-Path $InHold)) { throw "T17: Hunyuan3D のモデルがない: $InHold" }
  $hyNow = $InHold; if ($placed) { $hyNow = $InCk }
  if ((Get-Item $hyNow).Length -ne $HySize) { throw "T17: Hunyuan3D のモデルの大きさが違う: $hyNow" }
  L "Hunyuan3D のモデル: $hyNow（大きさ一致。sha256 はピロット2で確認済み）"

  function Upload([string]$path, [string]$name) {
    $hc = New-Object System.Net.Http.HttpClient
    try {
      $mp = New-Object System.Net.Http.MultipartFormDataContent
      $fc = New-Object System.Net.Http.ByteArrayContent -ArgumentList (,[IO.File]::ReadAllBytes($path))
      $fc.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse('image/png')
      $mp.Add($fc, 'image', $name)
      $mp.Add((New-Object System.Net.Http.StringContent 'task17'), 'subfolder')
      $mp.Add((New-Object System.Net.Http.StringContent 'true'), 'overwrite')
      $resp = $hc.PostAsync("$Base/upload/image", $mp).Result
      if (-not $resp.IsSuccessStatusCode) { throw "T17: $name を送れない 状態=$([int]$resp.StatusCode)" }
      $u = $resp.Content.ReadAsStringAsync().Result | ConvertFrom-Json
      if ($u.subfolder) { "$($u.subfolder)/$($u.name)" } else { [string]$u.name }
    } finally { $hc.Dispose() }
  }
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
  function WaitDone([string]$id, [int]$limit, [string]$tag) {
    $t1 = Get-Date; $tick = 0
    while ($true) {
      $el = ((Get-Date) - $t1).TotalSeconds
      if ($el -gt $limit) { try { Invoke-RestMethod "$Base/interrupt" -Method Post -TimeoutSec 10 | Out-Null } catch { }; throw "T17: $tag が $limit 秒を超えた" }
      if ($el - $tick -ge 30) { $tick = $el; Write-Host ("  … $tag {0:N0} 秒" -f $el) }
      Start-Sleep -Milliseconds 800
      $e = (Invoke-RestMethod "$Base/history/$id" -TimeoutSec 10).$id
      if ($e) {
        if ($e.status.status_str -eq 'error') {
          $info = ''
          foreach ($mm in @($e.status.messages)) { if ($mm[0] -eq 'execution_error') { $info = "node=$($mm[1].node_id):$($mm[1].node_type) $($mm[1].exception_type)" } }
          throw "T17: $tag で ComfyUI が error $info"
        }
        if ($e.status.completed) { return $e }
      }
    }
  }
  function Fetch($it, [string]$dst) {
    Invoke-WebRequest ("$Base/view?filename=" + [uri]::EscapeDataString($it.filename) + "&subfolder=" + [uri]::EscapeDataString([string]$it.subfolder) + "&type=" + $it.type) -OutFile $dst -UseBasicParsing -TimeoutSec 120
  }
  function FindGlb($outputs) {
    foreach ($p in $outputs.PSObject.Properties) { foreach ($q in $p.Value.PSObject.Properties) { foreach ($it in @($q.Value)) {
      if ($it -and $it.PSObject -and $it.PSObject.Properties['filename'] -and ([string]$it.filename) -like '*.glb') { return $it } } } }
    return $null
  }
  function PadSquare([string]$src, [string]$dst) {
    $b0 = New-Object Drawing.Bitmap $src
    $bg = $b0.GetPixel(3, 3); $m = [math]::Max($b0.Width, $b0.Height)
    $b = New-Object Drawing.Bitmap $m, $m
    $g = [Drawing.Graphics]::FromImage($b); $g.Clear($bg)
    $g.DrawImage($b0, [int](($m - $b0.Width) / 2), [int](($m - $b0.Height) / 2), $b0.Width, $b0.Height)
    $g.Dispose(); $b0.Dispose(); $b.Save($dst, [Drawing.Imaging.ImageFormat]::Png); $b.Dispose()
  }
  if (-not ('T17Img4' -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices; using System.Collections.Generic;
public class T17Img4 {
  public int W, H, Stride; public byte[] Px; public int Br, Bgc, Bb;
  public T17Img4(string path) {
    using (var src = new Bitmap(path)) {
      W = src.Width; H = src.Height;
      using (var b = new Bitmap(W, H, PixelFormat.Format24bppRgb)) {
        using (var g = Graphics.FromImage(b)) { g.DrawImage(src, new Rectangle(0, 0, W, H)); }
        var d = b.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.ReadOnly, PixelFormat.Format24bppRgb);
        Stride = d.Stride; Px = new byte[Stride * H]; Marshal.Copy(d.Scan0, Px, 0, Px.Length); b.UnlockBits(d);
      }
    }
    int n = 16; var rs = new List<int>(); var gs = new List<int>(); var bs = new List<int>();
    int[] xs = { 0, W - n }; int[] ys = { 0, H - n };
    foreach (int x0 in xs) foreach (int y0 in ys) for (int y = y0; y < y0 + n; y++) for (int x = x0; x < x0 + n; x++) { int i = y * Stride + x * 3; bs.Add(Px[i]); gs.Add(Px[i + 1]); rs.Add(Px[i + 2]); }
    rs.Sort(); gs.Sort(); bs.Sort(); Br = rs[rs.Count / 2]; Bgc = gs[gs.Count / 2]; Bb = bs[bs.Count / 2];
  }
  public bool Fg(int x, int y, int t) { int i = y * Stride + x * 3; return Math.Abs(Px[i + 2] - Br) > t || Math.Abs(Px[i + 1] - Bgc) > t || Math.Abs(Px[i] - Bb) > t; }
  public int[] Cols(int t) { var c = new int[W]; for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) if (Fg(x, y, t)) c[x]++; return c; }
  public int[] Span(int x0, int x1, int t) {
    int top = -1, bot = -1;
    for (int y = 0; y < H && top < 0; y++) for (int x = x0; x <= x1; x++) if (Fg(x, y, t)) { top = y; break; }
    for (int y = H - 1; y >= 0 && bot < 0; y--) for (int x = x0; x <= x1; x++) if (Fg(x, y, t)) { bot = y; break; }
    return new int[] { top, bot };
  }
}
'@
  }
  New-Item -ItemType Directory -Force $OutDir, (Join-Path $OutDir 'crops'), (Join-Path $OutDir 'sq') | Out-Null

  # ---- 1. 骨格の見本（横の腕を前へ） ----
  $C18 = @(@(255,0,0),@(255,85,0),@(255,170,0),@(255,255,0),@(170,255,0),@(85,255,0),@(0,255,0),@(0,255,85),@(0,255,170),@(0,255,255),@(0,170,255),@(0,85,255),@(0,0,255),@(85,0,255),@(170,0,255),@(255,0,255),@(255,0,170),@(255,0,85))
  $Limbs = @(@(1,2),@(1,5),@(2,3),@(3,4),@(5,6),@(6,7),@(1,8),@(8,9),@(9,10),@(1,11),@(11,12),@(12,13),@(1,0),@(0,14),@(14,16),@(0,15),@(15,17))
  $Front = @(@(0,.10),@(0,.19),@(-.085,.21),@(-.15,.37),@(-.21,.50),@(.085,.21),@(.15,.37),@(.21,.50),@(-.055,.52),@(-.065,.74),@(-.075,.96),@(.055,.52),@(.065,.74),@(.075,.96),@(-.025,.075),@(.025,.075),@(-.055,.085),@(.055,.085))
  $Back = @(); for ($i = 0; $i -lt 18; $i++) { if (0,14,15 -contains $i) { $Back += ,$null } else { $Back += ,@(-$Front[$i][0], $Front[$i][1]) } }
  $Side = @(@(-.05,.10),@(0,.19),@(-.005,.21),@(-.045,.36),@(-.095,.48),@(.005,.21),@(-.035,.36),@(-.085,.48),@(-.01,.52),@(-.02,.74),@(-.03,.96),@(.01,.52),@(.01,.74),@(.02,.96),$null,@(-.03,.075),$null,@(.02,.085))
  $PosePath = Join-Path $OutDir 'pose_a3b.png'
  $bmp = New-Object Drawing.Bitmap $W1, $H1, ([Drawing.Imaging.PixelFormat]::Format24bppRgb)
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::Black); $g.SmoothingMode = 'AntiAlias'
  foreach ($v in @(@($Front, 256), @($Side, 768), @($Back, 1280))) {
    $kp = $v[0]; $cx = $v[1]; $pts = @()
    foreach ($k in $kp) { if ($null -eq $k) { $pts += ,$null } else { $pts += ,(New-Object Drawing.PointF ([float]($cx + $k[0] * 560)), ([float](40 + $k[1] * 560))) } }
    for ($i = 0; $i -lt $Limbs.Count; $i++) {
      $a = $pts[$Limbs[$i][0]]; $b = $pts[$Limbs[$i][1]]
      if ($null -eq $a -or $null -eq $b) { continue }
      $c = $C18[$i]; $pen = New-Object Drawing.Pen ([Drawing.Color]::FromArgb([int]($c[0]*0.6), [int]($c[1]*0.6), [int]($c[2]*0.6))), 8
      $pen.StartCap = 'Round'; $pen.EndCap = 'Round'; $g.DrawLine($pen, $a, $b); $pen.Dispose()
    }
    for ($i = 0; $i -lt 18; $i++) {
      $p = $pts[$i]; if ($null -eq $p) { continue }
      $c = $C18[$i]; $br = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb($c[0], $c[1], $c[2]))
      $g.FillEllipse($br, $p.X - 5, $p.Y - 5, 10, 10); $br.Dispose()
    }
  }
  $g.Dispose(); $bmp.Save($PosePath, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
  $PoseRef = Upload $PosePath 'task17_pose_a3b.png'
  L "骨格の見本: $PosePath（ComfyUI では $PoseRef）横の手首を前へ（x=-0.095/-0.085）"

  # ---- 2. シート ----
  $wf0 = Get-Content (Join-Path $Root 'companion\workflows\sdxl_txt2img.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  $exp = @{ '3'='KSampler'; '4'='CheckpointLoaderSimple'; '5'='EmptyLatentImage'; '6'='CLIPTextEncode'; '7'='CLIPTextEncode'; '8'='VAEDecode'; '9'='SaveImage' }
  if (@($wf0.PSObject.Properties).Count -ne 7) { throw 'T17: ワークフローのノードが 7 個でない' }
  foreach ($k in $exp.Keys) { if ($wf0.$k.class_type -ne $exp[$k]) { throw "T17: ノード $k が $($exp[$k]) でない" } }
  $ks = $wf0.'3'.inputs
  try {
    $ps = Invoke-RestMethod "$Ollama/api/ps" -TimeoutSec 5; $ms = @($ps.models)
    if ($ms.Count -gt 0) { foreach ($m in $ms) { Invoke-RestMethod "$Ollama/api/generate" -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 60 | Out-Null }; L "Ollama 11435 から降ろした: $(($ms | ForEach-Object { $_.name }) -join ',')" }
    else { L 'Ollama 11435 に載っているモデル: なし' }
  } catch { L 'Ollama 11435 に繋がらない（動いていなければ問題なし）' }
  L ''
  L '## シート（秒、背景色、体の数、体ごとの左右・高さ、高さの差、自動判定）'
  $sheets = @(); $n = 0; $genStarted = $true
  foreach ($seed in $Seeds) {
    $n++; $tag = '{0:00}_s{1}' -f $n, $seed
    $wf = @{
      '4'  = @{ class_type = 'CheckpointLoaderSimple'; inputs = @{ ckpt_name = $Model } }
      '5'  = @{ class_type = 'EmptyLatentImage'; inputs = @{ width = $W1; height = $H1; batch_size = 1 } }
      '6'  = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $Pos; clip = @('4', 1) } }
      '7'  = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $Neg; clip = @('4', 1) } }
      '20' = @{ class_type = 'ControlNetLoader'; inputs = @{ control_net_name = $CnName } }
      '21' = @{ class_type = 'LoadImage'; inputs = @{ image = $PoseRef } }
      '22' = @{ class_type = 'ControlNetApplyAdvanced'; inputs = @{ positive = @('6', 0); negative = @('7', 0); control_net = @('20', 0); image = @('21', 0); strength = $CnStr; start_percent = 0.0; end_percent = $CnEnd; vae = @('4', 2) } }
      '3'  = @{ class_type = 'KSampler'; inputs = @{ seed = $seed; steps = $ks.steps; cfg = $ks.cfg; sampler_name = $ks.sampler_name; scheduler = $ks.scheduler; denoise = 1.0; model = @('4', 0); positive = @('22', 0); negative = @('22', 1); latent_image = @('5', 0) } }
      '8'  = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('3', 0); vae = @('4', 2) } }
      '10' = @{ class_type = 'ImageScaleBy'; inputs = @{ image = @('8', 0); upscale_method = 'lanczos'; scale_by = $Scale } }
      '11' = @{ class_type = 'VAEEncode'; inputs = @{ pixels = @('10', 0); vae = @('4', 2) } }
      '12' = @{ class_type = 'KSampler'; inputs = @{ seed = $seed; steps = $Steps2; cfg = $ks.cfg; sampler_name = $ks.sampler_name; scheduler = $ks.scheduler; denoise = $Denoise2; model = @('4', 0); positive = @('6', 0); negative = @('7', 0); latent_image = @('11', 0) } }
      '13' = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('12', 0); vae = @('4', 2) } }
      '9'  = @{ class_type = 'SaveImage'; inputs = @{ images = @('13', 0); filename_prefix = "task17_p2b_$tag" } }
    }
    $t1 = Get-Date
    $id = PostPrompt $wf
    $e = WaitDone $id 300 $tag
    $sec = ((Get-Date) - $t1).TotalSeconds
    $dst = Join-Path $OutDir "$tag.png"
    Fetch $e.outputs.'9'.images[0] $dst
    $img = New-Object T17Img4 $dst; $W = $img.W; $H = $img.H; $c = $img.Cols(30)
    $runs = New-Object System.Collections.ArrayList; $s = -1; $last = -100
    for ($x = 0; $x -lt $W; $x++) { if ($c[$x] -ge 3) { if ($s -lt 0) { $s = $x } elseif ($x - $last -gt 7) { [void]$runs.Add(@($s, $last)); $s = $x }; $last = $x } }
    if ($s -ge 0) { [void]$runs.Add(@($s, $last)) }
    $figs = @()
    foreach ($r in $runs) {
      if ($r[1] - $r[0] + 1 -lt 24) { continue }
      $sp = $img.Span($r[0], $r[1], 30); $hh = ($sp[1] - $sp[0] + 1) / $H
      if ($hh -lt 0.3) { continue }
      $figs += ,([pscustomobject]@{ x0 = $r[0]; x1 = $r[1]; top = $sp[0]; bot = $sp[1]; h = $hh })
    }
    $tw = $W / 3; $idx = @(); $cross = $false
    foreach ($f in $figs) { $i = [math]::Floor((($f.x0 + $f.x1) / 2) / $tw); $idx += $i; if ($f.x0 -lt $i * $tw -or $f.x1 -ge ($i + 1) * $tw) { $cross = $true } }
    $hs = @($figs | ForEach-Object { $_.h }); $hdiff = 0; if ($hs.Count) { $hdiff = ($hs | Measure-Object -Maximum).Maximum - ($hs | Measure-Object -Minimum).Minimum }
    $ok = ($figs.Count -eq 3) -and ((($idx | Sort-Object -Unique) -join ',') -eq '0,1,2') -and (-not $cross) -and ($hdiff -le 0.08)
    $src = [Drawing.Image]::FromFile($dst); $names = 'front', 'side', 'back'; $up = @{}
    for ($i = 0; $i -lt 3; $i++) {
      $cp = Join-Path $OutDir "crops\${tag}_$($names[$i]).png"
      $cr = ([Drawing.Bitmap]$src).Clone((New-Object Drawing.Rectangle ([int]($i * $tw)), 0, ([int]$tw), $H), $src.PixelFormat); $cr.Save($cp, [Drawing.Imaging.ImageFormat]::Png); $cr.Dispose()
      $sq = Join-Path $OutDir "sq\${tag}_$($names[$i]).png"
      PadSquare $cp $sq
      if ($ok) { $up[$names[$i]] = Upload $sq "task17_p2b_${tag}_$($names[$i]).png" }
    }
    $src.Dispose()
    $fs = ($figs | ForEach-Object { '[x={0}-{1} h={2:N2}]' -f $_.x0, $_.x1, $_.h }) -join ' '
    L ('{0} {1:N1}s bg={2},{3},{4} figures={5} {6} hdiff={7:N2} auto={8}' -f $tag, $sec, $img.Br, $img.Bgc, $img.Bb, $figs.Count, $fs, $hdiff, $(if ($ok) { 'OK' } else { 'NG' }))
    $sheets += ,([pscustomobject]@{ tag = $tag; path = $dst; figs = $figs; ok = $ok; up = $up; W = $W; H = $H })
  }
  $cw = 960; $chh = 400; $lab = 18
  $cb = New-Object Drawing.Bitmap $cw, ($sheets.Count * ($chh + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $gp = New-Object Drawing.Pen ([Drawing.Color]::Lime), 1; $rp = New-Object Drawing.Pen ([Drawing.Color]::FromArgb(160, 255, 0, 0)), 1
  $k = 0
  foreach ($r in $sheets) {
    $oy = $k * ($chh + $lab); $sc = $cw / $r.W
    $im2 = [Drawing.Image]::FromFile($r.path); $g.DrawImage($im2, 0, $oy + $lab, $cw, $chh); $im2.Dispose()
    $g.DrawString(("{0} auto {1}" -f $r.tag, $(if ($r.ok) { 'OK' } else { 'NG' })), $font, $wb, 2, $oy + 1)
    foreach ($sx in @(($cw / 3), (2 * $cw / 3))) { $g.DrawLine($rp, $sx, $oy + $lab, $sx, $oy + $lab + $chh) }
    foreach ($f in $r.figs) { $g.DrawRectangle($gp, [float]($f.x0 * $sc), [float]($oy + $lab + $f.top * $sc), [float](($f.x1 - $f.x0) * $sc), [float](($f.bot - $f.top) * $sc)) }
    $k++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'sheets.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  $okSheets = @($sheets | Where-Object { $_.ok })
  L "シート自動判定: OK $($okSheets.Count) / $($sheets.Count)（一覧: $OutDir\sheets.png）"
  if ($okSheets.Count -eq 0) { throw 'T17: OK のシートがないので形は作らない' }

  # ---- 3. 形 ----
  Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  Start-Sleep 3
  L "シートの後に /free。3 秒後 nvidia-smi 使用中: $(Vram) MiB"
  if (-not $placed) { Move-Item $InHold $InCk; $placed = $true; L 'Hunyuan3D のモデルを checkpoints に移した（形を作る間だけ）' }
  if ((Names "$Base/models/checkpoints") -notcontains $HyName) { throw 'T17: checkpoints の一覧に Hunyuan3D が出ない' }
  L ''
  L '## 形（秒、GLB の大きさ）'
  $done = @()
  foreach ($sh in $okSheets) { foreach ($v in $Variants) {
    if (((Get-Date) - $t0).TotalSeconds -gt 3600) { throw 'T17: 全体の時間を超えた' }
    $name = "$($sh.tag)_$($v.name)"
    $cond = @{}
    $wf = @{
      '1'  = @{ class_type = 'ImageOnlyCheckpointLoader'; inputs = @{ ckpt_name = $HyName } }
      '2'  = @{ class_type = 'ModelSamplingAuraFlow'; inputs = @{ model = @('1', 0); shift = 1.0 } }
      '5'  = @{ class_type = 'EmptyLatentHunyuan3Dv2'; inputs = @{ resolution = 3072; batch_size = 1 } }
      '6'  = @{ class_type = 'Hunyuan3Dv2ConditioningMultiView'; inputs = $cond }
      '7'  = @{ class_type = 'KSampler'; inputs = @{ seed = $HySeed; steps = $HySteps; cfg = $HyCfg; sampler_name = 'euler'; scheduler = 'normal'; denoise = 1.0; model = @('2', 0); positive = @('6', 0); negative = @('6', 1); latent_image = @('5', 0) } }
      '8'  = @{ class_type = 'VAEDecodeHunyuan3D'; inputs = @{ samples = @('7', 0); vae = @('1', 2); num_chunks = 8000; octree_resolution = $Octree } }
      '9'  = @{ class_type = 'VoxelToMesh'; inputs = @{ voxel = @('8', 0); algorithm = 'surface net'; threshold = $Thr } }
      '10' = @{ class_type = 'SaveGLB'; inputs = @{ mesh = @('9', 0); filename_prefix = "mesh/task17_p2b_$name" } }
    }
    $k = 20
    foreach ($slot in $v.views.Keys) {
      $wf["$k"] = @{ class_type = 'LoadImage'; inputs = @{ image = $sh.up[$v.views[$slot]] } }
      $wf["$($k + 1)"] = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @("$k", 0); crop = 'none' } }
      $cond[$slot] = @("$($k + 1)", 0); $k += 2
    }
    $t1 = Get-Date
    $id = PostPrompt $wf
    $e = WaitDone $id 600 $name
    $sec = ((Get-Date) - $t1).TotalSeconds
    $it = FindGlb $e.outputs
    if (-not $it) { throw "T17: $name の出力に GLB が見つからない" }
    $glb = Join-Path $OutDir "$name.glb"
    Fetch $it $glb
    L ('{0} {1:N0}s GLB={2:N1} MB 入力={3}' -f $name, $sec, ((Get-Item $glb).Length / 1MB), (($v.views.Keys | ForEach-Object { "$_=$($v.views[$_])" }) -join ','))
    $done += ,([pscustomobject]@{ name = $name; tag = $sh.tag; variant = $v.name; glb = $glb; stat = $null })
  } }
  Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  $freed = $true; L '/free を送った'
  Start-Sleep 2; L "/free の 2 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 3; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 5; L "/free の 10 秒後 nvidia-smi 使用中: $(Vram) MiB"
  try { Move-Item $InCk $InHold; $placed = $false; L "Hunyuan3D のモデルを _hold に戻した" } catch { L 'モデルをまだ戻せない（終わりにもう一度試す）' }

  # ---- 4. Blender ----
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
vs = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
mn = Vector((min(p.x for p in vs), min(p.y for p in vs), min(p.z for p in vs)))
mx = Vector((max(p.x for p in vs), max(p.y for p in vs), max(p.z for p in vs)))
size = mx - mn
ctr = (mn + mx) / 2
h = size.z
def band(lo, hi):
    ys = [p.y for p in vs if mn.z + lo * h <= p.z <= mn.z + hi * h]
    return (min(ys), max(ys)) if ys else (0.0, 0.0)
b = band(0.42, 0.56)
c = band(0.66, 0.76)
st = {'objects': len(objs), 'verts': len(vs), 'faces': sum(len(o.data.polygons) for o in objs),
      'size_xyz': [round(v, 4) for v in size],
      'belly_depth': round(b[1] - b[0], 4), 'chest_depth': round(c[1] - c[0], 4), 'belly_fwd': round(c[0] - b[0], 4)}
print('T17STAT ' + json.dumps(st))
sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = 384
sc.render.resolution_y = 384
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
  L '## Blender で見た形（頂点、面、大きさ x,y,z、前後の厚み 腹/胸、belly_fwd=腹が胸より前に出た量。前は -y）'
  foreach ($d in $done) {
    $prefix = Join-Path $OutDir $d.name
    $so = Join-Path $OutDir "$($d.name)_blender_out.txt"; $se = Join-Path $OutDir "$($d.name)_blender_err.txt"
    $p = Start-Process -FilePath $Blender -ArgumentList @('-b', '--factory-startup', '-P', $py, '--', $d.glb, $prefix) -RedirectStandardOutput $so -RedirectStandardError $se -NoNewWindow -PassThru
    if (-not $p.WaitForExit(300000)) { try { $p.Kill() } catch { }; L "$($d.name): Blender が 300 秒で終わらない"; continue }
    $outTxt = [string](Get-Content $so -Raw -ErrorAction SilentlyContinue)
    $stat = ([regex]::Match($outTxt, 'T17STAT (\{.*\})')).Groups[1].Value
    if ($stat) {
      $j = $stat | ConvertFrom-Json; $d.stat = $j
      L ('{0}: 部品 {1}、頂点 {2:N0}、面 {3:N0}、大きさ {4}、厚み 腹 {5} / 胸 {6}、belly_fwd {7}' -f $d.name, $j.objects, $j.verts, $j.faces, ($j.size_xyz -join ' x '), $j.belly_depth, $j.chest_depth, $j.belly_fwd)
    } else { L "$($d.name): Blender から数字が取れない（exit=$($p.ExitCode)、$so を見る）" }
    if (-not $outTxt.Contains('T17DONE')) { L "$($d.name): 描き終わりの印がない" }
  }
  foreach ($vn in 'v1', 'v4') {
    $vals = @($done | Where-Object { $_.variant -eq $vn -and $_.stat } | ForEach-Object { [double]$_.stat.belly_fwd })
    if ($vals.Count) { L ("belly_fwd の平均 {0}: {1:N4}（{2} 個）" -f $vn, ($vals | Measure-Object -Average).Average, $vals.Count) }
  }

  # ---- 5. 一覧 ----
  $cell = 192; $lab = 18
  $cb = New-Object Drawing.Bitmap ($cell * 5), ([math]::Max(1, $done.Count) * ($cell + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $r = 0
  foreach ($d in $done) {
    $oy = $r * ($cell + $lab)
    $bf = ''; if ($d.stat) { $bf = " belly_fwd=$($d.stat.belly_fwd)" }
    $g.DrawString(("{0}{1}: 横の入力 / 0 / 90 / 180 / 270 度" -f $d.name, $bf), $font, $wb, 2, $oy + 1)
    $side = Join-Path $OutDir "sq\$($d.tag)_side.png"
    if (Test-Path $side) { $im = [Drawing.Image]::FromFile($side); $g.DrawImage($im, 0, $oy + $lab, $cell, $cell); $im.Dispose() }
    $c = 1
    foreach ($ang in 0, 90, 180, 270) {
      $f = Join-Path $OutDir ('{0}_{1:000}.png' -f $d.name, $ang)
      if (Test-Path $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $c * $cell, $oy + $lab, $cell, $cell); $im.Dispose() }
      $c++
    }
    $r++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'preview.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  L ''
  L "一覧: $OutDir\sheets.png（シート） / $OutDir\preview.png（形）"
} catch {
  $err = $_; $m = $err.Exception.Message
  if ($m -like 'T17:*') { L ('止めた: ' + $m.Substring(4).Trim()) }
  else { $code = ''; try { $code = [int]$err.Exception.Response.StatusCode } catch { }; L ('失敗: ' + $err.Exception.GetType().FullName + ' 状態=' + $code + ' 行=' + $err.InvocationInfo.ScriptLineNumber) }
} finally {
  if ($genStarted -and -not $freed) {
    try { Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null; L '/free を送った'; Start-Sleep 5; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB" } catch { L '/free 送れなかった' }
  }
  if ($placed -and $InCk -and (Test-Path $InCk)) {
    try { New-Item -ItemType Directory -Force $Hold | Out-Null; Start-Sleep 2; Move-Item $InCk $InHold; L "Hunyuan3D のモデルを _hold に戻した: $InHold" }
    catch { L "モデルを戻せなかった。ComfyUI を止めてから $InCk を $Hold へ手で移す" }
  }
  L ('全体 {0:N0} 秒' -f ((Get-Date) - $t0).TotalSeconds)
  New-Item -ItemType Directory -Force (Split-Path $OutFile) | Out-Null
  [IO.File]::WriteAllLines($OutFile, $Log, (New-Object Text.UTF8Encoding($false)))
  Write-Host "保存: $OutFile"
}
}
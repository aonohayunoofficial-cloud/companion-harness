& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_pilot5_$ts.txt"
$OutDir = "B:\outputs\3d\pilot5_$ts"
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$PyRig = Join-Path $Root 'scripts\task17_rig_test.py'
$PyW = Join-Path $Root 'scripts\task17_rig_test2.py'
$Model = 'sdxl_animagine-xl-v3-1_v403131.safetensors'
$CnName = 'sdxl_controlnet_openpose_xinsir.safetensors'
$HyName = 'hunyuan3d-dit-v2-mv_fp16.safetensors'
$HySize = [int64]4928151562
$Seeds = 1001,2002,3003,4004,5005
$CnStr = 0.6; $CnEnd = 0.8
$W1 = 1536; $H1 = 640; $Scale = 1.5; $Steps2 = 20; $Denoise2 = 0.45
$HySeed = 12345; $HySteps = 20; $HyCfg = 7.5; $Octree = 256; $Thr = 0.6
$HeightM = '1.55'; $TargetFaces = 40000
$Tol = 24; $Step = 8
$CharA = '1girl, short silver hair, blue eyes, plain white t-shirt, short sleeves, plain black shorts, plain white sneakers'
$CharB = '1girl, short silver hair, blue eyes, plain white fitted long-sleeve shirt, slim fitted sleeves, plain black shorts, plain white sneakers'
$PoseTags = 'a-pose, arms spread away from body, legs slightly apart, multiple views, three views, front view, side view, back view, full body, standing, simple background, grey background, closed mouth, expressionless, masterpiece, best quality, very aesthetic, absurdres'
$Neg = 'nsfw, lowres, bad anatomy, bad hands, text, watermark, signature, username, color guide, multiple girls, 2girls, cropped, out of frame, close-up, portrait, upper body, head only, disembodied limb, extra arms, open mouth, smile, closed eyes, shadow, gradient background, scenery, logo, emblem, stripes, print, worst quality, low quality, jpeg artifacts, hands in pockets, hand in pocket, oversized clothes, baggy clothes, wide sleeves, hoodie'
$Kinds = @(
  @{ id = 'a'; char = $CharA; note = '腕 40 度・c 半袖 T シャツ' },
  @{ id = 'b'; char = $CharB; note = '腕 40 度・d 体に沿った長袖' }
)
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function Vram { try { (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1).Trim() } catch { '?' } }
function Names([string]$u) { @(Invoke-RestMethod $u -TimeoutSec 10 | ForEach-Object { $_ } | ForEach-Object { [string]$_ }) }
$t0 = Get-Date
$genStarted = $false; $freed = $false; $placed = $false
$InCk = $null; $InHold = $null; $Hold = $null
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_pilot5.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  foreach ($k in $Kinds) { $k.pos = '{0}, {1}' -f $k.char, $PoseTags; if ($k.pos.Length -gt 1000) { throw 'T17: prompt が上限超え' } }
  if ($Neg.Length -gt 500) { throw 'T17: negative が上限超え' }
  Add-Type -AssemblyName System.Drawing
  Add-Type -AssemblyName System.Net.Http
  L ('# TASK-17 ピロット5 腕を 40 度に広げて、シートからボーンまで通す {0}' -f $ts)
  L ('シート: {0} + {1}（強さ {2}、end {3}）、1段目 {4}x{5}、2段目 x{6}（steps {7}、denoise {8}）、シード {9}' -f $Model, $CnName, $CnStr, $CnEnd, $W1, $H1, $Scale, $Steps2, $Denoise2, ($Seeds -join ','))
  L ('形: {0} v1（front, left=横, back）背景を白に塗ってから / ボーン: 身長 {1} m、面 {2}、ARMATURE_AUTO' -f $HyName, $HeightM, $TargetFaces)
  foreach ($k in $Kinds) { L ('prompt[{0}]（{1}、{2} 文字）: {3}' -f $k.id, $k.note, $k.pos.Length, $k.pos) }
  L ('negative（{0} 文字）: {1}' -f $Neg.Length, $Neg)
  L ('nvidia-smi 使用中（始める前）: {0} MiB' -f (Vram))
  $ss = Invoke-RestMethod "$Base/system_stats" -TimeoutSec 10
  L ('ComfyUI {0} / VRAM 空き {1:N0} MiB' -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB))
  if ((Names "$Base/models/checkpoints") -notcontains $Model) { throw ('T17: checkpoints に {0} がない' -f $Model) }
  if ((Names "$Base/models/controlnet") -notcontains $CnName) { throw ('T17: controlnet に {0} がない' -f $CnName) }
  foreach ($f in $Blender, $PyRig, $PyW) { if (-not (Test-Path $f)) { throw ('T17: ない: {0}' -f $f) } }
  $fp = Invoke-RestMethod "$Base/internal/folder_paths" -TimeoutSec 10
  $CkDir = @($fp.checkpoints | ForEach-Object { $_ } | ForEach-Object { $_ })[0]
  if (-not $CkDir -or -not (Test-Path $CkDir)) { throw ('T17: checkpoints のフォルダーが分からない（得た値: {0}）' -f $CkDir) }
  $Hold = Join-Path (Split-Path $CkDir -Parent) '_hold'
  $InCk = Join-Path $CkDir $HyName; $InHold = Join-Path $Hold $HyName
  if (Test-Path $InCk) { $placed = $true; L '注意: Hunyuan3D のモデルが checkpoints に残っていた（終わりに _hold へ戻す）' }
  elseif (-not (Test-Path $InHold)) { throw ('T17: Hunyuan3D のモデルがない: {0}' -f $InHold) }
  $hyNow = $InHold; if ($placed) { $hyNow = $InCk }
  if ((Get-Item $hyNow).Length -ne $HySize) { throw ('T17: Hunyuan3D のモデルの大きさが違う: {0}' -f $hyNow) }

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
  if (-not ('T17Bg' -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices; using System.Collections.Generic;
public static class T17Bg {
  static int D(byte[] p, int o, int r, int g, int b) { return Math.Max(Math.Abs(p[o + 2] - r), Math.Max(Math.Abs(p[o + 1] - g), Math.Abs(p[o] - b))); }
  static int Dp(byte[] p, int o1, int o2) { return Math.Max(Math.Abs(p[o1 + 2] - p[o2 + 2]), Math.Max(Math.Abs(p[o1 + 1] - p[o2 + 1]), Math.Abs(p[o1] - p[o2]))); }
  public static double Whiten(string src, string dst, int tol, int step, int[] bgOut) {
    int W, H, S; byte[] px;
    using (var b0 = new Bitmap(src)) {
      W = b0.Width; H = b0.Height;
      using (var b = new Bitmap(W, H, PixelFormat.Format24bppRgb)) {
        using (var g = Graphics.FromImage(b)) { g.DrawImage(b0, new Rectangle(0, 0, W, H)); }
        var d = b.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.ReadOnly, PixelFormat.Format24bppRgb);
        S = d.Stride; px = new byte[S * H]; Marshal.Copy(d.Scan0, px, 0, px.Length); b.UnlockBits(d);
      }
    }
    int n = 16; var rs = new List<int>(); var gs = new List<int>(); var bs = new List<int>();
    int[] xs = { 0, W - n }; int[] ys = { 0, H - n };
    foreach (int x0 in xs) foreach (int y0 in ys) for (int y = y0; y < y0 + n; y++) for (int x = x0; x < x0 + n; x++) { int o = y * S + x * 3; bs.Add(px[o]); gs.Add(px[o + 1]); rs.Add(px[o + 2]); }
    rs.Sort(); gs.Sort(); bs.Sort();
    int br = rs[rs.Count / 2], bgc = gs[gs.Count / 2], bb = bs[bs.Count / 2];
    bgOut[0] = br; bgOut[1] = bgc; bgOut[2] = bb;
    var seen = new bool[W * H]; var q = new Queue<int>();
    for (int x = 0; x < W; x++) { foreach (int y in new int[] { 0, H - 1 }) { int i = y * W + x; if (!seen[i] && D(px, y * S + x * 3, br, bgc, bb) <= tol) { seen[i] = true; q.Enqueue(i); } } }
    for (int y = 0; y < H; y++) { foreach (int x in new int[] { 0, W - 1 }) { int i = y * W + x; if (!seen[i] && D(px, y * S + x * 3, br, bgc, bb) <= tol) { seen[i] = true; q.Enqueue(i); } } }
    int[] dx = { 1, -1, 0, 0 }; int[] dy = { 0, 0, 1, -1 };
    while (q.Count > 0) {
      int i = q.Dequeue(); int cx = i % W, cy = i / W; int oc = cy * S + cx * 3;
      for (int k = 0; k < 4; k++) {
        int nx = cx + dx[k], ny = cy + dy[k];
        if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
        int j = ny * W + nx; if (seen[j]) continue;
        int on = ny * S + nx * 3;
        if (D(px, on, br, bgc, bb) <= tol && Dp(px, oc, on) <= step) { seen[j] = true; q.Enqueue(j); }
      }
    }
    long cnt = 0;
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { if (seen[y * W + x]) { int o = y * S + x * 3; px[o] = 255; px[o + 1] = 255; px[o + 2] = 255; cnt++; } }
    using (var b = new Bitmap(W, H, PixelFormat.Format24bppRgb)) {
      var d = b.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.WriteOnly, PixelFormat.Format24bppRgb);
      Marshal.Copy(px, 0, d.Scan0, px.Length); b.UnlockBits(d);
      b.Save(dst, ImageFormat.Png);
    }
    return (double)cnt / (W * H);
  }
}
'@
  }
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
      if (-not $resp.IsSuccessStatusCode) { throw ('T17: {0} を送れない 状態={1}' -f $name, [int]$resp.StatusCode) }
      $u = $resp.Content.ReadAsStringAsync().Result | ConvertFrom-Json
      if ($u.subfolder) { '{0}/{1}' -f $u.subfolder, $u.name } else { [string]$u.name }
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
        try { $j = $txt | ConvertFrom-Json; $info = 'type=' + $j.error.type; foreach ($p in $j.node_errors.PSObject.Properties) { foreach ($er in @($p.Value.errors)) { $info += (' node={0}={1}/{2}' -f $p.Name, $er.type, $er.extra_info.input_name) } } } catch { }
        throw ('T17: /prompt が 状態={0} {1}' -f [int]$r.StatusCode, $info)
      }
      ($txt | ConvertFrom-Json).prompt_id
    } finally { $hc.Dispose() }
  }
  function WaitDone([string]$id, [int]$limit, [string]$tag) {
    $t1 = Get-Date; $tick = 0
    while ($true) {
      $el = ((Get-Date) - $t1).TotalSeconds
      if ($el -gt $limit) { try { Invoke-RestMethod "$Base/interrupt" -Method Post -TimeoutSec 10 | Out-Null } catch { }; throw ('T17: {0} が {1} 秒を超えた' -f $tag, $limit) }
      if ($el - $tick -ge 30) { $tick = $el; Write-Host ('  … {0} {1:N0} 秒' -f $tag, $el) }
      Start-Sleep -Milliseconds 800
      $e = (Invoke-RestMethod "$Base/history/$id" -TimeoutSec 10).$id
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
  function RunBlender([string[]]$argList, [string]$so, [string]$se) {
    $p = Start-Process -FilePath $Blender -ArgumentList $argList -RedirectStandardOutput $so -RedirectStandardError $se -NoNewWindow -PassThru
    if (-not $p.WaitForExit(600000)) { try { $p.Kill() } catch { }; return $null }
    $o = [string](Get-Content $so -Raw -ErrorAction SilentlyContinue)
    $e = [string](Get-Content $se -Raw -ErrorAction SilentlyContinue)
    $stat = ([regex]::Match($o, 'T17STAT (\{.*\})')).Groups[1].Value
    [pscustomobject]@{ code = $p.ExitCode; heat = ($o + $e).Contains('Bone Heat'); err = ([regex]::Match($o, 'T17ERR (.*)')).Groups[1].Value; stat = $(if ($stat) { $stat | ConvertFrom-Json } else { $null }) }
  }
  New-Item -ItemType Directory -Force $OutDir, (Join-Path $OutDir 'crops'), (Join-Path $OutDir 'in') | Out-Null

  # ---- 1. 骨格の見本（腕 40 度） ----
  $C18 = @(@(255,0,0),@(255,85,0),@(255,170,0),@(255,255,0),@(170,255,0),@(85,255,0),@(0,255,0),@(0,255,85),@(0,255,170),@(0,255,255),@(0,170,255),@(0,85,255),@(0,0,255),@(85,0,255),@(170,0,255),@(255,0,255),@(255,0,170),@(255,0,85))
  $Limbs = @(@(1,2),@(1,5),@(2,3),@(3,4),@(5,6),@(6,7),@(1,8),@(8,9),@(9,10),@(1,11),@(11,12),@(12,13),@(1,0),@(0,14),@(14,16),@(0,15),@(15,17))
  $Front = @(@(0,.10),@(0,.19),@(-.085,.21),@(-.185,.33),@(-.285,.45),@(.085,.21),@(.185,.33),@(.285,.45),@(-.055,.52),@(-.065,.74),@(-.075,.96),@(.055,.52),@(.065,.74),@(.075,.96),@(-.025,.075),@(.025,.075),@(-.055,.085),@(.055,.085))
  $Back = @(); for ($i = 0; $i -lt 18; $i++) { if (0,14,15 -contains $i) { $Back += ,$null } else { $Back += ,@(-$Front[$i][0], $Front[$i][1]) } }
  $Side = @(@(-.05,.10),@(0,.19),@(-.005,.21),@(-.04,.33),@(-.08,.45),@(.005,.21),@(-.03,.33),@(-.07,.45),@(-.01,.52),@(-.02,.74),@(-.03,.96),@(.01,.52),@(.01,.74),@(.02,.96),$null,@(-.03,.075),$null,@(.02,.085))
  $PosePath = Join-Path $OutDir 'pose_a40.png'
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
  $PoseRef = Upload $PosePath 'task17_pose_a40.png'
  L ('骨格の見本: {0}（手首 x=±0.285・高さ 0.45）' -f $PosePath)

  # ---- 2. シート ----
  $wf0 = Get-Content (Join-Path $Root 'companion\workflows\sdxl_txt2img.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  $exp = @{ '3'='KSampler'; '4'='CheckpointLoaderSimple'; '5'='EmptyLatentImage'; '6'='CLIPTextEncode'; '7'='CLIPTextEncode'; '8'='VAEDecode'; '9'='SaveImage' }
  if (@($wf0.PSObject.Properties).Count -ne 7) { throw 'T17: ワークフローのノードが 7 個でない' }
  foreach ($k in $exp.Keys) { if ($wf0.$k.class_type -ne $exp[$k]) { throw ('T17: ノード {0} が {1} でない' -f $k, $exp[$k]) } }
  $ks = $wf0.'3'.inputs
  try {
    $ps = Invoke-RestMethod "$Ollama/api/ps" -TimeoutSec 5; $ms = @($ps.models)
    if ($ms.Count -gt 0) { foreach ($m in $ms) { Invoke-RestMethod "$Ollama/api/generate" -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 60 | Out-Null }; L ('Ollama 11435 から降ろした: {0}' -f (($ms | ForEach-Object { $_.name }) -join ',')) }
    else { L 'Ollama 11435 に載っているモデル: なし' }
  } catch { L 'Ollama 11435 に繋がらない（動いていなければ問題なし）' }
  L ''
  L '## シート（秒、体の数、体ごとの左右・高さ、高さの差、自動判定、白に塗った割合 front/side/back）'
  $sheets = @(); $genStarted = $true
  foreach ($kd in $Kinds) { foreach ($seed in $Seeds) {
    $tag = '{0}_s{1}' -f $kd.id, $seed
    $wf = @{
      '4'  = @{ class_type = 'CheckpointLoaderSimple'; inputs = @{ ckpt_name = $Model } }
      '5'  = @{ class_type = 'EmptyLatentImage'; inputs = @{ width = $W1; height = $H1; batch_size = 1 } }
      '6'  = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $kd.pos; clip = @('4', 1) } }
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
      '9'  = @{ class_type = 'SaveImage'; inputs = @{ images = @('13', 0); filename_prefix = ('task17_p4_{0}' -f $tag) } }
    }
    $t1 = Get-Date
    $e = WaitDone (PostPrompt $wf) 300 $tag
    $sec = ((Get-Date) - $t1).TotalSeconds
    $dst = Join-Path $OutDir ('{0}.png' -f $tag)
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
    $src = [Drawing.Image]::FromFile($dst); $names = 'front', 'side', 'back'; $up = @{}; $wp = @()
    for ($i = 0; $i -lt 3; $i++) {
      $cp = Join-Path $OutDir ('crops\{0}_{1}.png' -f $tag, $names[$i])
      $cr = ([Drawing.Bitmap]$src).Clone((New-Object Drawing.Rectangle ([int]($i * $tw)), 0, ([int]$tw), $H), $src.PixelFormat); $cr.Save($cp, [Drawing.Imaging.ImageFormat]::Png); $cr.Dispose()
      $sq = Join-Path $OutDir ('crops\{0}_{1}_sq.png' -f $tag, $names[$i])
      PadSquare $cp $sq
      $wi = Join-Path $OutDir ('in\{0}_{1}.png' -f $tag, $names[$i])
      $bgv = New-Object int[] 3
      $wp += ('{0:N0}%' -f (100 * [T17Bg]::Whiten($sq, $wi, $Tol, $Step, $bgv)))
      if ($ok) { $up[$names[$i]] = Upload $wi ('task17_p4_{0}_{1}.png' -f $tag, $names[$i]) }
    }
    $src.Dispose()
    $fs = ($figs | ForEach-Object { '[x={0}-{1} h={2:N2}]' -f $_.x0, $_.x1, $_.h }) -join ' '
    L ('{0} {1:N1}s figures={2} {3} hdiff={4:N2} auto={5} 白 {6}' -f $tag, $sec, $figs.Count, $fs, $hdiff, $(if ($ok) { 'OK' } else { 'NG' }), ($wp -join '/'))
    $sheets += ,([pscustomobject]@{ tag = $tag; kind = $kd.id; path = $dst; figs = $figs; ok = $ok; up = $up; W = $W; H = $H })
  } }
  $cw = 768; $chh = 320; $lab = 18
  $cb = New-Object Drawing.Bitmap $cw, ($sheets.Count * ($chh + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $gp = New-Object Drawing.Pen ([Drawing.Color]::Lime), 1; $rp = New-Object Drawing.Pen ([Drawing.Color]::FromArgb(160, 255, 0, 0)), 1
  $k = 0
  foreach ($r in $sheets) {
    $oy = $k * ($chh + $lab); $sc = $cw / $r.W
    $im2 = [Drawing.Image]::FromFile($r.path); $g.DrawImage($im2, 0, $oy + $lab, $cw, $chh); $im2.Dispose()
    $g.DrawString(('{0} auto {1}' -f $r.tag, $(if ($r.ok) { 'OK' } else { 'NG' })), $font, $wb, 2, $oy + 1)
    foreach ($sx in @(($cw / 3), (2 * $cw / 3))) { $g.DrawLine($rp, $sx, $oy + $lab, $sx, $oy + $lab + $chh) }
    foreach ($f in $r.figs) { $g.DrawRectangle($gp, [float]($f.x0 * $sc), [float]($oy + $lab + $f.top * $sc), [float](($f.x1 - $f.x0) * $sc), [float](($f.bot - $f.top) * $sc)) }
    $k++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'sheets.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  $okSheets = @($sheets | Where-Object { $_.ok })
  L ('シート自動判定: OK {0} / {1}' -f $okSheets.Count, $sheets.Count)
  if ($okSheets.Count -eq 0) { throw 'T17: OK のシートがないので形は作らない' }

  # ---- 3. 形 ----
  Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  Start-Sleep 3
  L ('シートの後に /free。3 秒後 nvidia-smi 使用中: {0} MiB' -f (Vram))
  if (-not $placed) { Move-Item $InHold $InCk; $placed = $true; L 'Hunyuan3D のモデルを checkpoints に移した（形を作る間だけ）' }
  if ((Names "$Base/models/checkpoints") -notcontains $HyName) { throw 'T17: checkpoints の一覧に Hunyuan3D が出ない' }
  L ''
  L '## 形（秒、GLB の大きさ）'
  $done = @()
  foreach ($sh in $okSheets) {
    if (((Get-Date) - $t0).TotalSeconds -gt 3600) { throw 'T17: 全体の時間を超えた' }
    $wf = @{
      '1'  = @{ class_type = 'ImageOnlyCheckpointLoader'; inputs = @{ ckpt_name = $HyName } }
      '2'  = @{ class_type = 'ModelSamplingAuraFlow'; inputs = @{ model = @('1', 0); shift = 1.0 } }
      '5'  = @{ class_type = 'EmptyLatentHunyuan3Dv2'; inputs = @{ resolution = 3072; batch_size = 1 } }
      '6'  = @{ class_type = 'Hunyuan3Dv2ConditioningMultiView'; inputs = @{ front = @('21', 0); left = @('23', 0); back = @('25', 0) } }
      '7'  = @{ class_type = 'KSampler'; inputs = @{ seed = $HySeed; steps = $HySteps; cfg = $HyCfg; sampler_name = 'euler'; scheduler = 'normal'; denoise = 1.0; model = @('2', 0); positive = @('6', 0); negative = @('6', 1); latent_image = @('5', 0) } }
      '8'  = @{ class_type = 'VAEDecodeHunyuan3D'; inputs = @{ samples = @('7', 0); vae = @('1', 2); num_chunks = 8000; octree_resolution = $Octree } }
      '9'  = @{ class_type = 'VoxelToMesh'; inputs = @{ voxel = @('8', 0); algorithm = 'surface net'; threshold = $Thr } }
      '10' = @{ class_type = 'SaveGLB'; inputs = @{ mesh = @('9', 0); filename_prefix = ('mesh/task17_p4_{0}' -f $sh.tag) } }
      '20' = @{ class_type = 'LoadImage'; inputs = @{ image = $sh.up['front'] } }
      '21' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('20', 0); crop = 'none' } }
      '22' = @{ class_type = 'LoadImage'; inputs = @{ image = $sh.up['side'] } }
      '23' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('22', 0); crop = 'none' } }
      '24' = @{ class_type = 'LoadImage'; inputs = @{ image = $sh.up['back'] } }
      '25' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('24', 0); crop = 'none' } }
    }
    $t1 = Get-Date
    $e = WaitDone (PostPrompt $wf) 600 $sh.tag
    $sec = ((Get-Date) - $t1).TotalSeconds
    $it = FindGlb $e.outputs
    if (-not $it) { throw ('T17: {0} の出力に GLB が見つからない' -f $sh.tag) }
    $glb = Join-Path $OutDir ('{0}.glb' -f $sh.tag)
    Fetch $it $glb
    L ('{0} {1:N0}s GLB={2:N1} MB' -f $sh.tag, $sec, ((Get-Item $glb).Length / 1MB))
    $done += ,([pscustomobject]@{ tag = $sh.tag; kind = $sh.kind; glb = $glb; rig = $null; w = $null; ok = $false })
  }
  Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  $freed = $true; L '/free を送った'
  Start-Sleep 2; L ('/free の 2 秒後 nvidia-smi 使用中: {0} MiB' -f (Vram)); Start-Sleep 8; L ('/free の 10 秒後 nvidia-smi 使用中: {0} MiB' -f (Vram))
  try { Move-Item $InCk $InHold; $placed = $false; L 'Hunyuan3D のモデルを _hold に戻した' } catch { L 'モデルをまだ戻せない（終わりにもう一度試す）' }

  # ---- 4. ボーンと重み ----
  L ''
  L '## ボーンと重み（自動の重み。カッコは直した重み）'
  foreach ($d in $done) {
    $prefix = Join-Path $OutDir $d.tag
    $r1 = RunBlender @('-b', '--factory-startup', '--python-exit-code', '1', '-P', $PyRig, '--', $d.glb, $prefix, $HeightM, [string]$TargetFaces) ($prefix + '_rig_out.txt') ($prefix + '_rig_err.txt')
    if (-not $r1 -or -not $r1.stat) { L ('{0}: ボーン入れで数字が取れない' -f $d.tag); continue }
    $d.rig = $r1.stat
    $blend = $prefix + '_rig.blend'
    if (-not (Test-Path $blend)) { L ('{0}: _rig.blend がない {1}' -f $d.tag, $r1.err); continue }
    $r2 = RunBlender @('-b', $blend, '--python-exit-code', '1', '-P', $PyW, '--', $prefix) ($prefix + '_w_out.txt') ($prefix + '_w_err.txt')
    if (-not $r2 -or -not $r2.stat) { L ('{0}: 重みの比較で数字が取れない' -f $d.tag); continue }
    $d.w = $r2.stat
    $j = $d.rig; $w = $d.w
    $zeroPct = 0.0; if ($j.verts_out) { $zeroPct = 100.0 * [double]$j.zero_weight_verts / [double]$j.verts_out }
    $noBone = @($j.bones_without_verts)
    $d.ok = (-not $r1.err) -and (-not $r1.heat) -and ($zeroPct -le 0.5) -and ($noBone.Count -eq 0) -and ([double]$w.auto_drag -le 0.05) -and ([double]$w.auto_pose_stretch -lt 0.01)
    L ('{0}: 面 {1:N0}→{2:N0}、大きさ {3}、重みのない頂点 {4:N2}%、頂点のないボーン [{5}]、Bone Heat {6}' -f $d.tag, $j.faces_in, $j.faces_out, (@($j.size_m) -join ' x '), $zeroPct, ($noBone -join ','), $(if ($r1.heat) { 'あり' } else { 'なし' }))
    L ('   胴体が 2cm 以上動いた割合 {0:P1}（最大 {1} mm）（直した重み {2:P1}）/ 伸び 2 倍以上 腕だけ {3:P2} 全身 {4:P2}（直した重み 全身 {5:P2}）/ 判定 {6}' -f [double]$w.auto_drag, $w.auto_drag_max_mm, [double]$w.clean_drag, [double]$w.auto_arm_stretch, [double]$w.auto_pose_stretch, [double]$w.clean_pose_stretch, $(if ($d.ok) { 'OK' } else { 'NG' }))
  }
  L ''
  L '## まとめ（自動の重み。前回ピロット3-2: 胴体の動き 平均 15.8%、全身の伸び 平均 1.28%、OK 1/5 相当）'
  foreach ($kd in $Kinds) {
    $sel = @($done | Where-Object { $_.kind -eq $kd.id -and $_.w })
    if (-not $sel.Count) { L ('  {0}（{1}）: 数字なし' -f $kd.id, $kd.note); continue }
    $ad = ($sel | ForEach-Object { [double]$_.w.auto_drag } | Measure-Object -Average).Average
    $as = ($sel | ForEach-Object { [double]$_.w.auto_pose_stretch } | Measure-Object -Average).Average
    L ('  {0}（{1}）: 胴体の動き 平均 {2:P1}、全身の伸び 平均 {3:P2}、OK {4} / {5}（シート OK {6} / 5）' -f $kd.id, $kd.note, $ad, $as, @($sel | Where-Object { $_.ok }).Count, $sel.Count, @($sheets | Where-Object { $_.kind -eq $kd.id -and $_.ok }).Count)
  }

  # ---- 5. 一覧 ----
  $cell = 168; $lab = 18
  $cols = @('IN', 'rest_000', 'auto_arm_000', 'auto_arm_030', 'auto_pose_000', 'clean_pose_000')
  $cb = New-Object Drawing.Bitmap ($cell * $cols.Count), ([math]::Max(1, $done.Count) * ($cell + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $r = 0
  foreach ($d in $done) {
    $oy = $r * ($cell + $lab)
    $g.DrawString(('{0} {1}: 入力 front / 関節 / 自動の重み 腕だけ 正面・斜め・全身 / 直した重み 全身' -f $d.tag, $(if ($d.ok) { 'OK' } else { 'NG' })), $font, $wb, 2, $oy + 1)
    $c = 0
    foreach ($col in $cols) {
      if ($col -eq 'IN') { $f = Join-Path $OutDir ('in\{0}_front.png' -f $d.tag) } else { $f = Join-Path $OutDir ('{0}_{1}.png' -f $d.tag, $col) }
      if (Test-Path $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $c * $cell, $oy + $lab, $cell, $cell); $im.Dispose() }
      $c++
    }
    $r++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'preview.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  L ''
  L ('一覧: {0}\sheets.png（シート） / {0}\preview.png（形とボーン）' -f $OutDir)
} catch {
  $err = $_; $m = $err.Exception.Message
  if ($m -like 'T17:*') { L ('止めた: ' + $m.Substring(4).Trim()) }
  else { L ('失敗: ' + $err.Exception.GetType().FullName + ' 行=' + $err.InvocationInfo.ScriptLineNumber) }
} finally {
  if ($genStarted -and -not $freed) {
    try { Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null; L '/free を送った'; Start-Sleep 5; L ('/free の 5 秒後 nvidia-smi 使用中: {0} MiB' -f (Vram)) } catch { L '/free 送れなかった' }
  }
  if ($placed -and $InCk -and (Test-Path $InCk)) {
    try { New-Item -ItemType Directory -Force $Hold | Out-Null; Start-Sleep 2; Move-Item $InCk $InHold; L ('Hunyuan3D のモデルを _hold に戻した: {0}' -f $InHold) }
    catch { L ('モデルを戻せなかった。ComfyUI を止めてから {0} を {1} へ手で移す' -f $InCk, $Hold) }
  }
  L ('全体 {0:N0} 秒' -f ((Get-Date) - $t0).TotalSeconds)
  New-Item -ItemType Directory -Force (Split-Path $OutFile) | Out-Null
  [IO.File]::WriteAllLines($OutFile, $Log, (New-Object Text.UTF8Encoding($false)))
  Write-Host "保存: $OutFile"
}
}
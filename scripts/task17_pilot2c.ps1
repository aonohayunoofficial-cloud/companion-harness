& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_pilot2c_$ts.txt"
$OutDir = "B:\outputs\3d\pilot2c_$ts"
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$Py = Join-Path $Root 'scripts\task17_glb_preview.py'
$SrcDir = 'B:\outputs\3d\pilot2b_20261219-174048\sq'
$Tags = '01_s1001', '02_s2002', '03_s3003', '04_s4004', '05_s5005'
$Prev = @{ '01_s1001' = @(1.0898, 79471); '02_s2002' = @(1.032, 72373); '03_s3003' = @(1.0687, 76299); '04_s4004' = @(1.6229, 173975); '05_s5005' = @(1.1402, 67324) }
$HyName = 'hunyuan3d-dit-v2-mv_fp16.safetensors'
$HySize = [int64]4928151562
$HySeed = 12345; $HySteps = 20; $HyCfg = 7.5; $Octree = 256; $Thr = 0.6
$Tol = 24; $Step = 8
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function Vram { try { (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1).Trim() } catch { '?' } }
function Names([string]$u) { @(Invoke-RestMethod $u -TimeoutSec 10 | ForEach-Object { $_ } | ForEach-Object { [string]$_ }) }
$t0 = Get-Date
$genStarted = $false; $freed = $false; $placed = $false
$InCk = $null; $InHold = $null; $Hold = $null
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_pilot2c.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  Add-Type -AssemblyName System.Drawing
  Add-Type -AssemblyName System.Net.Http
  L "# TASK-17 ピロット2-3 背景を白に塗ってから形を作る $ts"
  L ('入力: {0}（ピロット2-2 の切り出し）/ 塗り: 縁からたどる、背景との差 {1} 以下・隣との差 {2} 以下を白に' -f $SrcDir, $Tol, $Step)
  L ('形: {0} v1（front, left=横, back）seed={1} steps={2} cfg={3} euler/normal octree={4} surface net threshold={5}' -f $HyName, $HySeed, $HySteps, $HyCfg, $Octree, $Thr)
  L "nvidia-smi 使用中（始める前）: $(Vram) MiB"
  $ss = Invoke-RestMethod "$Base/system_stats" -TimeoutSec 10
  L ("ComfyUI {0} / VRAM 空き {1:N0} MiB" -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB))
  if (-not (Test-Path $Blender)) { throw "T17: Blender がない: $Blender" }
  if (-not (Test-Path $Py)) { throw "T17: $Py がない" }
  foreach ($t in $Tags) { foreach ($v in 'front', 'side', 'back') { $f = Join-Path $SrcDir ('{0}_{1}.png' -f $t, $v); if (-not (Test-Path $f)) { throw "T17: 入力がない: $f" } } }
  $fp = Invoke-RestMethod "$Base/internal/folder_paths" -TimeoutSec 10
  $CkDir = @($fp.checkpoints | ForEach-Object { $_ } | ForEach-Object { $_ })[0]
  if (-not $CkDir -or -not (Test-Path $CkDir)) { throw "T17: checkpoints のフォルダーが分からない（得た値: $CkDir）" }
  $Hold = Join-Path (Split-Path $CkDir -Parent) '_hold'
  $InCk = Join-Path $CkDir $HyName; $InHold = Join-Path $Hold $HyName
  if (Test-Path $InCk) { $placed = $true; L '注意: Hunyuan3D のモデルが checkpoints に残っていた（終わりに _hold へ戻す）' }
  elseif (-not (Test-Path $InHold)) { throw "T17: Hunyuan3D のモデルがない: $InHold" }
  $hyNow = $InHold; if ($placed) { $hyNow = $InCk }
  if ((Get-Item $hyNow).Length -ne $HySize) { throw "T17: Hunyuan3D のモデルの大きさが違う: $hyNow" }
  L "Hunyuan3D のモデル: $hyNow（大きさ一致）"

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
  function FindGlb($outputs) {
    foreach ($p in $outputs.PSObject.Properties) { foreach ($q in $p.Value.PSObject.Properties) { foreach ($it in @($q.Value)) {
      if ($it -and $it.PSObject -and $it.PSObject.Properties['filename'] -and ([string]$it.filename) -like '*.glb') { return $it } } } }
    return $null
  }
  New-Item -ItemType Directory -Force $OutDir, (Join-Path $OutDir 'in') | Out-Null

  # ---- 1. 背景を白に ----
  L ''
  L '## 背景を白に（元の背景色、白に塗った割合）'
  $Up = @{}
  foreach ($t in $Tags) {
    $Up[$t] = @{}; $parts = @()
    foreach ($v in 'front', 'side', 'back') {
      $src = Join-Path $SrcDir ('{0}_{1}.png' -f $t, $v)
      $dst = Join-Path $OutDir ('in\{0}_{1}.png' -f $t, $v)
      $bgv = New-Object int[] 3
      $frac = [T17Bg]::Whiten($src, $dst, $Tol, $Step, $bgv)
      $parts += ('{0} bg={1},{2},{3} 白={4:N1}%' -f $v, $bgv[0], $bgv[1], $bgv[2], ($frac * 100))
      $Up[$t][$v] = Upload $dst ('task17_p2c_{0}_{1}.png' -f $t, $v)
    }
    L ('{0}: {1}' -f $t, ($parts -join ' / '))
  }

  # ---- 2. 形 ----
  try {
    $ps = Invoke-RestMethod "$Ollama/api/ps" -TimeoutSec 5; $ms = @($ps.models)
    if ($ms.Count -gt 0) { foreach ($m in $ms) { Invoke-RestMethod "$Ollama/api/generate" -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 60 | Out-Null }; L ('Ollama 11435 から降ろした: {0}' -f (($ms | ForEach-Object { $_.name }) -join ',')) }
    else { L 'Ollama 11435 に載っているモデル: なし' }
  } catch { L 'Ollama 11435 に繋がらない（動いていなければ問題なし）' }
  if (-not $placed) { Move-Item $InHold $InCk; $placed = $true; L 'Hunyuan3D のモデルを checkpoints に移した（形を作る間だけ）' }
  if ((Names "$Base/models/checkpoints") -notcontains $HyName) { throw 'T17: checkpoints の一覧に Hunyuan3D が出ない' }
  L ''
  L '## 形（秒、GLB の大きさ）'
  $done = @(); $genStarted = $true
  foreach ($t in $Tags) {
    $name = '{0}_v1w' -f $t
    $wf = @{
      '1'  = @{ class_type = 'ImageOnlyCheckpointLoader'; inputs = @{ ckpt_name = $HyName } }
      '2'  = @{ class_type = 'ModelSamplingAuraFlow'; inputs = @{ model = @('1', 0); shift = 1.0 } }
      '5'  = @{ class_type = 'EmptyLatentHunyuan3Dv2'; inputs = @{ resolution = 3072; batch_size = 1 } }
      '6'  = @{ class_type = 'Hunyuan3Dv2ConditioningMultiView'; inputs = @{ front = @('21', 0); left = @('23', 0); back = @('25', 0) } }
      '7'  = @{ class_type = 'KSampler'; inputs = @{ seed = $HySeed; steps = $HySteps; cfg = $HyCfg; sampler_name = 'euler'; scheduler = 'normal'; denoise = 1.0; model = @('2', 0); positive = @('6', 0); negative = @('6', 1); latent_image = @('5', 0) } }
      '8'  = @{ class_type = 'VAEDecodeHunyuan3D'; inputs = @{ samples = @('7', 0); vae = @('1', 2); num_chunks = 8000; octree_resolution = $Octree } }
      '9'  = @{ class_type = 'VoxelToMesh'; inputs = @{ voxel = @('8', 0); algorithm = 'surface net'; threshold = $Thr } }
      '10' = @{ class_type = 'SaveGLB'; inputs = @{ mesh = @('9', 0); filename_prefix = ('mesh/task17_p2c_{0}' -f $name) } }
      '20' = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$t]['front'] } }
      '21' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('20', 0); crop = 'none' } }
      '22' = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$t]['side'] } }
      '23' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('22', 0); crop = 'none' } }
      '24' = @{ class_type = 'LoadImage'; inputs = @{ image = $Up[$t]['back'] } }
      '25' = @{ class_type = 'CLIPVisionEncode'; inputs = @{ clip_vision = @('1', 1); image = @('24', 0); crop = 'none' } }
    }
    $t1 = Get-Date
    $id = PostPrompt $wf
    $e = WaitDone $id 600 $name
    $sec = ((Get-Date) - $t1).TotalSeconds
    $it = FindGlb $e.outputs
    if (-not $it) { throw ('T17: {0} の出力に GLB が見つからない' -f $name) }
    $glb = Join-Path $OutDir ('{0}.glb' -f $name)
    Invoke-WebRequest ("$Base/view?filename=" + [uri]::EscapeDataString($it.filename) + "&subfolder=" + [uri]::EscapeDataString([string]$it.subfolder) + "&type=" + $it.type) -OutFile $glb -UseBasicParsing -TimeoutSec 120
    L ('{0} {1:N0}s GLB={2:N1} MB' -f $name, $sec, ((Get-Item $glb).Length / 1MB))
    $done += ,([pscustomobject]@{ name = $name; tag = $t; glb = $glb; stat = $null })
  }
  Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null
  $freed = $true; L '/free を送った'
  Start-Sleep 2; L "/free の 2 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 3; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 5; L "/free の 10 秒後 nvidia-smi 使用中: $(Vram) MiB"
  try { Move-Item $InCk $InHold; $placed = $false; L 'Hunyuan3D のモデルを _hold に戻した' } catch { L 'モデルをまだ戻せない（終わりにもう一度試す）' }

  # ---- 3. Blender ----
  L ''
  L '## Blender で見た形（今回 / 前回 ピロット2-2 の v1）'
  foreach ($d in $done) {
    $prefix = Join-Path $OutDir $d.name
    $so = Join-Path $OutDir ('{0}_blender_out.txt' -f $d.name); $se = Join-Path $OutDir ('{0}_blender_err.txt' -f $d.name)
    $p = Start-Process -FilePath $Blender -ArgumentList @('-b', '--factory-startup', '-P', $Py, '--', $d.glb, $prefix) -RedirectStandardOutput $so -RedirectStandardError $se -NoNewWindow -PassThru
    if (-not $p.WaitForExit(300000)) { try { $p.Kill() } catch { }; L ('{0}: Blender が 300 秒で終わらない' -f $d.name); continue }
    $outTxt = [string](Get-Content $so -Raw -ErrorAction SilentlyContinue)
    $stat = ([regex]::Match($outTxt, 'T17STAT (\{.*\})')).Groups[1].Value
    if ($stat) {
      $j = $stat | ConvertFrom-Json; $d.stat = $j; $pv = $Prev[$d.tag]
      L ('{0}: 頂点 {1:N0}（前回 {2:N0}）、横幅 {3}（前回 {4}）、大きさ {5}、厚み 腹 {6} / 胸 {7}、belly_fwd {8}' -f $d.name, $j.verts, $pv[1], $j.size_xyz[0], $pv[0], ($j.size_xyz -join ' x '), $j.belly_depth, $j.chest_depth, $j.belly_fwd)
    } else { L ('{0}: Blender から数字が取れない（exit={1}）' -f $d.name, $p.ExitCode) }
  }
  $d4 = @($done | Where-Object { $_.tag -eq '04_s4004' -and $_.stat })
  if ($d4.Count) {
    $ok4 = ([double]$d4[0].stat.size_xyz[0] -lt 1.25) -and ([int]$d4[0].stat.verts -lt 100000)
    L ('04 の背景の板: {0}' -f $(if ($ok4) { '消えた（横幅 1.25 未満・頂点 10 万未満）' } else { '残っている' }))
  }

  # ---- 4. 一覧 ----
  $cell = 160; $lab = 18
  $cb = New-Object Drawing.Bitmap ($cell * 7), ($done.Count * ($cell + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $r = 0
  foreach ($d in $done) {
    $oy = $r * ($cell + $lab)
    $g.DrawString(('{0}: 入力 front / 横 / back（白に塗った後） | 形 0 / 90 / 180 / 270 度' -f $d.name), $font, $wb, 2, $oy + 1)
    $c = 0
    foreach ($v in 'front', 'side', 'back') { $f = Join-Path $OutDir ('in\{0}_{1}.png' -f $d.tag, $v); $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $c * $cell, $oy + $lab, $cell, $cell); $im.Dispose(); $c++ }
    foreach ($ang in 0, 90, 180, 270) {
      $f = Join-Path $OutDir ('{0}_{1:000}.png' -f $d.name, $ang)
      if (Test-Path $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $c * $cell, $oy + $lab, $cell, $cell); $im.Dispose() }
      $c++
    }
    $r++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'preview.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  L ''
  L ('一覧: {0}\preview.png' -f $OutDir)
} catch {
  $err = $_; $m = $err.Exception.Message
  if ($m -like 'T17:*') { L ('止めた: ' + $m.Substring(4).Trim()) }
  else { L ('失敗: ' + $err.Exception.GetType().FullName + ' 行=' + $err.InvocationInfo.ScriptLineNumber) }
} finally {
  if ($genStarted -and -not $freed) {
    try { Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null; L '/free を送った'; Start-Sleep 5; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB" } catch { L '/free 送れなかった' }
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
& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_sheet4_$ts.txt"
$OutDir = "B:\outputs\3d\sheet_test4_$ts"
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Model = 'sdxl_animagine-xl-v3-1_v403131.safetensors'
$CnName = 'sdxl_controlnet_openpose_xinsir.safetensors'
$Repo = 'xinsir/controlnet-openpose-sdxl-1.0'
$Rev = '23f966cd5cfdd3f7729c903e243d87152162d2b7'
$Url = "https://huggingface.co/$Repo/resolve/$Rev/diffusion_pytorch_model.safetensors"
$Size = [int64]2502139104
$Sha = 'b8524e557a7df60d081f5d4a0eb109967d107df217943bf88c2d99b9ebcc06c5'
$Seeds = 1001,2002,3003,4004,5005
$Strengths = 0.6,0.9
$CnEnd = 0.8
$W1 = 1536; $H1 = 640; $Scale = 1.5; $Steps2 = 20; $Denoise2 = 0.45
$Char = '1girl, short silver hair, blue eyes, plain white hoodie, white drawstrings, plain black shorts, plain white sneakers'
$Pos = "$Char, a-pose, arms slightly spread, legs slightly apart, multiple views, three views, front view, side view, back view, full body, standing, simple background, grey background, closed mouth, expressionless, masterpiece, best quality, very aesthetic, absurdres"
$Neg = 'nsfw, lowres, bad anatomy, bad hands, text, watermark, signature, username, color guide, multiple girls, 2girls, cropped, out of frame, close-up, portrait, upper body, head only, disembodied limb, extra arms, open mouth, smile, closed eyes, shadow, gradient background, scenery, logo, emblem, stripes, print, worst quality, low quality, jpeg artifacts'
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function Vram { try { (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1).Trim() } catch { '?' } }
function Names([string]$u) { @(Invoke-RestMethod $u -TimeoutSec 10 | ForEach-Object { $_ } | ForEach-Object { [string]$_ }) }
$t0 = Get-Date
$genStarted = $false
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_sheet_test4.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  if ($Pos.Length -gt 1000 -or $Neg.Length -gt 500) { throw 'T17: prompt か negative が上限超え' }
  L "# TASK-17 ピロット1-4 ControlNet OpenPose で並びを固定 $ts"
  L "モデル=$Model ControlNet=$CnName 強さ=$($Strengths -join ',') end=$CnEnd 1段目=${W1}x$H1 2段目=x$Scale（steps=$Steps2 denoise=$Denoise2、ControlNet なし） シード=$($Seeds -join ',')"
  L "negative（$($Neg.Length) 文字）: $Neg"
  L "prompt（$($Pos.Length) 文字）: $Pos"
  L "nvidia-smi 使用中（始める前）: $(Vram) MiB"
  $ss = Invoke-RestMethod "$Base/system_stats" -TimeoutSec 10
  L ("ComfyUI {0} / VRAM 空き {1:N0} MiB" -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB))
  $ck = Names "$Base/models/checkpoints"
  L "checkpoints の数: $($ck.Count)"
  if ($ck -notcontains $Model) { L ("animagine を含む名前: " + (($ck | Where-Object { $_ -match 'animagine' }) -join ' | ')); throw "T17: checkpoints に $Model がない" }

  # ---- 1. ダウンロードと検査 ----
  $fp = Invoke-RestMethod "$Base/internal/folder_paths" -TimeoutSec 10
  $CnDir = @($fp.controlnet | ForEach-Object { $_ } | ForEach-Object { $_ })[0]
  if (-not $CnDir -or -not (Test-Path $CnDir)) { throw "T17: ComfyUI の controlnet フォルダーが分からない（得た値: $CnDir）" }
  $Final = Join-Path $CnDir $CnName
  L "controlnet の置き場所: $CnDir"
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
  $need = $true
  if (Test-Path $Final) {
    if ((Get-Item $Final).Length -ne $Size) { throw "T17: 同じ名前で大きさの違うファイルがある: $Final" }
    L 'すでに置いてある。sha256 を確かめる'
    if ((Get-FileHash $Final -Algorithm SHA256).Hash.ToLower() -ne $Sha) { throw "T17: 置いてあるファイルの sha256 が違う: $Final（手で確認）" }
    $need = $false; L 'sha256 一致。ダウンロードしない'
  }
  if ($need) {
    $inc = Join-Path $CnDir '_incoming'
    $part = Join-Path $inc ($CnName + '.part')
    $have = 0; if (Test-Path $part) { $have = (Get-Item $part).Length }
    $free = (Get-PSDrive ((Split-Path $CnDir -Qualifier).TrimEnd(':'))).Free
    if ($free -lt ($Size - $have) * 1.1) { throw ("T17: 空きが足りない（空き {0:N1} GB）" -f ($free / 1GB)) }
    Write-Host ''
    Write-Host '---- ダウンロードの確認 ----'
    Write-Host "配布元: $Repo（版 $Rev、apache-2.0、確認日 2026-12-19）"
    Write-Host ("大きさ: {0:N0} バイト（途中まであるもの {1:N0}）" -f $Size, $have)
    Write-Host "sha256: $Sha"
    Write-Host "置き場所: $Final"
    $ans = Read-Host 'ダウンロードしてよければ y'
    if ($ans -ne 'y') { throw 'T17: y 以外なのでダウンロードせず終了' }
    L 'ダウンロード承認: y'
    New-Item -ItemType Directory -Force $inc | Out-Null
    & curl.exe -L --fail --retry 3 --retry-delay 5 --connect-timeout 30 -C - -o $part $Url
    if ($LASTEXITCODE -ne 0) { throw "T17: curl の終了コード $LASTEXITCODE（もう一度貼れば続きから落とす）" }
    $len = (Get-Item $part).Length
    if ($len -ne $Size) { throw "T17: 大きさが違う ($len)。もう一度貼れば続きから" }
    $h = (Get-FileHash $part -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $Sha) { Remove-Item $part -Force; throw "T17: sha256 不一致のため消した ($h)" }
    L 'sha256 一致'
    Test-St $part
    Move-Item $part $Final
    if (-not (Get-ChildItem $inc -Force)) { Remove-Item $inc }
    L "置いた: $Final"
  } else { Test-St $Final }
  $cl = Names "$Base/models/controlnet"
  if ($cl -notcontains $CnName) { throw "T17: ComfyUI の controlnet 一覧に出ない（一覧 $($cl.Count) 件。ComfyUI を再起動してもう一度）" }
  L 'ComfyUI の controlnet 一覧に出た'

  # ---- 2. 骨格の見本 ----
  Add-Type -AssemblyName System.Drawing
  Add-Type -AssemblyName System.Net.Http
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
  New-Item -ItemType Directory -Force $OutDir, (Join-Path $OutDir 'crops') | Out-Null
  $C18 = @(@(255,0,0),@(255,85,0),@(255,170,0),@(255,255,0),@(170,255,0),@(85,255,0),@(0,255,0),@(0,255,85),@(0,255,170),@(0,255,255),@(0,170,255),@(0,85,255),@(0,0,255),@(85,0,255),@(170,0,255),@(255,0,255),@(255,0,170),@(255,0,85))
  $Limbs = @(@(1,2),@(1,5),@(2,3),@(3,4),@(5,6),@(6,7),@(1,8),@(8,9),@(9,10),@(1,11),@(11,12),@(12,13),@(1,0),@(0,14),@(14,16),@(0,15),@(15,17))
  $Front = @(@(0,.10),@(0,.19),@(-.085,.21),@(-.15,.37),@(-.21,.50),@(.085,.21),@(.15,.37),@(.21,.50),@(-.055,.52),@(-.065,.74),@(-.075,.96),@(.055,.52),@(.065,.74),@(.075,.96),@(-.025,.075),@(.025,.075),@(-.055,.085),@(.055,.085))
  $Back = @(); for ($i = 0; $i -lt 18; $i++) { if (0,14,15 -contains $i) { $Back += ,$null } else { $Back += ,@(-$Front[$i][0], $Front[$i][1]) } }
  $Side = @(@(-.05,.10),@(0,.19),@(-.01,.21),@(-.02,.37),@(-.03,.50),@(.01,.21),@(0,.37),@(-.01,.50),@(-.01,.52),@(-.02,.74),@(-.03,.96),@(.01,.52),@(.01,.74),@(.02,.96),$null,@(-.03,.075),$null,@(.02,.085))
  $PosePath = Join-Path $OutDir 'pose_a3.png'
  $bmp = New-Object Drawing.Bitmap $W1, $H1, ([Drawing.Imaging.PixelFormat]::Format24bppRgb)
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::Black); $g.SmoothingMode = 'AntiAlias'
  $views = @(@($Front, 256), @($Side, 768), @($Back, 1280))
  foreach ($v in $views) {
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
  $hc = New-Object System.Net.Http.HttpClient
  $mp = New-Object System.Net.Http.MultipartFormDataContent
  $fc = New-Object System.Net.Http.ByteArrayContent -ArgumentList (,[IO.File]::ReadAllBytes($PosePath))
  $fc.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse('image/png')
  $mp.Add($fc, 'image', 'task17_pose_a3.png')
  $mp.Add((New-Object System.Net.Http.StringContent 'task17'), 'subfolder')
  $mp.Add((New-Object System.Net.Http.StringContent 'true'), 'overwrite')
  $resp = $hc.PostAsync("$Base/upload/image", $mp).Result
  if (-not $resp.IsSuccessStatusCode) { throw "T17: 骨格の見本を送れない 状態=$([int]$resp.StatusCode)" }
  $up = $resp.Content.ReadAsStringAsync().Result | ConvertFrom-Json
  $PoseRef = if ($up.subfolder) { "$($up.subfolder)/$($up.name)" } else { $up.name }
  $hc.Dispose()
  L "骨格の見本: $PosePath（ComfyUI では $PoseRef）、中心 x=256,768,1280（左から正面・横・後ろ）"

  # ---- 3. 描く ----
  $wf0 = Get-Content (Join-Path $Root 'companion\workflows\sdxl_txt2img.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  $exp = @{ '3'='KSampler'; '4'='CheckpointLoaderSimple'; '5'='EmptyLatentImage'; '6'='CLIPTextEncode'; '7'='CLIPTextEncode'; '8'='VAEDecode'; '9'='SaveImage' }
  if (@($wf0.PSObject.Properties).Count -ne 7) { throw 'T17: ワークフローのノードが 7 個でない' }
  foreach ($k in $exp.Keys) { if ($wf0.$k.class_type -ne $exp[$k]) { throw "T17: ノード $k が $($exp[$k]) でない" } }
  $ks = $wf0.'3'.inputs
  L "1段目: steps=$($ks.steps) cfg=$($ks.cfg) $($ks.sampler_name)/$($ks.scheduler)（ワークフローの値）"
  try {
    $ps = Invoke-RestMethod "$Ollama/api/ps" -TimeoutSec 5; $ms = @($ps.models)
    if ($ms.Count -gt 0) { foreach ($m in $ms) { Invoke-RestMethod "$Ollama/api/generate" -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 60 | Out-Null }; L "Ollama 11435 から降ろした: $(($ms | ForEach-Object { $_.name }) -join ',')" }
    else { L 'Ollama 11435 に載っているモデル: なし' }
  } catch { L 'Ollama 11435 に繋がらない（動いていなければ問題なし）' }
  L ''
  L '## 1枚ずつ（秒、背景色、捨てたゴミ、離れた部品、体の数、体ごとの左右・高さ、3等分の線上の濃さ%、高さの差、自動判定）'
  $results = @(); $n = 0; $genStarted = $true
  foreach ($str in $Strengths) { foreach ($seed in $Seeds) {
    $n++; $tag = '{0:00}_c{1:00}_s{2}' -f $n, ($str * 10), $seed
    if (((Get-Date) - $t0).TotalSeconds -gt 1500 + 600) { throw 'T17: 全体の時間を超えた' }
    $wf = @{
      '4'  = @{ class_type = 'CheckpointLoaderSimple'; inputs = @{ ckpt_name = $Model } }
      '5'  = @{ class_type = 'EmptyLatentImage'; inputs = @{ width = $W1; height = $H1; batch_size = 1 } }
      '6'  = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $Pos; clip = @('4', 1) } }
      '7'  = @{ class_type = 'CLIPTextEncode'; inputs = @{ text = $Neg; clip = @('4', 1) } }
      '20' = @{ class_type = 'ControlNetLoader'; inputs = @{ control_net_name = $CnName } }
      '21' = @{ class_type = 'LoadImage'; inputs = @{ image = $PoseRef } }
      '22' = @{ class_type = 'ControlNetApplyAdvanced'; inputs = @{ positive = @('6', 0); negative = @('7', 0); control_net = @('20', 0); image = @('21', 0); strength = $str; start_percent = 0.0; end_percent = $CnEnd; vae = @('4', 2) } }
      '3'  = @{ class_type = 'KSampler'; inputs = @{ seed = $seed; steps = $ks.steps; cfg = $ks.cfg; sampler_name = $ks.sampler_name; scheduler = $ks.scheduler; denoise = 1.0; model = @('4', 0); positive = @('22', 0); negative = @('22', 1); latent_image = @('5', 0) } }
      '8'  = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('3', 0); vae = @('4', 2) } }
      '10' = @{ class_type = 'ImageScaleBy'; inputs = @{ image = @('8', 0); upscale_method = 'lanczos'; scale_by = $Scale } }
      '11' = @{ class_type = 'VAEEncode'; inputs = @{ pixels = @('10', 0); vae = @('4', 2) } }
      '12' = @{ class_type = 'KSampler'; inputs = @{ seed = $seed; steps = $Steps2; cfg = $ks.cfg; sampler_name = $ks.sampler_name; scheduler = $ks.scheduler; denoise = $Denoise2; model = @('4', 0); positive = @('6', 0); negative = @('7', 0); latent_image = @('11', 0) } }
      '13' = @{ class_type = 'VAEDecode'; inputs = @{ samples = @('12', 0); vae = @('4', 2) } }
      '9'  = @{ class_type = 'SaveImage'; inputs = @{ images = @('13', 0); filename_prefix = "task17_sheet4_$tag" } }
    }
    $body = @{ prompt = $wf; client_id = "task17-$ts" } | ConvertTo-Json -Depth 10 -Compress
    $t1 = Get-Date
    $id = (Invoke-RestMethod "$Base/prompt" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 30).prompt_id
    while ($true) {
      if (((Get-Date) - $t1).TotalSeconds -gt 300) { try { Invoke-RestMethod "$Base/interrupt" -Method Post -TimeoutSec 10 | Out-Null } catch { }; throw "T17: $tag が 300 秒を超えた" }
      Start-Sleep -Milliseconds 700
      $e = (Invoke-RestMethod "$Base/history/$id" -TimeoutSec 10).$id
      if ($e) { if ($e.status.status_str -eq 'error') { throw "T17: $tag で ComfyUI が error（中身は記録しない）" }; if ($e.outputs.'9'.images) { break } }
    }
    $sec = ((Get-Date) - $t1).TotalSeconds
    $im = $e.outputs.'9'.images[0]
    $dst = Join-Path $OutDir "$tag.png"
    Invoke-WebRequest ("$Base/view?filename=" + [uri]::EscapeDataString($im.filename) + "&subfolder=" + [uri]::EscapeDataString($im.subfolder) + "&type=" + $im.type) -OutFile $dst -UseBasicParsing -TimeoutSec 60
    $img = New-Object T17Img4 $dst; $W = $img.W; $H = $img.H; $c = $img.Cols(30)
    $runs = New-Object System.Collections.ArrayList; $s = -1; $last = -100
    for ($x = 0; $x -lt $W; $x++) { if ($c[$x] -ge 3) { if ($s -lt 0) { $s = $x } elseif ($x - $last -gt 7) { [void]$runs.Add(@($s, $last)); $s = $x }; $last = $x } }
    if ($s -ge 0) { [void]$runs.Add(@($s, $last)) }
    $figs = @(); $parts = 0; $noise = 0
    foreach ($r in $runs) {
      if ($r[1] - $r[0] + 1 -lt 24) { $noise++; continue }
      $sp = $img.Span($r[0], $r[1], 30); $hh = ($sp[1] - $sp[0] + 1) / $H
      if ($hh -lt 0.3) { $parts++; continue }
      $figs += ,([pscustomobject]@{ x0 = $r[0]; x1 = $r[1]; top = $sp[0]; bot = $sp[1]; h = $hh })
    }
    $tw = $W / 3; $idx = @(); $cross = $false
    foreach ($f in $figs) { $i = [math]::Floor((($f.x0 + $f.x1) / 2) / $tw); $idx += $i; if ($f.x0 -lt $i * $tw -or $f.x1 -ge ($i + 1) * $tw) { $cross = $true } }
    $hs = @($figs | ForEach-Object { $_.h }); $hdiff = 0; if ($hs.Count) { $hdiff = ($hs | Measure-Object -Maximum).Maximum - ($hs | Measure-Object -Minimum).Minimum }
    $line = 0; foreach ($sx in @([int]$tw, [int](2 * $tw))) { for ($x = $sx - 3; $x -le $sx + 3; $x++) { $line += $c[$x] } }
    $linePct = 100.0 * $line / ($H * 14)
    $ok = ($figs.Count -eq 3) -and ((($idx | Sort-Object -Unique) -join ',') -eq '0,1,2') -and (-not $cross) -and ($hdiff -le 0.08)
    $src = [Drawing.Image]::FromFile($dst); $names = 'front', 'side', 'back'
    for ($i = 0; $i -lt 3; $i++) { $cr = ([Drawing.Bitmap]$src).Clone((New-Object Drawing.Rectangle ([int]($i * $tw)), 0, ([int]$tw), $H), $src.PixelFormat); $cr.Save((Join-Path $OutDir "crops\${tag}_$($names[$i]).png"), [Drawing.Imaging.ImageFormat]::Png); $cr.Dispose() }
    $src.Dispose()
    $fs = ($figs | ForEach-Object { '[x={0}-{1} h={2:N2}]' -f $_.x0, $_.x1, $_.h }) -join ' '
    L ('{0} {1:N1}s bg={2},{3},{4} noise={5} parts={6} figures={7} {8} line={9:N2}% hdiff={10:N2} auto={11}' -f $tag, $sec, $img.Br, $img.Bgc, $img.Bb, $noise, $parts, $figs.Count, $fs, $linePct, $hdiff, $(if ($ok) { 'OK' } else { 'NG' }))
    $results += ,([pscustomobject]@{ tag = $tag; path = $dst; figs = $figs; ok = $ok; str = $str; W = $W; H = $H })
  } }

  # ---- 4. 一覧 ----
  $cw = 460; $chh = 192; $lab = 18; $cols = 2; $rows = [math]::Ceiling(($results.Count + 1) / $cols)
  $cb = New-Object Drawing.Bitmap ($cw * $cols), ($rows * ($chh + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $gp = New-Object Drawing.Pen ([Drawing.Color]::Lime), 1; $rp = New-Object Drawing.Pen ([Drawing.Color]::FromArgb(160, 255, 0, 0)), 1
  $pi = [Drawing.Image]::FromFile($PosePath); $g.DrawImage($pi, 0, $lab, $cw, $chh); $pi.Dispose(); $g.DrawString('00 pose（左から正面・横・後ろ）', $font, $wb, 2, 1)
  $k = 1
  foreach ($r in $results) {
    $ox = ($k % $cols) * $cw; $oy = [math]::Floor($k / $cols) * ($chh + $lab); $sc = $cw / $r.W
    $im2 = [Drawing.Image]::FromFile($r.path); $g.DrawImage($im2, $ox, $oy + $lab, $cw, $chh); $im2.Dispose()
    $g.DrawString(("{0} auto {1}" -f $r.tag, $(if ($r.ok) { 'OK' } else { 'NG' })), $font, $wb, $ox + 2, $oy + 1)
    foreach ($sx in @(($cw / 3), (2 * $cw / 3))) { $g.DrawLine($rp, $ox + $sx, $oy + $lab, $ox + $sx, $oy + $lab + $chh) }
    foreach ($f in $r.figs) { $g.DrawRectangle($gp, [float]($ox + $f.x0 * $sc), [float]($oy + $lab + $f.top * $sc), [float](($f.x1 - $f.x0) * $sc), [float](($f.bot - $f.top) * $sc)) }
    $k++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'contact.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  L ''
  L "一覧（緑=見つけた体、赤=3等分の線）: $OutDir\contact.png"
  L '## 自動判定のまとめ（体がちょうど 3、それぞれ自分の3等分の中、高さの差 0.08 以下）'
  foreach ($str in $Strengths) { $sel = @($results | Where-Object { $_.str -eq $str }); L ("  強さ {0}: OK {1} / {2}" -f $str, @($sel | Where-Object { $_.ok }).Count, $sel.Count) }
} catch {
  $err = $_; $m = $err.Exception.Message
  if ($m -like 'T17:*') { L ('止めた: ' + $m.Substring(4).Trim()) }
  else { $code = ''; try { $code = [int]$err.Exception.Response.StatusCode } catch { }; L ('失敗: ' + $err.Exception.GetType().FullName + ' 状態=' + $code + ' 行=' + $err.InvocationInfo.ScriptLineNumber) }
} finally {
  if ($genStarted) {
    try { Invoke-RestMethod "$Base/free" -Method Post -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 10 | Out-Null; L '/free を送った'
      Start-Sleep 2; L "/free の 2 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 3; L "/free の 5 秒後 nvidia-smi 使用中: $(Vram) MiB"; Start-Sleep 5; L "/free の 10 秒後 nvidia-smi 使用中: $(Vram) MiB"
    } catch { L '/free 送れなかった' }
  }
  L ('全体 {0:N0} 秒' -f ((Get-Date) - $t0).TotalSeconds)
  New-Item -ItemType Directory -Force (Split-Path $OutFile) | Out-Null
  [IO.File]::WriteAllLines($OutFile, $Log, (New-Object Text.UTF8Encoding($false)))
  Write-Host "保存: $OutFile"
}
}
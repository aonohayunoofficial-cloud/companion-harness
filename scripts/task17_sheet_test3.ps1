# TASK-17 ピロット1-3: 並び方と衣装の揃い方を直す試験（2026-12-19）
# 意図: 1・2回目は体の数が4〜8で揃わず（reference sheet が顔のアップや手の部品を呼んだ）、
#   T ポーズは腕で体がつながった。A ポーズと描き直しの段（2回目の値）で固定し、
#   シートのタグ2通り（t1 character turnaround / t2 multiple views。どちらも reference sheet なし、3方向）、
#   衣装の色と柄なしの指定、ネガティブの追加、灰色の背景で、ちょうど3体がそろう割合を見る。
#   切り出しは等分ではなく背景のすき間で行い（幅の狭いゴミは捨てる）、体ごとに色の濃い画素の割合（accent）を出す。
# 決まり: キーは押させない。時間で区切る（1枚 300 秒、全体 1500 秒）。最後に必ず /free を送り、
#   2・5・10 秒後の VRAM を測る（10 秒後に 4000 MiB を超えていたら /free をもう一度送って測る）。
#   LLM が載っていたら keep_alive 0 で降ろしてから描く。11434 には触らない。
#   画像は B:\outputs\3d\sheet_test3_<日時>\（OUTPUTS、L0）、記録は results\（BOM なし UTF-8）。ComfyUI の文章は記録しない。
$ErrorActionPreference = 'Stop'
[System.Net.WebRequest]::DefaultWebProxy = $null
$Root = 'A:\workspace'
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Model = 'sdxl_animagine-xl-v3-1_v403131.safetensors'
$CkptDir = 'A:\ComfyUI\ComfyUI\models\checkpoints'
$Width = 1536; $Height = 640
$Scale = 1.5; $Steps2 = 20; $Denoise2 = 0.45
$Seeds = @(1001, 2002, 3003, 4004, 5005)
$Want = 3
$JobLimitSec = 300; $TotalLimitSec = 1500
$MaxPrompt = 1000; $MaxNegative = 500
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutDir = "B:\outputs\3d\sheet_test3_$Stamp"
$CropDir = Join-Path $OutDir 'crops'
$LogFile = Join-Path $Root "results\task17_sheet3_$Stamp.txt"

$Char = '1girl, short silver hair, blue eyes, plain white hoodie, white drawstrings, plain black shorts, plain white sneakers'
$Pose = 'a-pose, arms slightly spread, legs slightly apart'
$Common = 'three views, front view, side view, back view, full body, standing, simple background, grey background, closed mouth, expressionless'
$Sheets = [ordered]@{ t1 = 'character turnaround, ' + $Common; t2 = 'multiple views, ' + $Common }
$Quality = 'masterpiece, best quality, very aesthetic, absurdres'
$Negative = 'nsfw, lowres, bad anatomy, bad hands, text, watermark, signature, username, color guide, multiple girls, 2girls, cropped, out of frame, close-up, portrait, upper body, head only, disembodied limb, extra arms, open mouth, smile, closed eyes, shadow, gradient background, scenery, logo, emblem, stripes, print, worst quality, low quality, jpeg artifacts'
$WfNodes = [ordered]@{ '3' = 'KSampler'; '4' = 'CheckpointLoaderSimple'; '5' = 'EmptyLatentImage'; '6' = 'CLIPTextEncode'; '7' = 'CLIPTextEncode'; '8' = 'VAEDecode'; '9' = 'SaveImage' }

$Cs = @"
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Globalization;
using System.Text;
using System.IO;

public static class SheetCheck3
{
    public static Dictionary<string, List<int[]>> Boxes = new Dictionary<string, List<int[]>>();

    static byte[] Load(string path, out int w, out int h, out int stride)
    {
        using (var bmp = new Bitmap(path))
        {
            w = bmp.Width; h = bmp.Height;
            var data = bmp.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format24bppRgb);
            stride = data.Stride;
            var buf = new byte[stride * h];
            Marshal.Copy(data.Scan0, buf, 0, buf.Length);
            bmp.UnlockBits(data);
            return buf;
        }
    }

    public static string Analyze(string path, int want, string cropDir, string stem)
    {
        int w, h, stride;
        byte[] buf = Load(path, out w, out h, out stride);
        long sr = 0, sg = 0, sb = 0; int cnt = 0;
        int[] xs = { 0, w - 8 }; int[] ys = { 0, h - 8 };
        foreach (int x0 in xs) foreach (int y0 in ys)
            for (int y = y0; y < y0 + 8; y++) for (int x = x0; x < x0 + 8; x++)
            { int i = y * stride + x * 3; sb += buf[i]; sg += buf[i + 1]; sr += buf[i + 2]; cnt++; }
        int br = (int)(sr / cnt), bgc = (int)(sg / cnt), bbc = (int)(sb / cnt);
        bool[] fg = new bool[w * h]; int[] col = new int[w];
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
        {
            int i = y * stride + x * 3;
            int d = Math.Max(Math.Abs(buf[i + 2] - br), Math.Max(Math.Abs(buf[i + 1] - bgc), Math.Abs(buf[i] - bbc)));
            if (d > 40) { fg[y * w + x] = true; col[x]++; }
        }
        int minCol = Math.Max(1, h / 100);
        var raw = new List<int[]>(); int start = -1, last = -1, gap = 1000;
        for (int x = 0; x < w; x++)
        {
            if (col[x] >= minCol)
            {
                if (start < 0) start = x;
                else if (gap >= 8) { raw.Add(new int[] { start, last }); start = x; }
                last = x; gap = 0;
            }
            else gap++;
        }
        if (start >= 0) raw.Add(new int[] { start, last });
        int minW = Math.Max(4, w / 96);
        var figs = new List<int[]>(); int noise = 0;
        foreach (var r in raw) { if (r[1] - r[0] + 1 >= minW) figs.Add(r); else noise++; }
        var inv = CultureInfo.InvariantCulture; var o = new StringBuilder();
        o.Append("bg=").Append(br).Append(',').Append(bgc).Append(',').Append(bbc)
         .Append(" raw=").Append(raw.Count).Append(" noise=").Append(noise).Append(" figures=").Append(figs.Count).Append(' ');
        var boxes = new List<int[]>();
        double hmin = 1, hmax = 0; int m = 8;
        using (var src = new Bitmap(path))
        {
            for (int k = 0; k < figs.Count; k++)
            {
                int x0 = figs[k][0], x1 = figs[k][1], top = -1, bottom = -1; long fgc = 0, acc = 0;
                for (int y = 0; y < h; y++) for (int x = x0; x <= x1; x++)
                {
                    if (!fg[y * w + x]) continue;
                    fgc++; if (top < 0) top = y; bottom = y;
                    int i = y * stride + x * 3;
                    int b = buf[i], g = buf[i + 1], rr = buf[i + 2];
                    int mx = Math.Max(rr, Math.Max(g, b)), mn = Math.Min(rr, Math.Min(g, b));
                    double s = mx == 0 ? 0 : (double)(mx - mn) / mx;
                    if (s > 0.45 && mx > 60) acc++;
                }
                if (top < 0) continue;
                double hr = (double)(bottom - top + 1) / h; hmin = Math.Min(hmin, hr); hmax = Math.Max(hmax, hr);
                boxes.Add(new int[] { x0, top, x1, bottom });
                o.Append("[x=").Append(x0).Append('-').Append(x1).Append(" h=").Append(hr.ToString("0.00", inv))
                 .Append(" accent=").Append((fgc == 0 ? 0 : 1000.0 * acc / fgc).ToString("0.0", inv)).Append("] ");
                int cx0 = Math.Max(0, x0 - m), cx1 = Math.Min(w - 1, x1 + m), cy0 = Math.Max(0, top - m), cy1 = Math.Min(h - 1, bottom + m);
                using (var part = src.Clone(new Rectangle(cx0, cy0, cx1 - cx0 + 1, cy1 - cy0 + 1), src.PixelFormat))
                    part.Save(Path.Combine(cropDir, stem + "_f" + (k + 1) + ".png"), ImageFormat.Png);
            }
        }
        Boxes[stem] = boxes;
        bool ok = (figs.Count == want && boxes.Count == want && hmax - hmin <= 0.08);
        o.Append("hdiff=").Append((boxes.Count > 0 ? hmax - hmin : 0).ToString("0.00", inv)).Append(" auto=").Append(ok ? "OK" : "NG");
        return o.ToString();
    }

    public static void Contact(string[] paths, string[] stems, string[] labels, string outPath)
    {
        int tw = 768, th = 320, band = 22, cols = 2;
        int rows = (paths.Length + cols - 1) / cols;
        using (var sheet = new Bitmap(tw * cols, (th + band) * rows))
        using (var g = Graphics.FromImage(sheet))
        using (var font = new Font("Arial", 12))
        using (var pen = new Pen(Color.Lime, 1))
        {
            g.Clear(Color.Gray);
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            for (int i = 0; i < paths.Length; i++)
            {
                int ox = (i % cols) * tw, oy = (i / cols) * (th + band);
                g.DrawString(labels[i], font, Brushes.White, ox + 4, oy + 3);
                using (var img = new Bitmap(paths[i]))
                {
                    g.DrawImage(img, new Rectangle(ox, oy + band, tw, th));
                    double sx = (double)tw / img.Width, sy = (double)th / img.Height;
                    List<int[]> bx;
                    if (Boxes.TryGetValue(stems[i], out bx))
                        foreach (var b in bx)
                            g.DrawRectangle(pen, ox + (int)(b[0] * sx), oy + band + (int)(b[1] * sy), (int)((b[2] - b[0]) * sx), (int)((b[3] - b[1]) * sy));
                }
            }
            sheet.Save(outPath, ImageFormat.Png);
        }
    }
}
"@
Add-Type -TypeDefinition $Cs -ReferencedAssemblies 'System.Drawing'

$L = New-Object System.Collections.Generic.List[string]
function Add-Line([string]$t) { $L.Add($t); Write-Host $t }
function Get-Json([string]$url) { Invoke-RestMethod -Uri $url -Method Get -TimeoutSec 10 }
function Send-Json([string]$url, $obj) {
  $body = ConvertTo-Json -InputObject $obj -Depth 20 -Compress
  Invoke-RestMethod -Uri $url -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 30
}
function Why($err) {
  $ex = $err.Exception; $code = ''
  if ($ex.Response -and $ex.Response.StatusCode) { $code = ' status=' + [int]$ex.Response.StatusCode }
  return $ex.GetType().Name + $code
}
function Get-Used {
  try { $s = ((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>&1) -join '').Trim(); return [int]($s -replace '\D', '') } catch { return -1 }
}
function Add-Node($g, [string]$id, [string]$type, [hashtable]$inputs) {
  $g | Add-Member -NotePropertyName $id -NotePropertyValue ([pscustomobject]@{ class_type = $type; inputs = [pscustomobject]$inputs })
}

$results = New-Object System.Collections.Generic.List[object]
$started = Get-Date
$sent = $false
try {
  Add-Line "# TASK-17 ピロット1-3 並び方と衣装の揃い方 $Stamp"
  Add-Line "モデル=$Model 1段目=${Width}x$Height 2段目=x$Scale（steps=$Steps2 denoise=$Denoise2） シード=$($Seeds -join ',') 欲しい体の数=$Want"
  $wfText = [System.IO.File]::ReadAllText((Join-Path $Root 'companion\workflows\sdxl_txt2img.json'), [System.Text.Encoding]::UTF8)
  $g0 = $wfText | ConvertFrom-Json
  $names = @($g0.PSObject.Properties | ForEach-Object { $_.Name })
  if ($names.Count -ne 7) { Add-Line "!! ワークフローのノードが $($names.Count) 個"; return }
  foreach ($k in $WfNodes.Keys) { if ($g0.$k.class_type -ne $WfNodes[$k]) { Add-Line "!! ワークフローのノード $k の種類が違う"; return } }
  if (-not (Test-Path -LiteralPath (Join-Path $CkptDir $Model) -PathType Leaf)) { Add-Line "!! モデルがない: $Model"; return }
  if ($Negative.Length -gt $MaxNegative) { Add-Line "!! negative が長い: $($Negative.Length)"; return }
  Add-Line "negative（$($Negative.Length) 文字）: $Negative"
  foreach ($t in $Sheets.Keys) { $p = '{0}, {1}, {2}, {3}' -f $Char, $Pose, $Sheets[$t], $Quality; Add-Line "prompt[$t]（$($p.Length) 文字）: $p" }

  Add-Line ("nvidia-smi 使用中（始める前）: {0} MiB" -f (Get-Used))
  try { $ss = Get-Json "$Base/system_stats" } catch { Add-Line "!! ComfyUI に接続できない（$(Why $_)）。ComfyUI を起動してからもう一度貼る"; return }
  Add-Line ("ComfyUI {0} / VRAM 空き {1:N0} MiB / 全体 {2:N0} MiB" -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB), ($ss.devices[0].vram_total / 1MB))

  try {
    $ps = Get-Json "$Ollama/api/ps"
    $loaded = @($ps.models | Where-Object { $_ } | ForEach-Object { $_.name })
    Add-Line ("Ollama 11435 に載っているモデル: " + $(if ($loaded.Count) { $loaded -join ', ' } else { 'なし' }))
    foreach ($m in $loaded) { Send-Json "$Ollama/api/generate" @{ model = $m; keep_alive = 0 } | Out-Null }
    if ($loaded.Count) {
      $t = Get-Date
      do { Start-Sleep -Seconds 1; $left = @((Get-Json "$Ollama/api/ps").models | Where-Object { $_ }) } while ($left.Count -gt 0 -and ((Get-Date) - $t).TotalSeconds -lt 20)
      if ($left.Count -gt 0) { Add-Line '!! LLM を降ろせないので描かない'; return }
    }
  } catch { Add-Line "Ollama 11435: 接続できない（$(Why $_)）。LLM は載っていないとみなす" }

  New-Item -ItemType Directory -Path $CropDir -Force | Out-Null
  Add-Line "保存先: $OutDir"
  Add-Line ''; Add-Line '## 1枚ずつ（秒、背景色、すき間の数、捨てたゴミ、体の数、体ごとの左右・高さ・accent（千分率）、高さの差、自動判定）'
  $cid = [guid]::NewGuid().ToString()
  $n = 0
  :all foreach ($tk in $Sheets.Keys) { foreach ($seed in $Seeds) {
    $n++
    $stem = '{0:D2}_{1}_s{2}' -f $n, $tk, $seed
    if (((Get-Date) - $started).TotalSeconds -gt $TotalLimitSec) { Add-Line "!! 全体の上限 $TotalLimitSec 秒を超えたので $stem から先は描かない"; break all }
    $prompt = '{0}, {1}, {2}, {3}' -f $Char, $Pose, $Sheets[$tk], $Quality
    if ($prompt.Length -gt $MaxPrompt) { Add-Line "!! $stem prompt が長い"; continue }
    $g = $wfText | ConvertFrom-Json
    $g.'3'.inputs.seed = $seed
    $g.'4'.inputs.ckpt_name = $Model
    $g.'5'.inputs.width = $Width; $g.'5'.inputs.height = $Height; $g.'5'.inputs.batch_size = 1
    $g.'6'.inputs.text = $prompt
    $g.'7'.inputs.text = $Negative
    Add-Node $g '10' 'ImageScaleBy' @{ image = @('8', 0); upscale_method = 'lanczos'; scale_by = $Scale }
    Add-Node $g '11' 'VAEEncode' @{ pixels = @('10', 0); vae = @('4', 2) }
    Add-Node $g '12' 'KSampler' @{ seed = $seed; steps = $Steps2; cfg = $g.'3'.inputs.cfg; sampler_name = $g.'3'.inputs.sampler_name; scheduler = $g.'3'.inputs.scheduler; denoise = $Denoise2; model = @('4', 0); positive = @('6', 0); negative = @('7', 0); latent_image = @('11', 0) }
    Add-Node $g '13' 'VAEDecode' @{ samples = @('12', 0); vae = @('4', 2) }
    $g.'9'.inputs.images = @('13', 0)
    $g.'9'.inputs.filename_prefix = 'companion_sheettest3'
    $t0 = Get-Date
    try {
      $r = Send-Json "$Base/prompt" @{ prompt = $g; client_id = $cid }
      $sent = $true
      $promptId = [string]$r.prompt_id
      $entry = $null
      while (-not $entry -and ((Get-Date) - $t0).TotalSeconds -lt $JobLimitSec) {
        Start-Sleep -Seconds 1
        $h = Get-Json "$Base/history/$promptId"
        $entry = $h.PSObject.Properties[$promptId]
      }
      if (-not $entry) { Send-Json "$Base/interrupt" @{} | Out-Null; Add-Line "!! $stem 上限 $JobLimitSec 秒で止めた"; break all }
      $e = $entry.Value
      $img = @($e.outputs.'9'.images)[0]
      if ($e.status.status_str -ne 'success' -or -not $img) { Add-Line "$stem 失敗（status=$($e.status.status_str)）"; continue }
      $q = 'filename=' + [uri]::EscapeDataString([string]$img.filename) + '&subfolder=' + [uri]::EscapeDataString([string]$img.subfolder) + '&type=' + [uri]::EscapeDataString([string]$img.type)
      $dst = Join-Path $OutDir "$stem.png"
      Invoke-WebRequest -Uri "$Base/view?$q" -OutFile $dst -UseBasicParsing -TimeoutSec 60
      $bytes = [System.IO.File]::ReadAllBytes($dst)
      if ($bytes.Length -lt 8 -or $bytes[0] -ne 0x89 -or $bytes[1] -ne 0x50 -or $bytes[2] -ne 0x4E -or $bytes[3] -ne 0x47) { Add-Line "$stem PNG ではない"; continue }
      $sec = [Math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
      $an = [SheetCheck3]::Analyze($dst, $Want, $CropDir, $stem)
      Add-Line "$stem ${sec}s $an"
      $results.Add([pscustomobject]@{ Stem = $stem; Path = $dst; An = $an })
    } catch { Add-Line "!! $stem 止まった（$(Why $_)）"; break all }
  } }

  if ($results.Count -gt 0) {
    $contact = Join-Path $OutDir 'contact.png'
    $labels = [string[]]@($results | ForEach-Object { $_.Stem + ' ' + $(if ($_.An -match 'auto=OK') { 'auto OK' } else { 'auto NG' }) })
    [SheetCheck3]::Contact([string[]]@($results | ForEach-Object { $_.Path }), [string[]]@($results | ForEach-Object { $_.Stem }), $labels, $contact)
    Add-Line ''; Add-Line "一覧（緑の枠が見つけた体）: $contact"
  }
  Add-Line ''; Add-Line "## 自動判定のまとめ（体がちょうど $Want、高さの差 0.08 以下）"
  foreach ($tk in $Sheets.Keys) {
    $grp = @($results | Where-Object { $_.Stem -match "_${tk}_" })
    Add-Line ("  {0}: OK {1} / {2}" -f $tk, @($grp | Where-Object { $_.An -match 'auto=OK' }).Count, $grp.Count)
  }
} catch {
  Add-Line "!! 止まった（$(Why $_)）"
} finally {
  if ($sent) {
    try { Send-Json "$Base/free" @{ unload_models = $true; free_memory = $true } | Out-Null; Add-Line '/free を送った' } catch { Add-Line "/free 失敗（$(Why $_)）" }
    $prev = 0; $u = -1
    foreach ($w in 2, 5, 10) { Start-Sleep -Seconds ($w - $prev); $prev = $w; $u = Get-Used; Add-Line ("/free の {0} 秒後 nvidia-smi 使用中: {1} MiB" -f $w, $u) }
    if ($u -gt 4000) {
      try { Send-Json "$Base/free" @{ unload_models = $true; free_memory = $true } | Out-Null; Add-Line '/free をもう一度送った' } catch { Add-Line "/free 2回目 失敗（$(Why $_)）" }
      Start-Sleep -Seconds 3
      Add-Line ("2回目の /free の 3 秒後 nvidia-smi 使用中: {0} MiB" -f (Get-Used))
    }
    try { $ss2 = Get-Json "$Base/system_stats"; Add-Line ("ComfyUI の見る VRAM 空き: {0:N0} MiB" -f ($ss2.devices[0].vram_free / 1MB)) } catch { Add-Line "system_stats 失敗（$(Why $_)）" }
  }
  Add-Line ("全体 {0:N0} 秒" -f ((Get-Date) - $started).TotalSeconds)
  [System.IO.File]::WriteAllText($LogFile, ($L -join "`r`n") + "`r`n", (New-Object System.Text.UTF8Encoding($false)))
  Write-Host ''; Write-Host "保存: $LogFile"
}

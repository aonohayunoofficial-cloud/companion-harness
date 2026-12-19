# TASK-17 ピロット1-2: シートに高解像度の描き直し（hires fix）を足して比べる（2026-12-19）
# 意図: 1回目（task17_sheet_test.ps1）は1体の高さ約 600px・顔 60〜70px で、細部が崩れた。
#   同じシードで、描いた絵を 1.5 倍に広げて弱めに描き直す段（標準ノードだけ）を足し、顔の細部が良くなるかを見る。
#   最初の段は1回目と同じ値なので構図は同じになる見込み。前回と今回の頭のあたりを並べた zoom.png を作る。
#   体ごとの左右の範囲（spans）も記録し、等分ではなく背景のすき間で切る方法の材料にする。
# 決まり: キーは押させない。時間で区切る（1枚 300 秒、全体 1500 秒）。最後に必ず /free を送り、5 秒待って VRAM を測る。
#   LLM が載っていたら keep_alive 0 で降ろしてから描く。11434 には触らない。
#   画像は B:\outputs\3d\sheet_test2_<日時>\（OUTPUTS、L0）、記録は results\（BOM なし UTF-8）。ComfyUI の文章は記録しない。
$ErrorActionPreference = 'Stop'
[System.Net.WebRequest]::DefaultWebProxy = $null
$Root = 'A:\workspace'
$Base = 'http://127.0.0.1:8188'
$Ollama = 'http://127.0.0.1:11435'
$Model = 'sdxl_animagine-xl-v3-1_v403131.safetensors'
$CkptDir = 'A:\ComfyUI\ComfyUI\models\checkpoints'
$OldDir = 'B:\outputs\3d\sheet_test_20261219-154813'
$Width = 1536; $Height = 640
$Scale = 1.5; $Steps2 = 20; $Denoise2 = 0.45
$Seeds = @(1001, 2002, 3003)
$ZoomStems = @('02_apose_v4_s2002', '05_apose_v3_s2002', '08_tpose_v4_s2002', '11_tpose_v3_s2002')
$JobLimitSec = 300; $TotalLimitSec = 1500
$MaxPrompt = 1000; $MaxNegative = 500
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutDir = "B:\outputs\3d\sheet_test2_$Stamp"
$CropDir = Join-Path $OutDir 'crops'
$LogFile = Join-Path $Root "results\task17_sheet2_$Stamp.txt"

# 1回目と同じ候補の値
$Char = '1girl, short silver hair, blue eyes, white hoodie, black shorts, white sneakers'
$Sheet = 'character turnaround, reference sheet, multiple views, full body, standing, simple background, white background, closed mouth, expressionless'
$Quality = 'masterpiece, best quality, very aesthetic, absurdres'
$Poses = [ordered]@{ apose = 'a-pose, arms slightly spread, legs slightly apart'; tpose = 't-pose, arms out, outstretched arms, legs slightly apart' }
$Views = [ordered]@{ '4' = 'four views, front view, side view, back view, from side, from behind'; '3' = 'three views, front view, side view, back view, from side, from behind' }
$Negative = 'nsfw, lowres, bad anatomy, bad hands, text, speech bubble, watermark, signature, username, character name, color guide, multiple girls, 2girls, cropped, out of frame, close-up, upper body, open mouth, smile, closed eyes, shadow, gradient background, scenery, worst quality, low quality, jpeg artifacts, extra digits'
$WfNodes = [ordered]@{ '3' = 'KSampler'; '4' = 'CheckpointLoaderSimple'; '5' = 'EmptyLatentImage'; '6' = 'CLIPTextEncode'; '7' = 'CLIPTextEncode'; '8' = 'VAEDecode'; '9' = 'SaveImage' }

$Cs = @"
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Globalization;
using System.Text;
using System.IO;

public static class SheetCheck2
{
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

    public static string Analyze(string path, int n, string cropDir, string stem)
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
        int minCol = Math.Max(1, h / 100), figures = 0, gap = 1000, start = -1, last = -1;
        var inv = CultureInfo.InvariantCulture; var sp = new StringBuilder();
        for (int x = 0; x < w; x++)
        {
            if (col[x] >= minCol)
            {
                if (gap >= 8)
                {
                    if (start >= 0) { sp.Append(start).Append('-').Append(last).Append(' '); }
                    figures++; start = x;
                }
                last = x; gap = 0;
            }
            else gap++;
        }
        if (start >= 0) sp.Append(start).Append('-').Append(last);
        var o = new StringBuilder();
        bool ok = (figures == n);
        o.Append("size=").Append(w).Append('x').Append(h).Append(" figures=").Append(figures).Append(" spans=[").Append(sp.ToString().Trim()).Append("] cut_hit=");
        for (int k = 1; k < n; k++)
        {
            int cx = k * w / n, rows = 0;
            for (int y = 0; y < h; y++)
                for (int x = Math.Max(0, cx - 2); x <= Math.Min(w - 1, cx + 2); x++)
                    if (fg[y * w + x]) { rows++; break; }
            double r = (double)rows / h; if (r >= 0.02) ok = false;
            if (k > 1) o.Append('/');
            o.Append(r.ToString("0.00", inv));
        }
        using (var src = new Bitmap(path))
        {
            for (int k = 0; k < n; k++)
            {
                int x0 = k * w / n, x1 = (k + 1) * w / n;
                using (var part = src.Clone(new Rectangle(x0, 0, x1 - x0, h), src.PixelFormat))
                    part.Save(Path.Combine(cropDir, stem + "_c" + (k + 1) + ".png"), ImageFormat.Png);
            }
        }
        o.Append(" auto=").Append(ok ? "OK" : "NG");
        return o.ToString();
    }

    public static void Contact(string[] paths, string[] labels, string outPath)
    {
        int tw = 768, th = 320, band = 22, cols = 2;
        int rows = (paths.Length + cols - 1) / cols;
        using (var sheet = new Bitmap(tw * cols, (th + band) * rows))
        using (var g = Graphics.FromImage(sheet))
        using (var font = new Font("Arial", 12))
        {
            g.Clear(Color.Gray);
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            for (int i = 0; i < paths.Length; i++)
            {
                int ox = (i % cols) * tw, oy = (i / cols) * (th + band);
                g.DrawString(labels[i], font, Brushes.White, ox + 4, oy + 3);
                using (var img = new Bitmap(paths[i]))
                    g.DrawImage(img, new Rectangle(ox, oy + band, tw, th));
            }
            sheet.Save(outPath, ImageFormat.Png);
        }
    }

    static void DrawPart(Graphics g, string path, int dx, int dy, int dw, int dh, bool nearest)
    {
        if (!File.Exists(path)) return;
        using (var img = new Bitmap(path))
        {
            var src = new Rectangle(0, 0, img.Width / 4, (int)(img.Height * 0.4));
            g.InterpolationMode = nearest ? InterpolationMode.NearestNeighbor : InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.Half;
            g.DrawImage(img, new Rectangle(dx, dy, dw, dh), src, GraphicsUnit.Pixel);
        }
    }

    public static void Zoom(string[] olds, string[] news, string[] labels, string outPath)
    {
        int cw = 576, ch = 384, band = 22;
        using (var sheet = new Bitmap(cw * 2, (ch + band) * olds.Length))
        using (var g = Graphics.FromImage(sheet))
        using (var font = new Font("Arial", 12))
        {
            g.Clear(Color.Gray);
            for (int i = 0; i < olds.Length; i++)
            {
                int oy = i * (ch + band);
                g.DrawString(labels[i] + "   left: before (x1.5)   right: hires (x1.0)", font, Brushes.White, 4, oy + 3);
                DrawPart(g, olds[i], 0, oy + band, cw, ch, true);
                DrawPart(g, news[i], cw, oy + band, cw, ch, false);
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
function Add-Node($g, [string]$id, [string]$type, [hashtable]$inputs) {
  $g | Add-Member -NotePropertyName $id -NotePropertyValue ([pscustomobject]@{ class_type = $type; inputs = [pscustomobject]$inputs })
}

$results = New-Object System.Collections.Generic.List[object]
$started = Get-Date
$sent = $false
try {
  Add-Line "# TASK-17 ピロット1-2 シート＋高解像度の描き直し $Stamp"
  Add-Line "モデル=$Model 1段目=${Width}x$Height 2段目=x$Scale（steps=$Steps2 denoise=$Denoise2、lanczos で広げて描き直す） シード=$($Seeds -join ',')"
  Add-Line "比べる前回: $OldDir（ある=$(Test-Path -LiteralPath $OldDir)）"
  $wfText = [System.IO.File]::ReadAllText((Join-Path $Root 'companion\workflows\sdxl_txt2img.json'), [System.Text.Encoding]::UTF8)
  $g0 = $wfText | ConvertFrom-Json
  $names = @($g0.PSObject.Properties | ForEach-Object { $_.Name })
  if ($names.Count -ne 7) { Add-Line "!! ワークフローのノードが $($names.Count) 個"; return }
  foreach ($k in $WfNodes.Keys) { if ($g0.$k.class_type -ne $WfNodes[$k]) { Add-Line "!! ワークフローのノード $k の種類が違う"; return } }
  Add-Line "ワークフロー: 7ノード OK。2段目に ImageScaleBy(10)・VAEEncode(11)・KSampler(12)・VAEDecode(13) を足し、SaveImage(9) は 13 から受ける"
  if (-not (Test-Path -LiteralPath (Join-Path $CkptDir $Model) -PathType Leaf)) { Add-Line "!! モデルがない: $Model"; return }
  if ($Negative.Length -gt $MaxNegative) { Add-Line "!! negative が長い"; return }

  try { $ss = Get-Json "$Base/system_stats" } catch { Add-Line "!! ComfyUI に接続できない（$(Why $_)）。ComfyUI を起動してからもう一度貼る"; return }
  Add-Line ("ComfyUI {0} / VRAM 空き {1:N0} MiB / 全体 {2:N0} MiB" -f $ss.system.comfyui_version, ($ss.devices[0].vram_free / 1MB), ($ss.devices[0].vram_total / 1MB))
  try { Add-Line ('nvidia-smi 使用中（始める前）: ' + ((& nvidia-smi --query-gpu=memory.used --format=csv,noheader 2>&1) -join ' ')) } catch { Add-Line 'nvidia-smi: 読めない' }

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
  Add-Line ''; Add-Line '## 1枚ずつ（秒、大きさ、写っている数、体ごとの左右の範囲、等分の線にかかった割合、自動判定）'
  $cid = [guid]::NewGuid().ToString()
  $n = 0
  :all foreach ($pose in $Poses.Keys) { foreach ($v in $Views.Keys) { foreach ($seed in $Seeds) {
    $n++
    $stem = '{0:D2}_{1}_v{2}_s{3}' -f $n, $pose, $v, $seed
    if (((Get-Date) - $started).TotalSeconds -gt $TotalLimitSec) { Add-Line "!! 全体の上限 $TotalLimitSec 秒を超えたので $stem から先は描かない"; break all }
    $prompt = '{0}, {1}, {2}, {3}, {4}' -f $Char, $Poses[$pose], $Sheet, $Views[$v], $Quality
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
    $g.'9'.inputs.filename_prefix = 'companion_sheettest2'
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
      $an = [SheetCheck2]::Analyze($dst, [int]$v, $CropDir, $stem)
      Add-Line "$stem ${sec}s $an"
      $results.Add([pscustomobject]@{ Stem = $stem; Path = $dst; An = $an })
    } catch { Add-Line "!! $stem 止まった（$(Why $_)）"; break all }
  } } }

  if ($results.Count -gt 0) {
    $contact = Join-Path $OutDir 'contact.png'
    [SheetCheck2]::Contact([string[]]@($results | ForEach-Object { $_.Path }), [string[]]@($results | ForEach-Object { $_.Stem }), $contact)
    Add-Line ''; Add-Line "一覧: $contact"
    $zs = @($ZoomStems | Where-Object { Test-Path -LiteralPath (Join-Path $OutDir "$_.png") })
    if ($zs.Count -gt 0 -and (Test-Path -LiteralPath $OldDir)) {
      $zoom = Join-Path $OutDir 'zoom.png'
      [SheetCheck2]::Zoom([string[]]@($zs | ForEach-Object { Join-Path $OldDir "$_.png" }), [string[]]@($zs | ForEach-Object { Join-Path $OutDir "$_.png" }), [string[]]$zs, $zoom)
      Add-Line "拡大の比較: $zoom（$($zs -join ', ')）"
    } else { Add-Line '拡大の比較: 作れなかった（前回のフォルダーか今回の絵がない）' }
  }
} catch {
  Add-Line "!! 止まった（$(Why $_)）"
} finally {
  if ($sent) {
    try { Send-Json "$Base/free" @{ unload_models = $true; free_memory = $true } | Out-Null; Add-Line '/free を送った' } catch { Add-Line "/free 失敗（$(Why $_)）" }
    foreach ($w in 2, 5) {
      Start-Sleep -Seconds ($(if ($w -eq 2) { 2 } else { 3 }))
      try { Add-Line ("/free の {0} 秒後 nvidia-smi 使用中: {1}" -f $w, ((& nvidia-smi --query-gpu=memory.used --format=csv,noheader 2>&1) -join ' ')) } catch { Add-Line 'nvidia-smi: 読めない' }
    }
    try { $ss2 = Get-Json "$Base/system_stats"; Add-Line ("ComfyUI の見る VRAM 空き: {0:N0} MiB" -f ($ss2.devices[0].vram_free / 1MB)) } catch { Add-Line "system_stats 失敗（$(Why $_)）" }
  }
  Add-Line ("全体 {0:N0} 秒" -f ((Get-Date) - $started).TotalSeconds)
  [System.IO.File]::WriteAllText($LogFile, ($L -join "`r`n") + "`r`n", (New-Object System.Text.UTF8Encoding($false)))
  Write-Host ''; Write-Host "保存: $LogFile"
}

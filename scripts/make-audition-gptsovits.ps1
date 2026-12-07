# make-audition-gptsovits.ps1 — A(GPT-SoVITS) の10本を api_v2.py で一括生成する
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\make-audition-gptsovits.ps1
#
# 置き場所
#   GPT-SoVITS : A:\workspace\tools\GPT-SoVITS
#   参照WAV    : A:\workspace\refaudio\ref_ja_aivis_888753760.wav
#   参照TXT    : 同名 .txt（BOM付きUTF-8）
#   出力       : A:\workspace\voices\A_01..A_10.wav
#   ログ       : A:\workspace\SETUP-LOG.md
[CmdletBinding()]
param(
  [string]$Root   = 'A:\workspace\tools\GPT-SoVITS',
  [string]$RefWav = 'A:\workspace\refaudio\ref_ja_aivis_888753760.wav',
  [string]$RefTxt = 'A:\workspace\refaudio\ref_ja_aivis_888753760.txt',
  [string]$OutDir = 'A:\workspace\voices',
  [string]$Log    = 'A:\workspace\SETUP-LOG.md',
  [int]$Port      = 9880,
  [string]$Lang   = 'ja',
  [switch]$NoStart,
  [switch]$KeepServer
)
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
try { chcp 65001 > $null } catch { }
function W([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

$TEXTS = @(
  'ちょっと準備するね',
  'プロンプト、これで合ってる？',
  'まず構図から',
  '線、引いてくね',
  '色を載せてる',
  '髪の色むずかしいな',
  '仕上げに入るね',
  '1枚できた',
  'わわっ、見られてる…！',
  'あ、ここで詰まった'
)

$Py  = Join-Path $Root 'runtime\python.exe'
$Api = Join-Path $Root 'api_v2.py'
$Yml = Join-Path $Root 'GPT_SoVITS\configs\tts_infer.yaml'

W '' ; W '=== 1. 置き場所 ===' Cyan
W ("  GPT-SoVITS : " + $Root)
W ("  python     : " + $Py)
W ("  参照WAV    : " + $RefWav)
W ("  参照TXT    : " + $RefTxt)
W ("  出力       : " + $OutDir)
W ("  ログ       : " + $Log)
W ("  ポート     : " + $Port + " / 言語=" + $Lang)

$bad = 0
foreach ($p in @($Py,$Api,$RefWav,$RefTxt)) {
  if (Test-Path $p) { W ("  OK  " + $p) Green } else { W ("  [NG] 見つかりません: " + $p) Red; $bad++ }
}
if ($bad -gt 0) { W '  上の [NG] を直してから再実行してください。' Red; exit 1 }
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }

# 参照テキスト（BOM と改行を落とす）
$promptText = ([IO.File]::ReadAllText($RefTxt, [Text.Encoding]::UTF8)).Trim().TrimStart([char]0xFEFF)
W '' ; W ("=== 2. 参照テキスト (" + $promptText.Length + " 文字) ===") Cyan
W ("  " + $promptText)

if (Test-Path $Yml) {
  W '' ; W '=== 3. モデル設定（tts_infer.yaml の先頭） ===' Cyan
  Get-Content $Yml -TotalCount 40 | ForEach-Object { W ("  | " + $_) DarkGray }
}

# ---- サーバ起動 ----
$proc = $null
if (-not $NoStart) {
  W '' ; W '=== 4. api_v2.py 起動（モデル読込に数十秒） ===' Cyan
  $logOut = Join-Path $env:TEMP 'gptsovits_api.out.txt'
  $logErr = Join-Path $env:TEMP 'gptsovits_api.err.txt'
  $proc = Start-Process -FilePath $Py -ArgumentList @('api_v2.py','-a','127.0.0.1','-p',"$Port") `
            -WorkingDirectory $Root -RedirectStandardOutput $logOut -RedirectStandardError $logErr `
            -WindowStyle Hidden -PassThru
  W ("  pid=" + $proc.Id + "  ログ: " + $logOut)
  $up = $false
  for ($i = 0; $i -lt 120; $i++) {
    Start-Sleep -Seconds 2
    if ($proc.HasExited) { break }
    try { $t = New-Object Net.Sockets.TcpClient; $t.Connect('127.0.0.1',$Port); $t.Close(); $up = $true; break } catch { }
    if ($i % 10 -eq 9) { W ("  ...待機 " + (($i+1)*2) + "秒") }
  }
  if (-not $up) {
    W '[NG] 起動しませんでした。ログの末尾:' Red
    if (Test-Path $logOut) { Get-Content $logOut -Tail 25 | ForEach-Object { W ("  | " + $_) DarkGray } }
    if (Test-Path $logErr) { Get-Content $logErr -Tail 25 | ForEach-Object { W ("  ! " + $_) Red } }
    if ($proc -and -not $proc.HasExited) { $proc.Kill() }
    exit 1
  }
  W '  起動OK' Green
} else {
  W '' ; W '=== 4. 起動スキップ（-NoStart）: 既に動いている前提 ===' Yellow
}

# ---- 10本 ----
W '' ; W '=== 5. 10本を合成 ===' Cyan
$url = "http://127.0.0.1:$Port/tts"
$ok = @(); $fail = @()
for ($i = 0; $i -lt $TEXTS.Count; $i++) {
  $n = '{0:D2}' -f ($i + 1)
  $dst = Join-Path $OutDir ("A_" + $n + ".wav")
  $payload = @{
    text = $TEXTS[$i]
    text_lang = $Lang
    ref_audio_path = $RefWav
    prompt_text = $promptText
    prompt_lang = $Lang
    text_split_method = 'cut5'
    batch_size = 1
    media_type = 'wav'
    streaming_mode = $false
    speed_factor = 1.0
    top_k = 15
    top_p = 1.0
    temperature = 1.0
    repetition_penalty = 1.35
  } | ConvertTo-Json -Compress
  $t = Get-Date
  try {
    $r = Invoke-WebRequest -Uri $url -Method Post -Body ([Text.Encoding]::UTF8.GetBytes($payload)) `
           -ContentType 'application/json; charset=utf-8' -TimeoutSec 180 -UseBasicParsing
    if ($r.StatusCode -ne 200) { throw ("HTTP " + $r.StatusCode) }
    $bytes = $r.RawContentStream.ToArray()
    if ($bytes.Length -lt 2000) { throw ("応答が小さすぎます " + $bytes.Length + " B") }
    [IO.File]::WriteAllBytes($dst, $bytes)
    $kb = [math]::Round($bytes.Length/1KB,1)
    $ok += $dst
    W ("  A_" + $n + "  " + $kb + " KB  (" + [math]::Round(((Get-Date)-$t).TotalSeconds,1) + "s)  " + $TEXTS[$i])
  } catch {
    $fail += $n
    W ("  [NG] A_" + $n + " : " + $_.Exception.Message) Red
  }
}

if ($proc -and -not $KeepServer) { if (-not $proc.HasExited) { $proc.Kill() }; W '  api_v2.py を停止しました（-KeepServer で残せます）' }

W '' ; W ("=== 6. 結果 成功 " + $ok.Count + " / 失敗 " + $fail.Count + " ===") Cyan
if ($fail.Count -gt 0) { W ("  失敗: " + ($fail -join ', ')) Red }
Get-ChildItem $OutDir -Filter 'A_*.wav' | Sort-Object Name | ForEach-Object {
  W ("  {0,-10} {1,8} KB" -f $_.Name, [math]::Round($_.Length/1KB,1))
}

Add-Content -Path $Log -Encoding UTF8 -Value @"

## $((Get-Date).ToString('yyyy-MM-dd HH:mm'))  make-audition-gptsovits.ps1
- out: $OutDir (A_01..A_10)
- ok: $($ok.Count) / fail: $($fail.Count)
- ref: $RefWav / lang: $Lang
"@
W ("  記録: " + $Log) Gray

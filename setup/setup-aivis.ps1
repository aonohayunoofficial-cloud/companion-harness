# setup-aivis.ps1 -- AivisSpeech を入れて、話者IDを取り、1行鳴らして記録する
# 使い方: powershell -ExecutionPolicy Bypass -File A:\workspace\setup-aivis.ps1
[CmdletBinding()]
param(
  [string]$Downloads = 'A:\workspace\downloads',
  [string]$Voices    = 'A:\workspace\voices',
  [string]$Log       = 'A:\workspace\SETUP-LOG.md',
  [string]$Version   = '1.3.0',
  [string]$Text      = 'こんばんは。今日はここまで、よく頑張りました。'
)
$ErrorActionPreference = 'Stop'
function W($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }

W ''
W '== setup-aivis.ps1 ==' Cyan

# --- 1. 置き場所
foreach ($d in @($Downloads, $Voices, (Split-Path $Log))) {
  if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
}
$name  = "AivisSpeech-Windows-x64-$Version.exe"
$exe   = Join-Path $Downloads $name
$url   = "https://github.com/Aivis-Project/AivisSpeech/releases/download/$Version/$name"
$want  = 1387180
$api   = 'http://127.0.0.1:10101'

function Get-Version {
  try { return (Invoke-RestMethod -Uri "$api/version" -TimeoutSec 3) } catch { return $null }
}

# --- 2. 既にエンジンが動いていれば、導入は飛ばして検証へ
$ver = Get-Version

if (-not $ver) {
  if ((Test-Path $exe) -and (Get-Item $exe).Length -ne $want) {
    W "サイズ違いのため取り直します: $((Get-Item $exe).Length) バイト" Yellow
    Remove-Item $exe -Force
  }
  if (-not (Test-Path $exe)) {
    W "取得: $name" Cyan
    W "  保存先: $exe"
    & curl.exe -L -C - --retry 5 --retry-all-errors --speed-limit 10240 --speed-time 120 -o $exe $url
    if (-not (Test-Path $exe)) { W '[NG] 取得できませんでした。' Red; exit 1 }
  }
  $got = (Get-Item $exe).Length
  if ($got -ne $want) {
    W ("[NG] サイズ不一致: {0} バイト（期待 {1} / 差 {2}）" -f $got, $want, ($want - $got)) Red
    W '  もう一度実行すると続きから取ります。'
    exit 1
  }
  W ("サイズ一致 OK: {0} バイト" -f $got) Green

  W ''
  W 'インストーラーを起動します。画面の指示に従って進めてください（完了まで待機）。' Yellow
  $p = Start-Process -FilePath $exe -PassThru
  $p.WaitForExit()
  W ("インストーラー終了: {0}" -f $p.ExitCode) Gray
}

# --- 3. 本体を探して起動
function Find-App {
  $roots = @("$env:LOCALAPPDATA\Programs", "$env:ProgramFiles", "${env:ProgramFiles(x86)}") |
           Where-Object { $_ -and (Test-Path $_) }
  foreach ($r in $roots) {
    $h = Get-ChildItem $r -Filter 'AivisSpeech.exe' -Recurse -Depth 4 -ErrorAction SilentlyContinue |
         Select-Object -First 1
    if ($h) { return $h.FullName }
  }
  return $null
}

$ver = Get-Version
if (-not $ver) {
  $app = Find-App
  if (-not $app) {
    W '[NG] AivisSpeech.exe が見つかりません。インストールが完了したか確認してください。' Red
    W '  探した場所: %LOCALAPPDATA%\Programs / Program Files / Program Files (x86)'
    exit 1
  }
  W "起動: $app" Cyan
  Start-Process -FilePath $app | Out-Null
  $t0 = Get-Date
  while (-not (Get-Version)) {
    if (((Get-Date) - $t0).TotalSeconds -gt 180) {
      W "[NG] エンジン($api)が180秒以内に応答しません。AivisSpeech の画面を確認してください。" Red
      exit 1
    }
    Start-Sleep -Milliseconds 800
  }
  $ver = Get-Version
}
W "エンジン応答 OK: version $ver" Green

# --- 4. 話者（手で書かない。API から取る）
$sp = Invoke-RestMethod -Uri "$api/speakers" -TimeoutSec 20
W ''
W ("話者 {0} 件 / スタイル {1} 件" -f $sp.Count, (($sp | ForEach-Object { $_.styles.Count }) | Measure-Object -Sum).Sum) Cyan
$rows = @()
foreach ($s in $sp) {
  foreach ($st in $s.styles) {
    $pol = ''
    if ($st.PSObject.Properties.Name -contains 'policy') { $pol = $st.policy }
    elseif ($s.PSObject.Properties.Name -contains 'policy') { $pol = $s.policy }
    $rows += [pscustomobject]@{
      speaker = $s.name; style = $st.name; id = $st.id; policy = $pol; uuid = $s.speaker_uuid
    }
  }
}
$rows | Sort-Object id | ForEach-Object {
  W ("  id={0,-4} {1} / {2}  {3}" -f $_.id, $_.speaker, $_.style, $_.policy)
}

# --- 5. 1行鳴らす
$pick = ($rows | Sort-Object id | Select-Object -First 1)
W ''
W ("試聴: id={0} （{1} / {2}）" -f $pick.id, $pick.speaker, $pick.style) Cyan
$q = [uri]::EscapeDataString($Text)
$query = Invoke-RestMethod -Uri "$api/audio_query?text=$q&speaker=$($pick.id)" -Method Post -TimeoutSec 60
$body  = $query | ConvertTo-Json -Depth 10 -Compress
$wav   = Join-Path $Voices ("aivis_test_id{0}.wav" -f $pick.id)
Invoke-RestMethod -Uri "$api/synthesis?speaker=$($pick.id)" -Method Post -Body $body `
  -ContentType 'application/json; charset=utf-8' -OutFile $wav -TimeoutSec 180
if (-not (Test-Path $wav)) { W '[NG] WAV ができませんでした。' Red; exit 1 }
$sec = [math]::Round((Get-Item $wav).Length / 48000, 2)
W ("WAV: {0}  ({1} バイト / 24kHz mono 16bit として約 {2} 秒)" -f $wav, (Get-Item $wav).Length, $sec) Green

# --- 6. 記録
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm'
$block = @()
$block += ""
$block += "## $stamp AivisSpeech 導入・1行試聴"
$block += ""
$block += "- 版: $ver / インストーラー: $name ($((Get-Item $exe).Length) バイト)" 
$block += "- エンジン: $api /speakers → 話者 $($sp.Count) 件 / スタイル $($rows.Count) 件"
$block += "- 試聴: id=$($pick.id) $($pick.speaker) / $($pick.style) → $wav"
$block += "- 文: $Text"
$block += ""
$block += "| id | 話者 | スタイル | 規約 |"
$block += "|---|---|---|---|"
foreach ($r in ($rows | Sort-Object id)) { $block += "| $($r.id) | $($r.speaker) | $($r.style) | $($r.policy) |" }
$block += ""
$block += "話者IDはこの記録から写す（手打ちしない）。"
Add-Content -Path $Log -Value $block -Encoding UTF8

W ''
W '== 完了 ==' Cyan
W ''
W 'PASTE START' Yellow
W ("AivisSpeech {0} / 話者 {1} 件・スタイル {2} 件" -f $ver, $sp.Count, $rows.Count)
W ("試聴 id={0} {1} → {2} ({3} バイト)" -f $pick.id, $pick.speaker, $wav, (Get-Item $wav).Length)
$rows | Sort-Object id | Select-Object -First 12 | Format-Table id, speaker, style, policy -AutoSize |
  Out-String -Width 160 | Write-Host
W 'PASTE END' Yellow

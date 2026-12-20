& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$Out = Join-Path $Root ('results\task17_write8b_' + $ts + '.txt')
$MsgFile = Join-Path $Root ('results\task17_write8b_msg_' + $ts + '.txt')
$ExpHead = '3ffbe2162ff5964a03112c2ab918dbf0bf12c8b3'
$TP = Join-Path $Root 'docs\TASKS.md'
$SP = Join-Path $Root 'docs\STATUS.md'
$Enc = New-Object Text.UTF8Encoding $false
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
function X([string]$exe, [string[]]$a) {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { $o = @(& $exe @a 2>&1 | ForEach-Object { [string]$_ }); $code = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
  [pscustomobject]@{ code = $code; out = ($o -join "`n") }
}
function Dec([byte[]]$b) {
  if ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF) { @{ bom = $true; text = $Enc.GetString($b, 3, $b.Length - 3) } }
  else { @{ bom = $false; text = $Enc.GetString($b) } }
}
function EncB([bool]$bom, [string]$text) {
  $b = $Enc.GetBytes($text)
  if (-not $bom) { return ,$b }
  $r = New-Object byte[] ($b.Length + 3); $r[0] = 0xEF; $r[1] = 0xBB; $r[2] = 0xBF
  [Array]::Copy($b, 0, $r, 3, $b.Length); return ,$r
}
function Tail([string]$s, [int]$n) { ($s -split "`n" | Select-Object -Last $n) | ForEach-Object { L ('    ' + $_) } }

$Pys = @('python')
foreach ($p in @((Join-Path $Root '.venv\Scripts\python.exe'), (Join-Path $Root 'companion\.venv\Scripts\python.exe'))) { if (Test-Path -LiteralPath $p) { $Pys += $p } }
$Cands = @()
foreach ($py in $Pys) {
  $Cands += @{ py = $py; dir = $Root; a = @('-m', 'unittest', 'discover', '-s', 'companion\tests') }
  $Cands += @{ py = $py; dir = (Join-Path $Root 'companion\tests'); a = @('-m', 'unittest', 'discover') }
  $Cands += @{ py = $py; dir = (Join-Path $Root 'companion'); a = @('-m', 'unittest', 'discover', '-s', 'tests') }
  $Cands += @{ py = $py; dir = $Root; a = @('-m', 'unittest', 'discover', '-s', 'companion\tests', '-p', 'test*.py', '-t', 'companion\tests') }
  $Cands += @{ py = $py; dir = $Root; a = @('-m', 'pytest', '-q', 'companion\tests') }
}
function RunOne($c) {
  Push-Location $c.dir
  try { $r = X $c.py $c.a } finally { Pop-Location }
  $ran = 0; $ok = $false
  $mu = [regex]::Match($r.out, 'Ran (\d+) tests?')
  if ($mu.Success) { $ran = [int]$mu.Groups[1].Value; $ok = ($r.code -eq 0 -and $r.out -match '(?m)^OK') }
  else {
    $mp = [regex]::Match($r.out, '(\d+) passed')
    if ($mp.Success) { $ran = [int]$mp.Groups[1].Value; $ok = ($r.code -eq 0 -and $r.out -notmatch '\d+ (failed|error)') }
  }
  [pscustomobject]@{ ran = $ran; ok = $ok; code = $r.code; out = $r.out; desc = ('{0} {1}（場所 {2}）' -f $c.py, ($c.a -join ' '), $c.dir) }
}

$TaskAdd = @'
- 結果（ピロット7・7-2、SkinTokens 試験1〜4、2026-12-20）: VRoid サンプルの骨格を型にした置き方は 10 体とも不合格（ピロット7・7-2。胴の幅や中心の測り違いが、直しても別の所に出た）。学習済みの SkinTokens（MIT、A:\SkinTokens\）に替えると、10 体とも骨と重みが自動で付き（1 体 約 65 秒、VRAM 最大 8.5 GB）、機械の検査で 9 体、近写しの目視で 6 体が合格した。脇の引っ張りは 150〜265 mm から最大 68 mm に減った。落ちた 4 体の原因は形（箱型の T シャツ、提灯の袖、垂れた布、段々）で、ボーンを作り直しても直らない。
- 結果（試験5-1、2026-12-20）: Hunyuan3D-2mv の octree を 256→384→512 にした（同じ 10 体・同じシード、ダウンロードなし）。512 で背中の段々と表面のでこぼこが減り、a_s1001 の 256 の黒いむらが消えた（人の評価: 512。384 と 256 は a_s1001・a_s4004 がだめ）。前後の厚みはほぼ同じ（差 0.006 以下）で、形そのものは変わらない。b_s4004 の提灯の袖と a_s4004 の箱型の T シャツは 512 でも残る。512 は 1 体約 60 秒、VRAM 最大約 10.4 GB、頂点 24〜31 万。
- 決め（2026-12-20 改2）: ボーンと重みは SkinTokens で付ける（--use_skeleton は使わず、骨の名前は検査の側で人型に割り当てる）。自作の関節の置き方は使わない。流れは「形 → 形の検査 → ボーン → ボーンの検査 → 近写しの目視」。形を作る工程は差し替えられる形にする。LLM が書くのはキャラの説明（$Char）だけで、使うモデルの順番はコードが持ち、形の検査に落ちたら次のモデルで作り直し、全部落ちたら「作れなかった」と報告する。順番は試験5の結果で決める。モデルはそれぞれ承認カード（取得元・版・大きさ・sha256・ライセンス）を通して入れ、VRAM に載せるのは一度に1つ。疑わしいものは合格にしない。Hunyuan3D-2mv の octree は 512 にする。
- 次（改7、改6 を置き換え）: (1) 試験5-1b: octree 512 の 10 体に SkinTokens でボーンを入れ、試験4 と同じ検査と近写しで、256 の合格 6 体から増えるか確かめる（ダウンロードなし）。(2) 試験5-2: TRELLIS.2 と Pixal3D の承認カード（画像の読み取りに使う DINOv3 のライセンス本文も載せる）を出し、入れて同じ 10 体で比べる。ComfyUI 0.47.0 に Trellis2・Pixal3D（Pixal3DMultiViewConditioning は front・left・back・right を受ける）と RemeshMesh・DecimateMesh・MeshSmoothNormals・FillHoles の標準ノードがある（results\task17_ctx_20261220-173818.txt）。(3) 胴体を測る範囲に脇の横と背中の上を足す。(4) 順番が決まったら code タスク（形の工程の差し替えと作り直し、承認カードの入口、SkinTokens の呼び出し、検査）にする。VRM の書き出し・表情・美麗化はそのあと。
'@

$StatusAdd = @'
## 2026-12-20 TASK-17 ピロット7・7-2（VRoid の型でボーン）
- 日付: 2026-12-20
- 意図: 自作の関節の推定をやめ、VRoid サンプルの骨格を型にして腕・脚ごとに伸び縮みさせてボーンを置けるか確かめる。合否は一次（関節が体の中か）・二次（骨線・左右比・厚みのかたより）・三次（近写しの目視）の三重検査で決め、毎回最初に物差しの検査（検査0）をする。
- ピロット7（results\task17_pilot7_20261220-132719.txt）: 10 体すべて不合格。関節の玉が体の横に浮いた。体の中心が −0.35〜+0.32 m ずれ、左右の腕の長さの比が 1.3〜1.7 / 0.7〜0.9。原因は2つ。腰の高さの輪切りで「一番大きいかたまり」を選ぶと、A ポーズで同じ高さにある手のかたまりを拾った。胸の幅が身長の 0.009（約 14 mm）と測られ、幅の倍率が 1.5〜6.2 に膨らんで肩と股の関節が体の外に出た。見本（AvatarSample_A）は 22 個中 7 個しか「中」にならず判定不能。VRoid は肌の上に服が重なるので、「光線が面を奇数回横切れば中」の判定が成り立たない。
- 見本のライセンス: 改変禁止・再配布不可・個人の非営利のみ。生成物には形も絵も入れず、比率の数字だけを使う。
- ピロット7-2（results\task17_pilot7b_20261220-134744.txt）: 中心を肩の下とひざの上の左右対称で取り、内外の判定を巻き数（面が点を囲む回数）にした。10 体すべて不合格（二次を通った体なし）。8 体で中心が取れ、主な関節は体の中に入った。残った誤り: 胴の半幅が見本で 0.004 m と測られ（本来 12 cm 前後）、倍率が 8 体で上限 1.50 に張り付いた。手首を寄せる処理が効かなかった（2 体だけ動いた）。すねの合格線 0.6 は見本自身が 0.56 で不適切。a_s1001・b_s1001 は中心を取り違え、検査0 も誤報した。背骨のジグザグは目視でしか見つからなかった。
- 教訓: (1) 体の形から関節の位置を計算で決めるやり方は、測る所を直すたびに別の誤りが出た（ピロット3〜7）。骨を置く仕事は学習済みのモデルに任せる。(2) 服を重ねて作ったモデル（VRoid）では、面の交差の偶奇で内外を決められない。巻き数を使う。(3) 見本のライセンスは使う前に読む（VRoid のサンプルは改変禁止）。
- 決め: TASKS の TASK-17 の「決め（2026-12-20 改2）」のとおり。

## 2026-12-20 TASK-17 SkinTokens の導入と試験1〜4（学習済みの自動ボーン）
- 日付: 2026-12-20
- 意図: 学習済みのモデルで骨と重みを自動で付け、ピロット3〜7 の「関節が肉の外」と「脇の引っ張り」が減るか確かめる。
- 入れたもの: SkinTokens（VAST-AI-Research、UniRig の後継、コード MIT、版 273b691d…）。モデルは VAST-AI/SkinTokens（版 79736cad…、MIT）の grpo_1400.ckpt（1,131,603,979 バイト）と skin_vae_2_10_32768/last.ckpt（487,311,745 バイト）で、どちらも sha256 一致。置き場所は A:\SkinTokens\（環境は uv の .venv、Python 3.13・PyTorch 2.10 cu128）。キャッシュは A:\ に向け、C:\ には書いていない。承認はユーザーの了承とスクリプトの y。
- 導入（results\task17_st_pre_20261220-143749.txt、task17_st_install_20261220-144231.txt、task17_st1_20261220-145201.txt）: flash-attn は Windows のビルド済みが個人配布しかないので使わず、PyTorch の SDPA に書き換えた（scripts\task17_skintokens_sdpa.patch）。重みは weights_only=True で読む。requirements に scipy がなく、diffusers 0.43 と transformers 5.27 が入って部品が読めなかったので、scipy を足し diffusers 0.35 系・transformers 4.57 系に固定した。
- ファイアウォール: bpy_server（SkinTokens が Blender の処理に使う内部サーバー）が 0.0.0.0 で待ち受けていて、Windows の確認画面でメインユーザーの PIN を求められ、python.exe の受信許可（Public）が2件できた。待ち受けを 127.0.0.1 に書き換え、2件は管理者の PowerShell で消した（0 件を確認）。外から使われた形跡はない。
- 試験2（results\task17_st2_20261220-145815.txt）: 2 体で自動ボーンが通った。1 体約 65 秒、VRAM 最大 6.5 GB。骨の名前は bone_0 などの番号で、本数は体で違う（48 / 34）。
- 試験3（results\task17_st3_20261220-165615.txt）: 10 体で 221 秒、VRAM 最大 8.5 GB。機械の検査（一次・二次）で 8 体合格。まとめ欄の「検査が途中で止まった」は集計のコードの誤り。
- 試験4（results\task17_st4_20261220-171422.txt）: 物差しの確認は OK（人工の悪い体 2/2 と前の悪い体 2/2 を不合格にした）。腕上げで胴体が 100 mm 超動いたら不合格、を足した。不合格の体は最大 3 回作り直した（毎回ランダム）。機械では 9 体合格（a_s2002 は作り直し2回目）、a_s4004 は 3 回とも胴体の動き 5.0〜9.5% で不合格。近写し（1 体 6 枚）の目視で a_s1001（背中の布の U 字の垂れ、お腹の段々）、b_s1001（背中の折れ線、脇の筋）、b_s4004（提灯のような袖、脇の布が扇形）を落とし、合格は 6 体（a_s2002・a_s3003・a_s5005・b_s2002・b_s3003・b_s5005）。脇の引っ張りは自作のボーン（Bone Heat）の 150〜265 mm から最大 68 mm に減った。
- 評価（人）: 形が荒いので、ボーンより見た目（グラフィック）で落ちる。
- 教訓: (1) 落ちた 4 体の原因は形（箱型の T シャツ、提灯の袖、垂れた布、段々）で、ボーンを作り直しても直らない。形の検査をボーンの前に置く。(2) 機械で合格・目視で不合格の崩れは脇の横と背中の上で、胴体を測る範囲（腰〜肩の 3 cm 下、肩幅の 8 割より内側）の外だった。(3) 外のプログラムが待ち受けるときは 127.0.0.1 かを先に確かめる（0.0.0.0 だとファイアウォールの確認が出る）。AgentUser の通常の PowerShell ではファイアウォールの規則を消せない。(4) requirements.txt にない部品や、版を固定していない部品がある。入れた版は記録しておく。
- 決め: TASKS の TASK-17 の「決め（2026-12-20 改2）」のとおり。

## 2026-12-20 TASK-17 試験5-1（Hunyuan3D-2mv の octree を上げる）
- 日付: 2026-12-20
- 意図: 形の荒さが Hunyuan3D の解像度（octree 256）のせいかを、ダウンロードなしで確かめる。モデルを替える前の一番安い手。
- やったこと（results\task17_s51_20261220-174908.txt、B:\outputs\3d\s51_20261220-174908\sheet_1.png・sheet_2.png）: ピロット5 の白塗りの入力（10 体）と同じシード・設定で、octree だけ 384・512 にした（256 はピロット5 の GLB）。Blender で灰色・なめらか表示にし、正面全身・斜め 35 度の上半身・背中の上半身を並べた。ComfyUI 0.47.0 の octree の上限は 512。
- 結果: 512 で背中の段々と表面のでこぼこが減り、a_s1001 の 256 の黒いむらが消えた。前後の厚みは 3 つでほぼ同じ（差 0.006 以下）。頂点は 256 で 6〜8 万、384 で 13〜18 万、512 で 24〜31 万。1 体の時間は 384 で約 35 秒、512 で約 60 秒、VRAM の最大は 384 で約 9.0 GB、512 で 9.6〜10.4 GB。/free のあと 3.7 GB に戻り、モデルは _hold に戻った。
- 評価（人）: 512。384 と 256 は a_s1001・a_s4004 がだめ。
- 教訓: (1) octree で良くなるのは表面の細かさで、形（b_s4004 の提灯の袖、a_s4004 の箱型の T シャツ）は変わらない。形の誤りはシートの絵の段階で決まる。(2) テストは「{TESTCMD}」で走らせる（記録8 の 1 回目は 3 つの形がどれも 0 本で止まり、docs を元に戻した）。書き込みスクリプトは scripts に残す。
- 決め: Hunyuan3D-2mv の octree は 512。
- この記録で、未コミットだった scripts\task17_* もまとめてコミットした。
'@

$Msg = 'TASK-17: ピロット7・7-2、SkinTokens 試験1〜4、試験5-1 を記録（ボーンは学習済みモデル、形づくりは差し替え式で検査が選ぶ、octree 512）'

$tb0 = $null; $sb0 = $null; $written = $false; $staged = $false; $committed = $false
try {
  Set-Location $Root
  try { $self = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_write8b.ps1'), ('& {' + $self + '}'), (New-Object Text.UTF8Encoding $true)) } catch { }
  L ('# TASK-17 記録8b（ピロット7・7-2、SkinTokens 試験1〜4、試験5-1、形づくりの決め） ' + $ts)
  $h = (X 'git' @('rev-parse', 'HEAD')).out.Trim()
  L ('HEAD: ' + $h)
  if ($h -ne $ExpHead) { throw ('T17: HEAD が想定と違う（想定 ' + $ExpHead + '）') }
  $st = @(((X 'git' @('-c', 'core.quotepath=false', 'status', '--porcelain')).out -split "`n") | Where-Object { $_.Trim() -ne '' })
  L ('未コミット: ' + $st.Count + ' 件')
  $st | ForEach-Object { L ('  ' + $_) }
  $bad = @($st | Where-Object { $_ -notmatch '^\?\? scripts/task17_' })
  if ($bad.Count -gt 0) { throw 'T17: scripts/task17_* 以外に変更がある' }

  L '== テストの走らせ方を探す（書き込む前）'
  L ('companion\tests\__init__.py: ' + (Test-Path -LiteralPath (Join-Path $Root 'companion\tests\__init__.py')) + ' / companion\__init__.py: ' + (Test-Path -LiteralPath (Join-Path $Root 'companion\__init__.py')))
  $tf = @(Get-ChildItem -LiteralPath (Join-Path $Root 'companion\tests') -Filter 'test*.py' -File -ErrorAction SilentlyContinue)
  L ('companion\tests の test*.py: ' + $tf.Count + ' 本のファイル')
  $hint = @()
  foreach ($f in @((Join-Path $Root '.ai_harness\runner.py'))) {
    if (Test-Path -LiteralPath $f) { $hint += @(Select-String -LiteralPath $f -Pattern 'unittest|pytest' -Encoding UTF8 | Select-Object -First 12 | ForEach-Object { '  runner.py ' + $_.LineNumber + ': ' + $_.Line.Trim() }) }
  }
  if ($hint.Count -gt 0) { L 'runner.py の unittest / pytest の行:'; $hint | ForEach-Object { L $_ } } else { L 'runner.py に unittest / pytest の行なし' }
  $TestC = $null
  foreach ($c in $Cands) {
    if (-not (Test-Path -LiteralPath $c.dir)) { continue }
    $r = RunOne $c
    $w = 'NG'; if ($r.ok) { $w = 'OK' }
    L ('  ' + $r.desc + ' → exit ' + $r.code + ' / ' + $r.ran + ' 本 / ' + $w)
    if ($r.ran -eq 400 -and $r.ok) { $TestC = $c; $TestDesc = $r.desc; break }
    if ($r.ran -ge 300 -and -not $r.ok) { Tail $r.out 25; throw 'T17: 書き込む前の状態でテストが落ちている（何も書いていない）' }
    Tail $r.out 4
  }
  if (-not $TestC) { throw 'T17: 400 本のテストを走らせる形が見つからない（何も書いていない。上の出力を添付）' }
  L ('→ この形で 400 本 OK: ' + $TestDesc)
  $TestShort = ('python ' + ($TestC.a -join ' ') + '（場所 ' + $TestC.dir + '）')
  $StatusAdd = $StatusAdd.Replace('{TESTCMD}', $TestShort)

  $tb0 = [IO.File]::ReadAllBytes($TP); $sb0 = [IO.File]::ReadAllBytes($SP)
  $td = Dec $tb0
  if ($td.text.Contains('次（改7')) { throw 'T17: TASKS.md にもう「次（改7」がある（二重の書き込み）' }
  $tnl = "`n"; if ($td.text.Contains("`r`n")) { $tnl = "`r`n" }
  $lines = New-Object 'System.Collections.Generic.List[string]'
  foreach ($ln in ($td.text -split "\r?\n")) { $lines.Add($ln) }
  $hd = @(); for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match '^### - \[[ x]\] TASK-17:') { $hd += $i } }
  if ($hd.Count -ne 1) { throw ('T17: TASK-17 の見出しが 1 つでない: ' + $hd.Count) }
  $ins = -1
  for ($j = $hd[0] + 1; $j -lt $lines.Count; $j++) {
    if ($lines[$j] -match '^#{1,3} ') { break }
    if ($lines[$j] -match '^- 種類: design') { $ins = $j; break }
  }
  if ($ins -lt 0) { throw 'T17: TASK-17 の「- 種類: design」が見つからない' }
  if ($lines[$ins - 1] -notmatch '^- 次（改6') { throw 'T17: 挿入位置の直前が「- 次（改6」でない' }
  $add = @($TaskAdd -split "\r?\n" | Where-Object { $_ -ne '' })
  $lines.InsertRange($ins, [string[]]$add)
  L ('TASKS.md: ' + ($hd[0] + 1) + ' 行目の TASK-17 の ' + ($ins + 1) + ' 行目の前に ' + $add.Count + ' 行')

  $sd = Dec $sb0
  if ($sd.text.Contains('SkinTokens の導入と試験1〜4')) { throw 'T17: STATUS.md にもう同じ節がある（二重の書き込み）' }
  $snl = "`n"; if ($sd.text.Contains("`r`n")) { $snl = "`r`n" }
  $body = (($StatusAdd.Trim([char[]]"`r`n")) -split "\r?\n") -join $snl
  $stxt = $sd.text.TrimEnd([char[]]"`r`n") + $snl + $snl + $body + $snl
  L ('STATUS.md: 末尾に 3 節（' + ($StatusAdd.Trim() -split "\r?\n").Count + ' 行）')

  [IO.File]::WriteAllBytes($TP, (EncB $td.bom (($lines.ToArray()) -join $tnl)))
  [IO.File]::WriteAllBytes($SP, (EncB $sd.bom $stxt))
  $written = $true

  $r = X 'python' @('.ai_harness\runner.py', 't')
  $m = [regex]::Match($r.out, 'SELFTEST OK tasks=(\d+)')
  $mtxt = 'SELFTEST OK なし'; if ($m.Success) { $mtxt = $m.Value }
  L ('自己検査: exit ' + $r.code + ' / ' + $mtxt)
  if (-not $m.Success -or $m.Groups[1].Value -ne '30') { Tail $r.out 15; throw 'T17: 自己検査が通らない' }
  $r = RunOne $TestC
  L ('テスト（書き込んだあと）: ' + $r.ran + ' 本 / exit ' + $r.code)
  if (-not ($r.ran -eq 400 -and $r.ok)) { Tail $r.out 25; throw 'T17: 書き込んだあとテストが通らない' }

  $st2 = @(((X 'git' @('-c', 'core.quotepath=false', 'status', '--porcelain')).out -split "`n") | Where-Object { $_.Trim() -ne '' })
  $bad2 = @($st2 | Where-Object { $_ -notmatch '^\?\? scripts/task17_' -and $_ -notmatch '^ M docs/(TASKS|STATUS)\.md$' })
  if ($bad2.Count -gt 0) { $bad2 | ForEach-Object { L ('  ' + $_) }; throw 'T17: テストのあと予定外の変更がある' }
  (X 'git' @('diff', '--stat')).out -split "`n" | ForEach-Object { L ('  ' + $_) }

  $r = X 'git' @('add', '--', 'docs/TASKS.md', 'docs/STATUS.md', 'scripts/task17_*'); $staged = $true
  if ($r.code -ne 0) { Tail $r.out 10; throw 'T17: git add に失敗' }
  [IO.File]::WriteAllText($MsgFile, $Msg, $Enc)
  $r = X 'git' @('-c', 'i18n.commitEncoding=utf-8', 'commit', '-q', '-F', $MsgFile)
  if ($r.code -ne 0) { Tail $r.out 10; throw 'T17: git commit に失敗' }
  $committed = $true
  $nh = (X 'git' @('rev-parse', 'HEAD')).out.Trim()
  L ('コミット: ' + $nh)
  $r = X 'git' @('push', '-q', 'origin', 'master')
  if ($r.code -ne 0) { Tail $r.out 10; L 'push に失敗（コミットは手元にある。git push origin master をもう一度）' }
  $rh = ((X 'git' @('ls-remote', 'origin', 'HEAD')).out -split "\s+")[0]
  $same = 'ちがう'; if ($rh -eq $nh) { $same = '一致' }
  L ('GitHub: ' + $rh + '（' + $same + '）')
  $st3 = @(((X 'git' @('status', '--porcelain')).out -split "`n") | Where-Object { $_.Trim() -ne '' })
  L ('作業ツリー: 残り ' + $st3.Count + ' 件')
} catch {
  L ('止めた: ' + $_.Exception.Message)
  if (-not $committed) {
    if ($staged) { [void](X 'git' @('reset', '-q')) }
    if ($written) { [IO.File]::WriteAllBytes($TP, $tb0); [IO.File]::WriteAllBytes($SP, $sb0); L '元に戻した: docs/TASKS.md と docs/STATUS.md（書き込む前のバイト列）' }
  }
} finally {
  $Log | Set-Content -LiteralPath $Out -Encoding UTF8
  Write-Host ('保存: ' + $Out)
}
}
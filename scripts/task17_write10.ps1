& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$Self = $MyInvocation.MyCommand.ScriptBlock
$ts   = Get-Date -Format 'yyyyMMdd-HHmmss'
$Root = 'A:\workspace'
Set-Location $Root
$Out  = Join-Path $Root "results\task17_write10_$ts.txt"
$ExpectHead = '090c6c3d39240105c94b94925a6d1571f6a2652f'
$HandoffRel = 'docs\HANDOFF-20261221_TASK17部品方式.md'
$HandoffGit = 'docs/HANDOFF-20261221_TASK17部品方式.md'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$log  = New-Object System.Collections.Generic.List[string]
$docs = @(); $written = $false; $committed = $false
$SelfPath = Join-Path $Root 'scripts\task17_write10.ps1'
$HandoffPath = Join-Path $Root $HandoffRel
function Note([string]$s) { $log.Add($s); Write-Host $s }
function GitRun([string[]]$a) {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $r = @(& git -c core.quotepath=false @a 2>&1 | ForEach-Object { "$_" })
  $c = $LASTEXITCODE; $ErrorActionPreference = $old
  if ($c -ne 0) { foreach ($x in $r) { Note "   $x" }; throw "T17: git $($a -join ' ') が失敗 (exit $c)" }
  return ,$r
}
function ReadDoc([string]$rel) {
  $p = Join-Path $Root $rel
  $b = [IO.File]::ReadAllBytes($p)
  $bom = ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)
  $off = 0; if ($bom) { $off = 3 }
  $t = $utf8.GetString($b, $off, $b.Length - $off)
  $nl = "`n"; if ($t.Contains("`r`n")) { $nl = "`r`n" }
  $ls = New-Object System.Collections.Generic.List[string]
  $ls.AddRange([string[]]($t -split "`r?`n"))
  return @{ Rel = $rel; Path = $p; Bytes = $b; Bom = $bom; Nl = $nl; Lines = $ls; N0 = $ls.Count }
}
function WriteDoc($d) {
  $body = $utf8.GetBytes([string]::Join($d.Nl, $d.Lines))
  if ($d.Bom) { $body = [byte[]]([byte[]](0xEF, 0xBB, 0xBF) + $body) }
  [IO.File]::WriteAllBytes($d.Path, $body)
}
function RestoreDocs() {
  foreach ($d in $docs) { [IO.File]::WriteAllBytes($d.Path, $d.Bytes) }
  if (Test-Path $HandoffPath) { Remove-Item $HandoffPath }
  if (Test-Path $SelfPath) { Remove-Item $SelfPath }
  Note '  docs を元のバイト列に戻し、HANDOFF を消した'
}
function FindLines($d, [string]$pat, [int]$from, [int]$to) {
  if ($to -lt 0) { $to = $d.Lines.Count - 1 }
  $r = @(); for ($i = $from; $i -le $to; $i++) { if ($d.Lines[$i] -match $pat) { $r += $i } }
  return ,$r
}
function AppendSection($d, [string[]]$sec) {
  while ($d.Lines.Count -gt 0 -and $d.Lines[$d.Lines.Count - 1] -eq '') { $d.Lines.RemoveAt($d.Lines.Count - 1) }
  $d.Lines.Add(''); $d.Lines.AddRange($sec); $d.Lines.Add('')
}
function SplitText([string]$s) { return ,[string[]]($s -split "`r?`n") }

# ---------- 書く中身 ----------
$TasksIns = SplitText @'
- 結果（ダウンロードと試験Q1、2026-12-21）: Qwen-Image-Edit-2511 の 4 ファイル（約 29GB）は大きさと sha256 が一致した。HairDeck（コード 2f954d5）は A:\HairDeck に入り、SAM 3・DINOv3（どちらも Hugging Face で承認済み）を含む重みと Blender 4.2 LTS を取得、環境の検査も通った（workspace 8.4GB、LICENSE も取得）。Glimmer 1.5（muse-glimmer-1.5:30b、17.9GB）を 11435 の Ollama（0.40.25）に取得した。試験Q1（results\task17_q1_20261221-222209.txt、B:\outputs\3d\q1_20261221-222209\contact.png）: animagine の元の絵 1 枚から、Qwen-Image-Edit（Lightning 4 ステップ）で体（T ポーズ）・髪なしの頭・髪の 4 方向と正面の顔を 2 シードで描いた。26 枚すべて止まらずに描け、1 枚 8〜17 秒、VRAM 最大 23.1〜24.0GB。人の目で、体の正面と後ろ、髪なしの頭の正面、顔の絵、髪の正面は 2 シードとも Y。髪の左右と後ろは顔や襟が出て N。頭と髪の left と right が同じ向きに見え、左右の描き分けは未確認。
- 決め（2026-12-21 改）: パーツの絵は Qwen-Image-Edit-2511 で描く（仮）。髪の 4 方向は描かず、HairDeck に元の絵か体の正面の絵を 1 枚渡す。3D 化に使う体の絵は正面・左・後ろで、右は省いてよい。試験Q1 の合格の線: 体は正面・左・後ろが Y、頭は正面と顔の絵が Y、髪は HairDeck の結果で決める。最後は人の Y/N。司令塔（頭の LLM）は Glimmer 1.5（Meta、Apache 2.0）を本命の候補にし、Ollama の今のモデルはサブとして残す。R3 の比較で確かめる。
- 次（改9、改8 を置き換え）: (1) Q1 の左右の確認（s1001_head_left.png と s1001_head_right.png で顔の向きを人が見る。left が正しくなければ ComfyUI 公式の多角度 LoRA を承認カードで検討）。(2) 試験H1: HairDeck に Q1 の元の絵を渡して髪と揺れものの骨を作り、骨入りの GLB で受け取る。(3) 素体を選ぶ（VRM 1.0、骨・重み・まばたきと口の形のキーがあり、改変と再配布の条件が緩いもの）。(4) 素体を体の絵に合わせて変形し、顔の絵を頭に貼り、髪を組み合わせて VRM 1.0 で書き出す。(5) 頭の LLM を Glimmer に替えて R3 の試験で今のモデルと比べる（Ollama で名前に「.」の入ったツールの呼び出しが落ちる報告あり。頭のツール名には「.」がないので当たらない見込み）。(6) paths.yaml に SkinTokens と HairDeck の行があるか確かめ、なければ足す（L1）。順番が決まったら code タスクにする。
'@
$SecS = SplitText @'
## 2026-12-21 TASK-17 ダウンロード、試験Q1（パーツの描き分け）、司令塔の候補 Glimmer

- 日付: 2026-12-21
- ダウンロード（results\task17_dl_qwen_20261221-212718.txt）: Qwen-Image-Edit-2511 の 4 ファイルを A:\ComfyUI\ComfyUI\models に入れた。diffusion_models\qwen_image_edit_2511_fp8mixed.safetensors（Comfy-Org/Qwen-Image-Edit 版 f68ace8）、text_encoders\qwen_2.5_vl_7b_fp8_scaled.safetensors と vae\qwen_image_vae.safetensors（Comfy-Org/Qwen-Image 版 1f12b17）、loras\Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors（lightx2v 版 107d238）。大きさ・sha256・safetensors の頭がすべて一致した。
- HairDeck（results\task17_hd_install_20261221-212740.txt、task17_hd_dl_20261221-215347.txt）: コード 2f954d5（zip の sha256 b8df0f5f…）を A:\HairDeck\src に入れ、uv で Python 3.12 の .venv を作り、公式の windows.ps1（PyTorch 2.8 cu128）が通った。1 回目は Hugging Face のログインで止まった（見えない入力に何度も貼ってトークンが繋がった見込み）。2 回目は入力を * で見せ、長さと先頭を確かめてから環境変数で渡した。SAM 3・DINOv3 は Hugging Face で承認済み（302）で、download_weights と check_environment --assets が通った。workspace 8.4GB、SAM 3 と DINOv3 の LICENSE も取得した。サーバーは立てていない。
- Glimmer（results\task17_glimmer_20261221-222018.txt、task17_glimmer2_20261221-222553.txt）: 1 回目は 11434 に取得しようとして止まった（11434 の Ollama は動いていなかった。モデルは 11435 にある）。11435（Ollama 0.40.25）に muse-glimmer-1.5:30b を取得した。digest 3f2693b5ab12、17.9GB で、ライブラリのページの 30b-q4_K と同じ（ページの latest は f43e38a7abe8）。VRAM にはまだ載せておらず、頭の設定も変えていない。
- 試験Q1（results\task17_q1_20261221-222209.txt、B:\outputs\3d\q1_20261221-222209\、scripts\task17_q1.ps1）: animagine（seed 1001）で元の絵 1 枚（明るい茶髪、左だけのサイドポニーと赤いリボン、緑の目、白いブラウス、紺のスカート）を描き、Qwen-Image-Edit（Lightning 4 ステップ、cfg 1、shift 3.1）で体（T ポーズ）・髪なしの頭・髪の 4 方向と正面の顔を seed 1001 と 2002 で描いた。正面のあとの 3 方向は、正面の絵と元の絵の 2 枚を参照に渡した。26 枚すべて描け、1 枚 8〜17 秒、VRAM 最大 23.1〜24.0GB、全体 325 秒。
- 結果（人の目、一覧の絵）: 体の正面と後ろは 2 シードとも同じキャラで腕が水平、頭から足まで入って Y。髪なしの頭は髪がきれいに消え、顔・目の色・耳が元の絵と同じで Y。顔の絵（前髪を上げた正面）は Y。髪の正面は顔のないウィッグで Y。髪の左右は顔が描かれ、s2002 の後ろは襟が出て N。頭と髪の left と right が同じ向きに見え、左右の描き分けは未確認（一覧が小さい）。
- VRAM: Qwen-Image-Edit のあと /free を送った直後は 21,423 MiB、もう一度 /free を送って 10 秒待つと 1,430 MiB に戻った。
- 教訓: (1) PowerShell の関数名は既存の別名と重ねない（gv は Get-Variable で、関数より別名が先に呼ばれ、記録9 の 1 回目が最初の行で止まった）。(2) トークンなどの入力は、どの窓のどの場面で何回貼るか、画面にどう見えるかを先に伝える。入力は -AsSecureString で * を見せ、長さと先頭を確かめる。(3) Ollama は使う前に、どのポートで動いているかを確かめる（11434 は動いておらず、モデルは 11435）。(4) 大きいモデルは /free のあと手放すまで時間がかかる。次のモデルを載せる前に、待って VRAM を測り直す。(5) HairDeck は絵 1 枚から髪を作るので、髪の 4 方向を描く必要はない。
- 決め: TASKS の TASK-17 の「決め（2026-12-21 改）」のとおり。
- この記録で、未コミットだった scripts\task17_* もまとめてコミットした。書き込みは scripts\task17_write10.ps1。
'@
$DesignSecT = @'
## {VER} 追記（2026-12-21）司令塔の候補とパーツの絵（TASK-17）

- 司令塔（頭の LLM）の候補に Glimmer 1.5（Meta、Apache 2.0、30B、画像入力・ツール・思考、文脈 100 万）を足し、本命にする。Ollama 0.40.25 の公式ライブラリにあり、11435 に muse-glimmer-1.5:30b（Q4_K、17.9GB）を取得済み。Ollama の今のモデルはサブとして残す。R3 で同じ試験で比べて決める。GPU は切り替えて使う（ComfyUI と同時には使わない）。
- パーツの絵は Qwen-Image-Edit-2511 で描く（仮、試験Q1）。髪は HairDeck に絵 1 枚を渡して作る。3D 化に使う体の絵は正面・左・後ろ。
'@
$Handoff = @'
# HANDOFF-20261221 TASK-17 部品方式（AI で作る VRM）

この文書だけで続きを始められるように書く。添付: この文書、docs/STATUS.md、docs/TASKS.md、docs/DESIGN.md。詳しい経過は STATUS の 2026-12-19〜21 の節と、TASKS の TASK-17。

## 0. ゴール（必ず残す）

AI に指示するだけで、顔を含む見た目の幅も人の手なしで VRM を作り、自前のコンパニオンでデスクトップに表示する。動かし方もこちらが決める。作った VRM を他のアプリで使う想定はしない。表示に要るものを選んで作るのもこちらの仕事（ユーザー、2026-12-20）。

## 1. 守る決まり

- ComfyUI は標準ノードだけ使う（custom nodes は入れない）。標準でないものは A:\ の下に単独で入れる（SkinTokens、HairDeck）。
- モデルやソフトは承認カード（取得元・版・大きさ・sha256・ライセンス）を出し、ユーザーの承認のあとで入れる。版を固定し、_incoming で検査してから置く。
- C:\ に書かない。キャッシュと一時ファイルは環境変数で A:\ に向ける（既知の例外は TASKS の TASK-17 の前提 2026-12-17）。
- GPU は一度に 1 つ。LLM と ComfyUI は切り替えて使う（同時に使わない）。試験の前に 11435 の Ollama のモデルを keep_alive=0 で降ろし、ComfyUI に /free を送る。大きいモデルは手放すまで時間がかかるので、待って測り直す。
- 試験中、ユーザーは頭（コンパニオン）に話しかけない。
- 自分で立てるサーバーは 127.0.0.1 で待ち受ける。
- 合否は近写しを見た人の Y/N。機械の判定は変なものを落とす網で、通っても安全とは限らない。疑わしいものは合格にしない。合格にしたものも見直す（二重・三重の検査）。
- 作業は PowerShell のブロックで出し、ユーザーが貼る。出力は A:\workspace\results\ に保存し、ユーザーがそのファイルを添付する。キー入力（y、トークンなど）が要るときは、どの窓のどの場面で何回、画面にどう見えるかを先に伝える。
- PowerShell 5.1 の教訓: Invoke-RestMethod は JSON の配列を 1 つのまとまりで返す（ForEach-Object でばらす）。文字列の中の「$名前:」はドライブ付きの変数と読まれる（-f で組み立てる）。関数名を既存の別名（gv、gc、gi、ls など）と重ねない。
- 記録は区切りごとに書き、コミットして push する（TASKS の TASK-17 に結果・決め・次、STATUS の末尾に節）。書いたあとタスクの数が変わらないことと、テスト（python -m unittest discover -s companion\tests、場所 A:\workspace、400 本）を確かめ、通らなければ元に戻す。
- ユーザーへの説明は日本語で、平易な言葉で短く。ゴールと決まりは圧縮や引き継ぎで落とさない。

## 2. 場所

- リポジトリ: A:\workspace（GitHub aonohayunoofficial-cloud/companion-harness、master）
- ComfyUI 0.47.0: A:\ComfyUI\ComfyUI（http://127.0.0.1:8188、models は A:\ComfyUI\ComfyUI\models）
- Ollama 0.40.25: http://127.0.0.1:11435（モデルは A:\models\ollama。qwen3.8:27b、gemma4:26b、glm-4.7-flash、qwen3.6、muse-glimmer-1.5:30b）
- Blender 5.3.1: A:\Blender\blender-5.3.1-windows-x64\blender.exe
- SkinTokens（自動のボーンと重み）: A:\SkinTokens（.venv、_log）
- HairDeck（髪と揺れもの）: A:\HairDeck（src と src\.venv、workspace、_cache、_log。Blender 4.2 LTS は workspace の中）
- 出力: B:\outputs\3d\<名前>\。VRoid の見本は B:\outputs\3d\ref\vroid_sample.vrm（AvatarSample_A。改変禁止なので比べる見本だけに使う）

## 3. 今の状態（2026-12-21）

- 骨の工夫（補助ボーン、関節の置き直し、重みの後処理）は打ち切った。生成した形に毎回重みを付けると肩が崩れる。
- 方式を「素体と部品」に変えた: 体は骨と重みの入った素体を変形する、顔は素体の頭に AI が描いた顔の絵を貼る、髪・服・小物は部品ごとに作って素体から重みを写す、髪とスカートは揺れもの。順番はボーン（動く体）→美麗化。
- 入れたもの: Qwen-Image-Edit-2511（パーツの絵）、HairDeck（髪）、Glimmer 1.5（司令塔の候補）。
- 試験Q1: 体の正面と後ろ、髪なしの頭、顔の絵は描けた。左右の描き分けは未確認。

## 4. 次の一手

TASKS の TASK-17 の「次（改9）」のとおり。最初は (1) Q1 の左右の確認（B:\outputs\3d\q1_20261221-222209\s1001_head_left.png と s1001_head_right.png の顔の向き）と、(2) 試験H1（HairDeck で髪）。

## 5. 新しいチャットの始め方

この文書と STATUS・TASKS・DESIGN を添付して「HANDOFF-20261221 を読んで、§4 から」と頼む。AI が替わっても、区切りごとに記録をコミットさせる。
'@

Note "# TASK-17 記録10（ダウンロード、試験Q1、Glimmer、HANDOFF） $ts"
try {
  $head = (GitRun @('rev-parse', 'HEAD'))[0]
  Note "HEAD: $head"
  if ($head -ne $ExpectHead) { throw "T17: HEAD が想定 ($ExpectHead) と違う" }
  $st = GitRun @('status', '--porcelain')
  $bad = @($st | Where-Object { $_ -and $_ -notmatch '^\?\? scripts/task17_' })
  if ($bad.Count) { foreach ($x in $bad) { Note "   $x" }; throw 'T17: scripts/task17_* 以外の変更がある' }
  Note "未コミット（scripts/task17_*）: $(@($st | Where-Object { $_ }).Count) 件"
  if (Test-Path $HandoffPath) { throw 'T17: HANDOFF がもうある' }

  $T = ReadDoc 'docs\TASKS.md'; $S = ReadDoc 'docs\STATUS.md'; $D = ReadDoc 'docs\DESIGN.md'
  $docs = @($T, $S, $D)
  if (([string]::Join("`n", $T.Lines)).Contains('次（改9')) { throw 'T17: もう書いてある（TASKS に 次（改9 がある）' }

  $nTask0 = (FindLines $T '^### - \[[ x]\] TASK-\d+:' 0 -1).Count
  $h = FindLines $T '^### - \[[ x]\] TASK-17:' 0 -1
  if ($h.Count -ne 1) { throw "T17: TASK-17 の見出しが 1 つでない: $($h.Count)" }
  $h = $h[0]
  $nx = FindLines $T '^#{2,3} ' ($h + 1) -1
  $end = $T.Lines.Count - 1; if ($nx.Count) { $end = $nx[0] - 1 }
  $k = FindLines $T '^- 種類: design' ($h + 1) $end
  if ($k.Count -ne 1) { throw "T17: TASK-17 の「- 種類: design」が 1 つでない: $($k.Count)" }
  $T.Lines.InsertRange($k[0], $TasksIns)
  $nTask1 = (FindLines $T '^### - \[[ x]\] TASK-\d+:' 0 -1).Count
  if ($nTask1 -ne $nTask0) { throw "T17: タスクの数が変わった $nTask0 → $nTask1" }
  Note "SELFTEST OK tasks=$nTask1（TASKS +$($T.Lines.Count - $T.N0) 行）"

  if (([string]::Join("`n", $S.Lines)).Contains('試験Q1（パーツの描き分け）')) { throw 'T17: STATUS にもう節がある' }
  AppendSection $S $SecS
  Note "STATUS +$($S.Lines.Count - $S.N0) 行"

  $h8 = FindLines $D '^## 8\. ' 0 -1
  if ($h8.Count -ne 1) { throw 'T17: DESIGN の「## 8.」が 1 つでない' }
  $h8 = $h8[0]
  $n8 = FindLines $D '^## ' ($h8 + 1) -1
  $e8 = $D.Lines.Count - 1; if ($n8.Count) { $e8 = $n8[0] - 1 }
  $rows = FindLines $D '^\| v0\.\d+ \|' ($h8 + 1) $e8
  if ($rows.Count -eq 0) { throw 'T17: DESIGN の更新履歴の行が見つからない' }
  $vers = @()
  foreach ($i in (FindLines $D '^(\| v0\.\d+ \||## v0\.\d+ 追記)' 0 -1)) { $vers += [int]([regex]::Match($D.Lines[$i], 'v0\.(\d+)').Groups[1].Value) }
  $Ver = 'v0.' + (($vers | Measure-Object -Maximum).Maximum + 1)
  Note "DESIGN の版: $Ver"
  $D.Lines.Insert($rows[$rows.Count - 1] + 1, "| $Ver | 2026-12-21 | 司令塔の候補に Glimmer 1.5、パーツの絵は Qwen-Image-Edit-2511（TASK-17）を追記した |")
  AppendSection $D (SplitText ($DesignSecT.Replace('{VER}', $Ver)))
  Note "DESIGN +$($D.Lines.Count - $D.N0) 行"

  foreach ($d in $docs) { WriteDoc $d }
  [IO.File]::WriteAllText($HandoffPath, $Handoff, $utf8)
  $written = $true
  Note "HANDOFF: $HandoffRel（$(([IO.File]::ReadAllLines($HandoffPath, $utf8)).Count) 行）"

  $py = $null
  foreach ($c in @("$Root\.venv\Scripts\python.exe", "$Root\venv\Scripts\python.exe", "$Root\companion\.venv\Scripts\python.exe")) { if (-not $py -and (Test-Path $c)) { $py = $c } }
  if (-not $py) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
  if (-not $py) { throw 'T17: python が見つからない' }
  Note "python: $py"
  $env:PYTHONIOENCODING = 'utf-8'
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $tr = @(& $py -m unittest discover -s companion\tests 2>&1 | ForEach-Object { "$_" })
  $tc = $LASTEXITCODE; $ErrorActionPreference = $old
  [IO.File]::WriteAllLines((Join-Path $Root "results\task17_write10_tests_$ts.txt"), [string[]]$tr, $utf8)
  $ran = -1; foreach ($x in $tr) { if ($x -match '^Ran (\d+) test') { $ran = [int]$Matches[1] } }
  $ok = @($tr | Where-Object { $_ -match '^OK' }).Count -gt 0
  Note "テスト: Ran $ran tests、exit $tc、OK=$ok"
  if ($tc -ne 0 -or $ran -ne 400 -or -not $ok) { throw 'T17: テストが 400 本 OK にならない' }

  Note '== 差分'
  foreach ($x in (GitRun @('diff', '--stat'))) { Note "   $x" }
  if ($Self) {
    [IO.File]::WriteAllText($SelfPath, ('& {' + $Self.ToString() + '}'), (New-Object System.Text.UTF8Encoding($true)))
    Note "自分を保存: $SelfPath"
  }
  $ans = Read-Host 'docs 3 つと HANDOFF、scripts/task17_* をコミットして push する？ (y/n)'
  if ($ans -ne 'y') { throw 'T17: やめた（y 以外）' }

  $mf = Join-Path $Root "results\task17_write10_msg_$ts.txt"
  [IO.File]::WriteAllText($mf, "TASK-17: ダウンロード（Qwen-Image-Edit・HairDeck・Glimmer）と試験Q1 を記録、HANDOFF-20261221（部品方式）`n", $utf8)
  GitRun @('add', '--', 'docs/TASKS.md', 'docs/STATUS.md', 'docs/DESIGN.md', $HandoffGit, 'scripts/task17_*') | Out-Null
  GitRun @('commit', '-F', $mf) | Out-Null
  $committed = $true
  $new = (GitRun @('rev-parse', 'HEAD'))[0]
  Note "コミット: $new"
  foreach ($x in (GitRun @('push'))) { Note "   $x" }
  $up = (GitRun @('rev-parse', '@{u}'))[0]
  if ($up -ne $new) { throw "T17: push 後の GitHub が違う $up" }
  Note 'GitHub と一致'
  $left = @(GitRun @('status', '--porcelain') | Where-Object { $_ })
  Note "作業ツリー: $(if ($left.Count) { "$($left.Count) 件残り" } else { '空' })"
  Note '記録10 OK'
} catch {
  Note "止めた: $($_.Exception.Message)"
  if ($written -and -not $committed) { RestoreDocs }
} finally {
  New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
  [IO.File]::WriteAllLines($Out, $log, $utf8)
  Write-Host "保存: $Out"
}
}
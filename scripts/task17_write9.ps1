& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$Self = $MyInvocation.MyCommand.ScriptBlock
$ts   = Get-Date -Format 'yyyyMMdd-HHmmss'
$Root = 'A:\workspace'
Set-Location $Root
$Out  = Join-Path $Root "results\task17_write9_$ts.txt"
$ExpectHead = '968a17ca239438b3a884cb361172f14bbce7f4b4'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$log  = New-Object System.Collections.Generic.List[string]
$docs = @(); $written = $false; $committed = $false
$SelfPath = Join-Path $Root 'scripts\task17_write9.ps1'
function L([string]$s) { $log.Add($s); Write-Host $s }
function Gv([string[]]$a) {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $r = @(& git -c core.quotepath=false @a 2>&1 | ForEach-Object { "$_" })
  $c = $LASTEXITCODE; $ErrorActionPreference = $old
  if ($c -ne 0) { foreach ($x in $r) { L "   $x" }; throw "T17: git $($a -join ' ') が失敗 (exit $c)" }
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
function Restore() {
  foreach ($d in $docs) { [IO.File]::WriteAllBytes($d.Path, $d.Bytes) }
  if (Test-Path $SelfPath) { Remove-Item $SelfPath }
  L '  docs を元のバイト列に戻した'
}
function Find($d, [string]$pat, [int]$from, [int]$to) {
  if ($to -lt 0) { $to = $d.Lines.Count - 1 }
  $r = @(); for ($i = $from; $i -le $to; $i++) { if ($d.Lines[$i] -match $pat) { $r += $i } }
  return ,$r
}
function AppendSection($d, [string[]]$sec) {
  while ($d.Lines.Count -gt 0 -and $d.Lines[$d.Lines.Count - 1] -eq '') { $d.Lines.RemoveAt($d.Lines.Count - 1) }
  $d.Lines.Add(''); $d.Lines.AddRange($sec); $d.Lines.Add('')
}
function Split-Text([string]$s) { return ,[string[]]($s -split "`r?`n") }

# ---------- 書く中身 ----------
$GoalLine = '- ゴール（ユーザー、2026-12-20。判断の基準。圧縮や引き継ぎでも必ず残す）: AI に指示するだけで、顔を含む見た目の幅も人の手なしで VRM を作り、自前のコンパニオンでデスクトップに表示する。動かし方もこちらが決める（作った VRM を他のアプリで使う想定はしない。表示に要るものを選んで作るのもこちらの仕事）。'

$TasksIns = Split-Text @'
- 結果（試験5-1b〜5-1f、2026-12-20）: octree 512 の 10 体に SkinTokens でボーンを入れると、機械の検査で 9 体が合格した（a_s4004 は形をならして 4 万頂点にした 5-1d で初めて骨が入り、代わりに a_s5005 が 3 回とも失敗）。ただし腕を上げると肩がめり込む（人の目視）。肩を上腕と 1:2 で連動させても、休みの姿勢を T にしても、肩の補助ボーン（上腕の回転の半分を写す。VRM の Rotation Constraint にあたる）を足しても、肩は見本の VRoid に届かず、補助ボーンの効きは 0〜1.5 ポイント（b_s5005 2.8→2.1、a_s1001 15.6→15.0）。崩れの原因は骨の作りではなく重みと形。肩の数字（三角形のつぶれと伸び）は休みの姿勢と回す角度でほぼ決まり、見た目の良し悪しと連動しないので合否に使わない。脇の物差しは効いている。
- 決め（2026-12-21。決め（2026-12-20）の「VRoid の素体や顔を使う案は採らない」と、決め（2026-12-20 改2）の「ボーンと重みは毎回 SkinTokens で付ける」を置き換える）: 骨の工夫（補助ボーン、関節の置き直し、重みの後処理）は打ち切る。うまくいっている例（きゃらくる、Character Creator 5.2）はどれも、骨と重みを素体が持ち、AI は見た目を作り、部品を分けて作っている。これにならい、(1) 体は骨と重みの入った素体を体型に合わせて変形する（毎回重みを計算しない）、(2) 顔は素体の頭に AI が描いた顔の絵を貼り、輪郭は変形で合わせる（アニメの顔は絵でほぼ決まるので見た目の幅は保てる。動物の頭のような極端な頭は作れない。ケモミミは小物にする）、(3) 髪・服・小物は部品ごとに絵から 3D にして素体から重みを写し、髪とスカートは揺れもの（spring bone）にする。部品を分けないと動かしたときに破綻する（ユーザー）。順番はボーン（動く体）→美麗化のまま。絵のモデルは SDXL にこだわらず Qwen-Image-Edit-2511（Apache-2.0、ComfyUI 標準）にして、頭・髪・T ポーズの体の描き分けと顔の絵を任せる。MiniMax-H3-Image は VRAM 48GB が要るので採らない。髪は HairDeck（Apache-2.0、絵 1 枚から髪の板と揺れものの骨を作る）を第一候補にし、ComfyUI の custom nodes ではなく A:\HairDeck に単独で入れる（ComfyUI 用のノードは個人作で公式ではない）。SkinTokens は素体のない部品と比べるために残す。肩は上腕 2：肩 1 で連動させ、コンパニオン側の決まりにする（VRMC_node_constraint）。合否は人の Y/N を続ける。
- 次（改8、改7 を置き換え）: (1) ダウンロード: Qwen-Image-Edit-2511 の 4 ファイル（約 31GB、版と sha256 を固定）と HairDeck（コード 2f954d5、PyTorch 2.8 cu128、Blender 4.2 LTS と VRM Add-on は A:\HairDeck の中、SAM 3 と DINOv3 は利用申請のうえ取得）。(2) 素体を選ぶ（改変と再配布の条件が緩く、骨・重み・まばたきと口の形のキーがあるもの。AvatarSample_A は改変禁止なので使えない）。(3) 試験 Q1: Qwen-Image-Edit で 1 キャラの頭（髪なし）・髪・T ポーズの体を 4 方向に描き分ける（VRAM と時間も測る）。(4) 試験 H1: HairDeck で髪を作り、骨入りの GLB で受け取る（HairDeck の VRM 書き出しは VRM 0.x だけなので使わない）。(5) 素体の変形、顔の絵の貼り付け、部品の組み立て、VRM 1.0 の書き出し。(6) 最初の試験で合否の線を決める（絵・髪・体・顔・最終の 5 段。数字は見本と並べる目安で、最後は人の Y/N）。(7) paths.yaml に SkinTokens と HairDeck の行があるか確かめ、なければ足す（L1）。試験5-2（TRELLIS.2・Pixal3D）は服と小物の 3D 化の候補として後で比べる。順番が決まったら code タスクにする。
'@

$FwLine = '- 安全（2026-12-20、SkinTokens 試験2）: SkinTokens の bpy_server が 0.0.0.0 で待ち受けていて、Windows のファイアウォールの確認（メインのユーザーの PIN）が出た。127.0.0.1 に書き換え、残った受信の許可ルール 2 つ（python.exe、Public）は管理者の PowerShell で消した（AgentUser では Access is denied。消したあと 0 件を確認）。教訓: 自分で立てるサーバーは 127.0.0.1 で待ち受ける。'

$Sec1a = Split-Text @'
## 2026-12-20 TASK-17 試験5-1b〜5-1f（512 にボーン、肩）

- 日付: 2026-12-20
- 意図: octree 512 の形に SkinTokens でボーンを入れて合格が増えるか、腕を上げたときの肩のめり込みを直せるかを確かめる。
- 試験5-1b（results\task17_s51b_20261220-181539.txt）: 8 体は入力の欄がピロット5（octree 256）のまま測り直していた（task17_st4.ps1 は入力を 2 か所で読み、作り直しの側だけ 512 に替えていた）。512 で作り直した a_s2002 は 1 回目で合格し、脇の最大移動は 24 mm（256 では 68 mm）。a_s4004 は 3 回とも骨のつながりが型と違い、割り当てられなかった。人の目視で、腕を上げると肩がめり込む。試験4 の合格 6 体は「保留（肩）」にした。
- 試験5-1c（scripts\task17_s51c.ps1、task17_st_inspect3.py）: 10 体すべてを 512 から入れ直し、腕上げを肩 30 度＋上腕 60 度に分けた版と、肩の付け根 10 cm 以内の三角形の面積とつぶれの割合を測る項目を足した。機械の検査で 9 体が二次まで合格。a_s4004 は 4 回とも骨の並びが型と合わず、形の問題とした。わざと壊した体の検査は、元にした骨が 1 回目で失敗していた（b_s5005 の左手が体の外）ので、脇を壊す前に落ちて意味がなかった。SkinTokens が返す形は頂点が 143〜190 万で、入力（24〜31 万）より多い。
- 試験5-1d（results\task17_s51d_20261220-191647.txt、task17_s51d.ps1、task17_smooth.py、task17_st_inspect4.py、task17_helper_test.py）: 形をならして 4 万頂点にしてから入れた（1 体 17 秒。元の形とのずれは中央値 0.3〜0.4 mm、95% で 1.4〜2.3 mm）。a_s4004 に初めて骨が入り、a_s5005 は 3 回失敗して、合格は 9 体のまま。b_s2002 は元の形から最大 86 mm 削れた（絵では判別できず、未確認）。肩の崩れはならしても減らなかった（前へ水平 8.8→10.5）。返る形の頂点は入力のちょうど 6 倍で、重みは同じ、割れ目は 0 mm（割れ目の仮説は取り下げた）。見本の VRoid は T の休み（横へ水平で 0.0）、うちの体は A の休みで、崩れは回す角度でほぼ決まる。
- 試験5-1e（results\task17_s51e_20261220-220554.txt、task17_s51e.ps1、task17_st_inspect5.py）: 9 体を T ポーズにして測った。肩の崩れの中央値（下ろす／前へ水平／上 60 度／上 60 度・肩も）は、見本 5.6／5.8／3.8／1.9、A の休み 1.5／10.5／22.7／17.5、T の休み 13.3／9.2／4.5／3.4。上 60 度は見本並みになった。「下ろす」の 13.3 は、T の形からの離れを測っている物差しの都合の見込み（下ろすと A の形にほぼ戻るため）。
- 試験5-1f（results\task17_s51f_20261220-222456.txt、B:\outputs\3d\s51f_20261220-222456\shoulders_1.png・shoulders_2.png）: 上腕の付け根に補助ボーン（親は肩、Copy Rotation Local、影響 0.5）を足し、付け根から 10 cm 以内の上腕の重みを最大半分まで移した。補助ボーンは正しく動いた（10 体で 0.50 を確認）が、肩の崩れは 0〜1.5 ポイントしか減らなかった（b_s5005 2.8→2.1、a_s1001 15.6→15.0）。見本の VRoid は補助ボーンなしで、下ろす 5.0・前へ水平 6.6。
'@
$Sec1b = Split-Text @'
- 教訓: (1) 肩の数字は休みの姿勢と回す角度でほぼ決まるので、見本と同じ休みの姿勢・同じ角度で並べないと比べられない。合否には使わない。(2) 入力を差し替えるときは、スクリプトの中で入力を読む所をすべて探して替える（5-1b）。(3) わざと壊した体は、作り直しまで含めて合格した骨から作る（5-1c）。(4) 骨の工夫では重みと形の悪さは直らない（5-1f で撤退の線に達した）。
- 決め: 骨の工夫は打ち切る。TASKS の TASK-17 の「決め（2026-12-21）」へ。
- この記録で、未コミットだった scripts\task17_* もまとめてコミットした。書き込みは scripts\task17_write9.ps1。
'@
$Sec2 = Split-Text @'
## 2026-12-21 TASK-17 方針の見直し（素体と部品、絵と髪のモデル）

- 日付: 2026-12-20〜21
- ゴール（ユーザー、2026-12-20）: AI に指示するだけで、顔を含む見た目の幅も人の手なしで VRM を作り、自前のコンパニオンでデスクトップに表示する。動かし方もこちらが決める。TASKS の TASK-17 の先頭と DESIGN の追記にも書いた。
- 調べたこと（きゃらくる）: https://github.com/nanocle/Charakuru 。絵 1 枚から AI エージェントが VRM 1.0 まで作る。作例（DeepSeek-chan）は頭と体を分けて 4 方向の絵にし、Tripo で 3D にし、付属の素体から重みを写し、揺れものは別メッシュ、表情は部品の組み合わせで作る。Tripo は有料のクラウドで、ライセンスは他の製品への組み込みを禁じているので使わない。やり方だけ借りる。
- 調べたこと（Character Creator 5.2、Reallusion、2026-10）: AI の形を自社の素体の網目で包み直し（CC Wrap）、髪・服・小物を別に作って素体から重みを写す。有料で、生成はクラウドのクレジット。写実寄り。
- 調べたこと（Virmii）: 絵 1 枚から骨入りの VRM を作るクラウドのサービス。表情 13 種は書き出した VRM には入らない。
- 調べたこと（HairDeck）: https://github.com/hyz317/HairDeck 、Apache-2.0。絵 1 枚から髪の板と揺れものの骨を作り、GLB・骨入りの GLB・VRM（0.x だけ）で書き出す。Windows に公式対応（Python 3.12、PyTorch 2.8 cu128）。前処理に SAM 3（SAM License）と DINOv3（DINOv3 License）を使い、どちらも Hugging Face での利用申請が要る（ModelScope からも同じファイルを取れる）。ComfyUI 用のノード（visualbruno/ComfyUI-HairDeck）は個人作。
- 調べたこと（ほか）: StdGEN は絵 1 枚から体・服・髪を分けた 3D を作る研究。Qwen-Image-Edit-2511 は Apache-2.0 で ComfyUI 標準、カメラの角度を変えるテンプレートがある。MiniMax-H3-Image は VRAM 48GB が要る。AI と Blender を組み合わせる作例（Tripo、GPT、Blender MCP）が多く、ローカルの LLM だけで Blender を動かすと単純な作業止まりという報告がある。
- 分かったこと: うまくいっている例は、どれも骨と重みを素体が持ち、AI は見た目を作り、部品を分けて作る。ピロット4-x の重みの写しが効かなかったのは、写し元が生成した体の中の 1 体だったから（本物の素体からの写しはまだ試していない）。ローカルで指示だけで最後まで作れるものは見つからなかった。
- 承認（ユーザー、2026-12-21）: Qwen-Image-Edit-2511 の 4 ファイル（ComfyUI の models の diffusion_models・text_encoders・vae・loras）と、HairDeck 一式（A:\HairDeck。SAM 3・DINOv3・BiRefNet・Blender 4.2 LTS・VRM Add-on を含む）のダウンロード。新しく使う取得元は github.com、download.pytorch.org、pypi、download.blender.org、ModelScope（Hugging Face は既存）。SAM 3 は 12-21 に利用申請した。DINOv3 は前に承認された見込み。ダウンロードの結果は次の記録に書く。
- 決め: TASKS の TASK-17 の「決め（2026-12-21）」のとおり。
'@
$DesignRows = @(
  @{ Key = 'SkinTokens';      Row = '| SkinTokens（自動のボーンと重み、TASK-17） | `A:\SkinTokens\`（.venv と _log も中） |' },
  @{ Key = 'HairDeck';        Row = '| HairDeck（髪と揺れもの、TASK-17） | `A:\HairDeck\`（src、workspace、_cache、_log。Blender 4.2 LTS も workspace の中） |' },
  @{ Key = 'Qwen-Image-Edit'; Row = '| Qwen-Image-Edit-2511（TASK-17） | `A:\ComfyUI\ComfyUI\models\` の diffusion_models・text_encoders・vae・loras |' }
)
$DesignSecT = @'
## {VER} 追記（2026-12-21）AI で作る VRM の方針（TASK-17）

- ゴール（ユーザー、2026-12-20）: AI に指示するだけで、顔を含む見た目の幅も人の手なしで VRM を作り、自前のコンパニオンでデスクトップに表示する。動かし方もこちらが決める。作った VRM を他のアプリで使う想定はしない。
- 作り方: 骨・重み・まばたきと口の形のキーの入った素体を体型に合わせて変形して体にする。顔は素体の頭に AI が描いた顔の絵を貼る。髪・服・小物は部品ごとに絵から 3D にして素体から重みを写し、髪とスカートは揺れもの（spring bone）にする。順番はボーン（動く体）→美麗化。LLM が書くのはキャラの説明だけで、使うモデルの順番と固定のタグはコードが持つ。モデルは承認カード（取得元・版・大きさ・sha256・ライセンス）を通して入れ、VRAM に載せるのは一度に 1 つ。
- 表示: VRM 1.0 を自前のコンパニオンで表示する。肩は上腕 2：肩 1 で連動させ（VRMC_node_constraint の Rotation）、表示の側でこれを動かす（使う部品が対応しているかは選ぶときに確かめる）。表情は目と口の絵の切り替え（VRM 1.0 の表情のテクスチャ指定）を本命にする。
- 合否: プレビューの近写しを人が見て Y/N（BHV-079 と同じ）。数字は記録と目安にとどめる。
- 未決: 素体の選定（改変と再配布の条件が緩いもの）、HairDeck の髪を VRM 1.0 に組み込む方法、顔の絵の貼り方、SPEC-3D-001 案 v0.2 の直し（形の工程の差し替え、置き場所）、CHAR-004 の並行実験（AI 生成 VRM）の書き直し。
'@

L "# TASK-17 記録9（試験5-1b〜5-1f と方針の見直し） $ts"
try {
  $head = (Gv @('rev-parse', 'HEAD'))[0]
  L "HEAD: $head"
  if ($head -ne $ExpectHead) { throw "T17: HEAD が想定 ($ExpectHead) と違う" }
  $st = Gv @('status', '--porcelain')
  $bad = @($st | Where-Object { $_ -and $_ -notmatch '^\?\? scripts/task17_' })
  if ($bad.Count) { foreach ($x in $bad) { L "   $x" }; throw 'T17: scripts/task17_* 以外の変更がある' }
  L "未コミット（scripts/task17_*）: $(@($st | Where-Object { $_ }).Count) 件"

  $T = ReadDoc 'docs\TASKS.md'; $S = ReadDoc 'docs\STATUS.md'; $D = ReadDoc 'docs\DESIGN.md'
  $docs = @($T, $S, $D)
  if (([string]::Join("`n", $T.Lines)).Contains('決め（2026-12-21')) { throw 'T17: もう書いてある（TASKS に 決め（2026-12-21 がある）' }

  # TASKS
  $nTask0 = (Find $T '^### - \[[ x]\] TASK-\d+:' 0 -1).Count
  $h = Find $T '^### - \[[ x]\] TASK-17:' 0 -1
  if ($h.Count -ne 1) { throw "T17: TASK-17 の見出しが 1 つでない: $($h.Count)" }
  $h = $h[0]
  $nx = Find $T '^#{2,3} ' ($h + 1) -1
  $end = $T.Lines.Count - 1; if ($nx.Count) { $end = $nx[0] - 1 }
  $k = Find $T '^- 種類: design' ($h + 1) $end
  if ($k.Count -ne 1) { throw "T17: TASK-17 の「- 種類: design」が 1 つでない: $($k.Count)" }
  $T.Lines.InsertRange($k[0], $TasksIns)
  $T.Lines.Insert($h + 1, $GoalLine)
  $nTask1 = (Find $T '^### - \[[ x]\] TASK-\d+:' 0 -1).Count
  if ($nTask1 -ne $nTask0) { throw "T17: タスクの数が変わった $nTask0 → $nTask1" }
  if ((Find $T '^### - \[[ x]\] TASK-17:' 0 -1).Count -ne 1) { throw 'T17: 書いたあと TASK-17 の見出しが 1 つでない' }
  L "SELFTEST OK tasks=$nTask1（TASKS +$($T.Lines.Count - $T.N0) 行、TASK-17 は $($h + 1) 行目）"

  # STATUS
  $sAll = [string]::Join("`n", $S.Lines)
  if ($sAll.Contains('試験5-1b〜5-1f')) { throw 'T17: STATUS にもう節がある' }
  $sec1 = New-Object System.Collections.Generic.List[string]
  $sec1.AddRange($Sec1a)
  if (-not $sAll.Contains('0.0.0.0')) { $sec1.Add($FwLine); L 'STATUS: 0.0.0.0 の件が無かったので足す' } else { L 'STATUS: 0.0.0.0 の件は既にある' }
  $sec1.AddRange($Sec1b)
  AppendSection $S ([string[]]$sec1)
  AppendSection $S $Sec2
  L "STATUS +$($S.Lines.Count - $S.N0) 行"

  # DESIGN
  $h8 = Find $D '^## 8\. ' 0 -1
  if ($h8.Count -ne 1) { throw 'T17: DESIGN の「## 8.」が 1 つでない' }
  $h8 = $h8[0]
  $n8 = Find $D '^## ' ($h8 + 1) -1
  $e8 = $D.Lines.Count - 1; if ($n8.Count) { $e8 = $n8[0] - 1 }
  $rows = Find $D '^\| v0\.\d+ \|' ($h8 + 1) $e8
  if ($rows.Count -eq 0) { throw 'T17: DESIGN の更新履歴の行が見つからない' }
  $vers = @()
  foreach ($i in (Find $D '^(\| v0\.\d+ \||## v0\.\d+ 追記)' 0 -1)) { $vers += [int]([regex]::Match($D.Lines[$i], 'v0\.(\d+)').Groups[1].Value) }
  $Ver = 'v0.' + (($vers | Measure-Object -Maximum).Maximum + 1)
  L "DESIGN の版: $Ver"
  $D.Lines.Insert($rows[$rows.Count - 1] + 1, "| $Ver | 2026-12-21 | TASK-17 の方針（ゴール、素体と部品、表示の決まり、合否）を追記した。§4 に SkinTokens・HairDeck・Qwen-Image-Edit の置き場所 |")
  $h4 = Find $D '^## 4\. ' 0 -1
  if ($h4.Count -ne 1) { throw 'T17: DESIGN の「## 4.」が 1 つでない' }
  $h4 = $h4[0]
  $n4 = Find $D '^## ' ($h4 + 1) -1
  $p4 = Find $D '^\|' ($h4 + 1) ($n4[0] - 1)
  if ($p4.Count -eq 0) { throw 'T17: §4 の表が見つからない' }
  $li = $p4[$p4.Count - 1]
  if ($D.Lines[$li].Split('|').Count -ne 4) { throw "T17: §4 の最後の表が 2 列でない: $($D.Lines[$li])" }
  $sec4 = [string]::Join("`n", $D.Lines.GetRange($h4, $n4[0] - $h4))
  $add = @($DesignRows | Where-Object { -not $sec4.Contains($_.Key) } | ForEach-Object { $_.Row })
  if ($add.Count) { $D.Lines.InsertRange($li + 1, [string[]]$add) }
  L "DESIGN §4 に $($add.Count) 行（$($li + 2) 行目から）"
  AppendSection $D (Split-Text ($DesignSecT.Replace('{VER}', $Ver)))
  L "DESIGN +$($D.Lines.Count - $D.N0) 行"

  foreach ($d in $docs) { WriteDoc $d }
  $written = $true

  # テスト
  $py = $null
  foreach ($c in @("$Root\.venv\Scripts\python.exe", "$Root\venv\Scripts\python.exe", "$Root\companion\.venv\Scripts\python.exe")) { if (-not $py -and (Test-Path $c)) { $py = $c } }
  if (-not $py) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
  if (-not $py) { throw 'T17: python が見つからない' }
  L "python: $py"
  $env:PYTHONIOENCODING = 'utf-8'
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $tr = @(& $py -m unittest discover -s companion\tests 2>&1 | ForEach-Object { "$_" })
  $tc = $LASTEXITCODE; $ErrorActionPreference = $old
  [IO.File]::WriteAllLines((Join-Path $Root "results\task17_write9_tests_$ts.txt"), [string[]]$tr, $utf8)
  $ran = -1; foreach ($x in $tr) { if ($x -match '^Ran (\d+) test') { $ran = [int]$Matches[1] } }
  $ok = @($tr | Where-Object { $_ -match '^OK' }).Count -gt 0
  L "テスト: Ran $ran tests、exit $tc、OK=$ok"
  if ($tc -ne 0 -or $ran -ne 400 -or -not $ok) { throw 'T17: テストが 400 本 OK にならない' }

  L '== 差分'
  foreach ($x in (Gv @('diff', '--stat'))) { L "   $x" }
  if ($Self) {
    [IO.File]::WriteAllText($SelfPath, ('& {' + $Self.ToString() + '}'), (New-Object System.Text.UTF8Encoding($true)))
    L "自分を保存: $SelfPath"
  } else { L '自分を保存できなかった（続ける）' }
  $ans = Read-Host 'docs 3 つと scripts/task17_* をコミットして push する？ (y/n)'
  if ($ans -ne 'y') { throw 'T17: やめた（y 以外）' }

  $mf = Join-Path $Root "results\task17_write9_msg_$ts.txt"
  [IO.File]::WriteAllText($mf, "TASK-17: 試験5-1b〜5-1f と方針の見直しを記録（骨の工夫は打ち切り、素体と部品、Qwen-Image-Edit と HairDeck、ゴール）`n", $utf8)
  Gv @('add', '--', 'docs/TASKS.md', 'docs/STATUS.md', 'docs/DESIGN.md', 'scripts/task17_*') | Out-Null
  Gv @('commit', '-F', $mf) | Out-Null
  $committed = $true
  $new = (Gv @('rev-parse', 'HEAD'))[0]
  L "コミット: $new"
  foreach ($x in (Gv @('push'))) { L "   $x" }
  $up = (Gv @('rev-parse', '@{u}'))[0]
  if ($up -ne $new) { throw "T17: push 後の GitHub が違う $up" }
  L 'GitHub と一致'
  $left = @(Gv @('status', '--porcelain') | Where-Object { $_ })
  L "作業ツリー: $(if ($left.Count) { "$($left.Count) 件残り" } else { '空' })"
  L '記録9 OK'
} catch {
  L "止めた: $($_.Exception.Message)"
  if ($written -and -not $committed) { Restore }
} finally {
  New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
  [IO.File]::WriteAllLines($Out, $log, $utf8)
  Write-Host "保存: $Out"
}
}
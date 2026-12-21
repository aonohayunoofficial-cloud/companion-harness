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
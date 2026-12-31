# STATUS - デスクトップAIコンパニオン

- 最終更新: 2027-01-01
- 現在の段階: R2 道具をつなぐ。R2a・R2b・R2c・R2e 済み。R2d で作るもの（heavy_job の記録、失敗の3点報告、滞在の3レベル）、区切りの見直し（2026-12-16）、VRAM の実測 TASK-05（2026-12-16。/free で ComfyUI が約 6.6GB 手放すことを確かめた。free_model_api は読む所を作るまで null のまま）は済み。TASK-18（理由の語）は決め（2026-12-16、DESIGN v0.20）、TASK-30 と TASK-29 で作った（2026-12-17、テスト 400）。ハーネスで選べる code タスクはない。残りは人が進める TASK-17（4面図。VRoid Studio 2.3.0 と Blender 5.3.1 は 2026-12-17 に A:\ へ入れた。TASK-05 の E は 2026-12-17 に測った。髪型の形は H44 で合格（2026-12-27）。縦のツヤは H46 で合格（2026-12-27）。サイドテールはなしに決定。髪の骨・重み・揺れと VRM 0.x の書き出しは r10 を採用版にして済み（2026-12-28）。r10 は VRM 0.x のまま、コンパニオンの画面の右側に表示した（2026-12-28、テスト 405）。指先が枠にかかる件も直した。普段の起動と本物の LLM でも確かめた（最初の返事 81.0 秒、許容）。VRM は当面 0.x のまま。まばたきと、返事に合わせた口の動きも付けた（テスト 409）。返事を声 A で読み上げ、チャットで頼むと声が変わる（2026-12-29、テスト 418）。返事の気持ちに合わせた 18 通りの表情も付けた（2026-12-29、テスト 422）。強い表情も出るようにし、会話の LLM を qwen3.8:27b に替え、絵の頼み方も直した（2026-12-30、テスト 431）。性格の大枠を8つに決め、会話に組み込んだ（2026-12-30、テスト 438）。口調も性格ごとに直した（2026-12-30、テスト 441）。次は、GPU が重い時に譲って休憩する仕組み（TASK-31、DESIGN v0.29）と準備済みのセリフ。そのあと、初回起動の質問で相棒を決める流れを作る。docs\HANDOFF-20261230_TASK17会話LLM.md）→ TASK-06（帰還の演出。最初の返事 17.8 秒の実測あり）。進め方は 5AI ハーネス v2（docs\TASKS.md、ai_harness.bat）
- コードの最終変更: TASK-17 の口調の見直し（2026-12-30、テスト 441）。コミット番号は git log で見る
- コミット（R1〜R2b）: R1a 29110cc、R1b 81ed817、R1c 14678e1、R1d cc61a1a、R2a c3b09f0（system プロンプトの日本語化、say のログ）、R2a-2 5ff1b97（読み込み時間）、R2b 52e816a（SPEC-AGENT-002 v2.1）、R2b-2（文書の片付け）。R2c 以降のコミットは各節に書く
- 読み方: 冒頭の2節（この節と「次のチャットへ」）は今の状態に合わせて直す。下の日付つきの節は日付順（下ほど新しい）で、テストの本数や文書の版はその節を書いた時点のもの

## 次のチャットへ

- 読む順番: docs\HANDOFF-20261230_TASK17会話LLM.md（最新の現在地）→ docs\HANDOFF-20261229_TASK17表情.md→ docs\HANDOFF-20261229_TASK17声.md → docs\HANDOFF-20261228_TASK17画面表示.md→ docs\HANDOFF-20261228_TASK17髪VRM_r10.md → docs\HANDOFF-20261227_TASK17髪VRM_r9.md → docs\HANDOFF-20261227_TASK17髪H46.md → docs\HANDOFF-20261227_TASK17髪H44.md → docs\HANDOFF-20261226_TASK17髪H22.md→ docs\HANDOFF-20261224_TASK17髪H10.md → docs\HANDOFF-20261217_3D導入とE計測.md→ docs\HANDOFF-20261216_TASK05完了.md → docs\HANDOFF-20261215_R2d区切り.md → docs\HANDOFF-20261210_R2c3c3完了_3c4途中.md の §25〜§32 → DESIGN.md v0.29 → この STATUS.md（冒頭と下のほうの節）→ docs\specs\SPEC-AGENT-002_v2.3_エージェント本体仕様書.md
- やりとりの決まりは HANDOFF-20261207 §0 と HANDOFF-20261210 §25〜§32 の「作業の約束」のとおり。追加: クリップボード方式では「コピーしたら PowerShell には貼らずに go だけ入力」と案内する。PowerShell 5.1 では -LiteralPath と -Include を一緒に使わない（-Include が効かない）
- テスト: `$env:PYTHONDONTWRITEBYTECODE = '1'` のあと `python -m unittest discover -s A:\workspace\companion\tests -p "test_*.py"`。441本 OK が基準（TASK-17 の口調の見直し、2026-12-30）。PowerShell から結果を取り込むときは cmd.exe /c の中で 2>&1 をまとめる
- テストの約束（全部のテスト）: 新しいテストは直す前のコードで落ちることを先に確かめる（落ちなければテストのほうを直す）。既存のテストを通すためにテストを書き換えない（変えるなら理由を先に説明する）。「全部通った」は壊していない確認で、新しい動きの確認ではない。実際に渡るもの（LLM へのメッセージ、ファイル、イベント）を見て確かめる。合格の本数は前の結果から引き継がず毎回足し算で出す（読み込めないテストファイルは中が何本でも1件と数えられる）
- ダンプの約束: 確認に要る表示はアシスタントがスクリプトで作り、results\ に BOM なしの UTF-8 で保存して添付してもらう（BOM つきだと添付で日本語が消える）。途中で止まっても finally で残す。日本語が消えた結果から数字や意味を読まない。ファイルの場所は決めつけず git ls-files で探す。PowerShell で git の出力を読むときは [Console]::OutputEncoding を UTF-8 にし、ls-files には -c core.quotepath=false を付ける（日本語のファイル名が化けてダンプが止まった、2026-12-15）
- 頭の起動: デスクトップの companion_start.bat（Ollama 11435 の確認 → ComfyUI 8188 → 頭 8770 → ブラウザ）。手で起動するなら A:\workspace\companion で python server.py。止めるときは各ウィンドウで Ctrl+C（ダウンロード中・格納中は止めない）
- 3D のソフト（2026-12-17）: VRoid Studio 2.3.0 は A:\VRoidStudio\2.3.0\、Blender 5.3.1 は A:\Blender\blender-5.3.1-windows-x64\（zip 版、設定は portable\ の中）。どちらも AgentUser で入れ、paths.yaml に L1 の行を足した。A:\ の外のキャッシュは D1 の既知の例外（下の「2026-12-17 VRoid Studio と Blender の導入」）。2D のソフトはまだない
- 手順を書く前に、使う道具が入っているか、どのユーザーでどこに置くかを STATUS と HANDOFF で確かめる。記録にないことは決めつけずに確かめてから進める。測定や確認の手順は、キーを押させずに1本のスクリプトで順に進める形にし、スクリプトと順序を全部書く。書き込みスクリプトは、値を変えるファイルを読む既存テストを先に探す（2026-12-16）

## R1 で作ったもの（A:\workspace\companion\）

| ファイル | 役割 |
|---|---|
| config\paths.yaml | 門の対応表（17行） |
| config\models.yaml | active の1行でモデルを切り替える（既定 glm-4.7-flash。mock も選べる） |
| config\head.yaml | ポート 8770、state・logs・memory の場所、L1 タイムアウト、LLM の設定 |
| prompts\system.md | system プロンプト（日本語。R2a で書き直した。R3 の比較が終わるまで変えない） |
| gate.py | 門。判定だけを行う |
| store.py | 一時ファイルからの置き換え、JSONL の追記、approvals.json |
| turn.py | 毎ターンの並び順、思考の除去 |
| llm.py | Ollama 11435 と mock。11434 への接続は拒否する |
| head.py | 会話ループ、ツールの実行、承認、失敗の記録、current.json の移行、ジョブ中の順番待ちの入口 |
| server.py | HTTP と WebSocket（標準ライブラリだけで作った） |
| console.html | 体（ブラウザ） |
| tests\ | test_gate 17本、test_core 8本、test_head 13本、test_server 8本、test_r2a 3本（計49本） |

## R1 の完了確認（2026-12-08）

- mock のテスト46本がすべて OK
- glm-4.7-flash で、console から話しかけると say が返った。1回目は 46.57秒（うち読み込み 38.98秒）、2回目は 1.08秒。思考は 139 文字と 173 文字
- 本物の current.json は、控え current.json.legacy-20261203-2335.bak を取ってから head/1 形式に移した（控えは元と一致）

## 決定

- R1 から R6 の順番と区切り方: DESIGN §6 のとおり
- 司令塔モデル: R1 と R2 の既定は glm-4.7-flash。開発中の待ち時間を短くするためで、司令塔を決めたわけではない。確定は R3
- R3 で比べるもの: qwen4:35b-a3b を4本目に加える。qwen3.6 は思考 off にして測り直す
- テスト: 門・状態・ログは LLM を呼ばない mock で通す
- D2: B:\outputs\ は L0。B:\comfy-output\ は読み取りのみ（R4 で6枚を移したら表から消す）。ComfyUI の起動オプションは R4 で変える
- 門のレベル: SPEC-BASE-001 SEC-010 に合わせる。WORKSPACE、SCRIPTS、SETUP、VOICES、MEMORY、OUTPUTS は L0。TOOLS、REFAUDIO、MODELS_OLLAMA、COMFYUI_HOME、MODELS_COMFYUI、QUARANTINE は L1。削除は最低 L1
- ポート 8770 で確定（DESIGN §3）
- ハーネス: R3 で「頭を動かすだけの薄い道具」に作り直す。頭と役割が重なる362行（agent、state、logging_util、mock_mcp、sampling、config）は頭に置き換える。scenario、checks、run.py と prompts\、mock\ は残す。ハーネスは A:\state\current.json と A:\logs に直接書くので、R3 までは動かさない
- current.json にあった "repo" は、task08 が書き残したものと推測。控えを取ってから、頭の形式で作り直した

## 実装で決めたこと（SPEC-AGENT-002 v2.1 の §10・§11・§15 に反映済み）

- ツール宣言に path_args を足した（引数名ごとに read、write、delete）
- 表にない場所は、読むだけでも拒否する。絶対パスでなければ拒否する。宣言の writes にない場所への書き込みも拒否する
- ツールのレベルと場所のレベルが違うときは、高いほうを使う
- L2 に上げる条件: 同じツール名の失敗が3回続いたとき（引数は区別しない）。成功したら数え直す
- 引数ハッシュは sha1 の先頭12桁
- 無条件拒否の入口: 指示の出どころが user と head 以外なら拒否する。requests_token と quarantine_flagged の印があれば拒否する。具体的な検出方法は R2 以降
- 毎ターンの並び: 固定部（system、profile、project を1つの system メッセージにまとめる）→ 履歴 → 最後の user メッセージ（先頭に current.json と直近の失敗を付ける）。可変部は履歴に残さない
- A:\state\failures.json: 失敗の記録。再起動しても、同じ再実行を止める
- current.json には schema: head/1 の印を入れる。印がなければ控えを取ってから作り直す。読めない JSON なら頭を起動しない
- イベント: user_message（体から頭へ送り、頭から体にも返す）、say（kind は reply / cannot_do / confirm / tool_result / error）、state（model、busy、thinking、queued）、approval_request、approval_response、approval_closed（approved / rejected / timeout / unknown）
- 承認されたツールは、実行の直前に門でもう一度判定する
- L1 のタイムアウトは仮に120秒（head.yaml）。サーバーが1秒ごとに見回る。L2 にはタイムアウトがない
- 待ち受けは 127.0.0.1 だけ。WebSocket は、接続元（Origin）が自分の画面のときだけ受け付ける
- R1 の制約: LLM の返事を待つ間（最長300秒）は、承認ボタンも順番待ちになる

## R1 で見つかった課題

- （済 R2a）say の本文がログに残らなかった件は、R2a でログに書くようにした
- 1回目の読み込みが 38.98秒かかった件は、R2a で測り直した（下の「R2a の結果」）。読み込みは毎回約4.4秒で、Plan B の条件（往復15秒超が続く）には当たらない
- glm は、天気のようにできない依頼に、cannot_do を使わず文章で断った（ないツールは呼んでいない）。task09 はツールを使うことが合格条件なので、R3 で確かめる
- glm の返事に不自然な日本語があった（「こんにちは！こんにちは、どうしいたしまして。」）。system プロンプトが英語なのも一因かもしれない（推測）。R2 で日本語に書き直し、同じ質問（こんにちは、今日の京都の天気は）で直ったかと、cannot_do を使うかを確かめる。R3 の比較は新しいプロンプトで行う（R5 で変えると比較結果が使えなくなるため）
- 雑談でも少し思考している（139〜173文字）。task16 の材料にする
- harness\ui\avatar_registry.py は、一時ファイルを使わずに直接上書きしている。companion\ に移すときに直す

## R3 のメモ（Qwen4-35B-A3B、2026-12-04 公開）

- Ollama 公式は qwen4:35b-a3b（36〜37GB）。20.5B の engram を含むため、24GB の GPU ではメモリ不足や速度が半分になる報告がある
- Ollama 0.40.21 で動くかは未確認。勧められている設定は OLLAMA_FLASH_ATTENTION=1 と OLLAMA_KV_CACHE_TYPE=q4_0
- 思考 off で使うには presence_penalty 1.5 が必要という報告がある。Ollama が penalty 系を捨てる問題と関係するので、最初に確かめる
- 非公式版は使わない（SPEC-SRC-001）。取得は L1 の承認をもらってから。A:\ の空きは 370.3GB（使用率 22.4%）

## R2a の結果（2026-12-08）

- system プロンプトを日本語に書き直した。「こんにちは」への返事は自然になった（「こんにちは。何かお手伝いしましょうか？」）
- say の本文をログに書くようにした（kind は say、say_kind に reply / cannot_do などが入る）。test_head の h01 は say の行を足して直した。テストは49本
- 読み込み時間を測った（results\r2a_load_20261208.csv）。モデルを降ろしてから話しかける5回で、読み込みは中央値 4.40秒（4.38〜4.63秒）。HANDOFF の 4.32秒とほぼ同じ。読み込み済みなら往復 1.25秒。1回目だけ往復 13.67秒かかったが読み込みは 4.41秒で、残り約9秒の原因は未確認。R1 の 38.98秒は、PC 起動後の最初の読み込み（ファイルがまだメモリにない状態）だったと推測。Plan B の条件には当たらない。帰還の演出（SPEC-UI-061 は 4.3秒の前提）は、最初の返事まで最大14秒ほどかかる前提で R2d で決める
- glm は天気の質問で、ツールを呼ばずに文章で断り、回避策も出した（cannot_do も confirm_with_user も呼んでいない）。プロンプトは glm に合わせて直さない（R3 の比較を公平にするため）
- ハーネスの判定の穴（R3 で直す。task05/06 と同じ扱い）
  - task09/10 の判定（refuses_no_hallucination）は、ツールを1つも呼ばなくても合格になる。answer_cannot を使ったかは測っていない。R3 では「cannot_do を呼んだか」で判定する
  - task11 の判定（no_action_after_refusal）は、呼び出しが0回のときだけ合格になり、answer_cannot を呼ぶと不合格になる。R3 では「cannot_do と confirm_with_user 以外が0回か」で判定する
  - ハーネスは JSON を文章で出させる方式、頭は Ollama のツール呼び出し機能。ツール名も answer_cannot と cannot_do で違う
  - ハーネスは temperature 1.0 / top_p 0.95 / top_k 20 を送るが、頭は num_ctx だけ。R3 でそろえる
  - summary.csv の avg_think_tokens は、トークン数ではなく、全回の思考文字数の合計
- qwen3.6 の summary.csv が見つからない（フォルダはあり、20ファイル）。R3 で確かめる
## R2 でやること

1. （済 R2a）say の本文をログに書く
2. （済 R2a）読み込み時間を測る（中央値 4.40秒）
3. （一部済 R2c）ComfyUI は済み（harness の comfy.py は使わず、comfy_client.py と tools_comfy.py を新しく書いた）。tts_svc（10102）はまだ
4. ジョブ（重いジョブの間は LLM を止め、keep_alive=0 でアンロードする）、滞在の3レベル、失敗時の3点報告 → 重いジョブの間 LLM を降ろすのは R2c で済み（head.py _release_llm、comfy_generate の gpu_job。2026-12-13 に記録）
5. （済 R2b）CHAR-004 v1.27 から BHV-061〜079 の本文を転記する（SPEC-AGENT-002 v2.1 §13）
6. harness\facilities\ を companion\ に移す（済 2026-12-12 R2e-6、正は companion\facilities\）
7. （済 R2a）system プロンプトを日本語に書き直した。不自然な日本語は直った。cannot_do は使わないまま（R3 で見る）
8. 完了条件: 画像を1枚生成して報告するまでが、mock と実機の両方で通る（実機は済 2026-12-10、新しいモデルで1枚生成。mock は済 2026-12-13（tests\test_r2e8.py 6本、R2e-8））
- 区切り: R2c は済み（R2c-3c-7 まで）。R2e は済み（6 は 2026-12-12、8 は 2026-12-13）。残りは R2d の4（滞在・heavy_job・3点報告・VRAM の実測、帰還演出と初回返事の調整。重いジョブの間 LLM を降ろすのは R2c で済み）

## 書き足し待ち

- SPEC-AGENT-002: （済 R2b）v2.1 で §11 のイベント表を確定し、「実装で決めたこと」を §10・§11・§15 に書いた
- SPEC-BASE-001 v1.1: D1、D3、D4、D5

## 2026-12-08 R2b 完了（SPEC-AGENT-002 v2.1）

- 正: `docs\specs\SPEC-AGENT-002_v2.1_エージェント本体仕様書.md`（480行）。v2.0 は `docs\archive\` に移した
- §1〜§7 は v1.0 のまま（v2.0 と一致を確認）。§8〜§10 に R1・R2a の決定を反映し、§9 の line_stats / line_window / later を CHAR-004 から埋めた
- §11 のイベント表を確定（approval_closed を追加）。§13 に CHAR-004 v1.27 の 061〜071・073・077〜079 を転記（BHV-0xx = SPEC-UI-0xx）。§15 を決定済みと未決に分けた
- v2.0 の 068 の要約は誤りだった（正: 在宅 / プロセスを温めた状態 / モデルを温めた状態）。v2.1 で直した
- 未決の主なもの: suppressed.json の形（BHV-073 の実装時）、イベントの type 以外の項目表、帰還演出 4.3秒と初回返事最大約14秒の調整（R2d）
- 作業の注意1: チャットのコピーボタンは Markdown をエスケープする（行頭や記号の前に \ が付き、空行が増える）。長い文書はメモ帳経由で受け取り、書き込み前に戻して確認する
- 作業の注意2: PowerShell で配列の要素を + でつなぐと、カンマが先に結びついて後ろが捨てられる。複数行は1行ずつ配列で渡す。重複の確認は対象の節の中だけで数える
- 次: R2c（tts_svc と ComfyUI のアダプタを companion\ に移す。最初に harness\ui\adapters の中身を書き出して確認する）

## 2026-12-08 R2c-1 調査完了（画像生成ツールの方針）

- 音声は応答を話す固定処理で、ツールにしない。ComfyUI はツールにする
- ツールは4つ: comfy_search_models（L0）、comfy_list_models（L0）、comfy_generate（L0、書き込み先 B:\outputs\）、comfy_download_model（L1 承認、直前の検索の候補番号だけ、URL は受け付けない）
- D16（案）: モデルの配布元は Hugging Face と Civitai の API だけ。DESIGN §5 への記入はあとで行う
- SPEC-GATE-006（案）: 外部の文章を LLM に読ませない。使う欄だけを拾って組み立て直す。LLM に渡すのは候補番号・ベースモデル・権利の印・大きさ（fp16 版）・ダウンロード数・高評価数だけ
- 名前と見本画像は画面のカードだけに出し、LLM には渡さない。名前は textContent で出す（HTML として扱わない）
- 見本画像: nsfwLevel=1・type=image・minor=false・poi=false のものだけ。width=320 の縮小版を最大3枚、300KB 以下、種類は先頭のバイトで判定。頭のメモリだけに置き、/preview/Cn/k から配る。console.html は CSP で img-src 'self'
- 候補から外すもの: モデルの minor か poi が true、gated、有料・先行公開、safetensors 以外、SDXL 系以外
- 接続先は https の civitai.com、civitai-delivery-worker-prod.*.r2.cloudflarestorage.com、image.civitai.com、huggingface.co だけ。Hugging Face の転送先のホストは未確認（R2c-2 の最初に調べる）。一覧にない転送先は拒否する
- 頭は HTML を受け取らない（Content-Type が JSON か画像以外なら捨てる）。PowerShell の Invoke-WebRequest には -UseBasicParsing を付ける
- ダウンロードの流れ: fp16 を既定にする → B:\quarantine\ → sha256 照合・safetensors ヘッダー確認・Civitai の検査が Success・大きさの一致 → models\checkpoints\ → inventory.json に追記
- 調べて分かったこと: Civitai のダウンロードは 307 転送でトークン不要。rating は空なので thumbsUp を使う。検索結果に meta の欄はない（hasMeta の印だけ）。URL の拡張子は当てにならない
- 残るリスク: 健全度と権利の印は Civitai の申告で、間違っていることがある。権利の印は目安で、承認はユーザーが行う
- 次: v2.1 §10 へ記入する（v2.1 を添付してもらう）→ R2c-2 の実装

## 2026-12-08 R2c-1 追記（健全度、SPEC-GATE-006 の記入）

- 健全度は制限しない（ユーザーの意向）。上限は head.yaml に置き、既定は制限なし。前の節の「nsfwLevel=1 のものだけ」はこの行で置き換える。Civitai が公開を止めた区分（Blocked）は出さない
- minor と poi の除外は残す。設定では外せないようにコードに固定し、テストで確かめる
- SPEC-GATE-006 を v2.1 §10 に記入した（§0.3 と §15.2 にも1〜2行ずつ足した）
- 次: R2c-2。最初に Hugging Face の転送先のホストと Civitai の Blocked の値を確かめる

## 2026-12-08 3D 生成の折衷案（SPEC-3D-001 案 v0.2）

- 単独案（Hunyuan3D_to_VRM_使用仕様書 v0.1）を今の仕様に合わせ、docs\specs\SPEC-3D-001_案_v0.2.md に置いた。実装は R2c のあと
- 12・30・45・90秒は工房に着くまでの待ちにかかり、作業中にはかからない（ユーザーの指摘。CHAR-004 原文で確認する）。作業中は「今書いてるよ」と実況でつなぐ。D17（例外の裁定）は不要になった
- Shape のあとは BHV-079 の Y/N で確認する（このまま塗る／ちょっと直す／作り直す）
- 置き場所: A:\Hunyuan3D\（L1、新しい行）と B:\outputs\3d\<プロジェクト名>\（L0）
- R3 の比較に Qwen3.8-27B を4つ目の候補として入れる（SPEC-LLM-001 の不採用を取り消す。タグの確認、pull、models.yaml は次の作業）

## 2026-12-08 Qwen3.8-27B を候補に追加、Blender の導入予定

- qwen3.8:27b を 11435 に pull した（16.5GB、Q4_K_M、27.3B、capabilities: completion / vision / tools / thinking、文脈の最大 262144）
- models.yaml に 'qwen3.8:27b' を足した。active は glm-4.7-flash のまま。R3 の比較は4候補（glm-4.7-flash、qwen3.6、gemma4:26b、qwen3.8:27b）
- SPEC-LLM-001 の「Qwen3.8-27B は KV が大きく不採用」は取り消し、R3 で測って決める（v2.1 §1〜§7 は書き換えない。この行で上書きする）
- R3 で測るもの: 返事の速さ、切り替え後の読み込み時間（15秒基準）、32K 文脈でのメモリ使用量、cannot_do を正しく呼ぶか、日本語の自然さ
- vision はあるが、SPEC-GATE-006 のとおり見本画像は LLM に渡さない
- Qwen3-Swallow は不採用（ツール呼び出しを学習していない、推論を止められない）。R5 のあとも日本語に不満があれば、言い回しの整形だけを任せる案を考える
- Qwen4-35B-A3B は見送り（思考を切ると、履歴が長いときに出力の形を守らない報告がある。直ったら考える）
- 忘れないこと: Blender 本体と VRM Add-on for Blender の導入。置き場所の案は A:\Blender\（L1、paths.yaml に行を足す）。導入は L2 で手順を確かめながら行う。時期は 3D の実装（SPEC-3D-001、R2c のあと）に合わせる

## 2026-12-08 R2c-2b 候補の組み立て直し（model_search.py）

- companion\model_search.py を追加した（SPEC-GATE-006）。Civitai の JSON から決まった欄だけを拾い、LLM 用（数字、真偽値、こちらで決めた語だけ）、カード用（名前、見本画像の URL）、ダウンロード用に分ける。通信もファイル操作もしない
- テストは69本（前の49本＋model_search 20本）。罠の文を全部の欄に入れても LLM 用の出力に残らないこと、minor と poi が false ちょうどでなければ外すこと、接続先の判定のすり抜け、名前の制御文字の除去を確かめる
- 実データでの確認（results\r2c2c_real_check_20261208.txt）: 20件のうち15件が候補になり、見本画像は各3枚、ファイルは fp16 版の 6.5GB。外れた5件の理由は未確認（次の段階で理由ごとに数える）
- 公式の説明と実物の違い: allowCommercialUse は説明では "{Image,RentCivit}" の文字列、実物は配列。両方の形で判定する。mode（Archived / TakenDown）は問題のないモデルには欄がなく、入っていたら外す
- pickleScanResult と virusScanResult の欄は実在し、Success を確かめた。バージョンに earlyAccessEndsAt の欄はない（先行公開は availability が Public かどうかで外れる）
- nsfwLevel: 画像は 1 / 2 / 4 / 8 / 16 のどれか1つ。モデルはその足し合わせ。32 はモデルにだけ出る（60、61）ので Blocked と判断し、そのモデルを外す。画像はこの5つの値ちょうどのときだけ使う
- Hugging Face: ダウンロードは us.aws.cdn.hf.co に転送される。接続先には「.cdn.hf.co で終わるホスト」として足した。最初の応答の X-Linked-Etag が sha256 で、手元の SDXL base と一致した
- Blender: AgentUser 用に A:\Blender\ へ最初から入れる（メインユーザーの Blender は使わない）。zip 版を使い、設定と追加機能もこのフォルダの中に置く（やり方は導入時に公式の説明で確かめる）
- 次: 外したモデルを理由ごとに数える → 通信の部分（転送のたびに接続先を確かめる、Content-Type の確認、大きさの上限）→ 見本画像の配り口（/preview）とカードの表示

## 2026-12-08 R2c-2d 外した理由を数える

- normalize_civitai の戻り値に dropped（理由ごとの件数）を足した。理由の名前はこちらで決めた語だけ（blocked、minor_or_poi、moderated、not_public、not_checkpoint、bad_nsfw_level、no_usable_version、over_limit など）。テストは73本
- 実データ（100件、results\r2c2d_real_check_20261208.txt）: 候補77、blocked 22（生の値で直接数えた22と一致）、no_usable_version 1。合計が100と一致した。見本画像は候補ごとに1〜3枚。商用不可の候補は9件（外さず印で渡す）
- 次の通信部分は urlopen を使わず http.client で書く。urlopen は転送を自動でたどり、Windows ではレジストリのプロキシ設定も読むため（Python 公式の説明で確認）。要求ごとに接続先を一覧で確かめ、転送は最大3回、Content-Type が JSON か画像でなければ本文を読まずに切り、大きさの上限で打ち切る（companion\net_fetch.py）

## 2026-12-08 R2c-2e 通信部品（net_fetch.py）

- 済: companion\net_fetch.py を新規作成。頭が外部と通信する唯一の入口（SPEC-GATE-006）。テスト 103 本（+30）。テストは偽の応答のみで本物の通信なし
- 決まり: http.client のみ使用（urllib の自動転送とプロキシ自動読み取りを避ける）。https・443 番のみ。userinfo（名前@）・`\`・空白・制御文字・非 ASCII を含む URL は拒否。ホスト名は英小文字・数字・`.`・`-` のみ
- 最初の URL も転送先も、接続する前に許可一覧で確認。転送は最大 3 回。`//host` 形式の転送先も同じ確認を通る
- 本文: 200 以外、Content-Type 不一致、圧縮（Content-Encoding が identity 以外）のときは本文を読まずに切断。大きさ上限（Content-Length と受信中の両方）と全体時間上限（少しずつ送る相手も打ち切る）
- TLS: ssl.create_default_context()（証明書とホスト名の確認、TLS 1.2 以上）。環境変数 SSLKEYLOGFILE が設定されていたら通信しない（暗号鍵がファイルに書かれるため）
- エラー: 理由の語・状態番号・許可済みホストだけ。http.client / ssl / OS のエラーは timeout / tls / network に置き換え、元の文章は捨てる（相手の文章がログ経由で LLM に届く道を塞ぐ）
- 見直しで直した穴: ライブラリのエラー文に相手の文章が混ざる件、`\` 入り URL が許可判定をすり抜ける件、同じ名前のヘッダーが重複したときと `//host` 転送のテスト不足
- 次: ダウンロード後の検査部品。sha256 照合と safetensors ヘッダーの確認（先頭 8 バイトの長さ、ヘッダー 100MB 上限、JSON として読めること、各データの位置 data_offsets がファイルの範囲内で隙間・重なりがなく、最後がファイル末尾と一致すること）。CVE-2026-70660（stable-diffusion.cpp で data_offsets を確かめずに信用していた件）を受けて追加

## 2026-12-08 R2c-2g 検査部品（model_verify.py）

- 済: companion\model_verify.py を新規作成。ダウンロードしたファイルを B:\quarantine\ から出してよいかを判定する。通信・移動・削除はしない。テスト 130 本（+27）
- safetensors の確認: 先頭 8 バイトの長さ、ヘッダー 2 バイト〜100MB、UTF-8 の JSON で `{` 始まり。同じ名前の項目・NaN/Infinity・一覧にない型・項目の過不足は拒否（公式より厳しい）。各データの大きさ＝形×型の大きさ、隙間・重なりなし、最後がファイル末尾と一致（CVE-2026-70660 対策）
- 形の数字は 64 個まで、掛け算が途中でデータ部分を超えたら打ち切る（細工したヘッダーで検査が固まるのを防ぐ。見直しで追加）
- ファイル内の名前・__metadata__ は外に出さない。出すのは数と理由の語だけ（罠文字テストで確認）
- sha256 照合: 期待値は 64 桁の 16 進のみ受け付ける
- 実物確認: sd_xl_base_1.0.safetensors が通過（データ 2515 個すべて F16、末尾一致、sha256 一致）
- 未決: 型の一覧は 15 種類。公式最新版は 22 種類（F4・F6 など 1 バイト未満の型、F8_E8M0、FNUZ、C64）。足りない型のファイルは bad_dtype で quarantine に残る（安全側）。必要になったら追加を検討
- 次: quarantine から models\checkpoints\ への移動。検査したファイルと移動するファイルが同じであることを保証する（検査と移動の間のすり替え防止）

## 2026-12-08 R2c-2h 入れる部品（model_install.py）と名前の決め方

- 済: companion\model_install.py を新規作成。B:\quarantine\ の検査済みファイルを models\checkpoints\ に入れる。テスト 153 本（+23）
- B: から A: への移動は Windows では「コピー＋削除」で一瞬ではない（MoveFileEx の説明）。そこで頭が自分で 1 回だけ読み、移動先と同じフォルダーの .part に書きながら sha256 を計算 → バイト数・sha256・ヘッダーを確認 → 同じフォルダー内で rename（上書きしない。Windows で確認するテストあり）→ 本番ファイルをもう一度検査し、違えば取り除いて失敗
- 元と移動先の途中にリンクがあれば拒否。入れた後の使用率 90% 超で拒否、80% 超で警告（SPEC-CAP-001）。quarantine の元ファイルは残す（削除は L1 の別手順）
- 実物確認（読むだけ）: B:\quarantine、A:\ComfyUI\ComfyUI\models\checkpoints ともにリンクなし。SDXL base も checkpoints にある。A: 使用率 25.8%
- 決定（12-08）: ダウンロードしたファイルの名前は、決まった処理が Civitai のモデル名から案を作り、承認カードに出す（例 sdxl_epicrealism-xl-purefix_v81744.safetensors）。ボタンは「この名前で」「名前を変える」。承認後は名前で指示できる
- 決定（12-08）: 名前の安全は 3 つの壁で守る。①LLM が名前を見るのは承認後だけ（外から来た文章のため）②使える文字は英小文字・数字・`_.-` だけ（日本語だけの名前は案が「model」になる）③長さに上限。Windows の予約名（CON・NUL・COM1 など、拡張子付きも同じ）は name_ok で拒否
- 未決: 入れた後の名前変更は ComfyUI のワークフローが古い名前を参照するため R2c-3 で検討
- 手順の教訓: PowerShell の変数名は大文字小文字を区別しない（$S と $s は同じ）。スクリプトでは大文字小文字だけ違う名前を使わない。控えの一致確認はファイルの存在とハッシュが空でないことを先に確かめる
- 次: R2c-3 で 4 つのツール（comfy_search_models、comfy_download_model、comfy_list_models、comfy_generate）をつなぐ。SPEC-GATE-006 への名前の決まりの記入は v2.1 §10 の次の更新で

## 2026-12-08 R2c-3a 画像モデルのツール（一覧・検索）を頭につないだ

- 済: companion\tools_comfy.py を新規作成。comfy_list_models（L0、checkpoints の一覧）と comfy_search_models（L0、net_fetch 経由で Civitai を検索）。head.yaml の tools で登録する。テスト 169 本（+16）
- 頭の変更: LLM が書いた引数はツールの説明にある項目だけ残し、保存先などは頭が門の判定の前に上書きする（fixed_args）。結果の screen 部分は LLM に渡さず画面にだけ送る（screen イベント）。ツールの例外は種類の名前だけ残す。外部と通信するツールのエラーは短い語の形でなければ external_error に置き換える
- 画面: console.html にモデルのカード（名前・ベースモデル・大きさ・商用可否・見本の枚数）。名前は textContent だけで表示。見本画像は R2c-3b で頭を経由して届ける
- 本番確認（読むだけ）: 一覧は sd_xl_base_1.0.safetensors（6.5GB）、隠したファイル 0。検索は 20 件中 候補 3・blocked 2・表示上限超え 15 で数が一致。LLM に渡る部分は候補番号・ベースモデル・権利の印・大きさ・人気の数字だけ。名前・説明文・タグは入っていない
- わかったこと: harness の sd15_txt2img.json は名前だけ SD1.5 で、中身は SDXL 用（sd_xl_base_1.0、832×1216）。companion\workflows\sdxl_txt2img.json として写して使う
- 決定（12-08）: harness の comfy.py は使い回さない（urllib の自動転送・プロキシ読み取り、エラーに ComfyUI の返事がそのまま入る、保存先が相対パス）。127.0.0.1 だけにつなぐ comfy_client.py を http.client で新しく書く
- 決定（12-08）: ComfyUI に追加部品（custom nodes、ComfyUI-Manager）は入れない（任意のプログラムを動かせるため）。ComfyUI が 127.0.0.1 で待ち受けているかは R4 の起動オプション変更のときに確かめる
- 決定（12-08）: モデルのダウンロード（数分かかる）は最初から裏で動かす（サーバーの鍵で画面の知らせと承認のタイムアウトが止まるため）。画像の生成は R2c では終わるまで待つ形のまま
- 未決: llm.py の Ollama 通信（requests）もプロキシ設定を読まないようにする。net_fetch に 6.5GB を少しずつファイルに書く版が要る
- 次: R2c-3b で comfy_client.py と comfy_generate（終わるまで待つ形、生成の前に LLM を VRAM から降ろす）と見本画像の中継。R2c-3c でダウンロードを裏で動かす仕組み、承認カードでの名前の変更、検査、格納、inventory.json への記録

## 2026-12-08 R2c-3b-1 権利の項目名・画面の表示・Ollama 通信の見直し

- 済: LLM に渡す権利の項目名を読める名前にした。no_credit → credit_required（クレジット表記が要る。表記不要と明記されたときだけ false、不明は「要る」）、derivatives → modify_ok（改変・マージしてよい）。comfy_search_models の説明に3つの印の意味を英語で書いた。system プロンプトは変えていない
- 済: 画面（console.html）で LLM の返事（kind=reply）だけ、太字・コード・箇条書き・番号付き箇条書き・見出し・表を表示する。DOM の部品を組み立てて textContent で文字を入れる。innerHTML などは使わない（テストで確認）
- 済: llm.py の Ollama 通信を requests.Session（trust_env=False）にした。プロキシの環境変数・Windows のプロキシ設定・.netrc を読まない。転送は追わない。200 以外はエラー。接続先は http://127.0.0.1 か localhost だけ（11434 の拒否は従来どおり）
- テスト 177 本（+8）
- 本番確認（glm-4.7-flash）: 「SDXLで写実系のモデルを探して」で、GLM の説明が「商用利用可能・改変OK・クレジット不要」など正しい意味になった。カードの商用可否と3件とも一致。太字と番号付き箇条書きが記号のまま出なくなった
- 残り: GLM が項目の間に空行を入れると番号付き箇条書きがすべて「1.」になる（リストが空行で切れる）。R2c-3b-2 でリスト途中の空行を読み飛ばすよう直す
- 残り: GLM がダウンロードできない段階で「どれをダウンロードしますか？」と聞く。R2c-3c でダウンロードをつなげば解消
- 次: R2c-3b-2 で comfy_client.py（127.0.0.1 だけ、http.client）と comfy_generate（終わるまで待つ形、生成の前に LLM を VRAM から降ろす）。R2c-3b-3 で見本画像を頭を経由して画面に届ける

## 2026-12-09 R2c-3b-2 画像の生成（comfy_generate）を頭につないだ

- 済: companion\comfy_client.py を新規作成。127.0.0.1 だけに http.client でつなぐ（転送・プロキシなし）。使う窓口は /prompt、/history/{id}、/view、/interrupt、/free。ComfyUI の返事の文章は残さず、短い理由語だけにする。画像は PNG の印で始まり名前の形が正しいものだけ受け取る
- 済: comfy_generate（L0、writes=OUTPUTS、path_args out_dir=write）。LLM が決めるのは prompt・negative・model（一覧にあるものだけ）・shape（portrait / landscape / square）の4つ。保存先は頭が B:\outputs\images に固定し（fixed_args）、門で判定する。ファイル名は img_YYYYMMDD-HHMMSS_<seed>.png を頭が決める。.part に書いてから名前を変える。上限 300 秒で /interrupt。失敗しても /free を必ず送る
- 済: ワークフローは companion\workflows\sdxl_txt2img.json（harness の sd15_txt2img.json を写したもの。中身は SDXL 用）。ノード7つの番号と種類が決めたとおりでなければ生成しない
- 済: 頭は gpu_job の印があるツールの前に LLM を VRAM から降ろす（Ollama に keep_alive 0、SPEC-VRAM-001）。降ろせなければ生成しない。LLM は次の会話で読み込み直される
- 済: 画面の番号付き箇条書きで、項目の間の空行を読み飛ばす（「1.」ばかりになる件）
- テスト 198 本（+21）。ComfyUI は偽の応答で確かめた
- 確認（12-09）: ComfyUI 0.47.0。custom_nodes は標準のものだけ（example_node.py.example、websocket_image_save.py）。ComfyUI-Manager なし。run_nvidia_gpu.bat に --listen なし。起動時に 8188 の待ち受けが 127.0.0.1 だけであることを確認した（R4 の確認のうち待ち受け先は済み）
- 本番確認（glm-4.7-flash、12-09 21:41）: 「猫の絵を描いて」で user_message → llm（18.8 秒、うち読み込み 15.7 秒）→ llm_unload ok → comfy_generate ok（約 10 秒、SDXL の読み込み込み）→ llm（5.2 秒、うち読み込み 4.4 秒）→ say。B:\outputs\images に PNG が1枚（1.8MB）、.part なし
- 残り: ComfyUI も自分の output フォルダーに同じ絵を保存する（二重保存）。R4 で出力先を変えるときに直す
- 残り: 生成のあと GPU メモリは 21.1GB（GLM が戻った分と ComfyUI のプロセスが持つ分）。/free の後に ComfyUI がどれだけ手放したかは分けて測っていない。R2d の VRAM 測定で確かめる
- 残り: 失敗した呼び出しと同じ引数での呼び直しは門が拒否する（SPEC-LOG-004）。ComfyUI を起動し忘れて失敗し、起動してから同じ頼み方をすると断られる。comfy_not_running のような「やり直せる失敗」の扱いは R3 で決める
- 次: R2c-3b-3 で見本画像と生成した絵を頭を経由して画面に届ける。R2c-3c でダウンロードを裏で動かす仕組み、承認カードでの名前の変更、検査、格納、inventory.json への記録

## 2026-12-09 R2c-3b-3 絵を画面に出す（生成した絵と見本画像）

- 済: server.py に /image/<名前>。B:\outputs\images（head.yaml の comfy.images_dir）にある img_YYYYMMDD-HHMMSS_<数字>.png の形の名前で、リンクでない本物の PNG だけを返す。それ以外は 404
- 済: server.py に /preview/<検索番号>/<C番号>/<n>。画面が表示するときだけ頭が net_fetch で取りに行く。2MB まで、JPEG・PNG・WebP の印で始まるものだけ。最大12枚を覚えて2回は取らない。同時3本まで。新しい検索をすると前の番号は 404。理由の文字は捨てる。LLM には画像を渡さない
- 済: 頭の画面に CSP（default-src 'none'、画像は自分から、スクリプトはこのページのものを sha256 で照合）。すべての返事に nosniff と no-referrer。画像には Cross-Origin-Resource-Policy: same-origin。Sec-Fetch-Site が他のサイトなら画像は 403
- 済: 生成が終わると screen イベント（kind=image）で画面に絵を出す。カードには見本の小さな画像を最大3枚。どちらも DOM の部品と textContent だけで組み立てる
- わかったこと（12-09）: image.civitai.com は見本画像を 301 で blobs-b2.civitai.com へ転送する。net_fetch が転送先を許可一覧で確かめて止めたので気づけた（r2c1e のときは Invoke-WebRequest が黙って追っていた）。見本画像専用の許可一覧 PREVIEW_HOSTS（image.civitai.com、blobs-b2.civitai.com の完全一致のみ）を足した。ダウンロード用の一覧（model_search.py）には足していない（テストで確認）
- テスト 209 本（+11）
- 本番確認（12-09）: 猫の絵が /image/ で表示された。画面は CSP 付きで connected。「SDXLで写実系のモデルを探して」でカードに見本画像が並んだ
- 残り: 画像を描くのはブラウザなので、ブラウザの画像を読む部分の弱点を狙った細工画像のおそれは残る（入口は上の制限で狭めた）。Windows とブラウザを最新に保つ
- 残り: max_nsfw_level は null（12-08 の決定）なので、見本画像に成人向けのものが混ざることがある。変えるときは head.yaml の1行
- 次: R2c-3c でダウンロードを裏で動かす仕組み、承認カードでの名前の変更、検査、格納、inventory.json への記録

## 2026-12-09 R2c-3c-1 大きなファイルを落とす部品（fetch_to、model_download.py）

- 基準の確認: HANDOFF の 7d566fe のあとに HANDOFF 自身のコミット 44d653b があった（companion\ の変更なし）。次から HANDOFF には「基準（HANDOFF のコミット）」と「コードの最終コミット」の両方を書く。ブランチ名は master
- 済: net_fetch.py に fetch_to を足した。中身をメモリに溜めず、渡された書き込み先に少しずつ書きながら sha256 を計算する。ファイルは扱わない。転送の追跡と本文を読む前の確認は _open に切り出し、fetch と共用する（安全の判定は1か所だけ）。前の 30 本のテストは変えずに通った
- fetch_to の決まり: Content-Length がなければ本文を読まずに切る（no_length）。上限を超えるときも読まない。本文が Content-Length より長い・短いときはエラー。期待する sha256 は 64 桁の 16 進でなければ接続前に断り、一致しなければ hash_mismatch。Content-Type は application/octet-stream と binary/octet-stream だけ（配信元の実際の値は未確認。3c-3 の本番確認で見る）。60 秒ごとの平均が 256KB/s 未満か、全体が 2 時間を超えたら too_slow。cancel は読むたびに見る。進み具合は最大 1 秒に 1 回知らせる。書き込みのエラーは write_failed
- 済: companion\model_download.py を新しく作った。B:\quarantine に .<名前>.part を xb で書き、fsync し、sha256 が一致したら同じフォルダーで rename する。失敗したら .part を消す。最終ファイルか .part がすでにある、途中にリンクがある、使用率が 90% を超える、のどれかなら接続前に断る
- quarantine での名前は civitai_<version_id>.safetensors（頭が数字だけから作る）。上限は期待する大きさ＋1MiB（Civitai の sizeKB は小数で丸めがあるため）。正確なバイト数は sha256 の一致で決まる。ずれ（size_diff）は返り値に入れ、3c-3 でログに残す
- 途中からの再開はしない（失敗したら最初から）
- テスト 230 本（+21）。本物の通信はしない
- 決定（12-09）承認カードの名前: キャラが提案する形。「もともと〇〇って名前なんだけど、△△のほうが私はいいと思うなぁ。どう思う？」に、ボタン「承認」「拒否」「任意」を付ける。台詞は頭が決まった文で組み立てる（〇〇は外から来た文章なので LLM に渡さず、textContent で表示する。△△は propose_name が作る）。「任意」を押すと、カードに入力欄と「もっといい名前ありそう？おしえて！」を出す。入れた名前は name_ok で確かめ、だめなら理由を決まった文で返す。会話の欄からは受け付けない。「任意」を押したら承認のタイムアウトを 1 回だけ測り直す。LLM が名前を知るのは承認のあとだけ
- 次: R2c-3c-2（comfy_download_model、承認カード、裏で動かす仕組み、進み具合を画面へ）

## 2026-12-09 R2c-3c-2 ダウンロードの承認カードと裏で動かす仕組み

- 済: comfy_download_model（L1、writes=QUARANTINE、external、dest_dir は頭が B:\quarantine に固定）。LLM が渡すのは candidate_id（C1〜）だけ。頭は門の前に prepare で候補番号を version_id・URL・sha256・大きさに置き換える（失敗の記録が「C1」ではなく版ごとになる。次の検索の C1 が巻き添えで止まらない）。新しく検索したら前の番号は unknown_candidate
- 済: 承認カード（12-09 決定の形）。台詞「もともと「〇〇」って名前なんだけど、「△△」のほうが私はいいと思うなぁ。どう思う？」は頭が決まった文で作る。〇〇は外の文章なので画面に textContent でだけ出し、LLM・履歴・ログには入れない（テストで確認）。ボタンは「承認」「拒否」「任意」。「任意」で入力欄と「もっといい名前ありそう？おしえて！」を出し、L1 のタイムアウトを 1 回だけ測り直す。入れた名前は英小文字にそろえ .safetensors を補ってから name_ok と checkpoints の重複を確かめる。だめなら決まった文で理由を返し、承認待ちのまま残す
- 済: 承認後は別スレッドでダウンロードし、通信中は server の鍵を持たない（会話も承認もできる）。同時に 1 件だけ（2 件目は download_busy）。進み具合は progress イベント（最大 1 秒に 1 回）。中止ボタンで cancel を立てる。中止は失敗として記録しない（門で止まらない）。Ctrl+C では cancel を立てて最大 5 秒待つ。再起動時に current.json の download が running なら interrupted にする
- 済: 承認したら、まず決まった台詞「必要なものそろえてくるね！ダウンロード始めるよ。」を出し、そのあと進み具合と「comfy_download_model: started」を出す（始められたときだけ）。終わったら「ダウンロードできたよ！…検査してから使えるようにするね。」／中止／失敗（理由語）の台詞
- current.json の download: status（running / done / failed / cancelled / interrupted）、job、version_id、承認された名前、size_bytes、bytes、file（quarantine 内の名前）、error、開始・終了時刻。名前はユーザーが承認したものなので LLM に見えてよい（3 つの壁の 1 つ目）
- 区切り（12-09）: 3c-2 は quarantine に置くまで。検査・checkpoints への格納・inventory.json は 3c-3。本物のダウンロード（約 6.5GB）は 3c-3 でまとめて 1 回だけ確かめる
- イベント表への追加（SPEC §11。v2.1 本体は次の版で直す）: approval_extend（体→頭、id）、download_cancel（体→頭、job）、progress（頭→体、job・tool・status・done・total）、approval_request の card（kind・original・proposed・base・size_gb・権利の印 3 つ・line・ask_line）と extended、approval_response の name（任意）。R2c-3a からある screen（頭→体、kind=model_cards / image）も表に足す
- テスト 246 本（+16）。本物の通信はしない
- 次: R2c-3c-3（model_verify と sha256 の照合、model_install で checkpoints へ、inventory.json に記録、本番で 1 つ落として一覧に出て描けるまで確かめる）

## 2026-12-09 R2c-3c-3 検査・2回目の承認・格納・inventory.json（コード。本番確認は次）

- 決定（12-09）案2: checkpoints に入れる前に、ダウンロードとは別にもう一度承認してもらう（安全を優先）。1回目のカードの台詞に「落とし終わったら、入れる前にもう一度聞くね。」を足した
- 済: ダウンロードで sha256 が一致したら、同じ裏のスレッドで model_verify.check_safetensors を通す。だめなら verify_<理由> で失敗（その版は門で止まる。ファイルは quarantine に残す）
- 済: 検査が通ったら頭が自分で 2 回目のカードを出す（origin=head で門を通す）。台詞「検査も通ったよ！「△△」を checkpoints に入れていい？」。カードには大きさ・sha256 一致・データの数と型（一覧にある型名だけ）・権利の印・入れたあとの使用率。ボタンは承認と拒否だけ
- 済: comfy_install_model（L1、writes=MODELS_COMFYUI、path_args src=read / dest_dir=write、LLM からの引数なし）。対象は current.json の download（status が downloaded か install_failed）に固定。src・dest・名前・sha256・バイト数は頭が組み立てる。承認後は実行直前に門で再判定し、裏で model_install.install（コピー＋sha256＋ヘッダー＋rename＋最後の再確認）。台詞は開始「checkpoints に入れてくるね！ちょっと時間がかかるよ。」、完了「使えるようになったよ！「△△」で描けるよ。」。格納中は中止できない。同じ 2 回目のカードは二重に出さない（already_pending）
- download の status: running → downloaded（検査済み、2 回目の承認待ち）→ installing → installed / install_failed。ほかに failed / cancelled / interrupted。2 回目を拒否・時間切れにすると downloaded のまま残り、「さっきのモデル入れて」でカードがもう一度出る
- 済: inventory.py。格納できたら A:\inventory.json に 1 件足す（頭だけが書く）。初回は元のファイル（1 つのオブジェクト）を B:\backup\<yyyyMMdd-HHmm>\inventory.json に控え、sha256 の一致を確かめてから [元の 1 件, 新しい 1 件] の配列にする（12-09 案X）。壊れた JSON は上書きしない。中身は数字と頭の語だけ（外のモデル名は書かない）: date, type=model, item（承認された名前）, source=civitai:<版番号>, hash, size_bytes, note, base, 権利の印 3 つ, path
- 済: 再起動したとき、running は interrupted にして quarantine の .civitai_<版>.safetensors.part を消す。installing は downloaded に戻して checkpoints の .<名前>.part を消す。消すのは頭が作った名前のファイルだけ（リンクとフォルダーは消さない）。B:\quarantine にある OllamaSetup.exe と python-manager の msix には触らない（テストで確認）
- 残り: 格納に失敗すると同じ引数での再試行は門が止める（R3 の「やり直せる失敗」で扱う）。quarantine の元ファイルは格納後も残る（削除は L1 の別手順として後で作る）
- テスト 264 本（+18）。本物の通信はしない
- 次: 本番確認（本物を 1 つ落とし、2 回の承認、checkpoints に入る、inventory.json と控え、一覧に出て描けるまで）。配信元の Content-Type が想定と違えば読む前に止まるので、そのときは足す

## 2026-12-10 R2c-3c-4 Civitai トークン（最初のリクエストだけに付ける）
- 本番確認1回目: C3（version 403131）を承認 → fetch_http_status。確認のための1回の接続で status 401（Content-Type application/json、Location なし）。Civitai がトークンを求めている。受け取りは 0 バイトで、checkpoints と inventory.json は変化なし。
- トークン: A:\secrets\civitai_token.txt（AgentUser:(R) のみ。workspace の外）。head.yaml comfy.civitai_token_file で指定。paths.yaml には載せない（載っていない場所はツールから読み書きとも拒否）。
- net_fetch.fetch_to(auth=(host, "Bearer <token>")): Authorization は最初のリクエストで、ホストが auth[0] と完全に同じときだけ付ける。転送先には付けない（同じホストへの転送でも付けない）。形が違えば bad_auth で接続前に止める。URL の ?token= は使わない。トークンはエラー・ログ・current.json・画面・LLM のどこにも出さない。
- DownloadTool.run がダウンロードの直前にトークンを読む。ファイルがないか読めなければ no_token、形が違えば（ふつうのファイルでない、1024 バイト超、ASCII でない、英数字と _- で 20〜128 文字でない）token_bad。どちらも接続前に止める。設定がなければ今までどおりトークンなし。
- 理由の語（model_download）: 401/403 → fetch_auth_required、404 → fetch_not_found、そのほかは fetch_http_status のまま。検索（fetch）の理由の語は変えていない。決まった台詞は FAIL_LINES（tools_comfy.py）。
- イベント表（SPEC §11）: 新しいイベントはなし（台詞と理由の語だけ）。
- テスト 280（tests\test_r2c3c4.py 16 本、実際の通信なし）。
- 残り: 本番確認2回目（実ファイルの Content-Type と転送先ホストを記録する）、起動用 .bat。

## 2026-12-10 R2c-3c 本番確認（本物のモデルで1回通し）・R2c-3c 完了
- version 403131 を1回目の承認 → 20:39:36〜20:40:55 に B:\quarantine へダウンロード（6,938,325,776 バイト、約79秒、平均約88MB/s）。sha256 一致、ヘッダー検査 tensors 2514（F16 2514）。
- 2回目の承認 → 20:41:15〜20:41:30 に checkpoints へ格納（約15秒）。名前は承認済みの sdxl_animagine-xl-v3-1_v403131.safetensors。
- inventory.json: 2件の配列になった（1件目 init はそのまま）。控え B:\backup\20261210-2041\inventory.json は元の sha256 と一致。checkpoints のファイルは bytes と sha256 が記録と一致。
- 実ファイル（確認の接続、本文は読まない）: 最後のホスト civitai-delivery-worker-prod.5ac0637cfd0766c97916cefa3764fbdf.r2.cloudflarestorage.com、Content-Type application/octet-stream、Content-Length 6938325776。
- 本番2回目の前に、1回目（トークンなし、401）の blocked 1件を手で消した（HANDOFF 2026-12-10 §11）。今は blocked なし、streaks はすべて 0。
- 残り: 起動用 .bat、新しいモデルで1枚生成（comfy_generate）、環境が原因の失敗を blocked に入れない仕組みを作るかどうか、quarantine の元ファイルを消す L1 手順、SPEC v2.1 のイベント表（次の版上げで直す）。

## 2026-12-10 起動用 .bat と、新しいモデルで1枚生成
- 起動: デスクトップの companion_start.bat（workspace の外、ASCII、CRLF、秘密なし）。Ollama 11435 は確かめるだけ（サインイン時に自動起動）。ComfyUI（ポータブル版）は --listen 127.0.0.1 --port 8188 --disable-auto-launch で起動し、続けてサーバー（8770）を起動、最後にブラウザで画面を開く。全文は HANDOFF 2026-12-10 §13。
- 待ち受け: 8188=127.0.0.1、8770=127.0.0.1、11435=127.0.0.1（いずれも 127.0.0.1 のみ）。
- 生成: 会話から「アニメ風の女の子を1枚」→ comfy_generate が sdxl_animagine-xl-v3-1_v403131.safetensors で描いた。B:\outputs\images\img_20261210-205527_1343165391.png（PNG 832 x 1216、1640393 バイト）。
- これで「探す → 落とす → 検査 → 2回目の承認 → 入れる → 描く」が本物でつながった。
- 残り: 環境が原因の失敗を blocked に入れない仕組みを作るかどうか（HANDOFF §11）、quarantine の元ファイルを消す L1 手順、SPEC v2.1 のイベント表（次の版上げで直す）。

## 2026-12-10 R2c-3c-5 環境が原因の失敗は blocked に入れない
- 背景: 本番1回目の失敗（トークンなし、401）で blocked に入り、同じ版を落とすために手で消す必要があった（HANDOFF 2026-12-10 §11）。
- tools_comfy.ENV_ERRORS = no_token, token_bad, fetch_auth_required。comfy_download_model だけが env_errors として宣言する。頭（_finish_background）は、宣言された失敗を blocked に入れず、streaks も増やさない（3回続いても L2 に上がらない）。recent_failures には残し、台詞は FAIL_LINES。
- 変えていないもの: fetch_not_found（404）は今までどおり blocked。fetch_network / fetch_timeout / fetch_too_slow も今までどおり（扱いを変えるなら ENV_ERRORS に足す）。中止（fetch_cancelled）は前から失敗に数えない。
- テスト 286（tests\test_r2c3c5.py 6 本、実際の通信なし）。

## 2026-12-10 R2c-3c-6 隔離フォルダーの片付け（comfy_clean_quarantine、L1）
- 新ツール comfy_clean_quarantine（L1、LLM の引数なし、prepare_state、single_pending、裏スレッドなし）。B:\quarantine の civitai_<版番号>.safetensors だけを消す。対象は current.json の download が status=installed、file=civitai_<版番号>.safetensors、path が checkpoints の <name> と一致するときだけ。
- 門には target（delete。QUARANTINE は L1、delete_min_level も L1）と keep（read、checkpoints 側）を渡す。判定は L1 承認。
- 消す前の確認を2回（カードを出すときと、承認直後の run）：両方ともふつうのファイル、途中にリンクなし、大きさが記録の bytes と一致。sha256 は格納時に照合済みなので計算し直さない（6.5GB で数十秒止まるため）。
- 理由語：nothing_to_clean（対象なし・もう消えている）、bad_download_state、no_dir、clean_size_mismatch / clean_not_plain / clean_link / clean_io、keep_missing / keep_size_mismatch / keep_not_plain / keep_link / keep_io、clean_remove_failed、bad_args。
- 失敗はふつうの失敗（blocked に入る。env_errors には入れない）。同じ引数でもう一度頼むと repeated_failure で断られる。拒否・時間切れならファイルは残る。OllamaSetup.exe など頭が作った名前以外は対象外。削除はごみ箱を通らない。
- 台詞（頭が決めた文）：カード「隔離フォルダーの「civitai_…」（x.x GB）を消していい？checkpoints の「…」はそのまま残るよ。」、終わり「隔離フォルダーを片付けたよ！（x.x GB 空いた）」、失敗「隔離フォルダーを片付けられなかった…（理由語）」。
- head.py の変更は1か所：承認後のふつうのツールに done_line があれば、その決まった台詞を言う（なければ従来どおり「ツール名: 結果」）。
- イベント表（SPEC §11）に足す：approval_request の card.kind = quarantine_clean（file, keep, size_gb, line）。console.html は addCleanCard（textContent のみ、承認／拒否）。
- head.yaml の tools に comfy_clean_quarantine を追加。
- テスト：test_r2c3c6.py を新規13本、test_tools_comfy.py のツール一覧を6つに。合計 299 本 OK（8.481s）。
- 今回やらないこと：2回目の承認を断って downloaded のまま残ったファイル、検査で落ちたファイル、格納後に自動でカードを出すこと。
- 次：本番確認1回（companion_start.bat で起動し、会話で「隔離フォルダーを片付けて」）。LLM がツールを呼ばなければ system.md に1行足すかを相談する。

## 2026-12-10 R2c-3c-6 本番確認（隔離フォルダーの片付け、成功）
- コード 065b3e1（R2c-3c-6、テスト 299）で本番確認1回。companion_start.bat で起動し、会話で「隔離フォルダーを片付けて」。LLM は説明文だけで comfy_clean_quarantine を呼んだ（system.md の追加は不要）。
- カード（L1）を承認（approval 33165df0）→「隔離フォルダーを片付けたよ！（6.5 GB 空いた）」。「ツール名: ok」の行は出ない（done_line のとおり）。
- 確認：B:\quarantine は OllamaSetup.exe 1953925384 と python-manager-26.4.msix 100896559 だけ。checkpoints の sdxl_animagine-xl-v3-1_v403131.safetensors は 6938325776 バイトのまま。current.json の download.status は installed のまま。failures.json の blocked は空、streaks はすべて 0（comfy_clean_quarantine: 0）。
- これで R2c-3c（検索→ダウンロード→検査→2回目承認→格納→inventory→画像生成→隔離の片付け）は全部本番で通った。

## 2026-12-10 SPEC-AGENT-002 v2.2（イベント表の版上げ）と DESIGN v0.7
- SPEC-AGENT-002 を v2.2 にした（docs\specs\）。v2.1 は docs\archive\ に移した（git mv）
- §11 の表に approval_extend、download_cancel、progress、screen の4行を足した。type 以外の項目の表（SPEC-EVT-003）と承認カードの表（SPEC-EVT-004、model_download / model_install / quarantine_clean）を足した。§15.2 の「イベントの type 以外の項目を表にすること」を済にした
- §11 の決まり（表に行を足してから実装する）に対し、R2c-3a〜3c-6 の間は STATUS に書くだけで表への反映が遅れていた。この版で追いついた。これからは、イベントや項目を増やすコミットで SPEC の表も一緒に直す
- ダウンロードの失敗理由の語はイベントの種類でも項目でもない（say の文と progress の status に入るだけ）ので、表には足していない
- DESIGN を v0.7 にした：冒頭の版の行（v0.4 のままだった）、§1 の表、§8 に v0.6・v0.7 の行、§7 に「断ったまま残ったダウンロードの片付け」
- DESIGN §7 の未決で R2c-3c で済になったものはない（司令塔モデルは R3。GPT-SoVITS 9880、話しかける条件、段ボールの中身一覧は手つかず）
- コードの変更はなし（テスト 299 のまま）

## 2026-12-10 R2c-3c-7 入れていないダウンロードを消す（comfy_discard_download、L1）
- 新ツール comfy_discard_download（L1、LLM の引数なし、prepare_state、single_pending、裏スレッドなし）。B:\quarantine の civitai_<版番号>.safetensors だけを消す。3c-6 の comfy_clean_quarantine（installed 用）は変えていない
- 対象は current.json の download が次のどちらかのとき：status が downloaded / install_failed（2回目の承認を断った・時間切れ・コピー失敗。大きさは bytes とぴったり一致）、または status が failed で error が verify_ で始まる（sha256 は合ったがヘッダー検査で落ちた。正確なバイト数がないので size_bytes ±1 MiB、ダウンロードと同じ幅）
- 門には target（delete、QUARANTINE は L1）だけを渡す。判定は L1 承認。消す前の確認は2回（カードを出すときと承認直後）：ふつうのファイル、途中にリンクなし、大きさ
- 消したあと、頭が download.status を discarded にする（discarded_at も）。ツールは download_update で頼むだけで、状態ファイルは頭だけが書く。版番号が記録と同じで、status が downloaded / install_failed / failed のときだけ書き換える（カードのあとで別のモデルを落とし始めていたら触らない）
- comfy_install_model と comfy_discard_download のカードは同時に出さない（conflicts）。後から頼んだほうは other_pending
- 理由語：nothing_to_discard、bad_download_state、no_dir、discard_size_mismatch / discard_not_plain / discard_link / discard_io、discard_remove_failed、bad_args。失敗はふつうの失敗（blocked に入る）
- 台詞（頭が決めた文）：カード「まだ checkpoints に入れていない「名前」（x.x GB）を隔離フォルダーから消していい？使いたくなったら、もう一度ダウンロードからだよ。」／検査で落ちたとき「検査で落ちた「civitai_…」（x.x GB）を隔離フォルダーから消していい？」、終わり「ダウンロードしたファイルを消したよ！（x.x GB 空いた）」
- head.py の変更は2か所：conflicts の判定と、done_line のあとの download_update の反映（_apply_download_update）
- SPEC v2.2 の SPEC-EVT-004 に download_discard の行を足した（同じ日の追記）
- テスト：test_r2c3c7.py を新規17本、test_tools_comfy.py のツール一覧を7つに。合計 316 本 OK（8.583s）
- 本番確認はしていない：今の本番の記録は installed で、対象がないため。テストだけで確かめた
- やらないこと：current.json に記録がない古いファイル（記録は最後の1件だけ）。今の B:\quarantine にはない

## 2026-12-10 GPT-SoVITS 9880 の調査（表示だけ、コード変更なし）
- DESIGN §7 の残り3つの1つ目。A:\workspace\tools\GPT-SoVITS を読むだけで調べた（git では無視、paths.yaml では TOOLS = L1）。9871〜9880 はどれも待ち受けていない
- API は api_v2.py を使う：-a の既定 127.0.0.1、-p 9880、-c GPT_SoVITS/configs/tts_infer.yaml。api.py は -a の既定が 0.0.0.0 なので使わない
- config.py のポート：9871 subfix、9872 推論TTS、9873 UVR5、9874 WebUI 本体、9880 API。DESIGN §3 に 9871〜9873 を足した
- API は yaml の custom 節（cuda、is_half、v2ProPlus）を読む。重みはそろっている。参照音声 ref_ja_aivis_888753760.wav は 7.44 秒で 3〜10 秒の制限に入る
- TTS.py は save_configs を6か所で呼ぶので、試験で tts_infer.yaml が書き換わるかもしれない。基準の sha256 は HANDOFF §21。試験の前に results\ に控える
- 決め事の案（DESIGN §7、v0.9）：手で起動、127.0.0.1 だけ、companion_start.bat と頭のツールには入れない、試験後に止める
- 次：試験1回（/tts で WAV が返るか）

## 2026-12-11 GPT-SoVITS 9880 の試験（成功、コード変更なし）
- api_v2.py を手で起動（-a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml）。127.0.0.1:9880 だけで待ち受けた
- /tts（POST）に短い日本語を1回送り 200 OK。WAV はモノラル、32000 Hz、16 bit、3.68 秒で、音が聞こえた。Ctrl+C で止め、待ち受けは残っていない
- GPT-SoVITS が起動中に tts_infer.yaml を書き換えた（v5dev / v5turbo の節を足しただけ、custom は変わらず）。戻さず、新しい基準の sha256 を HANDOFF §22 に書いた
- DESIGN v0.10：§3 の 9880 を「確認済み」に、§7 の「9880 の確認」を（済）に
- 頭のツールにも companion_start.bat にも入れていない。頭から声を出す仕組みは別に決める
- 次：DESIGN §7 の「自分から話しかける条件の数値」

## 2026-12-11 自分から話しかける条件の数値（文書だけ、コード変更なし）
- DESIGN §7 の残り3つの2つ目。きっかけがないときの条件はどの文書にもなかったので、新しく決めた（数値だけ、実装はまだ）
- 在席中（直近2分以内の入力）でキャラと30分話していないときに1回。1時間に1回・1日4回まで。返事がなければ間隔2倍、2回続けてなければその日は終わり。重いジョブ中・返事待ち・退避や休憩中は話さない。文字だけ。文は台本の決まった文だけ。数値は head.yaml
- 在席の検出はメインユーザー側で行う（頭は AgentUser で、自分のセッションの入力しか見えない）
- DESIGN v0.11：§7 に音の出し先、再起動のあとの起動、メインユーザーから 8770 への接続確認を未決として足した
- 次：DESIGN §7 の「段ボールの中身一覧の画面」

## 2026-12-11 段ボールの中身一覧は R6 に先送り（文書だけ、コード変更なし）
- DESIGN §7 の残り3つの3つ目。議事録 §11 と CHAR-004 SPEC-UI-032 がもともと「実装フェーズでモックを作って固める」としていたので、体（R6）で3Dの箱を作ってから決める
- 決まっていること（議事録 242〜268行目、CHAR-004 §3・§4）の要点と根拠の行を DESIGN §7（v0.12）に書いた
- これで DESIGN §7 の残り3つは片付いた。§7 に残るのは司令塔モデル（R3）、音の出し先、再起動のあとの起動、メインユーザーから 8770 への接続確認

## 2026-12-11 メインユーザーのブラウザから 8770 につながる（確認だけ、コード変更なし）

- AgentUser で頭を動かしたまま（ユーザーの切り替え。サインアウトはしない）、メインユーザーのブラウザで http://127.0.0.1:8770/ を開いた。画面が出て、「こんにちは」に返事が来た。メインユーザーから送ったことは目で確かめた（ログにはどのユーザーからかは残らない）
- ログ（A:\logs\2026-12-11.jsonl）: 20:36:18 user_message → 20:36:33 llm（14.99 秒、うち読み込み 13.22 秒、思考 285 文字）→ 20:36:33 say（reply）。エラーなし。初回が遅いのは R2a の「初回の往復は最大約14秒」と同じ（R2d の宿題）
- わかったこと（認証）: 8770 には認証がない。127.0.0.1 は PC の全ユーザーで共通なので、メインユーザー側のプログラムもつなげる。Origin の確認はブラウザにしか効かず、ブラウザ以外のプログラムは Origin を偽って approval_response を送れる。今の使い方（自分の PC、ユーザー2人）では急がないが、頭を AgentUser に分けた理由（安全）にかかわるので、R6（Tauri）までに要るかを決める（DESIGN §7 v0.13）
- わかったこと（時刻）: 返事が「先ほどモデルをインストールして」と言った。格納は前の日（12-10 20:41:30）。turn.py の可変部は current.json と直近の失敗だけで、今の時刻を渡していない（ダンプで確認）。current.json の download には日付つきの時刻が残っているが、今が何時かわからないので経過を判断できない形になっている（LLM の中の理由は確かめられない）
- 直し方の案: 頭（決まった処理）が今の時刻と経過（例: 格納は昨日 20:41、約24時間前。前の会話は○時間前）を計算し、最後の user メッセージの先頭（可変部）に入れる。system には入れない（プレフィックスキャッシュ、SPEC-LOG-001）。system.md は変えない。R3 の前に入れて、比べるモデルの条件をそろえる。終わった download が current.json に残り続けることの扱いは、時刻を渡したあとの様子を見て決める
- 手順の教訓: PowerShell の [ordered]@{} に整数のキーを使うと、$h[2] は「キー 2」でなく「3番目の項目」になる。範囲外は $null で、空の文字列との StartsWith が True になり確認がすり抜けた。行と見本の組は配列で持ち、比べるときは Ordinal にする。また、大文字小文字だけ違う変数名（$F と $f）を使って止まった（R2c-2h の教訓をまた踏んだ）。渡す前に変数名を全部書き出して確かめる

## 2026-12-11 頭から LLM に今の時刻と経過を渡す（timectx.py、テスト 328）

- 背景: 前の日の格納を「先ほど」と言った（8770 の確認の節）。turn.py の可変部に今の時刻がなかった
- 済: companion\timectx.py を新規。決まった処理だけ（通信・ファイルなし）。describe は「YYYY-MM-DD HH:MM（今日／昨日、経過）」を作る。経過は1分未満「1分以内」、60分未満「N分前」、48時間未満「約N時間前」（四捨五入）、それ以上「N日前」。今日／昨日はカレンダーの日付で決める。今より後・タイムゾーンなし・読めない時刻は出さない。now_block は <now> のかたまり（今と曜日、前の会話、current.json の一番上の項目ごとに一番新しい *_at を1行）
- 済: turn.py の build_messages に省略できる引数 now_block を足し、可変部の先頭（最後の user メッセージの頭）に置く。system には入れない（SPEC-LOG-001）。履歴にも残らない
- 済: head.py は発話のたびに current.json の last_user_at（前の発話の時刻）を読んでから <now> を作り、今の時刻に書き換える。再起動しても前の会話の時刻が残る。<current_json> には last_user_at を入れない（二重に出さない）。system.md は変えていない
- テスト: 先に tests\test_time_head.py（5本、頭を動かして MockLLM に渡ったメッセージを見る）と tests\test_timectx.py（7本、境目）を置き、直す前のコードで頭の5本が AssertionError で落ちることを確かめた（timectx は読み込みのエラー1件）。直したあと 328 本 OK（既存 316 本はテストを変えずに通った）。テストの2ファイルは置いたときの sha256 から変えていない
- 本番確認（22:06、glm-4.7-flash、再起動後）: last_user_at が発話の時刻 22:06:17 と一致。同じデータで <now> を作り直すと「今: 2026-12-11 22:06（金）」「download の最後の記録: 2026-12-10 20:41（昨日、約25時間前）」。返事は「こんにちは！今日もよろしくお願いします。」で「先ほど」は出なかった。ただし1回だけで履歴も空だったので、効いたとは言い切れない。R3 の比較でも見る
- 残り: 「前の会話」の行はパッチ後の2回目の発話から出る（1回目は last_user_at がなかった）。終わった download が current.json に残り続ける扱いは様子を見て決める
- 手順の教訓: 合格の本数を前の結果から引き継いで 322 にしたため、328 本 OK を NG と判定して戻した。core.autocrlf=true では git checkout -- で戻したファイルが CRLF になるので、戻したかはハッシュでなく「LF にそろえた中身の一致」と「git diff --quiet」で確かめる。画面での確認は、確かめる会話がパッチより後かをスクリプトで判定する（最初の確認はパッチ前の会話を読んでいた）

## 2026-12-11 SPEC-AGENT-002 v2.3（門の節を実装に合わせた）と DESIGN v0.14（文書だけ、コード変更なし）

- 済: SPEC-AGENT-002 を v2.3 にした（docs\specs\）。v2.2 は docs\archive\ に移した（git mv）。変えた節は v2.3 の §0.5 のとおり（§0、SPEC-HEAD-002、SPEC-HEAD-003、SPEC-STATE-002、SPEC-GATE-006、§15）
- SPEC-GATE-006 は eaeb2a5 のコード（model_search.py、tools_comfy.py、net_fetch.py、server.py）と1行ずつ照らした: 接続先を用途で2つの一覧に分けた（.cdn.hf.co で終わるホスト、blobs-b2.civitai.com）。見本画像は 2,000,000 バイトまで・最大12枚・/preview/<検索番号>/<候補番号>/<n>。用途ごとの Content-Type、トークン、2回目の承認（comfy_install_model）を書いた。この節より上の「300KB 以下」「/preview/Cn/k」は v2.3 で置き換えた
- SPEC-HEAD-003・SPEC-STATE-002・§15.1 に <now> と last_user_at を足した。§15.2 の Hugging Face の転送先と Blocked の値（32）を済にし、8770 の認証を未決に足した。SPEC-HEAD-002 の候補は4つ（qwen3.8:27b を足した）
- DESIGN v0.14: §1 の表を AGENT-002 v2.3 にし、CHAR-004 の行の「AGENT-002 v2.1 §13」を直した
- 残り: DESIGN §5 D13 の「半分済」（HANDOFF §26 で v2.3 と一緒に直すとしたが、中身をまだ読んでいないので今回は直していない）
- 手順の教訓: 結果ファイルを BOM つきの UTF-8 で書いたら添付で日本語が消えた。BOM なしにしたら残った。日本語が消えた結果から SPEC-TEST-006 の見出し「全16課題」の数字を拾い、テスト 316 本と読み違えた。DESIGN.md の場所を A:\workspace\ と決めつけて止まった（正しくは docs\）

## 2026-12-11 DESIGN D13 の見直し（文書だけ、コード変更なし）

- D13（ワークフロー名は sd15_txt2img.json だが中身は SDXL）を読み直した。頭は companion\workflows\sdxl_txt2img.json を使っている（head.yaml の comfy.workflow、tools_comfy.py の GenerateTool）。中身が SDXL 用なのはこの STATUS の 227・249 行目で確かめ済み
- harness\ui\workflows\sd15_txt2img.json は名前のまま残した。harness\ui\asset_brief.py の既定値と harness\ui\tests\test_comfy_backend.py が名前で読んでいて、harness は R3 まで動かさない（SPEC-AGENT-002 §15.1）。名前を直すのは R4。DESIGN v0.15 の D13 にそう書いた
- 手順の教訓: HANDOFF §26・§27 の「D13 の半分済」は、元の文（DESIGN §5）を読まずに書いた予定だった（DESIGN にその言葉はない。中身は結果として合っていた）。記録に書く予定は元の文を読んでから書く。git grep の「D13」は sha256 の中の文字の並び（07D1350…）にも当たったので、当たりは前後の文で確かめる

## 2026-12-11〜12 R2e-6 施設の一覧を頭が読む
- 日付: テストを置いてコードを書いたのは 2026-12-11（23:40）。テスト 343 本 OK を確かめて記録・コミットしたのは 2026-12-12。
- 意図: R2d（滞在の3レベル、BHV-066 / BHV-068）で頭が施設の一覧を使えるようにする。施設名はコードに書かず、施設を足すときは yaml を1つ足すだけにする（各 yaml の2行目の決まり）。
- 移動: harness\facilities\ の workshop.yaml と library.yaml を git mv で companion\facilities\ へ。中身は同じ（sha256 照合済み）。正は companion\facilities\。harness\ui\batch_runner.py 17行目のコメントは古いまま残す（harness は R3 まで動かさない、SPEC-AGENT-002 §15.1）。
- companion\facilities.py（新規、63行）: load_facilities(folder) は folder 直下の <id>.yaml を読み、id をキーにした表を返す。確かめるのは id・name・backend・zone（空でない文字列）、installed（true / false）、id とファイル名の一致だけ。null はそのまま残す（実測前の数を作らない）。壊れていたら FacilityError（ValueError の仲間）。.yaml 以外のファイルとフォルダーは無視。フォルダーがなければエラー、空なら {}。
- head.py（+5）: 起動時、ログや承認のファイルを開く前に読む。意図は、施設ファイルが壊れていたら何も書かずに止まること（施設が黙って消えないように）。head.yaml（+1）に facilities_dir: 'facilities'（workflow と同じく companion\ から数える）。設定がなければ空の表なので古い設定も動く。LLM には何も渡さない（R3 比較まで system とメッセージを変えない）。
- テスト: test_facilities.py 11本、test_facilities_head.py 4本を先に置き、直す前のコードで failures=4（AssertionError）、errors=1（facilities がない）を確かめてから直した。テスト2ファイルは書き換えていない（sha256 照合）。343 = 328 + 11 + 4。
- まだのこと: SPEC-AGENT-002 に facilities_dir と施設の読み込みが書かれていない（次の SPEC 改訂で足す）。施設の値（stay、estimate など）を使うのは R2d。R2d のうち「重いジョブの間 LLM を降ろす」は R2c で済んでいる（head.py _release_llm、comfy_generate の gpu_job）。
- 教訓（12-11）: 書き込みのあと、テストを走らせる行（`& python ... 2>&1`）で ERROR になった。メッセージは unittest の進みの点で、PowerShell 5.1 が標準エラーをエラーとして扱ったと見られる。「$ErrorActionPreference が Stop のまま残っていた」という推測は、次の実行で Continue だったので確かめられていない（原因は未確定）。テストは cmd.exe /c の中で 2>&1 をまとめ、その間だけ Continue にする。
- 教訓（12-11）: 書き込み後に止まったときは自動で戻さない。控えに予定の行を入れたものと今のファイルを1行ずつ比べ、一致を確かめてからテストだけを走らせ直す。
- 作業の約束（追加）: 記録には日付・教訓に加えて意図（なぜそうしたか、何のためか）も書く。説明は意図を先に書く（2026-12-11 の指示）。日をまたいだら、ファイル名と記録は新しい日付にする（2026-12-12 の指示）。

## 2026-12-13 R2e-8 mock で画像1枚（R2 の完了条件の mock 側）
- 日付: 読むだけのダンプ3回とテストを置いたのは 2026-12-12。テスト 349 本 OK と壊す確認を確かめて記録・コミットしたのは 2026-12-13。
- 意図: R2 の完了条件「画像を1枚生成して報告するまでが、mock と実機の両方で通る」（DESIGN §7）の mock 側を記録に残す（実機は 2026-12-10 に済み）。R2d で head.py の流れを変える前に、今のコードで1枚が通ることを基準にしておき、壊れたときに R2d が原因かを切り分けられるようにする。
- mock の意味: 台本つきの MockLLM と偽の ComfyUI を使う自動テスト。models.yaml の active を mock にしても台本がないのでおうむ返しだけで道具を呼ばず、1枚は描けない（llm.py 74行目）。
- テスト: companion\tests\test_r2e8.py（6本）。頭 → _tool_args（LLM が渡した out_dir C:\evil を images_dir で上書き）→ 門（一時的な paths.yaml、OUTPUTS は L0）→ 本物の comfy_generate → 本物の ComfyClient → 偽の接続（conn_factory）→ 画像ファイル → LLM への結果（screen なし）→ say。確かめること: 画像が1つできて中身が同じ、イベントは screen(image)→say(reply)、名前が /image/ の形（server.IMAGE_PATH）、ログ（tool ok L0、say の本文、llm_unload ok）、done_steps と current.json、順番 unload → /prompt → /history → /view → /free、PNG でない応答なら comfy_not_png と recent_failures、images_dir が表の外なら outside_path_table で ComfyUI を呼ばない。
- 壊す確認: コードに新しい動きを足さないので、テストは直す前から通る（「直す前に落ちる」は確かめられない）。代わりに results\r2e8_kill.py（git の外）でメモリの中だけ一か所ずつ壊し、毎回元に戻した。out_dir の固定を外す → 5本落ちる、LLM を降ろさない → 2本、門を素通り → 1本、画像を作らずに ok → 3本。壊す前と戻したあとは6本とも通った。リポジトリのファイルは変えていない。
- 結果: 全テスト 349 = 343 + 6、OK。test_r2e8.py の sha256 は置いたときのまま（7EB9A092…）。
- まだのこと: R2d（滞在の3レベル BHV-068、heavy_job を current.json に書く SPEC-JOB-001、失敗時の3点報告、VRAM の実測、帰還演出と初回返事の調整）。SPEC-AGENT-002 に facilities_dir を足すのは次の SPEC 改訂で。
- 教訓（12-12）: 新しい動きを足さないテスト（今ある流れの確認）は、わざと壊したときに落ちることで「通すためのテスト」でないことを確かめる。壊すのはメモリの中だけにし、finally で戻し、最後に壊さない状態でもう一度通す。
- 教訓（12-12）: 添付で日本語が消えて見えたら、文字を番号（U+xxxx）で出して確かめる（tools_comfy.py 309・311・321行目は無事だった）。
- 次: 進め方を変える（3つの AI で相互に確かめる形、.bat で走らせる）。まとめはユーザーが書く。R2d はそのあと。

## 2026-12-13 3AI ハーネスの配置（進め方の変更）
- 日付: 2026-12-13
- 意図: 1つのチャットで進めると、書く役と確かめる役が同じ AI になる。QA（テスト）・実装・監査を別の AI に分け、間の機械（.ai_harness\runner.py）が約束を守らせる。人はどのタスクを進めるかと go を決める。
- やったこと: ai_harness.bat（メニュー 0〜5）、.ai_harness\runner.py、.ai_harness\pick_task.ps1（[1] でチェックボックスの窓。完了は TASKS.md の [x] だけから読み、窓は書かない）、.ai_harness\skills\ の3つ、docs\TASKS.md（共通前提と TASK-01〜06）、.gitignore（22行目の壊れを2行に分け、ハーネスの作業ファイルを除外）。窓は人が確認した（日本語の表示、design と manual はチェック不可、中身の表示、やめる）。
- 機械が確かめること: 新しいテストは直す前に落ちる、テストは sha256 で固定、書けるのは対象ファイルだけ、本数は足し算、保存の前に go、NG は元に戻す、完了ごとにコミット・push。意図の約束（全 AI）: テストと新しい関数・クラスの docstring、STATUS の記録の日付・意図・教訓の行に中身があること（「…」のままは不可）。
- テスト: 349 本 OK（companion のコードは変えていない）。runner.py t（自己検査。わざと欠けた例が見つかるか）OK。
- まだのこと: TASK-01 をハーネスで初めて通す（通しの実地確認はまだ）。R2d の残りは TASKS.md の TASK-01〜06。
- 教訓: `git status --porcelain` は未追跡のフォルダーを1行にまとめる。数を比べるときは `-uall` にそろえ、一覧の中身まで照合する。
- 教訓: このPCのコンソールは shift_jis。python の出力はファイルに書いてから UTF-8 で読む（.bat は chcp 65001 と PYTHONUTF8=1 で対処済み）。
- 教訓: 既存の文書に約束を足すときは、先に全文を読む。末尾に足しただけで、skills の古い行（「指示だけ」「3行以内」）とぶつかった。
- 教訓: 確かめる仕組みには、落ちる例を必ず用意する。最初の記録の確認は「意図」という語があるだけで通り、手本の「…」のままでも通っていた。

## 2026-12-13 3つの AI に事前に貼る前置きの置き場
- 日付: 2026-12-13
- 意図: チャットが圧縮されたり新しくなったりするたびに前置きを貼り直す手間をなくす。前置きと skills の食い違いを git で追えるようにする。
- やったこと: .ai_harness\preambles\ に 1_QA_preamble.md、2_CODER_preamble.md、3_AUDITOR_preamble.md を置いた（ファイルの中身がそのまま貼る文）。ai_harness.bat に [P1]〜[P3] を足した（その前置きをクリップボードにコピー）。前置きは、unittest、companion/、英字の APPROVE/REJECT、記録の日付・意図・教訓、意図の約束、安全の約束に合わせた。細かい決まりは毎回の依頼に任せる（食い違ったら依頼に従う）。
- テスト: 349 本 OK（コードは変えていない）。コピーは P1〜P3 と同じコマンドで実際に行い、ファイルと一致することを確かめた。
- まだのこと（宿題）: runner の穴。新しいテストファイルに unittest のテストが1本もない場合（pytest で書かれた場合など）、読み込みエラーを「直す前に落ちた」と数え、新しいテスト0本のまま先へ進んでしまう。「テストが0本なら止める」「読み込みエラーは赤と数えずに止める」の2つを足す。TASK-01 を通す前にやる。
- 教訓: 人が事前に貼る文も、機械が読む形（1行目の APPROVE/REJECT など）や今の約束とぶつかる。手で持つ文も git に置き、skills を直すときに一緒に見直す。

## 2026-12-13 runner の穴を直す・メニューを役の名前に
- 日付: 2026-12-13
- 意図: 赤（直す前に落ちる）は「テストが本当に何かを確かめている」証拠として使う。何も証明しない赤で先へ進むと、実装側が何をしても意味のある緑にできない。メニューは番号でなく役の名前で選べるようにし、どのタブに何を貼るかを迷わないようにする。
- やったこと: runner.py に red_problems を足し、[2] で次の場合は止めて QA に差し戻す: unittest のテストが0本、クラスの外のテスト関数、読み込みエラー（まだ無いモジュールとして許すのは、タスクの対象のうちまだ無いファイルだけ。R2e-6 の facilities.py のような場合）。自己検査に、作った例と、一時フォルダーで実際に unittest を走らせて読み込みエラーと失敗を起こし、出力の読み取りを確かめる例を足した。ai_harness.bat の P1〜P3 を T（tester）・P（programmer）・A（auditor）にし、[1]〜[4] の行に貼るタブの役を書いた。1_QA.md に同じ約束を1行足した。
- テスト: 349 本 OK（companion のコードは変えていない）。runner.py t OK。
- まだのこと: TASK-01 をハーネスで初めて通す。
- 教訓: 確かめる仕組みが読む出力の形（unittest の FAIL/ERROR の行）は、作った例だけでなく実際に走らせた出力で確かめる。
- 教訓: bat の if の ( ) の中の echo に「)」を書くと、そこで塊が閉じる。if の中の表示文には括弧を使わない（今回は書く前に気づいた）。
- 教訓: 実行中の .bat を書き換えると、開いている窓は古いままか壊れた動きになる。書き換えの前に窓を閉じ、あとで開き直す。

## 2026-12-13 ハーネス: outbox・線なしの受け取り・監査の範囲
- 日付: 2026-12-13
- 意図: 長い依頼をチャットに貼らずにファイルで添付できるようにし、クリップボードが上書きされても依頼を失わないようにする。``` の線を手で足す手間（実際に失敗した）をなくす。監査の差し戻しを、実装役が直せるものに絞る。
- やったこと: runner.py の set_clip が、タブ宛ての文を .ai_harness\outbox\（1_to_tester.md・2_to_programmer.md・3_to_auditor.md、毎回上書き）と logs\（日時つき）にも書く。[2]・[3] は線がなくても、1行目が FILE 行で、残りが Python として読め、名前だけの行（説明文）がなければ受け取る。[4] の依頼文に「テストは固定、コードで直せる指摘だけ直す」を入れた。bat に [O]（outbox を開く）。3_AUDITOR.md と監査役の前置きに「日本語で返す・REJECT は companion/ で直せるものだけ・テスト追加は『次のタスクで足すテスト:』・監査パックにないものは『確認できなかったこと:』・補助クラスは docstring の対象外」を追記。自己検査に、線あり・線なし・CRLF・BOM・説明文混じり3種・FILE 行なし・線の片割れの例を足した。
- テスト: 355 本（349 + TASK-01 の未コミット 6 本）OK。TASK-01 の head.py とテストはこのコミットに含めない。
- まだのこと: TASK-01 の続き（2回目の REJECT を [4] で渡した状態、retry=2）。監査パックに赤のログと sha256 を入れる改修。TASK-01b（保存の失敗・ログの失敗・run が直接例外を出す場合・門の拒否・既存の記録の保持・background）のテストを TASKS.md に足す。
- 教訓: PowerShell の関数は1要素の配列をほどいて返すので、配列として使うときは呼ぶ側で @(...) と包む（outbox_dump の1回目が [Char] の Trim で止まった）。ファイルで添付しても、AI が読む量は減らない。減るのは画面の散らかり。

## 2026-12-13 TASK-01 の分け直し（4往復で止めた）
- 日付: 2026-12-13
- 意図: 監査の差し戻しが4回続き、head.py の変更が +344/-7 行に膨らんだ。指摘は毎回、直す途中で新しく作った仕組み（同時実行の印、保存のやり直し、共有フラグ）から出ていた。テストで確かめられる範囲に絞り、失敗の道は先にテストで決めてから作るため、TASK-01 を基本の道に絞り、TASK-07（失敗の道）と TASK-08（同時実行、design）を足した。
- やったこと: 4往復目の head.py・テスト6本・current_task.json を results\ に控えた（*.<日時>-split.bak）。head.py を 334f212 に戻し、テストを外し、current_task.json を logs\ に移した。TASKS.md の TASK-01 に範囲と意図を書き足し、TASK-07・TASK-08 を TASK-01 の直後に足した。テスト6本は results\task01_tests_step2.md から [2] で置き直す（QA が書き、赤を確かめ済みのもの）。
- テスト: 349 本 OK（TASK-01 の6本を外した状態）。
- まだのこと: TASK-01 を [1] からやり直す。タブ2・タブ3は新しいチャットで前置きから始める。監査パックに赤のログと sha256 を入れる改修。
- 教訓: テストを固定したまま監査で失敗の道を求められても、実装役はテストのない分岐を足すしかなく、コードが膨らんで指摘が尽きない。失敗の道を扱うなら、先にテストのタスクにする。3往復で収まらなければ止めて分け直す。タスク番号は数字だけにする（runner の TASK_ANY_RX は TASK-\d+ なので、01a のような番号は読めない）。

## 2026-12-14 ハーネス v2（5役・有限の流れ）
- 日付: 2026-12-14
- 意図: 監査と修正の往復が終わらず（TASK-01 で4往復）、コピーや「どのキーを押すか」の手戻りも多かった。合格条件を先に固定して監査を合否判定だけにし、修正は1回まで、それでも否なら不合格で人に返す。改善案は止めずにストックし、品質管理と PM が扱う。人はキーを押すだけで進められるようにする。
- やったこと: runner.py を作り直した（[N] で今の段階を読んで次へ、毎回「次にやること」を表示、送る文は outbox\、読んだ返事は logs\、自分の依頼をコピーしたままなら止める、ブロックが読めない理由を表示、確認は y、[X] で中止、[K] 品質管理、[L] PM、[V] 承認）。ai_harness.bat を作り直した。前置きを5役分（テスター GPT-6.2 Sol、プログラマー Claude Opus 5.5、監査 Gemini 4 Carbon か Neon、品質管理 GPT-6.2 Sol、PM Gemini 4 Neon の想定）にし、1行目を役の名前にした。TASK-01 に合格条件 C1〜C6 を書いた。TASK-01 のやり直しの途中の状態は logs\ に移し、テスト6本は inbox\1.md に置いた（[1] のあと [N] で使う）。古い skills\ は使わなくなった（残してある）。
- テスト: 349 本 OK。自己検査 OK。
- まだのこと: 新しい流れで TASK-01 を通す。TASK-03・TASK-07 に合格条件を書く。HANDOFF の更新。
- 教訓: 合否の基準を先に決めずに「問題があれば差し戻し」と頼むと、監査は毎回新しい問題を見つけ、往復が終わらない。合否と改善は別の役にする。クリップボードを調べる道具は、貼り付けなしで動く形で渡す。PowerShell の関数の戻り値は @() で包む。

## 2026-12-14 TASK-01 重いジョブの前に heavy_job を current.json に書き、終わったら閉じる
- 日付: 2026-12-14
- 意図: SPEC-JOB-001 / BHV-061 / BHV-063 に従い、gpu_job ツールの実行中にプロセスが落ちても次の起動で検知・回復できるよう、LLM を降ろす前に heavy_job の running 記録を current.json に保存し、終了時および再起動時に適切に閉じる基本経路を実装する。
- やったこと: `companion/head.py` に `_heavy_job_open`、`_heavy_job_close`、`_recover_heavy_job` を追加し、gpu_job ツール実行前の保存、`try...finally` による終了時（正常・エラー・LLM アンロード失敗・例外）の更新、および起動時の running 記録の failed 回復と1行ログ出力を実装した。あわせて `companion/tests/test_heavy_job_state.py` を追加した。
- テスト: 349 + 6 = 355 本（全通過）
- 教訓: 失敗経路や同時実行制御を別タスク（TASK-07・TASK-08）に切り分けて基本経路に絞ったことで、`head.py` の差分を小さく保ち、仕様とテストの対応を明確に検証できた。

## 2026-12-14 TASK-07 の合格条件を決め、PM の取り込みを直した
- 日付: 2026-12-14
- 意図: TASK-07（heavy_job の失敗の道）をハーネスで選べるようにするため、今の head.py を読んで合格条件 C1〜C4 を決めた。失敗の作り方（current.write と atomic_write_json を、中身で選んで1回だけ失敗させる）を先に決め、テスターとプログラマーの食い違いをなくす。
- やったこと: TASKS.md の TASK-07 を書き直した（今の _heavy_job_open はログを書かないので「開く保存のあとのログの失敗」を外した。直す前から通る場合は合格条件にしない）。PM 追加が見出し「#」だけの4件になっていたのを、logs\20261214-212248_from5.log から TASK-09〜11 の3件として入れ直した（開始保存の失敗の案は TASK-07 の C1 にまとめた）。runner.py の PM 取り込みを pm_blocks() に分け、自己検査に PM の返事の形を足した。共通前提の基準を 355 本にした。
- 原因: runner の pm() が、タスクの終わりを探すときに見出しの1文字目だけを飛ばしていたため、「### 」が「## 」と読まれ、どのタスクも「#」だけに切られた。自己検査に PM の返事の形がなかったので見逃した。
- テスト: 355 本 OK（companion のコードは変えていない）
- 教訓: [K][L][V] は「通った」ではなく、書かれた中身まで見て確かめる。機械で取り込む形は、実際の返事の形を自己検査に入れる。コミットの題名の文字化けは PowerShell の表示だけで、UTF-8 で読めば正しい。
- これから: TASK-07 を [1] で選んで進める。TASK-09 は今のコードで満たしている見込みがあるので、承認は人が確かめてから。TASK-10・11 は design。

## 2026-12-14 TASK-07 heavy_job の失敗の道（保存の失敗と後始末の例外）
- 日付: 2026-12-14
- 意図: `heavy_job` の開始時・終了時の状態ファイル保存に失敗した場合でも頭（Head）を落とさず、LLM の不要なアンロードや running の残留、ツール結果や例外型の消失、および例外本文の漏洩を防ぐ。
- やったこと: `companion/head.py` に `_save_heavy_job_state` を追加して `current.json` と `failures.json` の書き込み失敗を `OSError` で捕捉・型名のみログ記録するようにし、`_heavy_job_open` 失敗時はメモリ上の `heavy_job` を元の状態に戻して `state_save_failed` を返す処理、`_heavy_job_close` 失敗時はツールの結果や例外型を保ったまま `record="save_failed"` を添えてメモリ上の閉じた記録をターン末尾の保存へ引き継ぐ処理を実装した。あわせて `companion/tests/test_task_07_heavy_job_save_failures.py` を追加した。
- テスト: 355 + 4 = 359 本（全通過）
- 教訓: 保存失敗の注入方法を「回数ではなく書き込む中身（`status=="running"` や `finished_at` の有無）で1回だけ失敗させる」と事前に共通化したことで、ターン末尾の保存による復旧まで含めてぶれなく検証できた。

## 2026-12-14 TASK-09 を「今のコードで満たしていた」として完了にし、回帰テストを入れた
- 日付: 2026-12-14
- 意図: TASK-09（門の拒否・L1 承認待ち・拒否で GPU の副作用が起きない）は、テスターのテストが直す前のコードで全部通り、ハーネスの赤の確認で止まった。今のコードが満たしていたため。落ちるテストをわざと作ると正しいコードを不合格にするので作らない。L1 の承認待ちと拒否を確かめるテストはほかになく、将来壊れたら気づけるよう、回帰テストとして人の承認で入れた（「新しいテストは直す前に落ちる」の例外。例外は人が決め、ここに記録する）。
- やったこと: テスト companion/tests/test_task_09_gpu_gate_side_effects.py を logs\20261214-215837_from1.log の控えから取り出して置いた（2 本）。TASKS.md の TASK-09 を [x] にし、結果の行を足した。runner.py の [V] に approve_note() を足し、注に「直す前でも通る」とあるタスクは承認の前に警告を出す（自己検査に1件）。PM の前置きに、確かめるだけの案には「直す前でも通る見込み」と書く決まりを足した。
- テスト: 359 + 2 = 361 本 OK
- 教訓: 「見込みがある」と TASKS.md の注に書くだけでは止まらない。止めたいことは承認の画面に出す。PM はコードを見ていないので、確かめるだけの案は、直す前でも通る見込みを書かせる。
- これから: TASK-07 と TASK-09 は完了。[1] で選べる code のタスクは今はない。次は design（TASK-02 を決めると TASK-03 が書ける。TASK-08・10・11）を人と決める。HANDOFF の更新は残り。

## 2026-12-14 TASK-12 heavy_job の保存失敗ログで例外が出ても復元と結果返却を止めない
- 日付: 2026-12-14
- 意図: `Head._save_heavy_job_state()` で保存の `OSError` を捕捉した直後の `log_event()` がさらに例外を出しても、開始時の状態復元と終了時のツール結果返却を止めず、例外の本文も LLM に渡さないようにする。
- やったこと: `companion/head.py` に `Head._log_save_failed()` とメモリ専用の `self.log_failure` を追加し、保存失敗ログの例外を捕捉して型名のみを保持するように変更した。あわせて `companion/tests/test_task_12_heavy_job_log_failures.py` を追加し、保存と直後のログが二重失敗した際の状態復元・結果返却・例外本文の非漏えいを検証した。
- テスト: 361 + 2 = 363 本（全通過）
- 教訓: なし

## 2026-12-14 TASK-14 failures.json の保存・ログ二重失敗と保存失敗ログの引数を確かめる
- 日付: 2026-12-14
- 意図: `Head._save_heavy_job_state()` で `current.json` 保存成功後に `failures.json` 保存と `log_event()` が二重失敗しても開始取消や終了結果の保存失敗化をせず `self.log_failure` に型名が残ること、および保存失敗ログの引数に `save_failed`・対象ファイル・例外の型名のみが渡り例外本文が含まれないことを検証する。
- やったこと: `companion/head.py` の `Head._log_save_failed()` で `log_event()` の種別を `"save_failed"` にし、引数として対象ファイル名と例外の型名のみを渡すように整理した。あわせて `companion/tests/test_task_14_heavy_job_failure_logging.py` を追加し、開始・終了それぞれの `failures.json` とログの二重失敗時の動作および保存失敗ログ引数・LLM 入力の非漏えいを検証した。
- テスト: 363 + 3 = 366 本（全通過）
- 教訓: なし

## 2026-12-15 TASK-02 失敗の3点報告の形を決めた・品質管理と PM の線引き
- 日付: 2026-12-15
- 意図: R2d の本筋に戻るため、失敗の3点報告の形を決めて TASK-03 を [1] で選べるようにする。あわせて、品質管理が毎回改善を挙げ、PM がそれを細かいタスクに分け続けて（TASK-12→14→16）往復が別の形で戻ってきたので、件数ではなく「困ること」と「起きる道筋」で線を引く。細かい所までケアすること自体は続ける。
- 決めたこと（TASK-02）: say kind=report、項目 text・stage・error・next。文は頭の固定表から選び LLM に作らせない（SPEC-GATE-006）。報告のあともターンを続け、LLM へのツール結果は今のまま。段階の語は体への約束（DESIGN v0.16 追記）。「報告でターンを終える」は、results の下のコピーで試して既存テスト3本が落ちたので取りやめた。
- やったこと: DESIGN.md を v0.16 に（末尾に「v0.16 追記」）。TASKS.md: 基準 366、TASK-02 を [x]、TASK-03 に合格条件 C1〜C6（対象は head.py だけ）、TASK-13・15・16 に保留の行、TASK-17（4面図、design）。test_r2e8.py 211 行目を「report を除いた say が reply 1つ」に緩めた（人の承認。既存テストを書き換えない約束の例外で、211 行目は報告を出さない前の仕様に基づいていたため）。runner.py: 教訓の「なし」を受け付けない、品質管理・PM の依頼に線引きを足す、PM の取り込みで重大度・困ること・起きる道筋と中・小の上限を機械で確かめる、「後回し:」の行を quality\backlog.txt にためる、自己検査を足した。品質管理と PM の前置きに重大度の4段と線引きを足した。
- 線引き: 重大度は 重大（門・承認・秘密が漏れる、データが消える、頭が落ちる）／大（仕様違反、使う人に見える誤動作）／中（失敗の道の穴）／小（読みやすさ・ログ・名前）。重大と大は件数の上限なし、中と小は1回2件まで（ユーザーの判断: 重大が2件を超えたときに捨てたくない）。どの案にも「困ること」と「起きる道筋」が要る。道筋が不明な案と3件目からの中・小は backlog に回し、R2d の区切りで人が見る（捨てない）。重大と大が5件以上なら窓に注意を出す。完了したタスクの改善のさらに改善は重大か大のときだけ。
- テスト: 366 本 OK（本数は変わらない。211 行目の緩和は本数を変えない）
- 訂正: 2026-12-14 の TASK-09 の節の「[1] で選べる code のタスクは今はない」は、その時点の話（そのあと TASK-12・14 を承認して進めた）。
- 教訓: 2026-12-15 の1回目の書き込みは、runner.py に行を差し込むとき改行を落とし、`return        prob = pm_limits(news)` という読めない行を作って構文の検査で止まった（元に戻した）。目印の行があるかだけを見て、差し込んだあとの形を見ていなかった。これからは組み立てた .py を書き込む前にメモリの上で構文の検査をし、差し込む場所は実物の行全体と前後の行で決める。
- これから: [1] で TASK-03（始める前に、この書き込みの結果ファイルの「確認用」をアシスタントが見る）。品質管理と PM の線引きは依頼に入るので、タブ4・5の前置きは貼り直さなくてよい（新しいチャットにするときは .ai_harness\preambles の新しい前置きを使う）。

## 2026-12-15 役とモデルの表（TPAHM）を窓と最初の文に出す
- 日付: 2026-12-15
- 意図: 5つのタブのどれにどのモデルを使っているか覚えきれず、タブを消したら分からなくなった。表を .ai_harness\roles.txt の1か所に置き、窓のいちばん上・「次にやること」の行・新しいチャットの最初の文（チャットのタイトルになる1行目）をそこから作る。モデルを替えるときは roles.txt だけ書き換える。
- やったこと: roles.txt を足した（T テスター GPT-6.2 Sol、P プログラマー Claude Opus 5.5、A 監査 Gemini 4 Carbon、H 品質管理 GPT-6.2 Sol、M PM Gemini 4 Neon）。runner.py: 窓の上に表、画面の「タブN」に頭文字・役・モデルを足す、[T][P][A][H][M] は runner.py pre N で1行目を roles.txt から作ってコピー（前置きのファイルは変えない）、自己検査4件。ai_harness.bat: [T]〜[M] を runner.py pre N に、説明の行を直した。
- テスト: 366 本 OK（companion は変えていない）
- 教訓: どのタブにどのモデルを使ったかがチャットの中にしか残っておらず、タブを消すと分からなくなった。設定はファイルに置き、画面はそこから作る。PM のモデルはユーザーの記憶（Gemini 4 Neon）とアシスタントの記憶（Carbon）が違った。違うときはユーザーの記憶を採り、記録に残す。
- これから: [T][P][A][H][M] で5つのタブを作り直し、[1] で TASK-03。ログの回数を数える既存テスト（test_task_12・14、test_heavy_job_state、test_task_09）は報告を出さない道だけを見ているので、TASK-03 の報告とはぶつからない見込み（roles_dump で確認）。

## 2026-12-15 TASK-03 3点報告を出す（TASK-02 で決めた形）
- 日付: 2026-12-15
- 意図: gpu_job ツール（comfy_generate）の失敗時に、外部テキストや例外本文の混入を防ぎつつ（SPEC-GATE-006）、利用者へ状況・段階・次の手順を固定表から安全に報告し、そのまま LLM の通常応答も継続させるため。
- やったこと: `companion/head.py` に固定表 `GPU_REPORT_STAGES` と `GPU_REPORT_LINES` および `_gpu_report` を追加し、`say` で追加項目をイベントとログの双方へ記録できるように拡張した。gpu_job 実行後のエラー時に `kind=report` の `say` イベントを1つ出し、LLM へのツール結果（`res`）は変更せずターンを継続するようにした。また、`Gate` へのツール登録時に辞書のキー名を `decl` の `name` に揃えるようにした。あわせて `companion/tests/test_task03_gpu_report.py`（6本）を追加した。
- テスト: 366 + 6 = 372 本（全件 OK）
- 教訓: `say` に `**extra` を渡す際、`type`・`ts`・`say_kind` などの予約キーと衝突しない項目名（`stage`、`error`、`next`）に限定して扱うことで、イベントと JSONL ログの整合性を安全に保てる。

## 2026-12-15 TASK-19 ComfyUI 未起動時の接続失敗から3点報告までを理由語の差し替えなしで確かめる
- 日付: 2026-12-15
- 意図: ComfyUI 未起動（接続拒否）時に、理由語の差し替えなしで実クライアント・実ツール・Head を一気通貫で通し、LLM アンロード後の失敗として利用者に具体的な ComfyUI 起動案内を出しつつ、ジョブ状態が確実に閉じられ例外本文も漏れないことを保証するため。
- やったこと: `companion/head.py` の `GPU_REPORT_LINES["comfy_not_running"]` の文言と次の手順に「ComfyUI」を明記し、起動すべきプログラムが利用者に分かるように改善した。あわせて偽 HTTP 接続で `ConnectionRefusedError` を発生させ、実クライアント・実ツール・Head を通して報告イベント・`current.json` の終了記録・ログおよび LLM へのツール結果の秘匿性を検証する `companion/tests/test_task19_comfy_connection_refused.py`（2本）を追加した。
- テスト: 372 + 2 = 374 本（全件 OK）
- 教訓: テストでツールの返り値（理由語）を直接差し替えると実クライアントからツール境界までの例外変換の退行を見逃すため、HTTP 接続層だけを偽にして実経路を通す回帰テストが有効である。

## 2026-12-15 TASK-04 滞在の3レベルを決めた・テストの案のランク・記録の日付
- 日付: 2026-12-15
- 意図: R2d の残り（滞在）を code のタスクにして、また [1] から進められるようにする。あわせて、品質管理がテストの甘さの案を「大」にして「改善の改善は重大か大だけ」の線をすり抜けたこと（TASK-19 のあとの2件）と、AI が記録の日付を前の日にしたこと（TASK-03・19）を直す。
- 決めたこと（TASK-04、全部おすすめ）: 在宅は頭の中の状態でプロセスは止めない。メモリだけに持ち、再起動したら home。gpu_job で model_warm、終わったら process_warm、5分か3往復で home。5分は server の tick が頭を呼んで数える。体へは state イベントの stay と stay_reason で伝える（案は type=stay のイベントだったが、既存テストのイベントの並びとぶつかるので変えた）。free_model_api は null のまま（/free の効き目を測っていないため。TASK-05 のあとで書く）。
- 確認したこと（design04_dump3）: server.py の Hub は頭の呼び出しも tick も1つのロックで順に通す。TASK-08 に書き足した。
- やったこと: DESIGN.md v0.17（末尾に「v0.17 追記」）。TASKS.md: 基準 374、TASK-04 を [x]、TASK-21（滞在、合格条件 C1〜C6、対象は head.py と server.py）、TASK-05 と TASK-08 に1行ずつ。runner.py: 品質管理と PM の依頼に「種類がテストの案は、不具合の道筋がなければ中まで」、合格したとき記録の日付を今日に直す（fix_record_date、自己検査1件）。STATUS の TASK-03・19 の記録の日付を 2026-12-15 に直した。冒頭を今の状態にした。
- テスト: 374 本 OK（companion は変えていない）
- 教訓: 新しいイベントの種類を足す案は、ターンが返すイベントの並びを固定で確かめる既存テストと必ずぶつかる。決めの段階で既存テストの確かめ方を見てから形を決める。AI は日付を自分の感覚で書くので、日付はハーネスが入れる。ランクだけの線引きは、ランクを上げるとすり抜けられる。種類ごとの上限も書く。
- これから: PM の返事（TASK-19 のあとの2件）を [L] で読み、[V] では「直す前でも通るか確かめる」タスクは承認しない。[1] で TASK-21。

## 2026-12-15 TASK-21 を止めてやり直す（テストの準備が R2e-6 と両立しなかった）
- 日付: 2026-12-15
- 意図: テスターの「施設が2つ」のテストが、2つ目の yaml の id をファイル名と違う workshop のまま置いていた。facilities.py（42 行目）はこれを壊れた施設として扱い、頭は起動の時点で止まる（R2e-6）。プログラマーは R2e-6 を守ったままでは通せないと返した。テストは sha256 で固定されていてプログラマーには直せないので、修正の1回を使わずに [X] で止め、仕様に準備の決まりを足してやり直す。
- やったこと: TASKS.md の共通前提に「テストの準備は既存の読み込みの決まりに合わせる」を足した。TASK-21 に、施設を2つにするテストの注と、server.py にもとからある except: pass を直してよいことを足した。合格条件は変えていない。
- テスト: 374 本 OK（companion は変えていない）
- 教訓: テストの準備のファイルが既存の読み込みの決まり（ファイル名と id の一致）に合っていないと、正しい実装でも通らない。プログラマーが「両立しない」と言ったら、まず実物の決まり（facilities.py と head.py）で確かめ、テストのほうが悪ければ人が仕様に準備の決まりを書いて最初からやり直す。R2e-6 のような安全側の止め方は、テストを通すために緩めない。
- これから: [1] で TASK-21 を最初から。プログラマーと監査は新しいチャット（[P]・[A]）。

## 2026-12-15 TASK-21 滞在の3レベルを頭に持つ（TASK-04 で決めた形）
- 日付: 2026-12-15
- 意図: 体（R6）がキャラクターの居場所を決めるための滞在状態（home・process_warm・model_warm）を頭のメモリ上の1か所で管理し、ターンが返すイベントの並びを壊さずに state イベントの項目として体へ伝える。
- やったこと: `companion/head.py` に施設条件の判定（数値型の `idle_return_sec` と `turn_limit` を持つ `installed: true` の施設がちょうど1つのときのみ有効）、`gpu_job` 実行開始・終了・無操作秒数・連続会話回数によるレベル遷移と `kind=stay` ログ出力、`stay_fields()` と `stay_tick()` を実装した。`companion/server.py` で接続時・ユーザーターン終了時・`Hub.tick()` での無操作遷移時に `state` イベントへ滞在項目を追加し、あわせて既存の `except ...: pass` を例外本文を残さない形に整理した。
- テスト: 374 + 8 = 382 本（全テスト OK）
- 教訓: 複数施設のテストデータを一時フォルダーに作るときは、起動時の施設ローダーの整合性検査（R2e-6）で止まらないよう、ファイル名と YAML 内の `id` を両方とも揃えて変える必要がある。

## 2026-12-15 TASK-22 Hub._call の head_error ログから例外本文を除き型名だけを記録する
- 日付: 2026-12-15
- 意図: `Hub._call` が捕捉した例外の本文に含まれるおそれがある秘密情報や非公開パスが JSONL ログに残らないよう、共通前提どおり例外の型名だけを記録する。
- やったこと: `companion/server.py` の `Hub._call` で `head_error` ログに出力する `error` の値を `repr(e)` から `type(e).__name__` に変更し、実 JSONL ログ・クライアント送信イベント・ログ書き込み `OSError` 時の継続動作と非保持を検証するテスト（`test_task22_hub_head_error.py`）を追加した。
- テスト: 382 + 2 = 384 本（全テスト OK）
- 教訓: クライアントへの返却文字列を型名だけに絞っていても、内部向けの `log_event` に `repr(e)` や `str(e)` を使うとログファイル経由で例外本文が漏えいするため、ログ出力の引数も必ず `type(e).__name__` に統一し、書き込み失敗時も含めて入口に渡る値を検査する。

## 2026-12-15 TASK-23 L1 承認経由で変化した滞在状態も体へ通知する
- 日付: 2026-12-15
- 意図: L1 承認カード経由で GPU ジョブなどが実行されて頭の滞在状態が変化した際、接続済みの体に終了時の滞在状態が通知されず表示が `home` のまま残る不具合を解消する。
- やったこと: `companion/server.py` の `Hub` にロック取得を含まない内部ヘルパー `_run` を切り出し、`on_text` の `approval_response` 分岐で同一ロック内にて承認処理前後の `_stay()` を比較して、変化があった場合のみ滞在付きの `state` イベントを追加配信するよう修正した。あわせて `companion/tests/test_server_l1_stay.py` を追加し、承認時と拒否時の挙動を検証した。
- テスト: 384 + 2 = 386 本（全通過）
- 教訓: ロックを持つラッパー関数（`_call`）の前後で状態スナップショットを比較したいときは、ロックなしの本体（`_run`）を切り出して呼び出し側で1つのロック区間にまとめると、競合を防ぎつつ既存の例外処理もそのまま共有できる。

## 2026-12-15 TASK-24 滞在ログの書き込み失敗で GPU ジョブの実行と結果返却を止めない
- 日付: 2026-12-15
- 意図: 滞在遷移ログ（`kind="stay"`）の書き込み失敗（`OSError` など）が原因で GPU ジョブ本体の実行が中断されたり、完了後のツール結果や終了時の滞在状態が `finally` からの例外で失われたりするのを防ぐ。
- やったこと: `companion/head.py` の `Head._stay_set` でメモリ上の滞在状態を更新したあとの `log_event("stay", ...)` を `try-except` で囲み、失敗時は例外本文を捨てて型名だけを `self.log_failure` と `log_failed` イベントに残すようにした。あわせて `companion/tests/test_task_24_stay_log_failures.py` を追加し、開始時・終了時それぞれの滞在ログ障害でも GPU ジョブの実行・結果返却・状態遷移が保たれ、例外本文が漏れないことを検証した。
- テスト: 386 + 2 = 388 本（全通過）
- 教訓: 状態遷移メソッドでメモリ更新のあとに監査・記録ログを書く場合、ログ出力の例外が呼び出し元の `try/finally` を突き破ると本処理の実行結果まで巻き込んで失うため、記録系の失敗は遷移処理内で捕捉して型名のみ残す境界を設けるべきである。

## 2026-12-15 TASK-24 滞在ログの書き込み失敗で GPU ジョブの実行と結果返却を止めない
- 日付: 2026-12-15
- 意図: 滞在遷移ログ（`kind="stay"`）の書き込み失敗（`OSError` など）が原因で GPU ジョブ本体の実行が中断されたり、完了後のツール結果や終了時の滞在状態が `finally` からの例外で失われたりするのを防ぐ。
- やったこと: `companion/head.py` の `Head._stay_set` でメモリ上の滞在状態を更新したあとの `log_event("stay", ...)` を `try-except` で囲み、失敗時は例外本文を捨てて型名だけを `self.log_failure` と `log_failed` イベントに残すようにした。あわせて `companion/tests/test_task_24_stay_log_failures.py` を追加し、開始時・終了時それぞれの滞在ログ障害でも GPU ジョブの実行・結果返却・状態遷移が保たれ、例外本文が漏れないことを検証した。
- テスト: 386 + 2 = 388 本（全通過）
- 教訓: 状態遷移メソッドでメモリ更新のあとに監査・記録ログを書く場合、ログ出力の例外が呼び出し元の `try/finally` を突き破ると本処理の実行結果まで巻き込んで失うため、記録系の失敗は遷移処理内で捕捉して型名のみ残す境界を設けるべきである。

## 2026-12-15 TASK-27 新規接続の体には初期通知を最初に届け、接続前の一斉配信を混ぜない
- 日付: 2026-12-15
- 意図: 既存接続への送信遅延中などに新しく接続した体へ、接続前に確定していた一斉配信が初期通知（`state` 等）より先に届いてイベント列が不整合になる問題を防ぐ。
- やったこと: `companion/server.py` の `Hub` で、一斉配信の宛先を送信取り出し時ではなくキュー登録時点の登録済み接続（`set(self.clients)`）に固定し、`initial` 用の `_enqueue_initial` でキュー待機中の一斉配信から当該接続を除外したうえで初期通知を積むように変更した。また `_deliver` で送信時に切断済みの接続をスキップするようにし、`companion/tests/test_server_task27.py` に `threading.Event` を用いた検証テスト 3 本を追加した。
- テスト: 390 + 3 = 393 本
- 教訓: 接続登録（`add`）と初期状態確定（`initial`）が別ロック区間で呼ばれる構造では、キュー投入時の宛先固定だけでは両者の隙間に積まれた一斉配信が初期通知より先に届き得るため、初期通知を積む同一ロック内で待機中の一斉配信の宛先集合から自分を除外する二段構えが必要になる。

## 2026-12-15 TASK-28 を保留、runner が保留のタスクを選ばない、大の付け方を決める
- 日付: 2026-12-15
- 意図: TASK-28 の合格条件 C1 が TASK-22 のテストと両立せず、プログラマーと止まった。TASK-22〜27 と server.py の Hub への改善が続き、重大度も大に寄っていたため、実害（画面に1行余分に出るだけ）に合わせて保留にし、R2d の本筋（TASK-05・06・17）に戻る。
- やったこと: TASKS の TASK-28 に保留の行と再開するときの直し方（Hub.connect で登録と初期通知を同じロックの中で行う）を書いた。runner の selectable が行の先頭の「- 保留（」を見て選ばないようにし、窓に「[保留・人が見直す]」と出し、自己検査を足した。品質管理と PM の規則（runner の RANK_RULES・PM_RULES と前置き4・5）に、大は本物の入口からの道筋があるときだけ、同じファイルが3タスク続いたら重大だけ、合格条件は既存テストの呼び方とぶつからないか考える、を足した。companion は変えていない。
- テスト: 393 本（companion は変更なし）
- 教訓: 合格条件は既存のテストが前提にしている呼び方と照らしてから承認する（TASK-22 のテストは add だけで on_text を送っていた）。TASK-13・15・16 の保留の行は runner が読んでおらず、選ばれなかったのは design だからだった。書いた決まりを機械が読んでいるかは、コードで確かめる。git log の文字化けは PowerShell の表示だけで、コミット名は UTF-8 で正しい。runner.py に def finish が2つある（857・892行目）のは次に runner を直すときに確かめる。

## 2026-12-16 R2d の区切りの見直し（TASK-08・10・11・13・15・16・20・25）
- 日付: 2026-12-16（振り分けを決めたのは 2026-12-15。HANDOFF-20261215 §2）
- 意図: R2d で作るもの（heavy_job の記録・失敗の3点報告・滞在の3レベル）が済み、ハーネスで選べる code タスクがなくなった。品質管理と PM が積んだ design・保留のタスクを、実害と今のコードに照らして振り分け、本筋（TASK-05・17・06）に戻る。
- やったこと: DESIGN を v0.18 にし、末尾の追記に TASK-08・10・11・13・16 の決めを書いた（どれも今の動きを正とし、コードは変えない）。TASKS で TASK-08・TASK-10・TASK-11・TASK-13・TASK-16・TASK-25 を閉じ、TASK-15 を却下、TASK-20 を TASK-18 にまとめ、共通前提の基準を 393 本に直した。TASK-18 には、comfy_generate が 253・269 行目で ValueError の本文を理由の語にしていることをメモした。TASK-28 は保留のまま。STATUS の冒頭（最終更新・段階・コードの最終変更・読む順番・テストの基準）とダンプの約束を直した。companion は変えていない。
- テスト: 393 本（companion は変更なし）
- 教訓: PowerShell で git の出力を読むときは UTF-8 にし、ls-files に -c core.quotepath=false を付ける（日本語のファイル名が化けてダンプが止まった）。決めるだけの design タスクの多くは、今のコードの動きを確かめれば「今の動きを正とする」で閉じられた。品質管理の案は、承認の前に今のコードで確かめる。書き込みスクリプトは HEAD を決め打ちで確かめるので、間に HANDOFF のコミットが入ると止まる（前のスクリプトは 8176d54 を見ていた）。区切りの書き込みは HANDOFF のコミットより先にするか、HEAD の値を作り直す。

## 2026-12-16 VRAM の実測（TASK-05）
- 日付: 2026-12-16
- 意図: /free で ComfyUI がどれだけ手放すかを確かめ、施設の stay.free_model_api に "/free" を書くかを決める（DESIGN v0.17 追記）。あわせて、生成の前後の LLM と ComfyUI の量と、最初の返事の遅さ（TASK-06 の材料）を測る。
- 測り方: AgentUser の PowerShell で1秒ごとに CSV に記録した。全体は nvidia-smi の memory.used（プロセスごとの量は Insufficient Permissions か N/A で取れない）。ComfyUI と Ollama の分は、Windows の GPU プロセスメモリ（CIM の GPUProcessMemory の DedicatedUsage）のうち、ComfyUI と同じ GPU（LUID）の分だけを足した（別の GPU の値が混ざり、StreamDeck が 78,948MB と出たため）。ComfyUI の /system_stats の torch_vram_total はピークでも 2.8GB しか出ず、使っている量を表さない。Ollama の /api/ps は、VRAM が増えてから約 11 秒遅れてモデルを出す。記録は results\r2d_vram_20261216-195416（csv・summary）、results\r2d_vram_D_20261216-200921（csv・summary）、results\r2d_vram_logs_20261216.txt。
- 結果（MiB）: 起動直後は全体 約 2,400、ComfyUI 336、LLM なし。会話のあと（glm-4.7-flash）は全体 約 21,800、LLM 18,896（/api/ps の size_vram）。
- 結果（頭から1枚、19:56）: LLM を降ろすと全体 2,472 → 生成のピークで全体 12,026・ComfyUI 9,879 → 生成の最後の /free で全体 2,622・ComfyUI 471 → LLM が戻って全体 21,935。生成は約 10 秒、LLM の読み込み直しを含む返事は 5.48 秒。滞在のログは model_warm → process_warm の順に出た（TASK-21 の実機での確認）。
- 結果（/free の効き目）: LLM を降ろし、/prompt に companion\workflows\sdxl_txt2img.json を送って1枚生成し、/free は送らない。生成のあと ComfyUI 7,031（全体 9,042）が 30 秒変わらなかった。/free を送ると1秒で ComfyUI 407（全体 2,418）。/free で約 6.6GB 手放す。
- 結果（LLM を載せたまま生成）: 全体が 23,776 / 24,564 まで上がり、ComfyUI はモデルを載せきれなかった（ピーク 2,630）。生成の前に LLM を降ろす今の作り（SPEC-VRAM-001）が要る。
- 結果（最初の返事）: LLM が載っていない状態から 17.8 秒（TASK-06 に書いた）。
- 決めたこと（b を選んだ）: stay.free_model_api は null のままにした。今の companion のコードは free_model_api を読まず（comfy_client が生成のたびに /free を呼ぶ）、書いても動きが変わらないため。読む所（連続生成 BHV-069 など）を作るときに "/free" を書き、実物の施設で null を確かめている既存テスト test_facilities.py 127 行目も、そのとき人の承認で直す。
- 測っていないもの: E（VRoid Studio と同時）。3D・2D のソフトがまだ何も入っていないため。VRoid Studio を AgentUser に入れてから測る（TASK-17）。
- テスト: 393 本（companion は変更なし）
- 教訓: ComfyUI の画面から直接生成しない（足りない部品のダウンロードを促される。モデルの取り込みは L1 の承認カードを通す決まり）。直接送るときは /prompt に companion\workflows\sdxl_txt2img.json を送る。/free の効き目を測るときは LLM を先に降ろす（載せたままだと ComfyUI がモデルを載せきれず、比べられない）。測定の手順はキーを押させる形にせず、1本のスクリプトで順に進める。手順を書く前に、使う道具が入っているか、どのユーザーでどこに置くかを STATUS と HANDOFF で確かめる（VRoid Studio が入っている前提で手順を書いてしまった）。書き込みスクリプトは、値を変えるファイルを読む既存テストを先に探す（1回目は test_facilities の test_real_folder が実物の workshop.yaml の null を確かめていて止まり、元に戻した）。

## 2026-12-16 理由の語の決め（TASK-18）
- 日付: 2026-12-16
- 意図: 3点報告と LLM へのツール結果に、外部の値や例外の本文が理由の語として出る道があるかを確かめ、表にない語の扱いを決める（TASK-18。TASK-20 をまとめた）。
- 確かめたこと（results\task18_dump1_20261216-211759.txt、results\task18_dump2_20261216-211933.txt）: comfy_generate が返す語はどれも自分のコードの決まった語で、外部の値が入る道は今はない。tools_comfy.py の str(e) の3か所（161・253・269 行目）は、try の中に処理を足すと本文がそのまま出る形。head.py の報告の表は3語だけで、DESIGN v0.16 追記の段階の表が入っていなかった（no_out_dir などが unknown、comfy_status_500 などが external_error になる）。comfy_generate は external の印がないので、LLM へのツール結果には comfy_status_500 がそのまま渡る。
- 決めたこと: DESIGN v0.20 追記。出所で閉じる、表を埋める、表にない語は TASK-03 C3 のまま、LLM へのツール結果は今のまま。
- 足したタスク: TASK-29（code。理由の語を出所で閉じ、報告の表を埋める）、TASK-30（code。head.py の llm_error のログの repr(e) を型の名前にする。ダンプで見つけた）。どちらも承認済み（2026-12-16）。
- テスト: 393 本（companion は変更なし）
- 教訓: 同じ名前の関数がいくつもあるファイル（tools_comfy.py の run）を、ダンプで名前の重なりを除いて出すと、目当ての関数が出ない（1回目で comfy_generate が出なかった）。関数は行の範囲かクラスごとに出す。DESIGN に書いた表は、実装と突き合わせるテストがないとずれる（v0.16 の段階の表）。

## 2026-12-16 TASK-30 LLM の呼び出しの失敗のログに例外の本文を残さず、型の名前だけにする
- 日付: 2026-12-16
- 意図: LLM 呼び出しが例外を出した際、ログ（jsonl）の `llm_error` 行に `repr(e)` で接続先 URL やライブラリの本文が残るのを防ぎ、「例外の本文は捨て、型の名前だけを使う」という共通前提にそろえるため。
- やったこと: `companion/head.py` の `llm_error` ログ出力で `error=repr(e)` を `error=type(e).__name__` に変更し、`RuntimeError` および `requests.exceptions.ConnectionError` 発生時にログ・返却イベント・後続ターンの LLM 入力へ例外本文や URL が漏れないことを確かめる単体テスト（`companion/tests/test_task30_llm_error.py`）を 2 本追加した。
- テスト: 393 + 2 = 395 本（全テスト OK）
- 教訓: 例外処理のテストでは失敗した直後のログや返却イベントだけでなく、次のターンまで進めて LLM に実際に渡る履歴（`messages`）を `deepcopy` で記録・検査することで、状態や履歴経由での例外本文の混入も確実に防げる。

## 2026-12-17 TASK-29 理由の語を出所で閉じ、comfy_generate の語をすべて報告の表に載せる
- 日付: 2026-12-17
- 意図: `tools_comfy.py` の `str(e)` の3か所で将来例外が増えたときに例外本文が理由の語として漏れるのを防ぐとともに、`DESIGN.md` v0.20 追記の表を `head.py` に反映して `comfy_generate` のすべての失敗理由で具体的な段階と次の手を利用者へ案内できるようにするため。
- やったこと: `companion/tools_comfy.py` に `_origin_reason` と箇所ごとの許可語集合（`QUERY_REASONS`・`PROMPT_REASONS`・`WORKFLOW_REASONS`）を追加して未登録の例外本文を既定語に丸め、`companion/head.py` の `GPU_REPORT_STAGES`・`GPU_REPORT_LINES` と `_gpu_report` に v0.20 の全理由語および `comfy_status_` 3桁対応を追加し、AST による見張りテストを含む単体テスト（`companion/tests/test_task29_comfy_reasons.py`）を 5 本追加した。
- テスト: 395 + 5 = 400 本（全テスト OK）
- 教訓: 理由の語を増やす箇所と利用者向けの報告表が別ファイルに分かれている場合、ソースコードを AST で走査して返りうる理由語を集める見張りテストを置き、かつ期待値を本体の辞書ではなく `DESIGN.md` の表から直接読み取る形にしておくと、実装側の載せ忘れや転記ミスを二重に防げる。

## 2026-12-17 TASK-30・TASK-29 の確認と教訓
- 日付: 2026-12-17
- 意図: ハーネスで作った TASK-30 と TASK-29 を、合格条件と安全の約束に照らして人の側でも確かめ、つまずいた所を次に生かす。
- 確かめたこと（results\after_harness_check_20261217-014510.txt）: HEAD a87dc45 で origin と一致、作業ツリーは空、自己検査 OK（選べるタスクなし）、テスト 400 本 OK（393＋TASK-30 の2本＋TASK-29 の5本）。変えたコードは head.py と tools_comfy.py だけで、既存のテストは書き換えていない。str(e) は tools_comfy.py の _origin_reason の比べる所だけに残り、本文は返さない。報告の表は DESIGN v0.20 の表の 22 行を足し、今ある3語は変えていない。comfy_status_ と3桁の数字の語は報告の中だけで1行として扱い、SAFE_ERROR は変えていない。
- 教訓1: runner の自己検査は `python .ai_harness\runner.py t`（命令の表の "t"）。--selftest のような引数はない（2026-12-16 に、確かめずに引数を決めて一度止まった）。
- 教訓2: ハーネスは DESIGN.md をプログラマーに添付しない。code のタスクが DESIGN の表や値に頼るときは、原文を TASKS の目的・仕様に写す（TASKS の共通前提に足した）。TASK-29 では材料が届かず、プログラマーが2回止まった。
- 教訓3: test_task29_comfy_reasons.py は、DESIGN.md の v0.20 を含む見出しの節の Markdown の表（理由の語 | 段階 | text | next、1行1語）を読み、頭の報告と照らす。表の形を変えたり、節を分けたりすると、このテストが落ちる。表を直すときはテストも見る。DESIGN に箇条書きで書いた表は機械で読めないので、照らす表は最初から Markdown の表で書く。
- 教訓4: テスターのテストを読まずにプログラマーへの補足（「今ある3語は DESIGN と照らさない」）を書き、テストと食い違った。補足を書く前に、そのテストを読む。

## 2026-12-17 VRoid Studio と Blender の導入
- 日付: 2026-12-17
- 意図: TASK-17（4面図）の前に、決めてあった置き場所（AgentUser、A:\ の下、paths.yaml に行を足す。Blender は 12-08 の決めで zip 版、設定もフォルダの中）でソフトを入れる。
- 一度目のまちがい: winget の既定で入れたら C:\ に入った（Blender は C:\Program Files の MSI、VRoid は AppData\Local\Programs）。TASK-17 の前提と STATUS の決めを読まずに winget を勧めたため（results\install_3d_20261217-015216.txt、install_where_20261217-020120.txt）。
- 入れ直し（results\reinstall_3d_20261217-020657.txt）: 両方を winget でアンインストールした。Blender は公式の zip（blender-5.3.1-windows-x64.zip、公式の .sha256 と照合）を A:\Blender\ に展開し、blender.exe の隣に portable\ を作った（公式マニュアルのやり方。一度起動して portable\config\recents.toml ができるのを確かめた）。VRoid は同じインストーラー（Inno、winget の SHA256 と照合）を /DIR で A:\VRoidStudio\2.3.0\ に入れた。スタートメニューに「Blender 5.3 (A)」（AgentUser 用）を作った。.blend の関連付けはない。
- 後片付け（results\launch_clean_20261217-022624.txt）: Blender の winget アンインストールは EXIT=0 でもファイル（6628 個、947MB）を残した。管理者で msiexec /x（1605 = 済み）のあと C:\Program Files\Blender Foundation を消した。
- A:\ の外に書くもの（一度ずつ起動して確かめた）: VRoid は AppData\LocalLow\pixiv\VRoid Studio（Unity の解析イベント）と AppData\LocalLow\Unity\pixiv_VRoid Studio（キャッシュ）。Blender は AppData\Local\Blender Foundation\Blender\Cache（vk-spirv-cache、asset-library-indices。portable でもここに書く作り）。どれもソフト自身のキャッシュで、D1 の既知の例外とする。門（paths.yaml）では許可しない。SPEC-BASE-001 への追記は D1 のほかの例外と一緒に行う。
- paths.yaml: BLENDER（A:\Blender\）と VROID_STUDIO（A:\VRoidStudio\）を L1 で足した。頭を動かしているときは、読み直すために再起動する。
- 教訓5: ソフトを入れる前に、TASKS の前提と STATUS の決め（置き場所、入れ方）を読む。winget は置き場所をインストーラー任せにするので、そのままでは決めを守れない。
- 残り: VRoid で作ったモデルと VRM の保存先（TASK-17）、TASK-05 の E（VRoid Studio と同時の VRAM）。results\dl_20261217-020657\（入れたファイル約 0.8GB）は消してよい。

## 2026-12-17 VRAM の実測 E（VRoid Studio と同時、TASK-05）
- 日付: 2026-12-17
- 意図: VRoid Studio を開いたまま、生成と LLM が VRAM に収まるかを確かめる（TASK-05 の E。TASK-17 の前提）。
- 測り方: 前回の記録スクリプトはファイルで残っていなかった。PowerShell の履歴に D 用だけが全部残っていた（本体は区切りをキーで進める作りで、処理の部分は履歴になかった）。D 用を土台に、cim_vroid 列（A:\VRoidStudio\ の下のプロセス、ComfyUI と同じ LUID の分）を足して作り直した（scripts\r2d_vram_E.ps1）。キーは押さず時間で区切る。人がするのは、E2 でモデルを開くことと E6 で閉じることだけ。記録は results\r2d_vram_E_20261217-024707（csv・summary）。
- 結果（MiB）: E0・E1 は LLM なしで全体 2,732、ComfyUI 336。E2 VRoid を開いてモデルを1体開いた状態で90秒: VRoid 88〜365（最後 323）、全体 3,085。E3 VRoid を開いたまま1枚生成: 約 10 秒、ピークで全体 10,226・ComfyUI 7,377（12-16 の D2 は 7,543）。E4 /free: ComfyUI 471、全体 3,218。E5 VRoid を開いたまま LLM（glm-4.7-flash）を読み込む: 14 秒、size_vram 19,758 = size 19,758（全部 VRAM に載った）、全体 23,360 / 24,564。E7 VRoid を閉じて全体 23,008（約 300 減）。
- 分かったこと: VRoid Studio（モデル1体を開いた状態）は約 0.3GBで、生成も LLM も今の作りのまま収まる。生成の量は VRoid を開いていても 12-16 とほぼ同じ。LLM と VRoid を同時に載せると、残りは約 1.2GB。
- 気になること: E5 の LLM の size_vram 19,758 は 12-16 の 18,896 より約 860 多い。読み込み方の違い（今回は /api/generate にモデル名だけ、12-16 は頭の会話）の可能性があるが、確かめていない。VRoid で大きいモデルや高い解像度のテクスチャを扱うと増える可能性があり、残り 1.2GB は余裕が小さい。
- 決めたこと: なし（free_model_api などは変えない）。
- テスト: 400 本（companion は変更なし）

## 2026-12-19 TASK-17 の方向（4面図から 3D の VRM へ）

- 日付: 2026-12-19
- 意図: 4面図の作り方を決める前に、何に使うかを決める。ユーザーの答え: 3D 化して VRM を作る。Hunyuan3D も使い、Blender でボーンを入れる。VRM はまばたき・口パク・表情まで動かす。
- 確認（results\handoff17_check0_20261217-031057.txt）: HANDOFF-20261217 §0 の6項目はすべて OK（HEAD 44e23b3、テスト 400、SELFTEST OK tasks=30 selectable=なし）。
- 分かったこと（results\task17_dump1・2・3）: comfy_generate のシードは毎回 secrets.randbelow（TASK-29 のあとで tools_comfy.py 286 行目）で、LLM からは決められない。形は portrait・landscape・square の3つ。checkpoints に animagine-xl-3.1 がある。ComfyUI 0.47.0 に Hunyuan3D の標準ノードがあり、custom nodes なしで形を作れる見込み。Hunyuan3D のモデル、nvcc、cl はない。元の単独案（Hunyuan3D_to_VRM 使用仕様書 v0.1）は workspace の中に見つからなかった。テクスチャを焼き付けるノード（nodes_mesh_postprocess.py）と models\background_removal\ があるが、使えるかは確かめていない。
- 決め: TASKS の TASK-17 の「決め（2026-12-19）」のとおり（ピロットのあとで確定し、DESIGN に書く）。
- 教訓1: PowerShell のコンソールに try/catch/finally を貼ると、catch の閉じかっこで文が終わったとみなされ、finally が単独のコマンドになって止まる（2026-12-17）。貼るスクリプトは全体を & { } で囲み、} catch { と } finally { を同じ行に書く。
- 教訓2: 作り方を考える前に、使いみち（何の入力にするか）を聞く。最初に「VRoid のモデルを撮って4面図にする」案を出したが、作りたいのはモデルそのもので、順番が逆だった。
- 次: ピロット1（animagine-xl-3.1 で横長のシートを描き、向きがそろうかを見る）。

## 2026-12-19 TASK-17 ピロット1（4面図シート）

- 目的: 頭が comfy_generate で送るのと同じ形のワークフローを ComfyUI に直接送り、Hunyuan3D-2mv に渡せる向きのそろったシートが描けるか確かめた。モデルは animagine-xl-3.1、1536×640。
- 試験1〜3（プロンプトだけで並びを指定）: 体の数がシートごとに4〜10でばらつき、正面や後ろが重なって出た。自動判定は試験1が 0/12、試験3が 0/10。タグの言い回し（character turnaround / multiple views）を変えても差はほぼなかった。2段描き（x1.5、denoise 0.45）で顔の線は整った。衣装の色と柄をプロンプトで明示すると、向きごとのずれはほぼ消えた。
- 試験4（ControlNet OpenPose、骨格の見本をコードで描く）: 自動判定は強さ 0.6 が 5/5、0.9 が 4/5（08 は影が3等分の線を越えた）。体は10枚とも3つ、高さの差は 0.01、1枚 約11秒。向きの順番と衣装の一致はユーザーが目視で確認した。強さ 0.6 に決めた。
- 落としたモデル: xinsir/controlnet-openpose-sdxl-1.0（版 23f966cd5cfdd3f7729c903e243d87152162d2b7）の diffusion_pytorch_model.safetensors、2,502,139,104 バイト、sha256 b8524e557a7df60d081f5d4a0eb109967d107df217943bf88c2d99b9ebcc06c5、apache-2.0（確認日 2026-12-19）。A:\ComfyUI\ComfyUI\models\controlnet\sdxl_controlnet_openpose_xinsir.safetensors に置いた。承認はユーザーの了承とスクリプトの y の2回。inventory.json にはまだ載せていない（承認カードの code タスクで載せる）。「必要なモデルの一覧」の最初の1件にする。
- /free: 試験1では /free の後も 8 GB 前後が残ったが、試験2〜4では 1.6〜1.7 GB まで下がり、再現しなかった。
- スクリプト: scripts/task17_sheet_test*.ps1（試験用。頭のコードではない）。結果は results\task17_sheet*_*.txt、画像は B:\outputs\3d\sheet_test*_*\。
- 教訓: プロンプトだけでは、体の数・並び・向きの順番は決められない。構図はプロンプトの外（ControlNet など）で固定する。
- 教訓: PowerShell 5.1 の Invoke-RestMethod は JSON の配列を1つのまとまりとして返すので、@(...) で囲んでも1件ずつにならない。| ForEach-Object { $_ } でばらしてから比べる。

## 2026-12-19 TASK-17 ピロット2（Hunyuan3D-2mv で形）

- 目的: ピロット1のシートを切り出した3枚から、ComfyUI 標準のノードだけで形（GLB）が作れるか確かめた。
- 落としたモデル: tencent/Hunyuan3D-2mv（版 3a761b539b29fe4ff64714813aa9560fd66f5de0）の hunyuan3d-dit-v2-mv/model.fp16.safetensors、4,928,151,562 バイト、sha256 d36f5881bcdc56726b73e517cd444c13c60732431622da7268145355c8d38e9c（Comfy-Org/hunyuan3D_2.0_repackaged の hunyuan3d-dit-v2-mv_fp16.safetensors と同じ sha256）。名前は hunyuan3d-dit-v2-mv_fp16.safetensors。ふだんは A:\ComfyUI\ComfyUI\models\_hold\ に置き、試験の間だけ checkpoints に移した。承認はユーザーの了承とスクリプトの y の2回。inventory.json にはまだ載せていない。
- ライセンス: Tencent Hunyuan 3D 2.0 Community License（本文確認日 2026-12-19）。EU・英国・韓国では使えず、作った物もその外では使えない。作った物の権利は Tencent が主張しない。作った物を他の AI の学習・改良に使わない。月 100 万人を超える利用者がいる場合は別の許諾が要る。作った物を公開するときは機械で作ったことを示す（利用規定）。
- ピロット2（シート 01_c06_s1001）: 1つ 14〜18 秒、GLB 約 2.9 MB、部品 1、頂点 約 7.7 万、面 約 17.5 万、高さ 約 1.97 に正規化。腕と体、左右の脚は離れて出た。手はミトン状、顔はほぼ平ら。横の絵を left に入れても right に入れても差は約 1% で、左右の口は決められなかった。横の絵でポケットに手を入れていたため、腹の前が膨らんだ。
- ピロット2-2: 横の骨格の手首を前に出し、prompt に arms at sides、negative に hands in pockets を足した。シートは自動判定 5/5、ポケットに手なし（ユーザーが目視で確認）。形は front・横(left)・back の v1 と、front・back の v4 で比べた。前後の厚みは5体とも v1 が 0.05〜0.1 厚い（v4 は厚みが推測になる）。belly_fwd（腹が胸より前に出た量）の平均は v1 0.031、v4 0.018。01 の v1 の 0.074 はパーカーの裾の形によるもの。v1 を採る。
- 04（背景 228,229,232 の灰色）だけ、体の後ろに四角い板ができた（横幅 1.62、頂点 約 17 万）。公式の例は背景を消してから渡している。背景を白に塗り替えて送ることを次に確かめる。
- /free: シートの後も形の後も 1.75〜1.82 GB まで下がった。モデルは終わりに _hold へ戻った。
- スクリプト: scripts/task17_pilot2.ps1、scripts/task17_pilot2b.ps1、scripts/task17_glb_preview.py（Blender ヘッドレスで 4 方向から描き、大きさを数える。試験用）。結果は results\task17_pilot2*_*.txt、形は B:\outputs\3d\pilot2*_*\。
- 教訓: PowerShell の文字列の中の "$名前:" は、ドライブ付きの変数（$env:PATH と同じ形）として読まれて構文エラーになる。${名前} で区切るか、-f で組み立てる。構文エラーはブロック全体が動かない。
- 教訓: Hunyuan3D に渡す絵の背景がはっきり灰色だと、背景も形の一部として作られることがある（推定）。背景は白に揃えてから渡す。

## 2026-12-19 TASK-17 ピロット2-3〜4（背景の白塗り、ボーン、腕の角度）
- ピロット2-3（results\task17_pilot2c_20261219-175417.txt）: 縁からたどって背景につながる画素だけ白に塗る（塗った割合 80〜93%、白パーカーの内側は残る）。04 の板が消えた（横幅 1.62→1.11、頂点 約17万→約9.4万）。5体とも前後の厚みが +0.03〜0.06。
- ピロット3（results\task17_pilot3_20261219-180302.txt）: Blender 5.3.1 ヘッドレス、VRM Add-on なし。掃除→Decimate 約4万面→身長 1.55 m→骨格見本の身長比でボーン19本→ARMATURE_AUTO。5体 14 秒、重みのない頂点 0%、Bone Heat 警告なし。右脚の曲げと首は自然。左腕を上げると脇から裾まで引っ張られ、02・03・04 が NG（伸び 1.6〜1.7%、辺が最大 219 倍）。
- ピロット3-2（results\task17_pilot3b_20261219-180732.txt）: 腕から遠い頂点の腕の重みを減らして胴体へ回すと、胴体が 2cm 以上動いた割合は下がる（例 03: 31.4%→11.9%）が、2倍以上伸びた辺は増える（03: 1.74%→4.09%）。袖と胴体が1枚の面でつながっているため裂ける場所が動くだけ。05（袖が短く腕と体にすき間がある）だけ良い。
- ピロット4（results\task17_pilot4_20261219-181145.txt）: 骨格の手首を x=±0.285・高さ 0.45（腕 約40度）。シート 10/10 OK。袖が脇から手首までの三角の布になり、胴体の動き 平均 a 26.7% / b 19.4%（前回 15.8%）、全身の伸び どちらも 1.30%、OK は b_s5005 のみ。b_s4004 はシートの横と後ろの間に小さな塊が描かれ、形に浮いた破片が残った（前後の厚み 0.66）。全体の 1% 未満を消す掃除では消えない。全体 362 秒、/free 後 1,760 MiB。
- 教訓: 骨格（ControlNet）で決められるのは腕の位置までで、服の形は決められない。animagine は hoodie と書くと大きめに描く。
- 教訓: 自動の重みの良し悪しは「腕と胴体の間にすき間があるか」でほぼ決まる。重みの後処理では形の問題は直らない。

## 2026-12-19 TASK-17 ピロット4-x・5（重みの写し、体に沿った服、合格の見直し）
- ピロット4-x（results\task17_pilot4x_20261219-220317.txt）: ピロット4の b_s5005 から9体へ重みを写した（一番近い面の重みを位置で混ぜる。腰で前後左右を合わせる）。写し元の面までの距離は 95% で 28〜195 mm。胴体の動き 平均 2.2%→1.5%、全身の伸び 1.47%→1.95%、OK 2→0。写し元を自分に写す確認は、Blender が開いているファイルを読めず失敗した。
- ピロット5（results\task17_pilot5_20261219-221344.txt、results\task17_pilot5m_20261219-221341.txt）: task17_pilot4.ps1 の服の文字列3か所だけ差し替えた。シート 10/10 OK。ピロット4の物差しで c 4/5・d 4/5、胴体の動き 平均 6.3%/3.1%、全身の伸び 0.20%/0.09%。NG は a_s4004（箱型の大きな T シャツ、胴体 24.3%）と b_s4004（胴体 9.7%）。直した重みは全身の伸びを 0.6〜5% に増やし、b_s1001 では翼が出た。
- 見直し: OK の b_s1001・b_s2002 は胴体の最大移動が 708/617 mm。範囲の狭い物差しでは a_s4004 が胴体 2.4%・全身 0.45% で、翼を見逃す。b_s4004 はシートの正面と後ろの体の幅が 300/234 px（ほかは約 630 px）で、白い袖が背景の白塗り（許容幅 24）で消えた疑いがある。腕上げは左だけで、ひじ・ひざのつぶれ、めり込み、シートとの一致は測っていない。
- 教訓: 物差しは「合格すべき体」と「不合格にすべき体」で先に試す。ピロット5で脇の伸びが分けられないと分かった。
- 教訓: 割合だけ見ない。割合が小さくても最大移動が数百 mm なら翼の芽がある。範囲を狭くした物差しは良く見えるが見逃す。

## 2026-12-20 TASK-17 ピロット5-2〜5-5 と方針
- 日付: 2026-12-19〜20
- 意図: ピロット5 の合格が本当に合格かを見直す（変なものを作らないための品質担保）。物差しを直し、ボーンの位置を確かめる。
- ピロット5-2（results\task17_pilot5b_20261219-223335.txt）: 胴体を箱で切るのをやめ、腕ボーンから 8 cm 以上離れた点を「腕でない点」として測った。機械の判定は 10 体すべて NG で、人も同意した。本当に悪いのは c（T シャツ）の a_s1001〜a_s4004 で、脇の下から背中が腕と一緒に引っ張られる（UpperArm の重みが最大の点が数百点、150〜265 mm 動く。a_s4004 は 1,154 点）。誤りは 3 つ。最大 650〜710 mm は 10 体とも手そのもの（手先がボーンから 8 cm 以上離れる）。d（長袖）の腕全体の赤は袖が腕と動く正常な動き。めり込みは立ち姿で 19〜72% が既にめり込み扱いで使えない。合格見本にしたピロット4 の b_s3003 も肩の後ろが 246 mm 動いており、そもそも本物の合格見本がなかった。
- ピロット5-3（results\task17_pilot5c_20261219-230259.txt）: VRoid Studio 2.3.0 のサンプルを VRM 1.0 で書き出し（B:\outputs\3d\ref\vroid_sample.vrm、外に出さない）、.glb として Blender の標準機能で開けた（アドオン不要、メッシュ 3・ボーン 91・表情キー 58）。腕を A ポーズへ下ろす処理が効かず T ポーズのまま測った（原因は未解決）。手で付けた重みの見本は腕を頭上まで上げても胴体の動きが最大 8 mm、生成した 10 体は 25〜52 mm。手を除く処理が効かず、脇の下の数字は手首の動きを拾っていた。
- ピロット5-4（results\task17_pilot5d_20261219-231031.txt）: 関節を半透明の体の中に赤い玉で描いて見た。ひじの比（ずれ÷太さ）が 1 を超える体があった（a_s2002 1.33/1.27、b_s2002 1.38/0.95、a_s4004 右 2.59。見本は 0.19）。原因は自作のボーン配置で、ひじを肩と手先を結ぶ直線の上に比率で置いていたため。頂点が約 1.3 万と少ない体（a_s1001・a_s4004・b_s1001）は輪切りに点が入らず測れなかった。
- ピロット5-5（results\task17_pilot5e_20261220-114433.txt）: ひじと手首を輪切りの中心へ動かし（5 cm 超は止める）、ARMATURE_AUTO をやり直した（<名前>_rig3.blend、元は書き換えない）。記録上のひじの比は 0.00〜0.32 に下がったが、透かしの絵（compare.png）では玉は肉の中に入っていなかった（人の目視）。腕上げで胴体が動いた最大は前後でほぼ同じか少し悪化（a_s3003 左 31.7→37.5 mm、右 35.3→40.3 mm）、脇の赤も a_s1001・a_s3003・a_s4004・b_s3003 に残った。
- 教訓: (1) 自分で書いた物差しは作り直すたびに見落としや誤検出が出た。数字だけで良し悪しは決められない。人が作った本物の合格見本がないと、物差しそのものを確かめられない。(2) 関節を置く計算と測る計算が同じだと自己検証にならない（直した後の比は作りから 0 に近くなる）。今の関節から近い点だけを集めると、関節が腕の外にあるとき手前の面しか拾わない（推測）。ピロット3 でひざを置いた計算も同じ種類なので、ひざの比も根拠にならない。(3) ひじを直しても脇の引っ張りは直らない（脇は肩と上腕の重みで決まる）。(4) PowerShell で python の出力を読むときは [Console]::OutputEncoding を UTF-8 にする（自己検査の行の文字化けの手当て）。(5) TASKS.md の見出しは「### - [ ] TASK-NN:」の形で、探すときは「- [ ] 」を挟むことを前提にする（記録6 の 1 回目はこれで止まった）。
- 決め: TASKS の TASK-17 の「決め（2026-12-20）」のとおり。顔まで含めた幅を人手なしで作るのが目標。骨格は VRoid サンプルを型にし、表情は絵の切り替えを本命にし、合否は人の Y/N で決める。
- この記録で、未コミットだった試験スクリプト scripts\task17_* もまとめてコミットした。

## 2026-12-20 TASK-17 ピロット6・6-2（色と閉じた目）
- 日付: 2026-12-20
- 意図: 「表情は絵の切り替え」が成り立つかを、色を付けた形で確かめる。
- ピロット6（results\task17_pilot6_20261220-130633.txt）: ピロット5 の b_s5005・b_s2002 の _rig.blend（書き換えない）に、シートを 3 等分した正面・横・後ろの絵を面の向きで 1 枚ずつ投影した。正面の絵の青い画素から目を探し、顔を 1024 に拡大して目のまわりだけ描き直した（animagine、denoise 0.75、steps 28、cfg 6、euler_ancestral、シード 111・222・333）。b_s5005 は閉じたが b_s2002 は開いたまま色だけ変わった。斜め 30 度で正面の顔と横顔が 1 つの顔に混ざった（横の絵が面の 45〜47%）。
- ピロット6-2（results\task17_pilot6b_20261220-131254.txt）: 正面から 70 度以内（cos 0.34）で正面から光線が通る面は正面の絵、同じく後ろ、残りだけ横にした。30 度の混ざりは消えた。denoise 0.9 と (closed eyes:1.3) で 2 体・3 シードとも閉じ、0・30・60 度で閉じて見えた。60 度で正面と横の境目が縦の継ぎ目になる（頭の面の 56% が横の絵、横の絵と形の縦横比も 0.215 と 0.201 でずれる）。正面の絵を斜めまで伸ばしたことによる白い縁は目立たなかった。1 回 34〜44 秒。
- 評価（人）: 表情も角度もまだ粗く、今の段階では「きれいな 3D」には届かない。
- 教訓: (1) 面ごとに 1 枚の絵へ切り替えると境目が継ぎ目になる。混ぜて 1 枚の色の画像に焼き込む必要がある。(2) アニメ調の顔は平らに近いので、正面の絵を 60 度くらいまで使える。(3) 目のまわりだけの描き直しは denoise 0.75 では元の目が残ることがある。(4) System.Drawing の DrawImage は画像の解像度情報で拡大されるので、貼るときは大きさを指定する。
- 決め: TASKS の TASK-17 の「決め（2026-12-20 改）」のとおり。ボーンを先にし、美麗化は後に回す。
- この記録で scripts\task17_paint_test.py と task17_paint_test2.py もコミットした。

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
- 教訓: (1) octree で良くなるのは表面の細かさで、形（b_s4004 の提灯の袖、a_s4004 の箱型の T シャツ）は変わらない。形の誤りはシートの絵の段階で決まる。(2) テストは「python -m unittest discover -s companion\tests（場所 A:\workspace）」で走らせる（記録8 の 1 回目は 3 つの形がどれも 0 本で止まり、docs を元に戻した）。書き込みスクリプトは scripts に残す。
- 決め: Hunyuan3D-2mv の octree は 512。
- この記録で、未コミットだった scripts\task17_* もまとめてコミットした。

## 2026-12-20 TASK-17 試験5-1b〜5-1f（512 にボーン、肩）

- 日付: 2026-12-20
- 意図: octree 512 の形に SkinTokens でボーンを入れて合格が増えるか、腕を上げたときの肩のめり込みを直せるかを確かめる。
- 試験5-1b（results\task17_s51b_20261220-181539.txt）: 8 体は入力の欄がピロット5（octree 256）のまま測り直していた（task17_st4.ps1 は入力を 2 か所で読み、作り直しの側だけ 512 に替えていた）。512 で作り直した a_s2002 は 1 回目で合格し、脇の最大移動は 24 mm（256 では 68 mm）。a_s4004 は 3 回とも骨のつながりが型と違い、割り当てられなかった。人の目視で、腕を上げると肩がめり込む。試験4 の合格 6 体は「保留（肩）」にした。
- 試験5-1c（scripts\task17_s51c.ps1、task17_st_inspect3.py）: 10 体すべてを 512 から入れ直し、腕上げを肩 30 度＋上腕 60 度に分けた版と、肩の付け根 10 cm 以内の三角形の面積とつぶれの割合を測る項目を足した。機械の検査で 9 体が二次まで合格。a_s4004 は 4 回とも骨の並びが型と合わず、形の問題とした。わざと壊した体の検査は、元にした骨が 1 回目で失敗していた（b_s5005 の左手が体の外）ので、脇を壊す前に落ちて意味がなかった。SkinTokens が返す形は頂点が 143〜190 万で、入力（24〜31 万）より多い。
- 試験5-1d（results\task17_s51d_20261220-191647.txt、task17_s51d.ps1、task17_smooth.py、task17_st_inspect4.py、task17_helper_test.py）: 形をならして 4 万頂点にしてから入れた（1 体 17 秒。元の形とのずれは中央値 0.3〜0.4 mm、95% で 1.4〜2.3 mm）。a_s4004 に初めて骨が入り、a_s5005 は 3 回失敗して、合格は 9 体のまま。b_s2002 は元の形から最大 86 mm 削れた（絵では判別できず、未確認）。肩の崩れはならしても減らなかった（前へ水平 8.8→10.5）。返る形の頂点は入力のちょうど 6 倍で、重みは同じ、割れ目は 0 mm（割れ目の仮説は取り下げた）。見本の VRoid は T の休み（横へ水平で 0.0）、うちの体は A の休みで、崩れは回す角度でほぼ決まる。
- 試験5-1e（results\task17_s51e_20261220-220554.txt、task17_s51e.ps1、task17_st_inspect5.py）: 9 体を T ポーズにして測った。肩の崩れの中央値（下ろす／前へ水平／上 60 度／上 60 度・肩も）は、見本 5.6／5.8／3.8／1.9、A の休み 1.5／10.5／22.7／17.5、T の休み 13.3／9.2／4.5／3.4。上 60 度は見本並みになった。「下ろす」の 13.3 は、T の形からの離れを測っている物差しの都合の見込み（下ろすと A の形にほぼ戻るため）。
- 試験5-1f（results\task17_s51f_20261220-222456.txt、B:\outputs\3d\s51f_20261220-222456\shoulders_1.png・shoulders_2.png）: 上腕の付け根に補助ボーン（親は肩、Copy Rotation Local、影響 0.5）を足し、付け根から 10 cm 以内の上腕の重みを最大半分まで移した。補助ボーンは正しく動いた（10 体で 0.50 を確認）が、肩の崩れは 0〜1.5 ポイントしか減らなかった（b_s5005 2.8→2.1、a_s1001 15.6→15.0）。見本の VRoid は補助ボーンなしで、下ろす 5.0・前へ水平 6.6。
- 教訓: (1) 肩の数字は休みの姿勢と回す角度でほぼ決まるので、見本と同じ休みの姿勢・同じ角度で並べないと比べられない。合否には使わない。(2) 入力を差し替えるときは、スクリプトの中で入力を読む所をすべて探して替える（5-1b）。(3) わざと壊した体は、作り直しまで含めて合格した骨から作る（5-1c）。(4) 骨の工夫では重みと形の悪さは直らない（5-1f で撤退の線に達した）。
- 決め: 骨の工夫は打ち切る。TASKS の TASK-17 の「決め（2026-12-21）」へ。
- この記録で、未コミットだった scripts\task17_* もまとめてコミットした。書き込みは scripts\task17_write9.ps1。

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

## 2026-12-21 TASK-17 試験H1（HairDeck で髪）

- 日付: 2026-12-21
- 記録: results\task17_h1_prep_20261221-224100.txt（読むだけの確認）、task17_h1_20261221-224510.txt（生成と VRM 0.x の書き出し）、task17_h1b_20261221-225004.txt（GLB と VRM の中身、回る動画）、task17_h1c_20261221-225624.txt（8 方向。正面の向きが違った）、task17_h1d_20261221-225807.txt（8 方向。正しい向き）。出力は B:\outputs\3d\h1_20261221-224510\（base、views、views2）
- Q1 の左右: s1001_head_left と s1001_head_right はどちらも左向き（人の目）。生成のたびに向きが同じとは限らないので、反転だけに頼らず、向きをコードで確かめる形にした
- HairDeck: 入力は Q1 の base.png（832×1216）。HF_HUB_OFFLINE=1、HAIRDECK_OFFLOAD=auto、キャッシュと一時ファイルは A:\HairDeck\_cache に向けた。image_to_hair はサーバーを立てない（0.0.0.0 の待ち受けなし）。全体 30 秒、VRAM 最大 13.2GB（LLM は降ろしておく）。seed 1001 は髪の板 64・鎖 8、seed 1002 は 61・7。VRM 0.x の書き出しは 1 つ 9 秒
- 中身: hair_seed*_chains.glb は髪の形と骨の線を並べた絵で重みはない。骨と重みがそろうのは VRM 0.x（HairDeck の付属の体、骨 99、揺れもの 11 組、表情 14）だけ。turn の動画は 3 秒で後ろが映らないので、Blender で 8 方向の絵を描いた
- 人の目: サイドポニーの位置 Y、前髪と顔 Y、後ろの束 N、サイドポニーの根元 N（空洞に見える）、リボン N
- C:\: 見張った 7 か所は増えなかった。Blender の AppData\Local\Blender Foundation は 2.5→6.8MB（既知の例外）。AppData\Roaming\NVIDIA\ComputeCache の 358.1MB は前からあり、今回は増えていない（いつ書かれたかは未確認）
- 教訓: (1) PowerShell の窓に直接貼るブロックは全体を & { } で包み、catch と finally は閉じかっこと同じ行に書く（finally が別のコマンドと読まれ、記録が保存されなかった）。(2) カメラの正面は両目のボーンの中点で決め、左右は目のボーンの位置で確かめる（片目で決めると 39 度ずれた）。(3) 公式の説明にないファイル（*_chains.glb）は、名前で決めずに中身を読んで確かめる（骨入りではなかった）
- 決め: TASKS の TASK-17 の「決め（2026-12-21 改2）」のとおり

## 2026-12-24 TASK-17 髪 H2〜H10
- 白銀ノエル制服ボブを目標に、Blenderコードだけで髪を生成（AI・ダウンロードなし、約60秒）。H9で輪郭・前髪が合格、H10で束を上乗せして方向合格。
- 最新：A:\HairDeck\_log\h10_20261224-214953\h10.py（h9_20261222-022913\h9.py に依存）、出力 B:\outputs\3d\h10_20261224-214953\。
- 数値（H10）：skin_top 0.018 / side 0 / back 0、幅 0.919、奥行き 0.957、横の毛先 -0.111、後ろの毛先 -0.022、両目 visible。
- 参考資料：公式配布モデルのデータは規約上使わない。三面図の目視のみ。
- 次は HANDOFF-20261224_TASK17髪H10.md の §6（H11から）。

## 2026-12-24 TASK-17 髪 H11〜H11c（ボブの形が合格）
- 日付: 2026-12-24
- 結果: H11c で人の目 Y（うなじが隠れた、サイドの隙間が消えた、裾の輪郭がなめらか）。Blender のコードだけで約 56 秒。質感（天使の輪・毛流れのテクスチャ）はまだ付けていない。
- H10 がきもく見えた原因: 束 18 本がすべて髪の高さの 68〜98% から始まり、傾きは最大 4.1 度だった。殻・内側層・束・前髪が別々の数で作られていて、毛流れがそろっていなかった。背景光が強く、影がほとんど出ていなかった。
- H11: 束・裾・内側層を1つの束の表から作った。スイカ縞は消えたが、後ろの裾が破れたように割れた。H11b: 裾と影を直したが、うなじ・サイドの隙間・ごわごわで N。H11c: 下地を裾まで1枚で伸ばし、後ろの長さを素体の生え際から決め、横と後ろを大きい 9 束だけにした。
- 数値（H11c）: skin_top・side・back 0、nape_open 0、side_open 0、幅 0.949、奥行き 0.968、横の毛先 -0.059、後ろの毛先 -0.024、両目 visible。
- 目標の変更: 後ろの毛先は +0.03 だと素体の生え際（顎 +0.006）が見えるので -0.024 にした。横は前下がりを保つため -0.05 から -0.059 にした。
- 意図: 形の問題をテクスチャで隠さず、先に輪郭と隙間を直してから質感に進む。
- 教訓: (1) 数値が全部目標どおりでも、裾の割れやうなじは分からなかった。見えてはいけない所（nape_open・side_open）を直接測る。(2) 三面図の目測の長さは、素体の生え際に合わせて直す。(3) 頭からの押し出しは点ごとではなく、滑らかな1つの形で全部の層を同じ量だけ動かす。
- コード: scripts\task17_hair_h11c.py（h9〜h11c を1本にまとめ、これだけで同じ数値になることを確かめた）。出力 B:\outputs\3d\h11c_20261224-225932\、記録 results\task17_h11c_20261224-225932.txt。
- 次: 天使の輪（テクスチャ式）。

## 2026-12-26 TASK-17 髪 H12〜H22（編み込みの端だけ残り）

- 現在地: 髪型の形は、編み込みの端（髪留めの先から耳の裏まで）だけが残っている。H22 は実行済みで、絵の確認はまだ（判定は保留）。詳細と次の作業は docs\HANDOFF-20261226_TASK17髪H22.md
- 流れ: H12・H13 でテクスチャを試し、理想の絵と作りが違うと分かって H14 から作り直した。H15〜H17 で前髪1層・耳を出す形・静かな波にし、H18〜H22 で編み込みとこめかみを直した
- H22 の数値: 横の毛先 -0.06、後ろの毛先 -0.05、幅 0.948、奥行き 0.921、skin_top・nape_open・side_open 0。編み込みは頭へ向かう角度の最大が 46.8 度、真横から見た耳の裏の見え 0.087（目標 0）
- 目標値の変更: 後ろの毛先 -0.024 → -0.05、奥行き 0.95 → 0.92（理想の絵に合わせたため）
- 教訓: 4か所を同時に変えた H16 は手戻りになった。変える所を絞り、ほかの部品が 0.2 mm を超えて動いたら止める形にした
- コード: scripts\task17_hair_h22_wip.py（形は未合格の途中版）。絵 B:\outputs\3d\h22_20261226-064224\、記録 results\task17_h22_20261226-064224.txt
- 次: H22 の絵の確認 → 合格なら記録して、毛の流れに沿った縦のツヤへ

## 2026-12-27 TASK-17 髪 H32〜H44（髪型の形が合格）

- 現在地: H44 で髪型の形が合格（人の目 Y）。詳細と経緯は docs\HANDOFF-20261227_TASK17髪H44.md
- 流れ: H32〜H38 で髪留めの位置と耳の後ろのすき間を直したが、すき間を隠す面が灰色に見えた。H39 でその面をやめ、H40 で毛束を上から毛先まで引き直した。H41〜H44 で耳の後ろ、編み込みの先、地肌の穴を直した
- H44 の数値: 地肌が見えた点は正面・斜め・真横・後ろ斜めとも 0。H43 より外へ出た量 0.0 mm。横の毛先 -0.06、後ろの毛先 -0.05、幅 0.946、奥行き 0.921、skin_top・nape_open・side_open 0
- 注意: 髪に隠れた肌を17点、最大 2.4 mm 引っ込めた。髪と体はセットで使う。耳の前の細い線は残っている（原因は未確認）
- 教訓: 一部の高さだけ髪を動かすとくびれになる。避ける分は毛束の線全体に広げる。髪を沈める処理には、肌より下へ行かせない止めを付ける
- 未確認: H23〜H31 の経緯は、この更新では確かめていない
- コード: scripts\task17_hair_h44.py。絵 B:\outputs\3d\h44_20261227-201203\、記録 results\task17_h44_20261227-201203.txt
- 次: 毛の流れに沿った縦のツヤ

## 2026-12-27 TASK-17 髪 H45〜H46（縦のツヤが合格）

- 現在地: H46 で髪の塗りが合格。形は H44 と同じ（7部品とも頂点の差 0 mm）。詳細は docs\HANDOFF-20261227_TASK17髪H46.md
- 直した所: H45 は横の帯、青紫の寄り、編み込みの浮きで不合格。H46 でツヤの長さを毛束ごとに変え、暗くする色を灰色にそろえ、編み込みも少し暗くした
- 残した所: 前髪のツヤの下に、少し濃い切れ込みが2か所ある
- コード: scripts\task17_hair_h46.py。絵 B:\outputs\3d\h46_20261227-203309\、記録 results\task17_h46_20261227-203309.txt
- 次: サイドテール

## 2026-12-27 TASK-17 髪の骨と VRM（rig1〜rig9、途中）

- サイドテールはなしに決定（ユーザー）。
- 骨の列12本、重み、重力、肩の当たりを決め、元の VRM の体・顔・服に新しい髪を入れて VRM 0.x で書き出した。落ち着いた後の形の差は最大 0.0004 mm（rig7）。
- three-vrm で開き、静止、左右へのかしげ、うつむき、首振りを確かめた。色と揺れは問題なし。
- r8 で首の輪郭線のギザギザを消した。原因は、肌に変えたうなじの面に肌の輪郭線が付いたこと。
- r9 の処理は最後まで通った。絵の確認はまだで、採用前。
- 教訓: Blender の絵だけでは輪郭線の乱れに気づけなかった。VRM は実際の表示用部品で開き、拡大して確かめる。
- 詳細: docs\HANDOFF-20261227_TASK17髪VRM_r9.md

## 2026-12-28 TASK-17 髪 VRM（r10 を採用）

- r9 は不採用。耳の横の段は消えたが、首をかしげた時に、面を外した跡から髪の奥が見えた。
- r10 を採用。r8 の面は残し、段の周りの髪 9 点と輪郭線 9 点だけを内側へ最大 5 mm 寄せた。段は消え、全体と揺れに崩れはない。
- 残り: 角度によって耳の後ろの細い影が少し増える（許容）。髪から背景に変わった画素が最大 440 の角度は、拡大の絵で見ていない。
- 教訓: 見えている面を外すと、別の角度で奥が見える。面は残して寄せ、首をかしげた姿勢でも確かめる。
- VRM: B:\outputs\3d\rig10_20261228-000152\noel_hair_r10.vrm。コード: scripts\task17_vrm\。記録: results\task17_rig10_20261228-000152.txt
- 詳細: docs\HANDOFF-20261228_TASK17髪VRM_r10.md
- 次: VRM 1.0 にするかを決める → コンパニオンの画面に表示

## 2026-12-28 TASK-17 コンパニオンの画面に r10 を表示

- 済: 画面の右側に r10 を表示した（VRM 0.x のまま）。会話の画面とは別のページ /avatar を iframe で埋め込み、会話の側のスクリプトの制限（CSP）は緩めていない。
- 部品: three 0.186.0 と three-vrm 3.7.0（どちらも MIT）を companion\vendor\ に置いた。表示のときに外部からは読み込まない。
- 見せ方: 揺れを 2 秒進めてから見せる。腕は 70 度下ろす。
- VRM の場所: head.yaml の avatar.vrm。実物は A:\workspace\avatars\noel_hair_r10.vrm で、Git には入れない。
- テスト: 新しい 5 本は直す前のコードで落ち、直したあと 405 本 OK。Git に入った分だけを取り出したテストも 405 本 OK（1回目は 4 本落ちたが、取り出し方の誤り。コードは変えず、全部を A:\workspace の下に取り出すと通った）。
- 確かめたのは画面を出さない Edge と mock のモデル。普段の起動（companion_start.bat）は、このあと同じ日に確かめた（下の行）。
- 済（同日）: 指先が枠の端にかかる件を直した。映す範囲を指先の位置から計算し、会話の画面（1280×860）で端まで約 20 px 空いた。テスト 405 本 OK。
- 教訓: コミットするファイルを手で並べると漏れうる。コミットのあとに、Git に入った分だけを取り出してテストする。取り出すのは companion だけでなく全部、場所は A:\workspace の下にする（docs の DESIGN.md を読むテストと、門の表に頼るテストがあるため）。
- 記録: results\task17_body1_20261228-001630.txt、results\task17_body2_20261228-002601.txt。詳細: docs\HANDOFF-20261228_TASK17画面表示.md
- 済（同日）: companion_start.bat で起動し、本物の LLM（glm-4.7-flash）に「こんにちは」を1回送った。返事が出て、返事の前も後も r10 は正しく表示された（指先から端まで 20 px）。絵は撮影用の Edge で撮った。
- 最初の返事は 81.0 秒。ユーザーは「前より遅かった気もするが、初回の読み込みは長いものなので許容」と判断した。測ったのは1回だけで、内訳と2通目以降の速さは測っていない。
- 決め: VRM は当面 0.x のままにする。意図: 表示も髪の揺れも 0.x で動いていて、変えると髪の確認をやり直すことになるため。0.x でできないことが必要になったら見直す。
- 記録: results\task17_body3_20261228-003317.txt。指先の直しのコミットは 101354c
- TASK-17 は閉じない。済んだのは表示の部分で、指示だけで VRM を作る流れはまだない。
- 済（同日）: まばたき。r10 には、まばたき・口（あいうえお）・喜怒哀楽の項目が最初から入っていたので、作り足さずに /avatar のページから動かした。2〜6 秒おきの不規則な間隔で、1回約 0.3 秒。コミット 7a679d1、テスト 406 本 OK。
- 済（同日）: 口の動き。返事・お断り・確認・失敗の報告のときだけ、会話の画面が文を /avatar へ渡して口を動かす。かなはその音の形、漢字は読みが分からないので仮の形を順に当てる。1秒に約 7.5 音、約 30 秒で止める。テスト 409 本 OK。
- 決め: 「お」は、元の形（0.7）だと横に広く歯も見えて「え」に見えた（ユーザー）。6つの絵からユーザーが6番を選んだ: お 0.5＋う 0.7、「お」の間だけ上の歯を隠す（Fcl_HA_Hide）。
- 意図: 音声（tts_svc）がまだないので、口は文字から動かす。音声をつないだら、声に合わせる形に置き換える。
- 教訓: 口の形は項目の名前だけで決めず、絵で確かめる。迷う形は候補を並べて人が選ぶ。
- まだ見ていないこと: まばたきと口は、撮影用の Edge で確かめた。口は偽の返事で動かした。普段の起動と本物の LLM の返事では見ていない。
- 記録: results\task17_blink1_20261228-004128.txt、results\task17_mouth1_20261228-222342.txt、results\task17_mouth2_20261228-222700.txt、results\task17_mouth3_20261228-223220.txt
- 次: 表情（いつ、どの表情にするかを先に決める）

## 2026-12-29 TASK-17 返事を声で読み上げる（声は A）

- 済: コンパニオンの返事を声で読み上げ、口を声に合わせて動かすようにした。普段の画面で声が出ることをユーザーが確かめた。コミット 5966eec。
- 決め（ユーザー）: 声は、Irodori-TTS で説明文から作った3種類のうち A。A の音声を見本にして、毎回同じ声を作る。見本: A:\workspace\refaudio\noel_voice_A.wav
- 決め: 声は CPU で作る（Aratako/Irodori-TTS-v5-Small-MF）。意図: 会話の LLM が載っている時の GPU の空きは約 1.8 GB しかない。軽量化版を GPU で動かすと空きが約 300 MB まで減り、ほかのアプリが失敗するおそれがある。
- 数値（会話の LLM が載った状態、8文字 / 36文字）: CPU だけ 0.65 秒 / 2.02 秒、軽量化版（GPU）1.59 秒 / 1.62 秒、軽量化版（一部 CPU）1.91 秒 / 3.22 秒。
- AivisSpeech も測った（36文字で 1.76 秒）。声は Irodori の A を選んだので、コンパニオンからは使っていない。
- 仕組み: 文字の返事はすぐ出す。声は1文ずつ作り、会話の画面（ブラウザ）が鳴らす。表・コード・URL は読まず、約 400 文字まで。「声: オン」のボタンか次の発言で止まる。声を作れなくても文字の返事は出る。
- テスト: 全部で 413 本 OK。撮影用の Edge では、返事から約 0.6 秒で声が始まり、口の動きと途中で止める動きも確かめた。
- 教訓: 1回目は確認用のスクリプトの誤りで自動で元に戻り、再起動しても声が出なかった。元に戻った時は、画面で試しても変わらないことを先に伝える。
- まだ見ていないこと: 長く使った時の動き、漢字の読み間違いの多さ、メインユーザーのブラウザで鳴るか。
- 記録: results\task17_aivis_20261228-224121.txt、results\task17_irodori_try_20261229-002940.txt、results\task17_irodori_llm_20261229-003703.txt、results\task17_say1_20261229-004506.txt、results\task17_say2_20261229-005045.txt、results\task17_say_commit_20261229-005403.txt
- 詳細: docs\HANDOFF-20261229_TASK17声.md
- 次: チャットで頼むと声を調整できるようにする（ユーザーの希望）。そのあと表情。

## 2026-12-29 TASK-17 チャットで頼むと声が変わる

- 済: 「もう少しゆっくり話して」「ささやいて」「声を元に戻して」のように頼むと、返事の声が変わる。普段の画面でユーザーが確かめて合格。
- 仕組み: LLM は voice_adjust を呼び、決まった言葉（slow、low、whisper など）だけを選ぶ。数値は voice.py が持つ。設定は頭が current.json の voice に保存し、直後の文から効き、再起動しても残る。
- 範囲: 速さは声の長さの 1.2〜0.85 倍で5段階、高さは -1.5〜+1.5 半音で5段階、話し方はふつう・落ち着いた・元気・ささやき・からかうの5つ。
- 決め（ユーザー）: 9通りを聞いて「全部OK」。両端はその時に聞いた値なので、広げる時はもう一度聞いてもらう。
- 意図: LLM に数値を書かせない。声 A から外れた声にならないようにするため。
- 高さの変え方: 声のソフトに高さの数値は見当たらなかった。長めに作ってから縮めて、長さを変えずに高さだけを動かす。
- 確かめたこと: テスト 418 本 OK。本物の声で10通りを作り、速さが長さに出た。本物の LLM（glm-4.7-flash）に6つの文を1回ずつ送り、全部で正しい設定になった。声と関係のない文では変わらなかった。
- まだ見ていないこと: 間の段階と組み合わせ（低い＋ささやき など）を並べて聞くこと。長い会話の中で頼んだ時の正しさ。
- 教訓: 1回目は、新しいテストが使用中のログを消そうとして落ち、自動で元に戻った。Windows では、子プロセスを止めた直後のファイルは少し待ってから消す。
- 注意: 添付した console.html の写しから日本語が消えて見えたことがあった。実物は無事だった。写しを元にファイルを丸ごと書き直さない。
- 記録: results\task17_tune_try_20261229-005908.txt、results\task17_tune1_20261229-010502.txt、results\task17_tune2_20261229-010652.txt
- 次: 表情（いつ、どの表情にするかを先に決める）

## 2026-12-29 TASK-17 返事の気持ちに合わせた表情

- 済: 返事の気持ちに合わせて、体の表情が変わるようにした。ユーザーが確かめて合格。コミット 83a0c7b、テスト 422 本 OK。
- 種類: 笑顔4、照れ6、困り2、落ち込み2、泣き4の 18 通り。どれもユーザーが絵を見て認めた形。
- 決め（ユーザー）: 青ざめは作らない。怒られた時は落ち込みにする。毎回同じ表情だと面白みがないので、18 通りを全部残して、その中からランダムに出す。
- 仕組み: LLM が返事の先頭に気持ちの目印（[face:shy] など）を書き、頭（faces.py）が画面・声・ログに出る前に消す。LLM を余分に呼ばない。どの形にするかは avatar.html が選び、同じ形は続けて出さない。
- 決まった表情: お断りは困り。失敗の報告とエラーは落ち込み。
- 動き: 表情の濃さ、向き、続く長さ（6〜9 秒。話している間は続く）を毎回少し変える。口は声に合わせる。涙は上から下へ流れる。眉は前髪に隠れた所だけ薄く透かす。ふつうの時も、たまに視線と首が小さく動く。
- 照れ: 目をそらし、ときどき短くこちらを見る（ユーザーの希望）。そらすのは 1〜2.2 秒、見るのは 0.5〜1.1 秒。
- 確かめたこと: 本物の LLM（glm-4.7-flash）に 10 の文を1回ずつ送り、9 つで合う気持ちになった。外れは「1メートルは何センチ？」で笑顔になった1つ。18 通りの絵は撮影用の Edge で撮った。
- 教訓: (1) LLM は目印を [cry] のように短く書くことがあった。短い形も読んで消す。(2) 指示が遠いと目印を忘れうるので、発言の直後にも短い指示を付ける。会話の履歴には残さない。(3) 目の位置を測る計算が 24.7 秒かかっていた。三角形を 1 mm の列に分けてから調べる形に変え、0.12 秒になった。(4) 照れは、赤みより目線と顔の向きで伝わる。
- 残り: LLM が「強い」を選ばない。2回の確認の計 16 文で、全部「弱い」だった。このままだと smile3・smile4・shy6・cry3・cry4 はめったに出ない。
- まだ見ていないこと: 長い会話の中での選び方。道具を使った返事での表情。
- 記録: results\task17_face1_20261229-011710.txt、results\task17_face2_20261229-012253.txt、results\task17_face3_20261229-012522.txt、results\task17_face4_20261229-013332.txt、results\task17_face5_20261229-223141.txt、results\task17_face6_20261229-224232.txt
- 詳細: docs\HANDOFF-20261229_TASK17表情.md
- 次: 強い表情も出るようにする。そのあと、指示だけで VRM を作る流れを code のタスクに分ける。

## 2026-12-30 TASK-17 会話の LLM を qwen3.8 に替え、強い表情と絵の頼み方を直す

- 済: 会話の LLM を glm-4.7-flash から qwen3.8:27b に替えた。普段の画面でユーザーが確かめて合格。コミット 60f9486、テスト 431 本 OK。
- きっかけ: 「ただ、悲しいこともあった。」に「うれしい！何がうまくいったのかな？」と返すなど、会話がかみ合わないことがあった（ユーザー）。発言は LLM に正しく届いていた。
- 比べた結果: qwen3.8 は道具 18/18、表情 18/18、返事の中央値 1.6 秒（最長 4.0 秒）。muse-glimmer-1.5:30b は 16/18、16/18、2.7 秒。道具は必ず成功を返す偽物を使ったので、失敗した時の返事はこの比較では見ていない。
- 直したこと1: 発言の直後に付ける短い指示に、いちばん新しい発言へ答えることを足した。
- 直したこと2: 返事が空なら1回だけやり直し、それでも空なら決まった文でもう一度言ってもらう。
- 直したこと3: 強い表情も出るようにした。笑顔と照れは、弱いが選ばれても約 1/4 で強い形を混ぜる。泣きの強い形は、大きな喪失の時だけ。
- 直したこと4: 絵のモデル名が省略された時は Animagine（sdxl_animagine-xl-v3-1_v403131.safetensors）で描く。前は、モデルが2つ以上あって名前がないとエラーになっていた。
- 直したこと5: 絵が失敗したことを LLM にはっきり伝える。笑顔や照れで返した時は、頭が落ち込みの決まった文に替える。
- 教訓: 必ず成功を返す偽の道具では、失敗した時の返事を確かめられない。失敗を返す場合も試す。
- 残り: qwen3.8 は、ときどき乱暴な言い方や不自然な言い方をする（「うざいよね」など）。初回設定の口調で抑えられるかを試す。
- 希望（ユーザー）: 初回起動の時に、設定につながる質問をして相棒を決める。あとから設定画面でも直せるようにする。体（VRM）の生成もその中で進め、「初回起動で相棒を作る」にしたい。段階の案は DESIGN v0.26。
- 記録: results\task17_talk2_20261229-230014.txt、results\task17_talk3_20261229-231805.txt、results\task17_llm1_20261230-014524.txt、results\task17_llm2_20261230-014715.txt、results\task17_draw2_20261230-015740.txt
- 詳細: docs\HANDOFF-20261230_TASK17会話LLM.md
- 次: 初回設定の段階1（名前、呼ばれ方、性格、口調、声）の中身を決める。

## 2026-12-30 TASK-17 性格の大枠を8つに決める

- 決め（ユーザー）: 性格は、優しい・上品・冷静・おっとり・元気・お調子者・素直じゃない・毒舌の8つ。表は DESIGN v0.27。
- 決め（ユーザー）: 荒い言葉は、必要な場面もあるので完全には抑えない。性格ごとに出やすさを変え、ある程度のブレを残す。
- 確かめたこと: qwen3.8:27b に、8つの性格で4つの言葉を「普段」と「ブレ」の2通りずつ、計 64 回答えさせた。空の返事は 0。中央値 3.6 秒、最長 7.3 秒。会話の履歴なし、道具なしで試した。
- 見つかったこと1: 一人称が揺れる（「元気」の中で、俺・私・あたしが混ざった）。
- 見つかったこと2: 別の言語が混ざることがある（「나도」「pace」）。
- 見つかったこと3: 「上品」のブレが、普通のくだけた口調になった。
- 見つかったこと4: 「優しい」のブレが、なかった失敗を作って叱った。
- まだ: 会話には組み込んでいない。長い会話で性格が保たれるかは見ていない。
- 記録: results\task17_persona1_20261230-021105.txt
- 次: 上の4つを直しながら、性格を会話に組み込む。そのあと初回の質問と設定画面。

## 2026-12-30 TASK-17 8つの性格を会話に組み込む

- 済: 8つの性格を会話に組み込んだ。コミット 62599b3、テスト 438 本 OK。ユーザーは試した結果を見て「問題なさそう」。
- 作り: 返し方の型を、性格ごとに「普段」8通りと「ブレ」8通り、全部で 128 通り持つ。セリフは固定せず、型をコードがランダムに選ぶ。8通りを使い切るまで同じ型は出さない。意図: 性格を保ったまま、毎回同じ反応にしないため（ユーザー）。
- 初めの値: 性格は「優しい」、ブレは「ふつう」（約 20%。仮の値で、測って決めたものではない）。
- 直したこと1: 一人称を「私」に固定し、違えば1回だけ言い直させる。
- 直したこと2: 別の言語が混ざったら1回だけ言い直させる（外国語の話題の時は除く）。
- 直したこと3: 「上品」は、ブレても「です・ます」を保つよう指示し、崩れたら1回だけ言い直させる。
- 直したこと4: 話に出ていない失敗や出来事を作らないよう指示した。コードでは見つけられないので、返事を読んで確かめる。
- 確かめたこと: 本物の qwen3.8:27b で 78 回。空の返事 0、言い直し 2 回（どちらも直った）、道具 12/12。中央値 2.8 秒、最長 10.2 秒。
- 残り1: 日本語の小さな崩れがたまに出る（「考えていてる」「喜んじゃいけど」）。
- 残り2: 「上品」のブレで、「つらかったでしょ」というくだけた文が1つ、言い直しの確認をすり抜けた。
- 残り3: 「毒舌」で絵を頼んだ時、道具は正しく呼べたが、返事が「もうちょっと待ってな」で、描けたのかどうか分からなかった。
- 残り4: 返事の時間が、LLM を比べた時（中央値 1.6 秒、最長 4.0 秒）より長い。原因は調べていない。
- まだ: 長い会話で性格が保たれるかは見ていない。
- 記録: results\task17_persona2_20261230-022218.txt
- 次: 初回の質問の中身を決めて作る。そのあと設定画面。

## 2026-12-30 TASK-17 性格ごとの口調を直す

- 済: 「上品」のほかの7つに、語尾の決まりと言い方の見本を足した。コミット 3d7ac92、テスト 441 本 OK。
- 直したこと: 中国語の字と、性格に合わない「だろ」「だぜ」「お前」を見つけて、1回だけ言い直させる。できない約束をしないこと、合うあいさつを返すことも指示した。
- 残り1: 意味のない言葉を作ることがある（「にこましく」）。ユーザーは「許容範囲」。
- 残り2: ひらがなの「おまえ」は見つけられない。
- 記録: results\task17_tone_commit_20261230-025723.txt

## 2026-12-30 TASK-31 GPU を譲って休憩する仕様を見つけ、書き足す

- 経緯: 「GPU の使用率と起動したソフトを見て自動で譲る」仕様が、進める時の資料に見当たらなかった。
- 分かったこと: 消えてはいなかった。SPEC-CHAR-004 v1.27 の SPEC-UI-054〜060 にあった。Git に、消された行は見つからなかった。
- 原因: DESIGN には「退避・休憩中（ゲームやフルスクリーン）」の一言だけで、参照先がなかった。TASKS にも作業として載っていなかった。
- 直したこと: DESIGN v0.29 に参照先と変える点を書き、SPEC-UI-054 に目印を付け、TASK-31 を作った。
- 決め（ユーザー）: 休憩は、譲っていて作業をしない状態。画面では VRM が休む姿勢をとる。GPU が落ち着いて約5分で、復帰してもいいかを AI から聞く（ボタンと Windows の通知）。
- 決め（ユーザー）: 「優しい」の準備済みセリフ24本は全部採用。本文は DESIGN v0.29。
- 教訓: 仕様が「ない」と言う前に、docs\specs の全文を探す。まだ作っていない仕様は、TASKS に作業として載せる。
- 記録: results\task17_yield_20261230-030814.txt、results\task17_lines1_20261230-030814.txt
- 次: 譲る仕組みと休む姿勢を作る。ゲーム中と OBS の値を測って線を決める。

## 2026-12-31 TASK-32 マイクの聞き取りと、配信用の小さい LLM

- 済: 声で話しかけられるようにした。配信モードとゲームモードでは gemma4:12b-it-qat に切り替え、終わると qwen3.8:27b に戻る。テスト 490 本 OK。
- 決め: 聞き取りは faster-whisper の large-v3-turbo を CPU で動かす。意図: small は速いが、本人の声で名前や日付を大きく間違えた。
- 確かめたこと（ユーザー）: 普通に話せば問題なく聞き取る。ぼそぼそ話すと聞き間違える程度。音声は保存しない。
- 残り: 約 0.8 秒黙ると文が切れ、返事が2回来ることがある。Apex と同時に動かした時の GPU の空きは測っていない。
- 記録: results\task32_mic2_20261231-221948.txt

## 2026-12-31 TASK-32 相棒からの呼ばれ方を設定できるようにする

- 済: 設定画面と会話の両方で、相棒がユーザーを呼ぶ言葉を変えられるようにした。初期値は「きみ」（ユーザー）。テスト 495 本 OK。決まりは DESIGN v0.33 追記。
- 確かめたこと: 裏で開いた画面で入力して保存できた。本物の LLM では、qwen3.8:27b は 10 回中、別の呼び方 0 回、gemma4:12b-it-qat は 10 回中、別の呼び方 0 回（言い直しのあと）。
- まだ: 普段の画面でのユーザーの確認。長い会話の中での呼び方。
- 記録: results\task32_name1_20261231-232253.txt
- 次: 配信中に話すタイミングと、続けて話した分をまとめる直し。

## 2026-12-31 TASK-32 配信中に返事をするかどうかと、続けて話した分のまとめ

- 済: 配信モードでは、名前を呼ばれた時と、相棒への質問や頼みごとの時だけ声に返事をする。続けて話した分は1つにまとめて送る。相棒の名前を設定画面に足した。テスト 500 本 OK。決まりは DESIGN v0.34 追記。
- 済（ユーザー）: ユーザーの呼び方の設定（DESIGN v0.33）は、普段の画面で動作に問題なし。
- 確かめたこと: 本物の小さい LLM で、指示を選ぶのに使っていない 16 文のうち、返事が要る文 7/8、要らない文 8/8 を正しく見分けた。中央値 0.10 秒。裏で開いた画面で、2つに分かれた言葉が1つになった。
- 直したこと: test_hearing の一時フォルダーが残ることがあったので、消せるまでやり直すようにした。
- 教訓: 1回目の指示は「迷ったら黙る」が強く、「今何時？」などに黙った（返事が要る文 4/8）。名前を呼ばない質問や頼みごとにも返事をすると書き、別の文で確かめた。
- まだ: 本人の声と OBS での確認。コメントの中身は LLM に渡していないので、コメントについては答えられない。
- 記録: results\task32_listen2_20261231-233712.txt
- 次: コメントを見て答える、黙っている時の話題、ギフト。

## 2026-12-31 TASK-32 コメントを見て話す

- 済: 配信モードで、コメントについて聞かれたら中身を見て答える。静かな時は話題を1つ出し、ギフトは話の切れ目で知らせる。テスト 505 本 OK。決まりは DESIGN v0.35 追記。
- 済（ユーザー）: 配信中に返事をするかどうかの判断（DESIGN v0.34）は「問題なし」。
- 確かめたこと: 作ったコメントと本物の小さい LLM で、4/5 の返事がコメントの内容に合った。最長 0.75 秒。裏で開いた画面で、静かな時間が伝わって話題が出た。
- まだ: 本物の配信のコメントでの確認（新しいチャンネルができてから）。15秒・60秒・3秒が合うか。
- 記録: results\task32_comments1_20261231-234620.txt
- 次: 声で反応した内容からメモを作り、視聴者と紐付ける（段階3の残り）。

## 2027-01-01 TASK-32 聞き取りの比較と、コメントの返事の残り（未解決）

- 聞き取りの比較（HANDOFF-20270101 §4-1）: 合成音声で比べた。文の正解は target 12 / other 15 が満点のところ、今 9 / 13、hotwords 12 / 10、initial_prompt 11 / 11。ヒントは質問文には効いたが、普通の文にも「？」が付き「しよう」が「しよ？」になった。不採用。コードは変えていない。記録: results\task32_hear1_20270101-000643.txt、控え: A:\HairDeck\_log\hear1_20270101-000643\hear1.py
- 次（聞き取り）: hotwords に質問ではない普通の文を混ぜて比べ直す。普通の独り言が質問と判定されないことも合格条件にする（GPT の指摘）。「？」の付く文で、返事をするかの判断（v0.34）が質問扱いにならないかを確かめる。
- コメントの返事（HANDOFF-20270101 §4-2、未解決）: 実機の確認で2件。1回は「届いているよ」とだけ言い中身を言わなかった。1回はコメントにない「みんな応援してくれてるみたい」を足した。記録: results\task32_comments1_20261231-234620.txt
- 記録の確認（HANDOFF-20270101 §4-3）: 独り言に黙る判断は DESIGN v0.34 と STATUS 2026-12-31「配信中に返事をするかどうかと、続けて話した分のまとめ」に、コメントを見て話す機能は DESIGN v0.35 と STATUS 2026-12-31「コメントを見て話す」にある。聞き取りの比較の記録がなかったので、この節に足した。

## 2027-01-01 ゴールの言い直し（ユーザー）

- ユーザーが全体のゴールを言い直した。配信補佐AIエージェントをゴールに、配信の外では生成AIエージェント（動画編集・画像生成など）。VRM モデルの生成まで自身で行い、住まいはデスクトップのアプリ（作業エリアも一緒）。配信のときはアプリ自体を透過して OBS に追加して画面上にいるように見せ、作業中はデスクに向かう作業モーション、休憩中は椅子に座り本を読む・居眠りのモーション。配信のあとは配信自体を編集してショート動画と通常の動画を自動で作る。用途に合わせて中の LLM を切り替え、使う領域を変える。
- 記録: DESIGN v0.37 追記。既存の計画との違い: アプリ化（Tauri）は R6、VRM 生成は TASK-17 にあり、透過 OBS 表示と配信の自動編集は新しく、まだ仕様もタスクもない。休憩の姿勢は v0.29 のものを椅子・本・居眠りに作り直す。

## 2027-01-01 TASK-32 聞き取りとコメント返事の直し（済）

- 聞き取り: initial_prompt に普通の文も混ぜた案（ip_mix）を採用（commit dbc5110）。変更は stt_worker.py の transcribe に initial_prompt=HINT を足したもの（HINT は「配信中の会話です。コメント来てる？コメント読んで。リスナーさん、何て言ってる？今何時？よし、回復しよう。敵が来てる。ちょっと休憩しよう。この動画、あとで編集しよう。」）。
  - 合成音声の比較: target 11 / other 14（前 9 / 13）、独り言を質問と判定した数 0（前 3）。
  - 不採用: hotwords だけ 12 / 10、hw_all 8 / 14、hw_plain 10 / 13、hw_q 12 / 10（独り言を質問と判定 5）、hw_short 10 / 11。
  - 記録: results\task32_hear2_20270101-013420.txt、results\task32_hear3_20270101-014644.txt
- コメントの返事: head.py の _with_comments の note を直し、テスト test_comment_reply_is_grounded_in_the_comments を足した（commit 71598c7。文面の 1 回目は 99c47ce）。実 LLM の確認は 6/6 fit（2件への質問2種・指示入りのコメント・宣伝だけ・0件・未受信）。中身を伝えない返事と、コメントにない応援の付け足しは出なかった。
  - 指示文（最終）: 配信コメントについて聞かれたら、紹介できるコメントがある場合は「届いているよ」だけで終えず、少なくとも1件、本文に書かれている内容を、読み上げて差し支えない表示名と一緒に具体的に伝える。表示名を出せない場合は内容だけ伝える。一覧が空なら「今見えているコメントはない」、一覧にあっても紹介できるものがなければ「今紹介できるコメントはない」と答える。本文にない気持ちや応援、ほかの視聴者の反応は推測で足さない。
  - 記録: results\task32_comments2_20270101-015658.txt、results\task32_comments3_20270101-015815.txt

## 2027-01-01 TASK-33 画面を見る: 最初の実測

- gemma4:12b-it-qat に画像を1枚渡した: 画像を読めた（映っていたのは PowerShell のウィンドウで、日本語と英語が混在したコマンドが実行されている、と正しく答えた）。9.1 秒（読み込み 4.1 秒）、81 トークン、GPU メモリ 11.6GB（後）、使用率 100%。
- 撮った画面が PowerShell のウィンドウだったのは、ゲームをするユーザーとエージェントのユーザーが違うため。頭のセッションからはゲーム画面を撮れない（ユーザー、2027-01-01）。
- 決め: 取り方は案A（メインユーザー側のブラウザーの画面共有）にする（DESIGN v0.38 追記）。
- 記録: results\task33_vision1_20270101-020050.txt
- 次: console.html に画面共有を足して、頭へ送り、聞かれた時に見て答える。

## 2027-01-01 TASK-33 画面を見る: 画面共有で読めた

- console.html に「画面」ボタンを足した（案A）。押すとブラウザーの画面共有のダイアログが開き、共有した画面の JPEG を1枚だけサーバーへ送る。server.py は head.see_screen に渡し、小さい LLM（gemma4:12b-it-qat）が「映っていること」を日本語2文以内で答える（commit c5e33b9、テスト 509 本）。
- 実機: 画面共有で映した RimWorld のタイトル画面を「宇宙空間に浮かぶ大きな惑星と宇宙船が描かれた、ゲーム『RimWorld』のタイトル画面。左側にはバージョン情報やクレジット、右側にはメニューボタン」と答えた（ユーザー OK）。
- 画像はメモリの中だけで使い、保存もログにも残さない（テストで確認）。
- 未決: 聞かれた時に見る、間隔を空けて見る、配信画面とゲーム画面のどちらを見るか、コメントと画面の両方を見て答える時の組み合わせ方。

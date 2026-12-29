# DESIGN — デスクトップAIコンパニオン 設計の地図

- 版：v0.25（2026-12-29）
- 位置づけ：ARCH-001 の代わり。各文書の役割、構成の判断、仕様と実機のずれの裁定、進め方をまとめる。
- 原則：詳細は各 SPEC に書く。DESIGN は書き写さず、参照だけする。食い違いがあれば、この文書の §5 の裁定を正とする。

## 1. 文書の役割と置き場所

文書の正は `A:\workspace\docs\`（Git 管理）。AIドライブはチャットに添付するための写しで、新しい版はまず docs\ に保存し、必要なときだけ AIドライブにも置く。

| 文書 | 場所 | 役割 | 状態 |
|---|---|---|---|
| DESIGN.md | docs\ | 地図・裁定（この文書） | v0.25 |
| STATUS.md | docs\ | 今どこまで進んだか（短く） | R1 で作成。段階ごとに更新 |
| SPEC-BASE-001 | docs\specs\ | 基盤（ドライブ・権限・置き場所・容量） | v1.0。§5 のずれを反映して v1.1 にする |
| SPEC-AGENT-002 | docs\specs\ | 頭（会話ループ・ツール・門・ジョブ） | v2.3（門の節を実装に合わせた、`<now>`）。v1.0・v2.0・v2.1・v2.2 は archive\ |
| SPEC-MEM-003 | docs\specs\ | 記憶（3層・面談） | 変更なし |
| SPEC-CHAR-004 | docs\specs\ | 体（描画・演出・UI） | v1.27。ふるまい系（061〜071・073・077〜079）は AGENT-002 §13 に転記済み（v2.1 で転記。v2.3 も同じ）。次の版で参照だけにし、誤記（077 の A:\outputs\、056 の A:\statepp_registry.json）も直す |
| SPEC-CHAR-004A | docs\specs\ | 台本 | 確定は31行。85本は将来の目標 |
| REF-VRM-001 / REF-VN-005 | docs\specs\ | 参考資料 | — |
| 議事録・HANDOFF v8・TODO v18・IMPL-*・CHAR-004 v1.22〜1.26・ASSET-INTAKE v0.30 | docs\archive\ | 経緯の記録（凍結） | 書き換えない |
| GPT-SoVITS 日本語UIガイド | docs\guides\ | 手順書 | — |

- 議事録は `議事録_20261206-1647_最新.md` が最新。`_旧.md`（02:40 時点）は、最新版にすべて含まれていることを確認済み（行の差 0）。
- ARCH-001・TEST-COMFY-001 は名前だけが出てきて、実体がない。今後は参照しない。新しい文書IDは、STATUS.md に書いた時点で有効とする。

## 2. 構成

| 役 | 中身 | いつから |
|---|---|---|
| 頭 | Python。唯一の司令塔で、状態ファイルを書くのはここだけ | R1 |
| 体 | TS/HTML。状態は持たない。最初はブラウザ（console.html）、R6 で shell_v3 にする | R1 |
| 殻 | Tauri（SPEC-UI-001 で MUST） | R6 |

- 開発中は、頭と体を HTTP＋WebSocket でつなぐ（START-UI.bat と同じやり方）。イベントの形式は R1 で決めて固定し、殻を入れてもイベントの形式は変えない。
- 殻が入るまでは、L1 の承認は体のボタンで代わりにする（OS 通知は R6 で足す）。
- 既存の部品（`harness\ui\` の line_engine・commentary・batch_runner・adapters など）は、R2 以降で頭（`A:\workspace\companion\`、R1 で作成）に移す。adapters は R2c で移す。

## 3. ポート

| ポート | 用途 | 状態 |
|---|---|---|
| 11434 | Ollama（普段のユーザー、Qwen2.5） | 触らない |
| 11435 | Ollama（AgentUser、`OLLAMA_HOST`） | 確定 |
| 10101 | AivisSpeech | 確定 |
| 10102 | tts_svc（`GET /say`、`GET /health`） | 確定 |
| 10103 | listen.html | 確定 |
| 9871〜9874 | GPT-SoVITS WebUI（config.py の値。9871 subfix、9872 推論TTS、9873 UVR5、9874 本体） | 使うときだけ手で起動 |
| 9880 | GPT-SoVITS API（api_v2.py、127.0.0.1 だけ） | 確認済み（2026-12-11）。手で起動し、使い終わったら止める |
| 8188 | ComfyUI | 確定 |
| 8199 | measure_comfy.ps1 | 測定用 |
| 8770 | 頭（HTTP＋WS） | 確定（R1、2026-12-08） |

## 4. 置き場所（実機に合わせた表・ここが正）

議事録の「パスの正」は 12-07 の整理より前のもので、古い。今後はこの表を正とする。

| 対象 | 正の場所 |
|---|---|
| Ollama モデル | `A:\models\ollama\`（`OLLAMA_MODELS`） |
| ComfyUI 本体 | `A:\ComfyUI\` |
| checkpoint | `A:\ComfyUI\ComfyUI\models\checkpoints\` |
| 文書 | `A:\workspace\docs\`（specs / archive / guides） |
| ハーネス（比較テスト） | `A:\workspace\harness\` |
| 既存UI・部品 | `A:\workspace\harness\ui\` |
| 起動・音声などのスクリプト | `A:\workspace\scripts\`（START-UI.bat もここ） |
| 導入用スクリプト | `A:\workspace\setup\` |
| 台詞データ | `A:\workspace\data\lines.json` |
| 実測CSV・比較結果 | `A:\workspace\results\`、`harness\results\`（どちらも Git 対象外） |
| VRM | `harness\ui\screens\` と `screens\assets\vrm\`（同じファイル。Git 対象外） |
| 面テクスチャ | `A:\workspace\assets\surfaces\`（Git 対象外） |
| 音声 | `voices\`、`refaudio\`（Git 対象外） |
| 状態・ログ・記憶 | `A:\state\`、`A:\logs\`、`A:\memory\` |
| 調達記録 | `A:\inventory.json` |
| 生成物の出力 | `B:\outputs\` に統一する（今は `B:\comfy-output\`。§5 の D2） |
| バックアップ | `B:\backup\<yyyyMMdd-HHmm>\` |
| SkinTokens（自動のボーンと重み、TASK-17） | `A:\SkinTokens\`（.venv と _log も中） |
| HairDeck（髪と揺れもの、TASK-17） | `A:\HairDeck\`（src、workspace、_cache、_log。Blender 4.2 LTS も workspace の中） |
| Qwen-Image-Edit-2511（TASK-17） | `A:\ComfyUI\ComfyUI\models\` の diffusion_models・text_encoders・vae・loras |

Git：origin は `companion-harness`（非公開）。`core.autocrlf=true`。除外の正は `A:\workspace\.gitignore` と `harness\.gitignore`。

追記（v0.5、2026-12-10）:
- A:\secrets\ : Civitai のトークン（civitai_token.txt）。AgentUser だけが読める。paths.yaml には載せない（載っていない場所はツールから読み書きとも拒否）。読むのは頭のコード（head.yaml comfy.civitai_token_file）だけ。
- B:\backup\<yyyyMMdd-HHmm>\ : inventory.json を最初に書き換える前の控え（頭が作る、head_only）。B:\backup\manual-<yyyyMMdd-HHmm>\ は人が手で直したときの控え。
- inventory.json は配列（1件目は初期化の記録をそのまま残す）。
- 起動用 C:\Users\AgentUser\Desktop\companion_start.bat（workspace の外）。全文は HANDOFF 2026-12-10 §13。

## 5. ずれの裁定

| # | ずれ | 裁定 | いつ直すか |
|---|---|---|---|
| D1 | 書き込み先は A:/B: だけのはずが、AivisSpeech のモデルや Miniconda が C:\Users\…\AppData にある | ユーザープロファイルの下は「既知の例外」として BASE-001 に書く。門（gate）では許可しない | v1.1 |
| D2 | 出力先が仕様では `B:\outputs\`、実機では `B:\comfy-output\` | `B:\outputs\` に統一する | R4 |
| D3 | モデルの場所が仕様では `A:\models\comfyui\`、実機は ComfyUI の中 | 実機に合わせて BASE-001 を直す | v1.1 |
| D4 | パスの対応表に voices・tools・refaudio・scripts・setup がない | 追加する。gate.py はこの表だけを読む | R1 の前 |
| D5 | 調達記録が仕様では JSONL、実機は `inventory.json` | 実機に合わせ、仕様に注記を足す | v1.1 |
| D6 | B:\backup の実行記録がない | 解消（2026-12-07 21:48 に取得） | 済 |
| D7 | 検収#3（ジャンクション迂回の拒否）・#6（使用率監視）が未検収 | #3 は門のテスト、#6 は disk イベントで確認する | R1 / R2 |
| D8 | SPEC-VRAM-001 が Qwen3.6 を名指ししているが、比較の結論は出ていない | 「暫定」と注記する。§7 の未決事項 | R3 |
| D9 | REF-VRM-001 に実測値がない | vrm_report.py の値を書き写す | R6 |
| D10 | 議事録 §9 は合成エンジンが Piper、実機は AivisSpeech | AivisSpeech 1.3.x を正とする | — |
| D11 | 机の高さが 0.72m と 0.748m で食い違っている | 0.748m を正とする | R6 |
| D12 | 台本が仕様では85本、確定しているのは31行 | 31行を正、85本は将来の目標とする | — |
| D13 | ワークフロー名は `sd15_txt2img.json` だが、実測は SDXL | 中身は SDXL 用（sd_xl_base_1.0、832×1216）と確かめた（STATUS 227・249 行目）。頭は SDXL の名前で写した `companion\workflows\sdxl_txt2img.json` を使う（head.yaml の comfy.workflow）。`harness\ui\workflows\sd15_txt2img.json` は名前のまま残す（harness\ui\asset_brief.py の既定値と harness\ui\tests\test_comfy_backend.py が名前で読む。harness は R3 まで動かさない） | 頭は済。harness 側は R4 |
| D14 | 議事録「パスの正」と実際の置き場所が違う（scripts\・setup\ に移動済み） | §4 を正とする。議事録は凍結したまま | 済 |
| D15 | 門の書き込み区分に、仕様にない read_only（B:\comfy-output\）と head_only（STATE・LOGS・INVENTORY・BACKUP）がある | 認める。read_only は 12-07 の決定（R4 で消す）、head_only は §2「状態を書くのは頭だけ」から | R4 / v1.1 |

## 6. 進め方（リビルドの段階）

| 段階 | 内容 | 終わったといえる条件 |
|---|---|---|
| R0 保全 | バックアップ・文書の整理・Git | 済（73384b4、GitHub 同期済み） |
| R1 頭の骨格 | 会話ループ、状態とログ、門（最小版）、console.html、イベント形式の固定 | console から話しかけると、Ollama 11435 の返事が say イベントで返る。門のテストが通る |
| R2 道具をつなぐ | tts_svc・ComfyUI のアダプタ、ジョブ、滞在3レベル、失敗時の3点報告 | 画像を1枚生成して報告するまでが、mock と実機の両方で通る |
| R3 司令塔の確定 | 段階1の課題バグ（task05/06）を直し、3モデルを再比較する | 採用モデルが DESIGN に書かれる |
| R4 実ジョブ | 軸4（task12〜14）、出力先の統一、ワークフローの整理 | task12 が実 ComfyUI で通る |
| R5 記憶 | profile・projects・面談 | 面談を1回やって Git にコミットされる |
| R6 体 | shell_v3 と接続、Tauri、描画をエージェントで埋める | 7時刻すべて PASS のまま、頭とつながって動く |

## 7. 未決事項

- 司令塔モデル。暫定の比較結果（モック12本、2026-12-03）：gemma4_26b は 9/18、glm-4.7-flash は 11/18（最大約25秒）、qwen3.6 は 11/18（60秒超のターン9回、最大約222秒）。3モデルとも task05/06 で落ちるため、課題側のバグを直してから決める。どのモデルも `presence_penalty` などが効いていない（Ollama の制約）点も考慮する。
- （済）頭のポート 8770 は R1 で確定した。
- （済 2026-12-11）GPT-SoVITS API 9880 の確認。決め事：起動は api_v2.py だけで、`-a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml` を既定と同じでも必ず書く（api.py は -a の既定が 0.0.0.0 なので使わない）。手で起動し、使い終わったら止める。companion_start.bat にも頭のツールにも入れない（/control、/set_gpt_weights などの入口があるため）。試験：127.0.0.1:9880 だけで待ち受け、/tts で WAV（32000 Hz、3.68 秒）が返り、音が聞こえた（HANDOFF §22）。頭から声を出す仕組みにするかは別に決める。
- （済 2026-12-11）自分から話しかける条件の数値（きっかけがないとき。BHV-062-A の道中の45秒、071 の実況、079 の Y/N はきっかけがあるので別）。在席中（直近2分以内にキーボードかマウスの入力がある）で、キャラと30分話していないときに1回。上限は1時間に1回、1日4回。返事がなければ次の間隔を2倍にし、2回続けて返事がなければその日はもう話しかけない。話しかけないとき：重いジョブ中、承認カードや Y/N の返事待ち、退避・休憩中（ゲームやフルスクリーン）。PC が無操作のときは話さない（SPEC-UI-060 の無音の原則と同じ）。出し方は文字の吹き出しだけで声は出さない。文は台本の決まった文だけで LLM には作らせない（中身は CHAR-004A で決める）。数値は companion\config\head.yaml に置く。在席の検出はメインユーザー側（体など）で行って頭に知らせる（頭は AgentUser で動き、GetLastInputInfo は自分のセッションの入力しか見えないため。方法は実装のときに調べる）。実装はまだ（HANDOFF §23）。
- （先送り R6）段ボールの中身一覧UI（議事録 §11 から引き継ぎ）。決めるのはレイアウト・並び順・容量表示の体裁で、議事録 §11（411行目）と CHAR-004 v1.27 SPEC-UI-032（1619・1710行目）のとおり、体（R6。CHAR-004 の S3f 机・段ボール）で3Dの箱のモックを作ってから固める。決まっていること：A:\ の警告段ボールはクリックですぐ開き、種類ごとのグループ・各容量・合計容量・A:\ 使用率を出す。整理に進むと最終使用日の古い順に削除候補を出し、inventory.json の記録を添える（議事録 262〜263行目、CHAR-004 §4）。B:\ の常設の箱はクリックで中身一覧と容量だけ（提案なし。議事録 254行目、SPEC-UI-022）。頭が体に渡すデータの形も R6 でいっしょに決める（HANDOFF §24）。
- （済 2026-12-29）音の出し先。下の案のとおり、体（会話の画面のブラウザ）が WAV を受け取って鳴らす形にした（v0.24 追記）。メインユーザーのブラウザで鳴るかは未確認。経緯：頭（AgentUser）のセッションで鳴らした音は、メインユーザーで使っているときスピーカーに出ない見込み（未確認）。案：声は体（メインユーザー側）が WAV を受け取って鳴らす。GPT-SoVITS・AivisSpeech が AgentUser 側で動くのは HTTP で頼むだけなのでかまわない。
- 再起動のあとの起動。Ollama.lnk は AgentUser のスタートアップなので、メインユーザーだけでサインインすると頭も Ollama も起動しない。タスクスケジューラ（ログオンしていなくても実行）などで決める。ロックやユーザー切り替えではセッションは止まらない見込み。
- （済 2026-12-11）メインユーザーのブラウザから http://127.0.0.1:8770/ につながるかの確認。AgentUser で頭を動かしたまま、メインユーザーのブラウザで開くと画面が出て、返事も来た（STATUS 2026-12-11、HANDOFF §26）。
- 8770 の認証。今は認証がなく、PC の別のユーザーのプログラムもつなげる。Origin の確認はブラウザにしか効かないので、ブラウザ以外のプログラムは Origin を偽って approval_response などを送れる。R6（Tauri）までに、要るかとやり方を決める（STATUS 2026-12-11）。
- （済 R2c-3c-7）断ったまま残ったダウンロード（2回目の承認を断って downloaded のまま残ったもの、検査で落ちたもの）の片付け。R2c-3c-6 では対象外にした。

## 8. 更新履歴

| 版 | 日付 | 内容 |
|---|---|---|
| v0.1 | 2026-12-07 | 草案（チャット内のみ。保存はしていない） |
| v0.2 | 2026-12-07 | R0 の結果を反映。文書の置き場所、議事録の新旧、実機に合わせた置き場所の表、ずれ D1〜D14 |
| v0.3 | 2026-12-08 | R1 完了。ポート 8770 を確定、ずれ D15 を追加 |
| v0.4 | 2026-12-08 | R2b 完了。§1 の文書の状態を更新（AGENT-002 v2.1）、§2 の companion の記述を更新 |
| v0.5 | 2026-12-10 | R2c-3c 完了（ダウンロード・検査・2回承認・格納・inventory.json）。§4 に A:\secrets\、B:\backup の使い方、起動用 .bat を追記 |
| v0.6 | 2026-12-10 | R2c-3c-6（隔離フォルダーの片付け）。末尾の「v0.6 追記」節を足した |
| v0.7 | 2026-12-10 | 冒頭の版の行を直した（v0.4 のままだった）。§1 の表を DESIGN v0.7・AGENT-002 v2.2 に更新。§7 に断ったまま残ったダウンロードの片付けを足した |
| v0.8 | 2026-12-10 | R2c-3c-7（入れていないダウンロードを消す）で §7 の「断ったまま残ったダウンロードの片付け」を済にした |
| v0.9 | 2026-12-10 | GPT-SoVITS の調査（表示だけ）。§3 に 9871〜9873 を足し、9880 を「調査済み・試験待ち」に。§7 に 9880 の決め事の案 |
| v0.10 | 2026-12-11 | GPT-SoVITS 9880 の試験が通った。§3 の 9880 を「確認済み」に、§7 の「9880 の確認」を（済）にした |
| v0.11 | 2026-12-11 | §7 の「自分から話しかける条件の数値」を（済）にした（数値だけ、実装はまだ）。§7 に音の出し先、再起動のあとの起動、メインユーザーから 8770 への接続確認を足した |
| v0.12 | 2026-12-11 | §7 の「段ボールの中身一覧UI」を R6（体）に先送りした（3Dの箱のモックで固める。SPEC-UI-032）。決まっていることと根拠の行を書いた |
| v0.13 | 2026-12-11 | §7 の「メインユーザーから 8770 への接続確認」を（済）にした。8770 の認証を未決に足した |
| v0.14 | 2026-12-11 | §1 の表を AGENT-002 v2.3 に更新（v2.2 は archive\ へ）。CHAR-004 の行の「AGENT-002 v2.1 §13」を直した |
| v0.15 | 2026-12-11 | §5 D13 を今の状態に直した（頭は sdxl_txt2img.json を使う。harness 側の名前は R4） |
| v0.16 | 2026-12-15 | 末尾に「v0.16 追記」（失敗の3点報告の形と段階の語、TASK-02）を足した。ゴールを書いた |
| v0.17 | 2026-12-15 | 末尾に「v0.17 追記」（滞在の3レベル、TASK-04）を足した |
| v0.18 | 2026-12-16 | 末尾に「v0.18 追記」（R2d の区切りの見直し。TASK-08・10・11・13・16 の決め）を足した |
| v0.19 | 2026-12-16 | 末尾に「v0.19 追記」（VRAM の実測と free_model_api、TASK-05）を足した |
| v0.20 | 2026-12-16 | 末尾に「v0.20 追記」（理由の語の出所と報告の表、TASK-18）を足した。同じ日に報告の表を Markdown の表の形にした（TASK-29 のテストが読むため） |
| v0.21 | 2026-12-21 | TASK-17 の方針（ゴール、素体と部品、表示の決まり、合否）を追記した。§4 に SkinTokens・HairDeck・Qwen-Image-Edit の置き場所 |
| v0.22 | 2026-12-21 | 司令塔の候補に Glimmer 1.5、パーツの絵は Qwen-Image-Edit-2511（TASK-17）を追記した |
| v0.23 | 2026-12-24 | 末尾に「v0.23 追記」（TASK-17 の決まり：無料・ローカルの道具、参考資料の扱い、素体と服の描き方）を足した。冒頭の版の行と §1 の表が v0.20 のままだったので v0.23 に直した |
| v0.24 | 2026-12-29 | 声（Irodori-TTS の声 A、CPU、チャットでの調整）を追記。§7 の「音の出し先」を（済）にした |
| v0.25 | 2026-12-29 | 末尾に「v0.25 追記」（表情、TASK-17）を足した |

## v0.6 追記（2026-12-10）R2c-3c-6 隔離フォルダーの片付け
- 隔離フォルダー（B:\quarantine）の削除は L1。消せるのは頭が自分で作った名前（civitai_<版番号>.safetensors）だけで、current.json で installed になり、checkpoints に同じ大きさのコピーがあるときだけ（comfy_clean_quarantine、LLM の引数なし）。
- 消す前の確認は、カードを出すときと承認直後の2回。sha256 は格納時の照合を使い、計算し直さない。
- 頭が作った名前以外（OllamaSetup.exe など）は、頭からは消さない。
- 承認後の台詞は頭が決めた文（done_line）。LLM には作らせない。
- 削除はごみ箱を通らない。

## v0.16 追記（2026-12-15）失敗の3点報告（TASK-02）
- 形: 頭は gpu_job ツールの失敗で say イベント kind=report を1つ出す。項目は text（表示する文）、stage（段階の語）、error（理由の語）、next（次に試す手1つ）。BHV-063-A の3点（どこまで進んだか＝stage、原因＝error と固定表の文、次の手＝next）にあたり、BHV-077 の「システム」の発話にあたる。
- 文は頭の固定表から選ぶ。LLM には作らせない（SPEC-GATE-006）。表にない語は「うまくいきませんでした（語）」と「もう一度試す」。例外の本文・外部の文・パスは入れない。
- 報告のあともターンは続け、ツールの結果は今のまま LLM に渡す。「報告でターンを終える」案は、results の下のコピーで試して既存テスト3本（LLM の2回目の返事が前提）が落ちたので取りやめた（2026-12-15）。LLM は次のターンから、recent_failures の理由の語で相談に乗れる（本文は渡さない）。
- state_save_failed（ジョブを始める前の失敗）は報告しない。
- 段階の語: not_started（llm_unload_failed）、llm_released（no_out_dir、bad_shape、list_failed、unknown_model、out_dir_failed、out_dir_link、comfy_not_running）、comfy_sent（comfy_ で始まるほかの語）、image_received（save_failed）、unknown（それ以外）。名前のある語が先。
- 段階の語は体への約束。R4 以降の演出で、VRM のモーションや小物の位置を段階で変える。頭は語だけを送り、演出は体が決める。progress と report で同じ語を使う。
- 成果物のパス: 今の comfy_generate の失敗の道では画像が保存されないので、パスは出さない。保存された成果物がある失敗の道ができたら、添付カード（BHV-077）をそのとき決める。
- ゴール: ウィジェット型のローカル生成AIエージェント（コンシェルジュ・配信補佐）。参考のゲーム4本は記録に残っていない（演出は R4 以降に確かめる）。

## v0.17 追記（2026-12-15）滞在の3レベル（TASK-04）
- レベルの語: home（在宅）、process_warm（プロセスを温めた状態）、model_warm（モデルを温めた状態）。BHV-068。
- 在宅は頭の中の状態。ComfyUI のプロセスは止めない（起動は companion_start.bat）。止めるかは TASK-05 の実測のあとで決める。
- 頭のメモリだけに持ち、current.json に保存しない。再起動したら home（ComfyUI のモデルの状態は再起動のあとで分からないため）。
- 移り方: gpu_job が始まると model_warm、終わると成功でも失敗でも process_warm（comfy_client が生成の最後に /free を呼ぶため）。process_warm で、最後の操作（ユーザーの発言か承認の返事）から idle_return_sec たつか、gpu_job を呼ばない発言が turn_limit 回続くと home（BHV-070）。gpu_job が始まらなかったとき（state_save_failed、llm_unload_failed、門・L1 で止まった）は変えない。
- 値は施設の yaml の stay（installed: true で stay を持つ施設がちょうど1つのとき）。それ以外は滞在を扱わない（home のまま）。施設名はコードに書かない。
- 5分の判定は server の tick（1秒ごと、頭と同じロック）が頭を呼ぶ。ターンの途中は同じロックで待つので割り込まない（design04_dump3 で確認）。
- 体への伝え方: 新しいイベントの種類は足さず、今ある state イベントに stay（レベルの語）と stay_reason（変わった理由の語）を入れる。台詞は体と台本が持ち、LLM には作らせない。決めの案は type=stay のイベントだったが、ターンが返すイベントの並びを固定で確かめている既存テスト（test_r2e8 174 行目、test_tools_comfy 211 行目）とぶつからないよう、state の項目にした。
- 生成中の model_warm は、今はターンの終わりにまとめて送るので体には届かない（ログには残る）。生成中の実況（BHV-071）を作るときに一緒に届ける（R4 以降）。
- free_model_api は null のまま。/free は comfy_client が生成のたびに呼んでいるが、手放した量は測っていない（STATUS 256 行目）。TASK-05 の実測で効いたことを確かめてから "/free" を書く。
- 連続生成（BHV-069）を作るときは、/free を最後の1枚のあとだけにする（そのとき決める）。

## v0.18 追記（2026-12-16）R2d の区切りの見直し（TASK-08・10・11・13・16）
- 振り分けは 2026-12-15 に決めた（HANDOFF-20261215 §2）。どれも今の動きを正とし、コードは変えない。
- 同時実行（TASK-08）: 頭の呼び出しは server の Hub の1つのロックを通る（発言・承認・tick・ダウンロードの終わりの run_locked）。gpu_job は頭のターンの中でしか走らないので、2つ重なることはない。ダウンロードは GPU を使わないので、生成と重なってよい。決まり: background と gpu_job の両方の印を1つのツールに持たせない（_execute は background の分岐が先で、両方持つと heavy_job が書かれないため）。
- 復旧のログと保存の順（TASK-10）: 起動時に running の heavy_job を見つけたら、中断のログ1行を書いてから保存する（今の順）。保存に失敗すると、次の起動で同じ記録をもう一度中断として書く。ログの重複は許し、欠けは許さない。ログの項目は増やさない。
- 保存の連続失敗（TASK-13）: 閉じる保存とターン末尾の保存が両方失敗しても、頭は止めずに応答を続ける。ディスクに残った running は、次の起動で failed に直る（TASK-01 の復旧）。そのため、成功していた生成が failed と記録されることがある（画像のファイルは残る）。再試行と利用者への通知は作らない（ディスクに書けない間は、どれも書けないため）。
- resume_from の null（TASK-11）: heavy_job の resume_from の null は「再開する場所がない」という意味の値で、共通前提の「null の値を作らない（実測前の数を作らない）」の対象外とする。コードは変えない。
- 保存失敗のログ（TASK-16）: kind は save_failed、項目は file（current.json か failures.json）と error（例外の型名）だけ（TASK-14 の形を正式にする）。旧形式（kind heavy_job と result save_failed）を読む所は、companion と docs（tests を除く）になかった（r2d_break_dump2・3）。起動時の復旧の行（kind heavy_job、result interrupted）は別の行で、そのまま。
- 語の重なり: save_failed は2つの意味で使っている。ログの種類（頭の状態ファイルの保存の失敗）と、comfy_generate の理由の語（画像の保存の失敗。段階は image_received）。動きは別々なので名前は変えない。
- 閉じたほかのタスク: TASK-25（TASK-26 の順番つき送信キューで解決）。TASK-15 は却下。TASK-20 は TASK-18 にまとめた（理由の語の表と出所の制限は TASK-18 で決める）。TASK-28 は保留のまま（再開するなら Hub.connect(conn) で登録と初期通知を同じロックの中で行い、_ws はそれを使う）。

## v0.19 追記（2026-12-16）VRAM の実測と free_model_api（TASK-05）
- 実測（STATUS 2026-12-16）: /free を送らないと、生成のあと ComfyUI は約 7.0GB を持ったまま（30 秒変わらない）。/free を送ると1秒で約 0.4GB まで手放す。
- free_model_api: stay.free_model_api は null のままにした。今の companion のコードは free_model_api を読まず（comfy_client が生成のたびに /free を呼ぶ）、書いても動きが変わらないため。読む所（連続生成 BHV-069 など）を作るときに "/free" を書き、実物の施設で null を確かめている既存テスト test_facilities.py 127 行目も、そのとき人の承認で直す。
- LLM を載せたまま生成すると、全体が 23.8GB / 24.6GB まで上がり、ComfyUI はモデルを載せきれなかった。生成の前に LLM を降ろす今の作り（SPEC-VRAM-001）を続ける。
- 頭からの1枚の生成では、ComfyUI のピークは約 9.9GB、LLM（glm-4.7-flash）は約 18.9GB。2つを同時には載せない。
- E（VRoid Studio と同時）はまだ測っていない（3D・2D のソフトが未導入）。VRoid Studio を AgentUser に入れてから測る（TASK-17）。

## v0.20 追記（2026-12-16）理由の語の出所と報告の表（TASK-18、TASK-20 をまとめた）
- 確かめたこと（task18_dump1・2、2026-12-16）: comfy_generate が返す理由の語は、どれも自分のコードに書いた決まった語だった（ツールの中の語、comfy_client の ComfyError の語に comfy_ を付けたもの、頭が作る llm_unload_failed と例外の型の名前）。ComfyUI や外部の文が理由の語に入る道は、今はない。ただし tools_comfy.py の str(e) の3か所（161・253・269 行目）は、try の中に別の処理を足すと、その例外の本文がそのまま理由の語になる形になっている。
- 決め1（出所で閉じる）: str(e) の3か所は、その場所で出しうる決まった語の集合と照らし、集合にない値はその場所の既定の語（161 行目 bad_query、253 行目 bad_prompt、269 行目 bad_workflow）にする。今返している語は変えない。
- 決め2（表を埋める）: comfy_generate が返す語をすべて頭の報告の表（GPU_REPORT_STAGES と GPU_REPORT_LINES）に載せる。v0.16 追記の段階の語の表は実装に入っていなかった（3語だけ）ので、ここで載せる。v0.16 の表に bad_prompt・empty_prompt・prompt_too_long・bad_workflow を llm_released として足す。comfy_status_ に3桁の数字が付く語（comfy_client の status_%d から）は、報告の中だけで1つの語として扱い（段階 comfy_sent）、external_error にしない。SAFE_ERROR そのものは変えない（ほかの所でも使っているため）。
- 決め3（表にない語）: 今のまま（TASK-03 C3。「うまくいきませんでした（語）」と「もう一度試す」）。gpu_job のツールは表に載った語だけを返すことを決まりにし、見張りのテストで確かめる。決め1と2のあとで表にない語になるのは、頭が作る例外の型の名前だけ。固定の語に丸める案は取らなかった（出所で閉じれば外部の値は来ない。TASK-03 C3 の既存テストとも食い違う）。
- 決め4（LLM へのツール結果）: 今のまま。頭が external_error に丸めるのは、今と同じく external の印のあるツールだけ（comfy_generate は external ではない）。
- 報告の表（2026-12-16 に表の形にした）: TASK-29 のテスト（test_task29_comfy_reasons.py）がこの節の表を読み、頭の報告と照らす。列の順（理由の語、段階、text、next）と1行1語を変えない。text と next はかぎかっこなしの文そのもの。今ある3語の文は head.py の今の値を写した。comfy_status_（3桁の数字）の行は人が読むためのもので、テストは読み飛ばす（報告の中で comfy_status_ と3桁の数字の形の語として扱う）。

| 理由の語 | 段階 | text | next |
|---|---|---|---|
| llm_unload_failed | not_started | 画像を作る準備ができず、始められませんでした | 少し待ってからもう一度試す |
| comfy_not_running | llm_released | ComfyUI が動いていませんでした | ComfyUI を起動してからもう一度試す |
| comfy_not_png | comfy_sent | できあがったものが画像ではありませんでした | もう一度試す |
| bad_prompt | llm_released | 描くものの書き方をうまく読めませんでした | 描くものを短く言い直す |
| empty_prompt | llm_released | 描くものの書き方をうまく読めませんでした | 描くものを短く言い直す |
| prompt_too_long | llm_released | 描くものの書き方をうまく読めませんでした | 描くものを短く言い直す |
| bad_shape | llm_released | 絵の形の指定を読めませんでした | 縦長・横長・正方形から選ぶ |
| unknown_model | llm_released | そのモデルが見つかりませんでした | 入っているモデルから選ぶ |
| no_out_dir | llm_released | 描く準備ができませんでした | 頭の設定を確かめる |
| list_failed | llm_released | 描く準備ができませんでした | 頭の設定を確かめる |
| bad_workflow | llm_released | 描く準備ができませんでした | 頭の設定を確かめる |
| out_dir_failed | llm_released | 描く準備ができませんでした | 頭の設定を確かめる |
| out_dir_link | llm_released | 描く準備ができませんでした | 頭の設定を確かめる |
| comfy_timeout | comfy_sent | 時間内に描き終わりませんでした | 少し待ってからもう一度試す |
| comfy_network | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_too_big | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_rejected | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_status_（3桁の数字） | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_not_json | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_bad_json | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_no_prompt_id | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_node_errors | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_generation_failed | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| comfy_no_image | comfy_sent | ComfyUI で描けませんでした | もう一度試す |
| save_failed | image_received | 描けましたが、保存できませんでした | 保存先の空きを確かめる |

- 段階の注: comfy_timeout は接続の時点の時間切れでも comfy_sent になる（comfy_client は区別しない）。
- 作るのは TASK-29。範囲の外で見つけた head.py の llm_error のログの repr(e)（例外の本文と接続先がログに入る）は TASK-30 にした。facilities.py の FacilityError の文は、起動を止めるときのコンソールにだけ出て、LLM にもログにも入らないので、今は扱わない。

## v0.21 追記（2026-12-21）AI で作る VRM の方針（TASK-17）

- ゴール（ユーザー、2026-12-20）: AI に指示するだけで、顔を含む見た目の幅も人の手なしで VRM を作り、自前のコンパニオンでデスクトップに表示する。動かし方もこちらが決める。作った VRM を他のアプリで使う想定はしない。
- 作り方: 骨・重み・まばたきと口の形のキーの入った素体を体型に合わせて変形して体にする。顔は素体の頭に AI が描いた顔の絵を貼る。髪・服・小物は部品ごとに絵から 3D にして素体から重みを写し、髪とスカートは揺れもの（spring bone）にする。順番はボーン（動く体）→美麗化。LLM が書くのはキャラの説明だけで、使うモデルの順番と固定のタグはコードが持つ。モデルは承認カード（取得元・版・大きさ・sha256・ライセンス）を通して入れ、VRAM に載せるのは一度に 1 つ。
- 表示: VRM 1.0 を自前のコンパニオンで表示する。肩は上腕 2：肩 1 で連動させ（VRMC_node_constraint の Rotation）、表示の側でこれを動かす（使う部品が対応しているかは選ぶときに確かめる）。表情は目と口の絵の切り替え（VRM 1.0 の表情のテクスチャ指定）を本命にする。
- 合否: プレビューの近写しを人が見て Y/N（BHV-079 と同じ）。数字は記録と目安にとどめる。
- 未決: 素体の選定（改変と再配布の条件が緩いもの）、HairDeck の髪を VRM 1.0 に組み込む方法、顔の絵の貼り方、SPEC-3D-001 案 v0.2 の直し（形の工程の差し替え、置き場所）、CHAR-004 の並行実験（AI 生成 VRM）の書き直し。

## v0.22 追記（2026-12-21）司令塔の候補とパーツの絵（TASK-17）

- 司令塔（頭の LLM）の候補に Glimmer 1.5（Meta、Apache 2.0、30B、画像入力・ツール・思考、文脈 100 万）を足し、本命にする。Ollama 0.40.25 の公式ライブラリにあり、11435 に muse-glimmer-1.5:30b（Q4_K、17.9GB）を取得済み。Ollama の今のモデルはサブとして残す。R3 で同じ試験で比べて決める。GPU は切り替えて使う（ComfyUI と同時には使わない）。
- パーツの絵は Qwen-Image-Edit-2511 で描く（仮、試験Q1）。髪は HairDeck に絵 1 枚を渡して作る。3D 化に使う体の絵は正面・左・後ろ。

## v0.23 追記（2026-12-24）TASK-17 の決まり（道具・参考資料・部品の描き方）

- 道具: 頭（ローカルの AI）が使う道具とモデルは、無料でローカルで動くものだけにする（ユーザー、2026-12-21）。有料のもの（例: SwayRig）とクラウドの 3D 生成は使わない。入れるときは今までどおり承認カードを通す。
- 参考資料: 公式配布の 3D モデルのデータは、規約で用途が限られているので開かない・測らない。ホロライブ公式 MMD は MMD 以外の用途・リバースエンジニアリングを禁止、原神・崩壊スターレイルの HoYo 配布は動画制作以外の用途を禁止している。三面図・設定画・スクリーンショットをユーザーが添付し、目で見て構造を読むのは可。数の基準に使えるのは VRoid Studio 旧ベータ版のサンプル（CC0）だけ（未入手）。AvatarSample A〜Z はキャラ作成サービスへの転用が禁止なので使わない。
- 部品の描き方: 素体と服は別々に作る。左右がほぼ対称の部品（頭・素体）は横の絵を 1 枚だけ描き、向きはコードで確かめる（試験Q1 で left・right の絵がどちらも左向きだったため）。服は片側だけのポケットや飾りがあるので、左右とも描く。
- 髪: 作り方は試験中（H1〜H10。TASKS.md の TASK-17 と HANDOFF-20261224_TASK17髪H10.md）。v0.21 の「髪は絵から 3D（HairDeck）」は H1 の結果（板が薄く下地がない）で見直し中で、今は Blender のコードで作っている。決まったら TASK-17 を閉じるときにここへ書く。

## v0.24 追記（2026-12-29）声（TASK-17）

- 声: Irodori-TTS（MIT）で声 A を使う（ユーザー）。見本の音声から毎回同じ声を作る。頭のサーバーが子プロセスとして CPU で動かし、ポートは開かない。意図: 会話の LLM と GPU を取り合わないため。
- 鳴らす場所: 会話の画面（ブラウザ）が WAV を受け取って鳴らす。文字の返事は声を待たず、声が作れなくても出す。
- 口: 声が鳴っている間は声に合わせて動かす。声がない時は文字に合わせて動かす。
- 調整: LLM は voice_adjust で決まった言葉だけを選ぶ。数値はコードが持ち、ユーザーが聞いて認めた範囲から出さない。設定は頭が current.json に保存する。
- §3 の 10101（AivisSpeech）、10102（tts_svc）、9880（GPT-SoVITS API）は、コンパニオンの声には使っていない。
- 未決: 自分から話しかける時の声。§7 の決め（文字だけ）は変えていない。

## v0.25 追記（2026-12-29）表情（TASK-17）

- 気持ちは LLM が選ぶ。返事の先頭に目印を1つ書き、頭が画面・声・ログに出る前に消す。意図: 返事の気持ちは書いた LLM がいちばん分かり、余分な呼び出しをしなくて済むため。
- 気持ちは、笑顔・照れ・困り・落ち込み・泣き・ふつうの6つ。青ざめは作らない（ユーザー）。怒られた時は落ち込み。
- お断りは困り、失敗の報告とエラーは落ち込みに、コードで固定する。
- 形はコードがランダムに選び、同じ形は続けて出さない。使うのはユーザーが絵を見て認めた形だけ。意図: 毎回同じ表情にしないため（ユーザー）。
- 作り方: VRM に入っている眉・目・口の項目を組み合わせ、赤み・涙・前髪に透ける眉は表示の側で重ねる。VRM のファイルは変えない。v0.21 の「表情は目と口の絵の切り替えを本命にする」は、今の r10 では使っていない。
- 表情の準備に失敗しても、体の表示・まばたき・口・声は止めない。
- head.yaml に avatar.vrm がない時は、LLM に目印を頼まない。

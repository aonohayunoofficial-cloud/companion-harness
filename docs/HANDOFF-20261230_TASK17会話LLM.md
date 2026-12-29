# HANDOFF 2026-12-30 TASK-17 会話の LLM と初回設定

## 1. 現在地
- 会話の LLM は qwen3.8:27b。強い表情、空の返事のやり直し、モデル名を省いた絵の依頼も直した。ユーザーが確かめて合格。コミット 60f9486、テスト 431 本 OK。
- 次にすること: 初回設定の段階1（名前、呼ばれ方、性格、口調、声）の中身を決める。
- TASK-17 は閉じていない。指示だけで VRM を作る流れがまだない。

## 2. 作業の約束
- 実行は AgentUser の PowerShell に & { ... } のブロック全文を貼って Enter するだけ。ユーザーは手作業できない。
- 1回に添付してもらう絵は4枚まで。
- docs を書き換える時は、先に実物の添付を頼む。推測で書かない。
- 結果は results\ に BOM なし UTF-8 で残す。
- 合格した髪の形、塗り、編み込み、髪留め、「お」の口の形、18 通りの表情、声 A は、頼まれずに変えない。

## 3. ユーザーの希望（2026-12-30）
- 初回起動の時に、設定につながる質問をして決めていく。
- あとから設定画面でも調整できる。
- 体の生成もその中で進め、「初回起動で相棒を作る」にする。
- 段階の案は DESIGN v0.26。案はまだ作っていない。

## 4. 残り
- qwen3.8 の乱暴な言い方や不自然な言い方。初回設定の口調で抑えられるかを試す。
- 体の生成は、髪だけでも絵を見ながら何度も直した。自動で合格の形にする方法はまだない。
- 初回の質問と、SPEC-MEM-003 の面談（R5）は重なりうる。先に分け方を決める。
- /avatar、/voice、voice_adjust、表情は SPEC-AGENT-002 にまだ書いていない。

## 5. ファイル
- LLM の切り替え: companion\config\models.yaml
- 絵の既定のモデル: companion\config\head.yaml
- テスト: companion\tests\test_talk.py、companion\tests\test_draw.py、companion\tests\test_face.py
- 表示中の VRM: A:\workspace\avatars\noel_hair_r10.vrm（Git には入れない。消さない）
- 声の見本: A:\workspace\refaudio\noel_voice_A.wav
- 前の経緯: docs\HANDOFF-20261229_TASK17表情.md、docs\HANDOFF-20261229_TASK17声.md

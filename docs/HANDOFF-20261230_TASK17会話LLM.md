# HANDOFF 2026-12-30 TASK-17 会話の LLM と初回設定

## 1. 現在地
- 会話の LLM は qwen3.8:27b。強い表情、空の返事のやり直し、モデル名を省いた絵の依頼も直した。ユーザーが確かめて合格。コミット 60f9486、テスト 431 本 OK。
- 8つの性格も会話に組み込んだ（§6）。コミット 62599b3、テスト 438 本 OK。
- 次にすること: 初回の質問の中身を決めて作る。そのあと設定画面。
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
- 段階の案は DESIGN v0.26。機能はまだ作っていない。

## 4. 残り
- qwen3.8 の乱暴な言い方や不自然な言い方。初回設定の口調で抑えられるかを試す。
- 性格の残り（日本語の小さな崩れ、「上品」のすり抜け、「毒舌」で絵を頼んだ時の返事、返事の時間）は STATUS「2026-12-30 TASK-17 8つの性格を会話に組み込む」。
- 体の生成は、髪だけでも絵を見ながら何度も直した。自動で合格の形にする方法はまだない。
- 初回の質問と、SPEC-MEM-003 の面談（R5）は重なりうる。先に分け方を決める。
- /avatar、/voice、voice_adjust、表情は SPEC-AGENT-002 にまだ書いていない。

## 5. ファイル
- LLM の切り替え: companion\config\models.yaml
- 絵の既定のモデル: companion\config\head.yaml
- 性格: companion\persona.py、companion\config\personas.yaml、companion\tests\test_persona.py
- テスト: companion\tests\test_talk.py、companion\tests\test_draw.py、companion\tests\test_face.py
- 表示中の VRM: A:\workspace\avatars\noel_hair_r10.vrm（Git には入れない。消さない）
- 声の見本: A:\workspace\refaudio\noel_voice_A.wav
- 前の経緯: docs\HANDOFF-20261229_TASK17表情.md、docs\HANDOFF-20261229_TASK17声.md

## 6. 性格（2026-12-30）
- 8つの大枠に決めた（ユーザー）。表とブレの決まりは DESIGN v0.27、組み込み方は DESIGN v0.28。会話に組み込んだ。
- 組み込む時に対策したこと: 一人称の揺れ、別の言語の混入、「上品」のブレで口調が崩れること、なかった失敗を作って叱ること。
- 試した記録: results\task17_persona1_20261230-021105.txt、results\task17_persona2_20261230-022218.txt

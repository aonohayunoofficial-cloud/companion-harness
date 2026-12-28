# HANDOFF 2026-12-28 TASK-17 コンパニオンの画面に r10 を表示

## 1. 現在地
- r10（髪を入れた VRM、0.x）を、コンパニオンの画面の右側に表示した。
- 普段の起動（companion_start.bat）と本物の LLM で確かめた。まばたきと口の動きも付けた。次にすること: 表情（いつ、どの表情にするかを先に決める）。
- TASK-17 のゴール（指示だけで VRM を作り、デスクトップに表示する）のうち、済んだのは表示の部分。TASK-17 は閉じていない。

## 2. 作業の約束
- 実行は AgentUser の PowerShell に & { ... } のブロック全文を貼って Enter するだけ。ユーザーは手作業できない。
- 1回に添付してもらう絵は4枚まで。
- docs を書き換える時は、先に実物の添付を頼む。推測で書かない。
- 元ファイルは上書きしない。結果は results\ に BOM なし UTF-8 で残す。
- 合格した髪の形、塗り、編み込み、髪留めは動かさない。

## 3. 作ったもの
- /avatar: VRM を表示するページ。会話の画面（console.html）に iframe で埋め込む。画面の幅が 700px 以下のときは出さない。
- /avatar/model.vrm: head.yaml の avatar.vrm に書いた VRM を配る。他のサイトからの要求は 403、VRM でないファイルと設定なしは 404。
- /vendor/<名前>: companion\vendor\ の決めた 6 ファイルだけを配る。
- 部品: three 0.186.0 と three-vrm 3.7.0（MIT）。npm の公式の配布物をハッシュで照合して置いた。
- 映す範囲: 頭の上から腰までを基本にし、指先が入らないときは引いて映す。枠の大きさが変わると計算し直す。
- まばたき: 2〜6 秒おき、1回約 0.3 秒。
- 口の動き: 会話の画面が、キャラの言葉（reply・cannot_do・confirm・report）だけを /avatar へ渡す。かなはその音の形、漢字は仮の形。「お」は お 0.5＋う 0.7 で、その間だけ上の歯を隠す（ユーザーが選んだ形）。音声をつないだら、声に合わせる形に置き換える。
- テスト: companion\tests\test_avatar.py（5 本）、test_avatar_blink.py（1 本）、test_avatar_mouth.py（3 本）。全部で 409 本 OK。

## 4. 確かめたこと
- 新しい 5 本は直す前のコードで落ち、直したあと 405 本 OK。
- Git に入った分だけを取り出したテストも 405 本 OK（1回目は 4 本落ちたが、取り出し方の誤り。コードは変えず、全部を A:\workspace の下に取り出すと通った）。
- 絵で見て、顔、髪、服に崩れはない。会話欄と入力欄に重ならない。
- 記録のエラー: ConnectionResetError 3 件は、撮影の Edge が接続を切った時のものと推測。favicon.ico の 404 は、タブのアイコンがないため。どちらも表示には影響していない。

## 5. 残り
- 指先の位置は、指の最後の2つの関節から推定している。端までの余白は会話の画面で約 20 px、/avatar だけで約 36 px（推定の値）。
- 普段の起動で、最初の返事は 81.0 秒だった（許容）。測ったのは1回だけで、内訳と2通目以降の速さは測っていない。
- VRM は当面 0.x のままにする（2026-12-28 の決め）。0.x でできないことが必要になったら見直す。
- 表情はまだない（次の作業）。まばたきと口の動きは、普段の起動と本物の LLM の返事ではまだ見ていない。
- 指示だけで VRM を作る流れはまだない。TASK-17 のゴールの残り。
- /avatar などの新しい入口は、SPEC-AGENT-002 にまだ書いていない。
- 髪から背景に変わった画素の件（r10 の HANDOFF §3）は未確認のまま。

## 6. ファイル
- 表示する VRM: A:\workspace\avatars\noel_hair_r10.vrm（Git には入れない）
  - 元: B:\outputs\3d\rig10_20261228-000152\noel_hair_r10.vrm
  - SHA256: 38B1FDF8A7E9535E6CE6FFF3CB73261CE1594F358FED2F55AAFDDFF6316F8A20
- コード: companion\server.py、console.html、config\head.yaml、vendor\、tests\test_avatar.py、アバターのページ。コミット番号は git log で見る。
- 記録: results\task17_body1_20261228-001630.txt、results\task17_body2_20261228-002601.txt、results\task17_body1_commit_20261228-001843.txt、results\task17_body3_20261228-003317.txt、results\task17_blink1_20261228-004128.txt、results\task17_mouth1_20261228-222342.txt、results\task17_mouth2_20261228-222700.txt、results\task17_mouth3_20261228-223220.txt
- 髪と VRM の経緯: docs\HANDOFF-20261228_TASK17髪VRM_r10.md

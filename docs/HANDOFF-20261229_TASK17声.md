# HANDOFF 2026-12-29 TASK-17 返事を声で読み上げる

## 1. 現在地
- コンパニオンの返事を声 A で読み上げ、口を声に合わせて動かす。普段の画面で声が出ることをユーザーが確かめた。コミット 5966eec。
- チャットで頼むと、声の速さ・高さ・話し方が変わる。普段の画面でユーザーが確かめて合格（テスト 418 本 OK）。
- 次にすること: 表情（いつ、どの表情にするかを先に決める）。
- TASK-17 は閉じていない。指示だけで VRM を作る流れがまだない。

## 2. 作業の約束
- 実行は AgentUser の PowerShell に & { ... } のブロック全文を貼って Enter するだけ。ユーザーは手作業できない。
- 1回に添付してもらう絵は4枚まで。
- docs を書き換える時は、先に実物の添付を頼む。推測で書かない。
- 結果は results\ に BOM なし UTF-8 で残す。
- 合格した髪の形、塗り、編み込み、髪留め、「お」の口の形は動かさない。

## 3. 作ったもの
- companion\voice.py: 声を作る子プロセスを動かす側。失敗しても文字の返事は止めない。
- companion\voice_worker.py: Irodori-TTS の環境で動き、文を WAV にする。
- server.py の POST /voice: 会話の画面だけが使う。別のサイトからの要求は 403。
- console.html: 1文ずつ声を頼んで鳴らす。「声: オン」のボタンがある。次の発言で止まる。約 400 文字まで。表・コード・URL は読まない。
- avatar.html: 声に合わせて口を動かす。声を作れない時は、前の文字だけの動きになる。
- 設定: companion\config\head.yaml。テスト: companion\tests\test_voice.py。全部で 413 本 OK。
- companion\tools_voice.py: LLM が呼ぶ voice_adjust。決まった言葉だけを受け付ける。テストは companion\tests\test_voice_adjust.py。
- voice.py の SPEEDS・PITCHES・STYLES: 言葉と数値の対応。両端はユーザーが聞いて認めた値。広げる時はもう一度聞いてもらう。
- 声の設定の保存: current.json の voice。頭だけが書く。

## 4. 決めと意図
- 声は A（ユーザー）。見本の音声から作るので、毎回同じ声になる。
- CPU で作る。会話の LLM と GPU を取り合わないため。短い文はこれがいちばん速かった。
- 音は会話の画面（ブラウザ）が鳴らす。
- 実在の人の声を、本人の同意なくまねない（Irodori-TTS の利用条件）。

## 5. 残り
- 声の調整のうち、間の段階と組み合わせ（低い＋ささやき など）は、並べて聞いていない。
- DESIGN は v0.24 で声の決めを書き、§7 の「音の出し先」を済にした。
- メインユーザーのブラウザで鳴るかは未確認。
- /avatar、/voice、voice_adjust は SPEC-AGENT-002 にまだ書いていない。
- 表情はまだない。

## 6. ファイル
- 見本の音声: A:\workspace\refaudio\noel_voice_A.wav（5966eec には入れていない。消さない）
  - 元: B:\outputs\voice\irodori_20261229-002940\voice_A.wav
- Irodori-TTS: A:\workspace\tools\irodori\Irodori-TTS（a5d93c2）。モデル: Aratako/Irodori-TTS-v5-Small-MF
- 声のログ: A:\logs\voice_worker.log
- 記録: results\task17_irodori_try_20261229-002940.txt、results\task17_irodori_llm_20261229-003703.txt、results\task17_say1_20261229-004506.txt、results\task17_say2_20261229-005045.txt、results\task17_say_commit_20261229-005403.txt
- 画面の表示の経緯: docs\HANDOFF-20261228_TASK17画面表示.md

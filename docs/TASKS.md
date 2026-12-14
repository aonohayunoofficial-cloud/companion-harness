# TASKS - 3AI ハーネスで進めるタスク

## 共通前提（ハーネスが毎回添付する）
- プロジェクト: デスクトップAIコンパニオンの「頭」（A:\workspace\companion\、Python 3.15、Windows）。正の記録は docs\STATUS.md と docs\specs\SPEC-AGENT-002_v2.3。
- テスト: unittest（pytest は使わない）。`python -m unittest discover -s companion\tests -p "test_*.py"`。今の基準 349 本 OK（2026-12-13）。
- テストの約束: 新しいテストは直す前のコードで落ちること。既存のテストは書き換えない。書き込みは tests\ の下の一時フォルダー（tempfile.mkdtemp(dir=HERE)）だけ。ネットワーク、本物の Ollama・ComfyUI は使わない（MockLLM、偽の接続を使う）。skip は使わない。
- 安全の約束（壊さない）: 門（gate.py と paths.yaml）を通らない書き込みをしない。外部の文章とエラーの本文を LLM に渡さない（理由の語だけ、SPEC-GATE-006）。L1 は承認カードを通す。施設名をコードに書かない。null の値を作らない（実測前の数を作らない）。
- 触らない: harness\（R3 まで）、prompts\system.md（R3 の比較まで）、config\paths.yaml（タスクに書かれたときだけ）。
- コードの書き方: docstring とコメントに「意図」（なぜそうするか）を書く。例外の本文は捨て、型の名前だけを使う。
- 記録: 日付・意図・教訓を書く。日をまたいだら新しい日付にする。
- 意図（全員）: QA は各テストの docstring に「何を・なぜ」、実装は新しい関数とクラスの docstring と変えた行のコメント、監査は判定の理由と記録の意図を書く。ハーネスが機械で確かめる（テストと新しい関数の docstring、記録の日付・意図・教訓）（2026-12-13）。
- 種類: code はハーネスで進める。design と manual は人が進め、終わったら手で [x] にする。
- 合格条件（2026-12-14、5AI ハーネス v2）: code のタスクは「- 合格条件:」に C1… を書く（ないと選べない）。監査は C と安全の項目 S1〜S5 ごとに合否を出し、修正は1回まで。改善案は品質管理と PM が扱い、PM の追加は「- 承認: 未」で、人が [V] で承認するまで選べない。

### - [x] TASK-01: 重いジョブの前に heavy_job を current.json に書き、終わったら閉じる（完了 2026-12-14）
- 種類: code
- 目的・仕様:
  - SPEC-JOB-001 / BHV-061 / BHV-063。gpu_job の印のあるツール（今は comfy_generate）を実行する直前、LLM を降ろす前に state["heavy_job"] を書いて保存する（rename による置き換え、_save_state）。
  - 中身（案）: target（ツール名）、task（"tool"）、started_at（clock の ISO 秒）、resume_from（None）、status（"running"）。
  - 終わったら同じ記録の status を "done" か "failed" にし、finished_at を足して保存する。失敗には LLM を降ろせなかった場合と、ツールの例外も含む。
  - 頭の起動時に status が "running" のまま残っていたら（途中で落ちた）、"failed" にして finished_at を入れ、ログに1行残す。
  - gpu_job でないツールでは heavy_job を書かない。LLM に渡るメッセージに例外の本文を入れない。
  - 範囲（2026-12-13 分け直し）: 基本の道だけを作る。gpu_job は同時に1つだけと前提し、ロックや「動いている印」などの同時実行の仕組みは作らない（TASK-08 で決める）。保存の失敗・ログの失敗・後処理の例外・保存のやり直しは TASK-07 で、テストを先に書いてから扱う。
  - 記録を開いたあとは、ツールが例外を出しても finally で閉じる処理を通す（running を残さない）。
  - 監査では、範囲外の失敗の道と同時実行は REJECT の理由にせず、「次のタスクで足すテスト:」に書く。
  - 意図: 4往復で head.py の変更が +344 行に膨らみ、テストで確かめていない分岐から新しい指摘が出続けた。テストで確かめられる範囲に絞り、失敗の道は先にテストで決めてから作る。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_r2e8.py`
- 完了条件:
  - 新しいテストが直す前のコードで落ち、直したあと全テストが OK（基準 349＋新しい本数）。
  - 実行中に current.json を読むと running、成功と失敗のあとはそれぞれ done と failed、再起動で running が failed になる、gpu_job でないツールでは書かない、の各場合を確かめる。
  - head.py の変更は小さく保つ（目安 100 行以内。人が読んで確かめられる大きさにするため）。
- 合格条件:
  - C1: comfy_generate（gpu_job）を実行するとき、LLM を降ろす前に current.json の heavy_job が status=running（target・task・started_at・resume_from を含む）で保存され、終わると done と finished_at が入る。
  - C2: ツールがエラーを返したら、heavy_job は failed と finished_at で閉じる。
  - C3: LLM を降ろせなかったら、ツールを動かさずに heavy_job を failed で閉じる。
  - C4: ツールが例外を出したら heavy_job を failed で閉じ、LLM に渡るメッセージに例外の本文を入れない。
  - C5: 起動時に heavy_job が running のまま残っていたら、failed と finished_at を入れて保存し、ログに1行だけ残す。
  - C6: gpu_job でないツールと、門で拒否された呼び出しでは、heavy_job を running で残さない。
### - [ ] TASK-07: heavy_job の失敗の道（保存・ログ・後処理の例外）
- 種類: code
- 目的・仕様:
  - TASK-01 のあとに行う。TASK-01 の監査（2026-12-13、2〜4回目の REJECT）で出た失敗の道を、テストを先に書いて決める。
  - 開く保存のあとでログに失敗しても running を残さない（failed で閉じる）。そのとき LLM を降ろさず、ツールも動かさない。
  - 閉じる保存の失敗を握りつぶさない。「ツールは成功したが記録に失敗した」を呼び出し側が区別できるようにする。ツールの成功に伴う状態の更新（download_update）は失わない。
  - 後処理や閉じる処理の例外が、先に起きた例外を消さない。成功のあとの後処理で失敗したら failed にする。
  - current.json は保存できたが failures.json だけ失敗した場合を扱う。
  - run が直接例外を出す GPU ツール、門が拒否したら出力が作られないこと、既存の heavy_job があるときに gpu_job でないツールを動かしても記録が変わらないこと、をそれぞれ確かめる。
  - 例外の本文は LLM にも記録にも入れない（型の名前だけ）。
  - 参考（人が見る用）: 4往復目の head.py の案を results\head.py.*-split.bak に控えてある。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_heavy_job_state.py`
- 完了条件:
  - 上の各場合に、直す前のコードで落ちるテストがあり、直したあと全テストが OK（基準＋新しい本数）。

### - [ ] TASK-08: 重いジョブの同時実行をどう扱うか決める
- 種類: design
- 目的・仕様:
  - 頭は、サーバーの複数のスレッド（ThreadingHTTPServer）と background のスレッド（ダウンロード）から呼ばれる。gpu_job（今は comfy_generate）が重なる道が実際にあるか、server.py のロックがターンを1本にしているかを確かめる。
  - 重なるなら、gpu_job をロックで1本に絞るなどの方針を決め、code のタスクにする。
  - background と gpu_job の両方の印を持つツールは今はない（_execute では background の分岐が先なので、両方持つと heavy_job が書かれない）。持たせないことを決まりにするかを決める。
- 完了条件:
  - 決めたことを DESIGN.md か SPEC に書き、必要なら code のタスクを足す。

### - [ ] TASK-02: 失敗の3点報告の形を決める
- 種類: design
- 目的・仕様:
  - BHV-063-A（どこまで進んだか＝成果物のパス、原因＝ログ1行、次に試す手1つ）と BHV-077（システムの発話として記録）を、イベントのどの種類・項目で出すか決める。原因の文は固定の表から選び、LLM に作らせない（SPEC-GATE-006）。
  - 決めたことを SPEC-AGENT-002 の次の版と TASK-03 に書く。
- 完了条件:
  - TASK-03 の目的・仕様が書ける状態になる。

### - [ ] TASK-03: 3点報告を出す（TASK-02 で決めた形）
- 種類: code
- 目的・仕様:
  - TASK-02 で決めた形に書き直してから始める。
- 対象ファイル:
  - `companion/head.py`
  - `companion/tools_comfy.py`
- 手本テスト: `companion/tests/test_r2e8.py`
- 完了条件:
  - TASK-02 で決める。

### - [ ] TASK-04: 滞在の3レベルを頭にどう持つか決める
- 種類: design
- 目的・仕様:
  - BHV-068（在宅、プロセスを温めた状態、モデルを温めた状態）と BHV-070（5分か3往復で在宅へ）。施設の stay の値（idle_return_sec、turn_limit、free_model_api は null）を使う。参照は harness\ui\batch_runner.py の StayManager。
  - ComfyUI の /free（R2c-3b-2）を free_model_api に使うか決める。決めたら code のタスクに分ける。
- 完了条件:
  - code のタスク（1〜3 ファイル単位）が TASKS に足される。

### - [ ] TASK-05: VRAM を実測する
- 種類: manual
- 目的・仕様:
  - 生成の前後と /free のあとの GPU メモリを、LLM の分と ComfyUI の分に分けて測る（STATUS 256 行目の残り）。
- 完了条件:
  - 数値と測り方が STATUS に書かれる。

### - [ ] TASK-06: 帰還の演出と初回の返事の遅さの調整を決める
- 種類: design
- 目的・仕様:
  - BHV-061 の帰還は 4.3 秒の前提だが、LLM を降ろしたあとの最初の返事は最大約 14 秒かかる（SPEC §15.2）。どちらに合わせるか決める。
- 完了条件:
  - 決めたことが SPEC の次の版の材料として STATUS に書かれる。

## PM 追加（未承認）

#
- 承認: 未（PM 追加 2026-12-14）

#
- 承認: 未（PM 追加 2026-12-14）

#
- 承認: 未（PM 追加 2026-12-14）

#
- 承認: 未（PM 追加 2026-12-14）

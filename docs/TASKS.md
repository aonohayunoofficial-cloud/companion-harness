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

### - [ ] TASK-01: 重いジョブの前に heavy_job を current.json に書き、終わったら閉じる
- 種類: code
- 目的・仕様:
  - SPEC-JOB-001 / BHV-061 / BHV-063。gpu_job の印のあるツール（今は comfy_generate）を実行する直前、LLM を降ろす前に state["heavy_job"] を書いて保存する（rename による置き換え、_save_state）。
  - 中身（案）: target（ツール名）、task（"tool"）、started_at（clock の ISO 秒）、resume_from（None）、status（"running"）。
  - 終わったら同じ記録の status を "done" か "failed" にし、finished_at を足して保存する。失敗には LLM を降ろせなかった場合と、ツールの例外も含む。
  - 頭の起動時に status が "running" のまま残っていたら（途中で落ちた）、"failed" にして finished_at を入れ、ログに1行残す。
  - gpu_job でないツールでは heavy_job を書かない。LLM に渡るメッセージに例外の本文を入れない。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_r2e8.py`
- 完了条件:
  - 新しいテストが直す前のコードで落ち、直したあと全テストが OK（基準 349＋新しい本数）。
  - 実行中に current.json を読むと running、成功と失敗のあとはそれぞれ done と failed、再起動で running が failed になる、gpu_job でないツールでは書かない、の各場合を確かめる。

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

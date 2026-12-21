# TASKS - 3AI ハーネスで進めるタスク

## 共通前提（ハーネスが毎回添付する）
- プロジェクト: デスクトップAIコンパニオンの「頭」（A:\workspace\companion\、Python 3.15、Windows）。正の記録は docs\STATUS.md と docs\specs\SPEC-AGENT-002_v2.3。
- テスト: unittest（pytest は使わない）。`python -m unittest discover -s companion\tests -p "test_*.py"`。今の基準 400 本 OK（2026-12-17、TASK-29 のあと）。
- テストの約束: 新しいテストは直す前のコードで落ちること。既存のテストは書き換えない。書き込みは tests\ の下の一時フォルダー（tempfile.mkdtemp(dir=HERE)）だけ。ネットワーク、本物の Ollama・ComfyUI は使わない（MockLLM、偽の接続を使う）。skip は使わない。
- テストの準備（2026-12-15、TASK-21）: 一時フォルダーに置く設定やファイルは、既存の読み込みの決まりに合わせる。例: 施設の yaml はファイル名と中の id を同じにする（違うと facilities.py が FacilityError を出し、頭は起動の時点で止まる。R2e-6 の止め方で、正しい動き）。
- 安全の約束（壊さない）: 門（gate.py と paths.yaml）を通らない書き込みをしない。外部の文章とエラーの本文を LLM に渡さない（理由の語だけ、SPEC-GATE-006）。L1 は承認カードを通す。施設名をコードに書かない。null の値を作らない（実測前の数を作らない）。
- 触らない: harness\（R3 まで）、prompts\system.md（R3 の比較まで）、config\paths.yaml（タスクに書かれたときだけ）。
- コードの書き方: docstring とコメントに「意図」（なぜそうするか）を書く。例外の本文は捨て、型の名前だけを使う。
- 記録: 日付・意図・教訓を書く。日をまたいだら新しい日付にする。
- 意図（全員）: QA は各テストの docstring に「何を・なぜ」、実装は新しい関数とクラスの docstring と変えた行のコメント、監査は判定の理由と記録の意図を書く。ハーネスが機械で確かめる（テストと新しい関数の docstring、記録の日付・意図・教訓）（2026-12-13）。
- 種類: code はハーネスで進める。design と manual は人が進め、終わったら手で [x] にする。
- 合格条件（2026-12-14、5AI ハーネス v2）: code のタスクは「- 合格条件:」に C1… を書く（ないと選べない）。監査は C と安全の項目 S1〜S5 ごとに合否を出し、修正は1回まで。改善案は品質管理と PM が扱い、PM の追加は「- 承認: 未」で、人が [V] で承認するまで選べない。
- DESIGN の原文（2026-12-17）: code のタスクが DESIGN.md の表や値（文、段階の語、数など）に頼るときは、その原文を TASKS の目的・仕様に写す。ハーネスは DESIGN.md を添付しないため（TASK-29 で、表が届かずプログラマーが2回止まった）。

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
### - [x] TASK-07: heavy_job の失敗の道（保存の失敗と後始末の例外）（完了 2026-12-14）
- 種類: code
- 目的・仕様:
  - TASK-01 のあとに行う。TASK-01 の監査（2026-12-13、2〜4回目の REJECT）と品質管理・PM（2026-12-14）で出た失敗の道を、テストを先に書いて決める。
  - 開く保存（_heavy_job_open の _save_state）に失敗したら、LLM を降ろさず、ツールも動かさない。メモリの heavy_job は開く前の値に戻す（running をメモリに残すと、ターンの終わりの保存でディスクに書かれてしまうため）。
  - 閉じる保存の失敗を握りつぶさず、頭も落とさない。「ツールは成功したが記録に失敗した」を LLM への結果で区別できるようにする。ツールの結果は失わない。
  - 後始末（閉じる保存）の例外が、先に起きたツールの例外を消さない。
  - current.json は保存できたが failures.json だけ失敗した場合は、current.json を正として続ける。
  - 例外の本文は LLM にもログにも current.json にも入れない（型の名前だけ）。
  - 失敗の作り方（テストと実装の共通の約束）: 保存の失敗は、テストが Head のインスタンスの `head.current.write`（current.json）か、head モジュールの `atomic_write_json`（failures.json）を差し替えて OSError を出して作る。どの書き込みを失敗させるかは、呼ばれた回数ではなく中身で決める（例: heavy_job.status が running の current.json の書き込み）。失敗させるのは1回だけで、そのあとの書き込みは通す。実装は今の `_save_state` のとおり、この2つを通して保存する。
  - 範囲外: 同時実行（TASK-08）、門・L1 承認で止まる呼び出し（TASK-09）、起動時の回復中の保存の失敗（TASK-10）、resume_from の表し方（TASK-11）。監査はこれらを否の理由にせず「次のタスク:」に書く。
  - 意図（2026-12-14）: 失敗の作り方を先に決め、テスターとプログラマーの食い違い（TASK-01 の4往復の原因）をなくす。今のコードがすでに満たしていて直す前から通るもの（run の例外だけ、既存の記録と gpu_job でないツール）は、合格条件にしない。今の _heavy_job_open はログを書かないので、「開く保存のあとのログの失敗」は外した。
  - 参考（人が見る用）: 4往復目の head.py の案を results\head.py.*-split.bak に控えてある。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_heavy_job_state.py`
- 完了条件:
  - 各合格条件に、直す前のコードで落ちるテストがあり、直したあと全テストが OK（基準 355＋新しい本数）。
  - head.py の変更は小さく保つ（目安 80 行以内。人が読んで確かめられる大きさにするため）。
- 合格条件:
  - C1: heavy_job が running の current.json の書き込みが失敗したら、LLM の unload も ComfyUI への要求も起きない。LLM へのツール結果は result=error、error=state_save_failed で、例外の本文を含まない。メモリと current.json の heavy_job は開く前のまま（前がなければキーなし、前に閉じた記録があればそのまま）。頭は落ちず、LLM の次の返事まで進む。
  - C2: heavy_job が running の current.json は書けて、その直後の failures.json の書き込みだけが失敗したら、ジョブは続き（unload と生成が行われる）、heavy_job は done と finished_at で閉じて current.json に保存される。頭は落ちず、ログに例外の本文を書かない（型の名前は書いてよい）。
  - C3: ツールが ok を返したあと、閉じる current.json の書き込み（heavy_job に finished_at がある最初の書き込み）が失敗しても、頭は落ちない。LLM へのツール結果は result=ok のままで record=save_failed が足され、ツールが返したほかの項目も失われない。ターンの終わりには current.json の heavy_job が done と finished_at になっている（running を残さない）。
  - C4: gpu_job ツールの run が直接例外を出し、さらに閉じる current.json の書き込みも1回失敗したとき、頭は落ちない。LLM へのツール結果の error は最初の例外の型の名前のまま（保存の失敗に置き換えない）で、record=save_failed が足される。ターンの終わりには current.json の heavy_job が failed と finished_at になっている。例外の本文は LLM・ログ・current.json のどこにも入らない。

### - [x] TASK-08: 重いジョブの同時実行をどう扱うか決める（閉じた 2026-12-16）
- 閉じた（2026-12-16、振り分けは 2026-12-15）: 頭の呼び出しはすべて Hub の1つのロックを通り、gpu_job は頭のターンの中でしか走らないので重ならない。ダウンロードは GPU を使わないので生成と重なってよい。background と gpu_job の両方の印を1つのツールに持たせない決まりを DESIGN v0.18 追記に書いた。code のタスクは足さない。
- 種類: design
- 目的・仕様:
  - 頭は、サーバーの複数のスレッド（ThreadingHTTPServer）と background のスレッド（ダウンロード）から呼ばれる。gpu_job（今は comfy_generate）が重なる道が実際にあるか、server.py のロックがターンを1本にしているかを確かめる。
  - 確認（2026-12-15、design04_dump3）: server.py の Hub は頭の呼び出しをすべて1つのロックで順に通す（120・163・164 行目）。tick も同じロック（204 行目）。background のダウンロードの終わりも run_locked で同じロックを通る（head.py 518 行目）。残るのは、background のスレッドの中の処理と gpu_job が重なるかどうか。
  - 重なるなら、gpu_job をロックで1本に絞るなどの方針を決め、code のタスクにする。
  - background と gpu_job の両方の印を持つツールは今はない（_execute では background の分岐が先なので、両方持つと heavy_job が書かれない）。持たせないことを決まりにするかを決める。
- 完了条件:
  - 決めたことを DESIGN.md か SPEC に書き、必要なら code のタスクを足す。

### - [x] TASK-02: 失敗の3点報告の形を決める（完了 2026-12-15）
- 結果（2026-12-15）: DESIGN.md v0.16 の「v0.16 追記」に書いた（say kind=report、項目 text・stage・error・next、文は頭の固定表、段階の語）。SPEC-AGENT-002 への反映は次の版でまとめて行う。TASK-03 に合格条件を書いた。
- 種類: design
- 目的・仕様:
  - BHV-063-A（どこまで進んだか＝成果物のパス、原因＝ログ1行、次に試す手1つ）と BHV-077（システムの発話として記録）を、イベントのどの種類・項目で出すか決める。原因の文は固定の表から選び、LLM に作らせない（SPEC-GATE-006）。
  - 決めたことを SPEC-AGENT-002 の次の版と TASK-03 に書く。
- 完了条件:
  - TASK-03 の目的・仕様が書ける状態になる。

### - [x] TASK-03: 3点報告を出す（TASK-02 で決めた形）（完了 2026-12-15）
- 種類: code
- 目的・仕様:
  - DESIGN.md v0.16 の「v0.16 追記」（2026-12-15）のとおり。gpu_job ツール（今は comfy_generate）がエラーを返したら、頭は say イベント kind=report を1つ出す。イベントの項目は text・stage・error・next。
  - text と next は head.py の固定表から選ぶ（LLM に作らせない、SPEC-GATE-006）。表にない語は text「うまくいきませんでした（語）」、next「もう一度試す」。
  - stage は理由の語から決める（表は DESIGN v0.16 追記）。表に名前のある語が先で、comfy_ で始まるほかの語は comfy_sent、それ以外は unknown。
  - 報告のあともターンは続ける。LLM へのツール結果は今のまま（項目を足さない）で、LLM の次の返事も今までどおり出る。
  - 範囲外: state_save_failed（ジョブを始める前の失敗）、gpu_job でないツール、門・L1 で止まった呼び出しでは報告しない。体の演出（R4 以降）、成果物のパスと添付カードはこのタスクでは作らない。
  - 意図（2026-12-15）: 失敗の文を LLM に作らせると外部の文やエラーの本文が混ざる恐れがある（SPEC-GATE-006）。「報告でターンを終える」は既存テスト3本（LLM の2回目の返事が前提）と食い違うため取りやめ、報告を先に出してターンを続ける形にした。test_r2e8.py 211 行目は人の承認で「report を除いた say が reply 1つ」に緩めた。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_r2e8.py`
- 完了条件:
  - 各合格条件に、直す前のコードで落ちるテストがあり、直したあと全テストが OK（基準 366＋新しい本数）。
  - head.py の変更は小さく保つ（目安 80 行以内。人が読んで確かめられる大きさにするため）。
- 合格条件:
  - C1: comfy_generate がエラー comfy_not_png を返したとき、イベントに type=say・kind=report が1つだけ出て、その項目は stage=comfy_sent、error=comfy_not_png、text と next が空でない文字列である。そのあと kind=reply の say も出る。
  - C2: LLM を降ろせなかったとき（llm_unload_failed）の report は stage=not_started。ComfyUI が動いていないとき（comfy_not_running）は stage=llm_released。
  - C3: 固定表にない理由の語では、text が「うまくいきませんでした（語）」、next が「もう一度試す」、stage が unknown（comfy_ で始まる語なら comfy_sent）。
  - C4: report のどの項目にも、例外の本文・外部の文・ファイルのパスが入らない（ツールが例外を出したときも、入るのは型の名前か理由の語だけ）。
  - C5: comfy_generate が成功したとき、gpu_job でないツールが失敗したとき、heavy_job の開く保存に失敗したとき（state_save_failed）は report を出さない。
  - C6: report を出しても、LLM へのツール結果（result と error）は今のまま変わらない。ログ（A:\logs の jsonl）には kind=say・say_kind=report の行が1つ残り、その行にも例外の本文が入らない。

### - [x] TASK-04: 滞在の3レベルを頭にどう持つか決める（完了 2026-12-15）
- 結果（2026-12-15）: DESIGN.md v0.17 の「v0.17 追記」に書いた。作るのは TASK-21。free_model_api は TASK-05 の実測のあとで書く。
- 種類: design
- 目的・仕様:
  - BHV-068（在宅、プロセスを温めた状態、モデルを温めた状態）と BHV-070（5分か3往復で在宅へ）。施設の stay の値（idle_return_sec、turn_limit、free_model_api は null）を使う。参照は harness\ui\batch_runner.py の StayManager。
  - ComfyUI の /free（R2c-3b-2）を free_model_api に使うか決める。決めたら code のタスクに分ける。
- 完了条件:
  - code のタスク（1〜3 ファイル単位）が TASKS に足される。

### - [x] TASK-21: 滞在の3レベルを頭に持つ（TASK-04 で決めた形）（完了 2026-12-15）
- 種類: code
- 目的・仕様:
  - DESIGN.md v0.17 の「v0.17 追記」（2026-12-15）のとおり。BHV-068 / BHV-070。レベルの語は home・process_warm・model_warm。頭のメモリだけに持ち、current.json には書かない（起動したら home、理由の語は start）。
  - 値は施設の一覧（self.facilities）から取る。installed が true で、stay の idle_return_sec と turn_limit がどちらも数の施設がちょうど1つのときだけ滞在を扱う。それ以外は home のまま何もしない。施設名をコードに書かない。
  - 移り方: gpu_job ツールが実際に始まったら model_warm（理由 gpu_job_start）、終わったら成功でも失敗でも process_warm（理由 gpu_job_end）。process_warm で、process_warm になった時刻か、そのあとの最後の操作（ユーザーの発言か承認の返事）から idle_return_sec 秒以上たつと home（理由 idle）。gpu_job を呼ばないユーザーの発言が turn_limit 回続くと、その回のターンのあとで home（理由 conversation）。gpu_job を呼ぶと数え直す。
  - レベルが変わったら、ログ（jsonl）に kind=stay の行を1つ書く（項目は level と reason だけ）。
  - 頭に2つのメソッドを足す（テスターとプログラマーの共通の約束）: `stay_fields()` は {"stay": レベルの語, "stay_reason": 最後に変わった理由の語} を返す。`stay_tick()` は時計（self.clock）で無操作を判定し、レベルが変わったら True、変わらなければ False を返す。
  - server.py: 接続したときとターンの終わりに送る state イベントに stay_fields() の中身を足す。Hub.tick() で stay_tick() が True のときだけ、stay_fields() の中身を持つ state イベントを1つ送る。頭にこの2つがないとき（偽の頭を使うテストなど）は今のまま動く（getattr で確かめる）。
  - 新しいイベントの種類は足さない。頭のターンが返すイベントの並びは変えない（既存テストが並びを固定で確かめているため。test_r2e8 174 行目、test_tools_comfy 211 行目）。
  - テストの作り方: 施設は companion/facilities/ にある installed: true の yaml を一時フォルダーに写し、stay の値だけ書き換えて cfg の facilities_dir に渡す。gpu_job ツールは、gpu_job の印を付けた偽のツールを tools に渡す（手本テストの形）。時間は差し替えた時計を進めて stay_tick() を直接呼ぶ。server は Hub を作り、tick() を直接呼んで送られたイベントを見る。
  - 施設を2つにするテストの注（2026-12-15、1回目のやり直し）: 2つ目の施設は、ファイル名と中の id を同じにする（例: second_workshop.yaml なら id: second_workshop）。1回目はテストが id を workshop のまま置き、頭が起動の時点で止まって、R2e-6 の止め方を守ったままでは通せなかった。R2e-6 の止め方と facilities.py は変えない。
  - server.py にもとからある `except ...: pass`（WSConn.close、Hub._call の中のログの失敗、start_ticker のループ）は、全文を出すとハーネスの検査に掛かるので、pass を使わない形に直してよい（例外の本文は残さず、残すなら型の名前だけ。頭を落とさない今の動きは変えない）。
  - 範囲外: 生成中の model_warm を体に届けること（今はターンの終わりにまとめて送る。実況 BHV-071 と一緒に R4 以降）、ComfyUI のプロセスの起動と終了、free_model_api（TASK-05）、連続生成（BHV-069）、条件に合う施設が2つ以上ある場合の選び方。監査はこれらを否の理由にせず「次のタスク:」に書く。
  - 意図（2026-12-15）: 体（R6）がキャラの居場所を決めるための状態を、頭が1か所で持つ。時間の判定を1か所に集めるのは StayManager（harness\ui\batch_runner.py）と同じ理由（「5分のはずが10分残る」を防ぐ）。state イベントの項目にしたのは、ターンが返すイベントの並びを確かめる既存テストとぶつけないため。
- 対象ファイル:
  - `companion/head.py`
  - `companion/server.py`
- 手本テスト: `companion/tests/test_heavy_job_state.py`
- 完了条件:
  - 各合格条件に、直す前のコードで落ちるテストがあり、直したあと全テストが OK（基準 374＋新しい本数）。
  - head.py と server.py の変更は合わせて小さく保つ（目安 100 行以内。人が読んで確かめられる大きさにするため）。
- 合格条件:
  - C1: 条件に合う施設が1つあるとき、gpu_job ツールが ok を返しても error を返しても、ターンのあとの stay_fields() は stay=process_warm、stay_reason=gpu_job_end で、ログに kind=stay の行が level=model_warm（reason=gpu_job_start）、level=process_warm（reason=gpu_job_end）の順に2行だけ増える。
  - C2: process_warm のとき、process_warm になった時刻か最後の操作から idle_return_sec 秒未満で stay_tick() を呼ぶと False でレベルは変わらない。idle_return_sec 秒以上なら True を返して home（stay_reason=idle）になり、kind=stay の行が1行増える。home のときの stay_tick() は False。
  - C3: process_warm のとき、gpu_job を呼ばないユーザーの発言が turn_limit 回続くと、その回のターンのあとで home（stay_reason=conversation）になる。turn_limit − 1 回では変わらない。途中で gpu_job を呼ぶと数え直す。
  - C4: server: 接続したときとターンの終わりに体へ送る state イベントに stay と stay_reason が入る。Hub.tick() は、頭の stay_tick() が True のときだけ stay と stay_reason を持つ state イベントを1つ送り、False のときは送らない。
  - C5: 施設がない（facilities_dir なし）か条件に合う施設が1つでないとき、gpu_job が始まらなかったとき（state_save_failed、llm_unload_failed）、門・L1 で止まったときは、レベルは変わらず kind=stay の行も増えない。頭のターンが返すイベントの並び（type と kind）は直す前と同じ。
  - C6: レベルは current.json に書かない（新しく作った頭は home、stay_reason=start）。kind=stay のログ行と state イベントに入るのはレベルと理由の語だけ（例外の本文・パス・施設名を入れない）。

### - [x] TASK-05: VRAM を実測する（完了 2026-12-16）
- 結果（2026-12-16）: STATUS「2026-12-16 VRAM の実測（TASK-05）」に数値と測り方を書いた。/free を送らないと ComfyUI は生成のあと約 7.0GB を持ったまま、/free を送ると1秒で約 0.4GB まで手放した。stay.free_model_api は null のままにした。今の companion のコードは free_model_api を読まず（comfy_client が生成のたびに /free を呼ぶ）、書いても動きが変わらないため。読む所（連続生成 BHV-069 など）を作るときに "/free" を書き、実物の施設で null を確かめている既存テスト test_facilities.py 127 行目も、そのとき人の承認で直す。 E（VRoid Studio と同時）は、3D・2D のソフトがまだ何も入っていないので測っていない。VRoid Studio を AgentUser に入れてから、同じ記録スクリプトで測る（TASK-17）。
- 結果 E（2026-12-17）: VRoid Studio を開いたまま測った（STATUS「2026-12-17 VRAM の実測 E」）。VRoid Studio（モデル1体を開いた状態）は約 0.3GB。生成は約 10 秒でピークの全体 10,226 MiB、LLM も全部 VRAM に載って全体 23,360 / 24,564 MiB（残り約 1.2GB）。記録スクリプトは作り直して scripts\r2d_vram_E.ps1 に置いた。
- 種類: manual
- 目的・仕様:
  - 生成の前後と /free のあとの GPU メモリを、LLM の分と ComfyUI の分に分けて測る（STATUS 256 行目の残り）。
  - /free で ComfyUI が手放した量が確かめられたら、施設の yaml の stay.free_model_api に "/free" を書く（TASK-04 決め5、2026-12-15。今は効き目を測っていないので null のまま）。
- 完了条件:
  - 数値と測り方が STATUS に書かれる。

### - [ ] TASK-06: 帰還の演出と初回の返事の遅さの調整を決める
- 実測（2026-12-16、TASK-05）: LLM が載っていない状態からの最初の返事は 17.8 秒（ログの latency_s）。VRAM は送ってから約3秒で 20.8GB まで上がり、/api/ps にモデルが出たのは送ってから約14秒後。どこで時間がかかっているかは未確認。生成のあとの、LLM の読み込み直しを含む返事は 5.48 秒。
- 種類: design
- 目的・仕様:
  - BHV-061 の帰還は 4.3 秒の前提だが、LLM を降ろしたあとの最初の返事は最大約 14 秒かかる（SPEC §15.2）。どちらに合わせるか決める。
- 完了条件:
  - 決めたことが SPEC の次の版の材料として STATUS に書かれる。

### - [ ] TASK-17: 4面図（キャラの turnaround）を作れるようにする方法を決める
- ゴール（ユーザー、2026-12-20。判断の基準。圧縮や引き継ぎでも必ず残す）: AI に指示するだけで、顔を含む見た目の幅も人の手なしで VRM を作り、自前のコンパニオンでデスクトップに表示する。動かし方もこちらが決める（作った VRM を他のアプリで使う想定はしない。表示に要るものを選んで作るのもこちらの仕事）。
- 前提（2026-12-16）: 3D・2D のソフト（VRoid Studio、Blender、画像編集など）はまだ何も入っていない。VRoid Studio は AgentUser に入れる（置き場所は A:\ の下にし、paths.yaml に行を足す。Blender の 12-08 の決めと同じ）。入れる手順（置き場所、門の表の行、導入は L2 で手順を確かめながら行う、インストーラーが C:\ にしか入らないなら D1 の既知の例外にするか）もこのタスクで決める。入れたら TASK-05 の E（VRoid Studio と同時の VRAM）を同じ記録スクリプトで測る。
- 前提（2026-12-17）: VRoid Studio 2.3.0 を A:\VRoidStudio\2.3.0\、Blender 5.3.1（zip 版。設定は blender.exe の隣の portable\ の中）を A:\Blender\blender-5.3.1-windows-x64\ に AgentUser で入れた。winget で一度 C:\ に入ってしまい、消して入れ直した（記録 results\reinstall_3d_20261217-020657.txt、results\launch_clean_20261217-022624.txt）。paths.yaml に BLENDER と VROID_STUDIO（どちらも L1）を足した。A:\ の外に書くのは、VRoid の AppData\LocalLow\pixiv\VRoid Studio と AppData\LocalLow\Unity\pixiv_VRoid Studio（Unity の解析とキャッシュ）、Blender の AppData\Local\Blender Foundation\Blender\Cache（シェーダーと資産の索引のキャッシュ）で、D1 の既知の例外とする（門では許可しない）。VRoid で作ったモデルと VRM の保存先はまだ決めていない（このタスクで決める）。2D のソフトはまだ入っていない。次は TASK-05 の E（VRoid Studio と同時の VRAM）。
- 前提（2026-12-19）: 4面図の使いみちは、3D 化して VRM を作ること（ユーザー、2026-12-19）。Hunyuan3D で形を作り、Blender でボーンを入れ、VRM で書き出す。VRM は R6 の体として、まばたき・口パク・表情まで動かす。CHAR-004 v1.27 の「並行実験（AI生成VRM）」（783〜789 行目）にあたり、本線（AvatarSample）は止めない。ComfyUI 0.47.0 に Hunyuan3D の標準ノード（comfy_extras\nodes_hunyuan3d.py の Hunyuan3Dv2ConditioningMultiView・EmptyLatentHunyuan3Dv2・VAEDecodeHunyuan3D・VoxelToMesh、nodes_save_3d.py の SaveGLB、nodes_video_model.py の ImageOnlyCheckpointLoader）があり、custom nodes なしで形を作れる見込み（results\task17_dump3_20261219-153245.txt）。Hunyuan3D のモデルはまだない。nvcc と cl はない（Paint を公式リポジトリで組み立てる道は今はない。results\task17_dump2_20261219-152819.txt）。
- 決め（2026-12-19、ピロットのあとで確定）:
  - 4面図は Hunyuan3D-2mv の入力（front・left・back。right は任意）にする。
  - 絵の条件: 全身、腕を体から離した T ポーズか A ポーズ（どちらかはピロットで決める。CHAR-004 823 行目は書き出し前に T ポーズ）、口を閉じた無表情で目は開ける、単色の背景、1体だけ、文字なし、4方向で大きさと高さをそろえる。
  - 作り方: animagine-xl-3.1 で1枚の横長のシートを描き、決まった処理（LLM ではない）で等分に切り出す。シードは固定できる形にする。SDXL が向きをそろえて描けるかはピロットで確かめる。
  - 形は ComfyUI の標準ノードで作る。SPEC-3D-001 案 v0.2 の公式 API サーバー（8081）は形の工程では使わない方向で、案は次の版で直す。色（Paint）は後で決める（Blender で4面図を投影する案もある）。
  - 表情（blink・aa・joy、CHAR-004 845 行目）は、(a) Blender で手で作る、(b) 目と口をテクスチャの切り替えで作る（VRM 1.0 の textureTransformBinds）、(c) 頭だけ VRoid で作る、のどれにするかをピロットで決める。Hunyuan3D の形は一続きのメッシュで、まぶたや口が開く作りにはならないため。
  - 置き場所は SPEC-3D-001 案 v0.2 §5 のとおり B:\outputs\3d\<名前>\（L0）。人の作業場所は 03_blender と 04_export。HANDOFF-20261217 §3 の「A:\ の下にし、paths.yaml に行を足す」はこれに置き換える。
- 次（2026-12-19、下の「改」で置き換え）: 手作業のピロットで1体作る（シート → 切り出し → 形 → Blender でボーン → 表情 → VRM の書き出し）。code のタスクは、ピロットで手順が決まってから足す。注意: Hunyuan3D のモデルを checkpoints に置くと comfy_list_models に出て、LLM が comfy_generate で選べてしまう（code のタスクで扱う）。Hunyuan3D のライセンス（使える地域の除外の報告がある）は、モデルを入れる前に本文で確かめる。VRM Add-on for Blender（Blender 5.3 に対応した版がある）はピロットの途中で入れる。
- 決め（2026-12-19、ピロット1の結果）: シートは 1536×640 で左から正面・横・後ろの3体、Aポーズ。1段目に ControlNet OpenPose（xinsir/controlnet-openpose-sdxl-1.0、強さ 0.6、end 0.8）、2段目は x1.5・steps 20・denoise 0.45 で ControlNet なし。骨格の見本はコードで描く（後ろは顔の点なし）。切り出しは3等分。衣装の色と柄はプロンプトで明示する。上の「決め（ピロットのあとで確定）」のうち、シートの描き方はこれで置き換える。
- 次（2026-12-19 改、下の「改2」で置き換え）: 手作業のピロットはしない。目標は「頭に頼めばできる形」。(1) ピロット2: 切り出した3枚を ComfyUI 標準の Hunyuan3D ノードに入れて GLB ができるか確かめる（Hunyuan3D-2mv は承認してからダウンロード）。(2) code タスク: sdxl_sheet.json と骨格の見本・3等分の切り出し。(3) code タスク: 必要なモデルの一覧から承認カードを出す入口（Hunyuan3D のモデルは comfy_list_models から外す）。(4) code タスク: 形を作るツール（gpu_job）。(5) Blender ヘッドレスでのボーン・表情・VRM 書き出しは別に決める。
- 決め（2026-12-19、ピロット2の結果）: 形は ComfyUI 標準ノードだけで作る（ImageOnlyCheckpointLoader → ModelSamplingAuraFlow 1.0 → CLIPVisionEncode crop none → Hunyuan3Dv2ConditioningMultiView → KSampler euler/normal steps 20 cfg 7.5 → VAEDecodeHunyuan3D octree 256 → VoxelToMesh surface net 0.6 → SaveGLB）。入力はシートの front・横・back の3枚で、横は left の口に入れる（仮。左右は片側に特徴のあるキャラで確かめる）。3枚は正方形に広げて送る。シートの横の骨格は手首を前に出し、prompt に arms at sides、negative に hands in pockets, hand in pocket を入れる。Hunyuan3D のモデルはふだん models\_hold に置き、使う間だけ checkpoints に移す（code タスクで comfy_list_models から外す形に置き換える）。
- 次（2026-12-19 改2）: (1) ピロット2-3: 背景をコードで白に塗り替えてから送り、04 で出た背景の板が消えるか確かめる。(2) ピロット3: Blender ヘッドレスで、面を減らす・身長に合わせて縮める・骨格の見本の点からボーンを置く・自動ウェイト・ポーズを付けて描いて確かめる（VRM Add-on なしでできる範囲）。(3) VRM Add-on for Blender の導入（L2、人が手順確認）と、VRM 書き出し・表情。(4) code タスク: sdxl_sheet.json と骨格の見本・3等分の切り出し、必要なモデルの一覧から承認カードを出す入口、形を作るツール（gpu_job）。
- 結果（ピロット2-3〜4、2026-12-19）: 背景を白に塗ってから形を作ると 04 の板が消えた（横幅 1.62→1.11）。Blender ヘッドレスでボーン19本と自動の重み（ARMATURE_AUTO）は機械だけで通った（重みのない頂点 0%）が、腕を上げると胴体が翼のように伸びる。重みを直しても裂ける場所が動くだけ（ピロット3-2）。骨格の腕を約40度に広げると袖が脇から手首までの三角の布になり、胴体の動きは平均 15.8%→26.7%（服は前と同じ）/19.4%（slim fitted sleeves）と悪くなった。OK は 10体中 b_s5005 の1体。
- 決め（ピロット4の結果）: 骨格の腕の角度では直らない。ぶかぶかの服（大きめのパーカー）が自動の重みの一番の弱点。重みの後処理（腕から遠い頂点の腕の重みを胴体へ回す）は採らない。
- 次（改3、2026-12-19）: 次（改2）の残りのピロットは止めて検討する。候補は (1) 3D 化のときだけ体に沿った服の固定タグを足す（ピロット5案: 半袖 T シャツ / 体に沿った長袖）、(2) 素体と衣装を分け、衣装には素体から重みを写す（素体は一度だけ作って使い回す）、(3) ゆったりした部分は揺れもの（VRM の spring bone）で動かす。決めてからピロットを出す。
- 結果（ピロット4-x・5、2026-12-19）: 合格した b_s5005（パーカー）から重みを写しても良くならない（9体で全身の伸び 平均 1.47%→1.95%、OK 2→0）。写し元が本物の素体ではないので、素体と衣装を分ける案を否定したことにはならない。服を体に沿わせる（c 半袖 T シャツ / d 体に沿った長袖、negative に oversized clothes, baggy clothes, wide sleeves, hoodie）と、ピロット4の物差しで OK 1/10→8/10、全身の伸び 平均 1.30%→0.20%（c）/0.09%（d）。ただし OK のうち b_s1001・b_s2002 は胴体の最大移動が 708/617 mm（ピロット4で翼が出た a_s1001 は 706 mm）で、合格と言い切れない。最大移動 100 mm 以下で数えると 6/10。
- 決め（ピロット5の結果、仮）: 3D 化するときは、体に沿った服の固定タグと、ぶかぶかの服を避ける negative をコードで足す（LLM に書かせない）。重みの後処理と、合格した体からの重みの写しは採らない。物差しは胴体の範囲が広いほう（task17_pilot4.ps1）を使う。狭いほう（task17_rig_xfer.py・task17_rig_measure.py）は翼を見逃す（ピロット4の a_s1001、ピロット5の a_s4004）。脇の伸び（1.5 倍）は普通の脇の伸びと区別できない（合格すべき b_s3003 が 5.65%、不合格にすべき a_s1001 が 7.87%）ので使わない。割合だけでなく最大移動も見る。機械の判定は変なものを落とす網で、最後は人が近写しを見て Y/N を決める。
- 次（改4、2026-12-19）: 合格の精査（胴体の大きく動いた点の正体、右腕上げ、ひじ・ひざのつぶれ、腕と体のめり込み、近写しの目視）をしてから合格の条件を決める。白い服が背景の白塗りで欠ける件（b_s4004 の正面と後ろの体の幅が 300/234 px、ほかは約 630 px、許容幅 24）と、シートの体の幅の確認を直す。そのあと色（テクスチャ）・表情・揺れもの・学習した重み付け（UniRig / SkinTokens）を調べる。試したのは1つのキャラ（短い銀髪、白い服）だけ。
- 結果（ピロット5-2〜5-5、2026-12-19〜20）: 合格の見直しで、機械の判定は 10 体すべて NG（人も同意）。ただし NG の理由の半分ほどは物差しの誤りだった（手の点を胴体に数えた、長袖が腕と動くのを引っ張りと数えた、立ち姿でもめり込み扱い）。VRoid のサンプル VRM は Blender の標準の読み込み（.glb）で開け、メッシュ 3・ボーン 91・表情キー 58。手で付けた重みは腕を上げても胴体の動きが最大 8 mm（生成した 10 体は 25〜52 mm）。ひじは肩と手先を結ぶ線の上に置いていたので肉の外に出ていた（比 1 超の体あり）。ひじと手首を輪切りの中心へ動かすと、記録上の比は 0.00〜0.32 に下がったが、透かしの絵では玉は肉の中に入っておらず、脇の引っ張りも減らなかった（a_s3003 左 31.7→37.5 mm）。
- 決め（2026-12-20）: 目標は「指示だけで人の手を入れずに、顔まで含めた見た目の幅で作る」。VRoid の素体や顔を使う案は顔の幅が狭まるので採らない。骨格は自作の推定をやめ、VRoid サンプルの骨格を型にして腕・脚ごとに伸び縮みさせる。表情は目と口の絵を切り替える方式（VRM 1.0 の表情のテクスチャ指定）を本命にし、顔の形のキーを自動で作るのは後の上積みにする。合否は機械の数字ではなく、プレビューの近写しを見た人の Y/N（BHV-079 と同じ）で決め、数字は記録と目安にとどめる。体に沿った服だけという制約は仮のもので、服の幅は後で検討する（候補 StdGEN。重みは研究目的のみと書かれているので条件の確認が要る）。
- 次（改5、改4 を置き換え）: ピロット6 は色と表情の確認。ピロット5 の形の 1 体に、シートの正面・横・後ろの絵を Blender で投影して色を付け、目だけ閉じた目の絵に差し替えて、まばたきに見えるかを近写しで見る（Blender と SDXL だけ。ダウンロードなし）。そのあと VRoid の骨格を型にしたボーン入れ（先にサンプルの腕が下りない件を直す）、重みの付け方の比較（型からの写し、UniRig／SkinTokens）、服の幅の順に進める。
- 結果（ピロット6・6-2、2026-12-20）: ピロット5 の形（b_s5005・b_s2002）にシートの正面・横・後ろの絵を Blender で投影して色を付け、正面の絵の目のまわりだけを SDXL で閉じた目に描き直して差し替えた（Blender と ComfyUI 標準ノードだけ、ダウンロードなし）。面ごとに向きの近い絵を当てると、斜めから見て正面の顔と横顔が混ざった。正面から 70 度以内で正面から見える面（光線で判定）を正面の絵にすると、30 度の混ざりは消えた。閉じた目は denoise 0.9 で 2 体・3 シードとも閉じ、0・30・60 度で閉じて見えた。60 度では正面と横の絵の境目が縦の継ぎ目になる。
- 決め（2026-12-20 改）: 表情は絵の切り替えで成り立つ見込み（このキャラで確認）。今の段階では「きれいな 3D」には届かないので、美麗化（継ぎ目の焼き込み、色の解像度、髪や手の形、MToon での見え方）は後に回し、先にボーンを通して VRM として動くところまで進める。目を青い画素で探すのはこのキャラ専用の仮のやり方で、本番では顔の検出が要る。
- 次（改6、改5 を置き換え）: ピロット7 は VRoid サンプルの骨格を型にしたボーン入れ。まず VRM の中の人型ボーンの対応を読み、腕を A ポーズへ下ろす（ピロット5-3 で効かなかった件。Blender のポーズではなく関節の位置を計算で回す）。腕・脚ごとに長さを合わせて生成した形に重ね、関節が肉の中にあるかを置き方とは別の計算（光線の交差の数）で判定し、透かしの近写しを人が見る。VRM の利用条件の欄も読む。そのあと重み（型からの写しと自動の比較）、VRM 書き出し、美麗化の順。
- 結果（ピロット7・7-2、SkinTokens 試験1〜4、2026-12-20）: VRoid サンプルの骨格を型にした置き方は 10 体とも不合格（ピロット7・7-2。胴の幅や中心の測り違いが、直しても別の所に出た）。学習済みの SkinTokens（MIT、A:\SkinTokens\）に替えると、10 体とも骨と重みが自動で付き（1 体 約 65 秒、VRAM 最大 8.5 GB）、機械の検査で 9 体、近写しの目視で 6 体が合格した。脇の引っ張りは 150〜265 mm から最大 68 mm に減った。落ちた 4 体の原因は形（箱型の T シャツ、提灯の袖、垂れた布、段々）で、ボーンを作り直しても直らない。
- 結果（試験5-1、2026-12-20）: Hunyuan3D-2mv の octree を 256→384→512 にした（同じ 10 体・同じシード、ダウンロードなし）。512 で背中の段々と表面のでこぼこが減り、a_s1001 の 256 の黒いむらが消えた（人の評価: 512。384 と 256 は a_s1001・a_s4004 がだめ）。前後の厚みはほぼ同じ（差 0.006 以下）で、形そのものは変わらない。b_s4004 の提灯の袖と a_s4004 の箱型の T シャツは 512 でも残る。512 は 1 体約 60 秒、VRAM 最大約 10.4 GB、頂点 24〜31 万。
- 決め（2026-12-20 改2）: ボーンと重みは SkinTokens で付ける（--use_skeleton は使わず、骨の名前は検査の側で人型に割り当てる）。自作の関節の置き方は使わない。流れは「形 → 形の検査 → ボーン → ボーンの検査 → 近写しの目視」。形を作る工程は差し替えられる形にする。LLM が書くのはキャラの説明（$Char）だけで、使うモデルの順番はコードが持ち、形の検査に落ちたら次のモデルで作り直し、全部落ちたら「作れなかった」と報告する。順番は試験5の結果で決める。モデルはそれぞれ承認カード（取得元・版・大きさ・sha256・ライセンス）を通して入れ、VRAM に載せるのは一度に1つ。疑わしいものは合格にしない。Hunyuan3D-2mv の octree は 512 にする。
- 次（改7、改6 を置き換え）: (1) 試験5-1b: octree 512 の 10 体に SkinTokens でボーンを入れ、試験4 と同じ検査と近写しで、256 の合格 6 体から増えるか確かめる（ダウンロードなし）。(2) 試験5-2: TRELLIS.2 と Pixal3D の承認カード（画像の読み取りに使う DINOv3 のライセンス本文も載せる）を出し、入れて同じ 10 体で比べる。ComfyUI 0.47.0 に Trellis2・Pixal3D（Pixal3DMultiViewConditioning は front・left・back・right を受ける）と RemeshMesh・DecimateMesh・MeshSmoothNormals・FillHoles の標準ノードがある（results\task17_ctx_20261220-173818.txt）。(3) 胴体を測る範囲に脇の横と背中の上を足す。(4) 順番が決まったら code タスク（形の工程の差し替えと作り直し、承認カードの入口、SkinTokens の呼び出し、検査）にする。VRM の書き出し・表情・美麗化はそのあと。
- 結果（試験5-1b〜5-1f、2026-12-20）: octree 512 の 10 体に SkinTokens でボーンを入れると、機械の検査で 9 体が合格した（a_s4004 は形をならして 4 万頂点にした 5-1d で初めて骨が入り、代わりに a_s5005 が 3 回とも失敗）。ただし腕を上げると肩がめり込む（人の目視）。肩を上腕と 1:2 で連動させても、休みの姿勢を T にしても、肩の補助ボーン（上腕の回転の半分を写す。VRM の Rotation Constraint にあたる）を足しても、肩は見本の VRoid に届かず、補助ボーンの効きは 0〜1.5 ポイント（b_s5005 2.8→2.1、a_s1001 15.6→15.0）。崩れの原因は骨の作りではなく重みと形。肩の数字（三角形のつぶれと伸び）は休みの姿勢と回す角度でほぼ決まり、見た目の良し悪しと連動しないので合否に使わない。脇の物差しは効いている。
- 決め（2026-12-21。決め（2026-12-20）の「VRoid の素体や顔を使う案は採らない」と、決め（2026-12-20 改2）の「ボーンと重みは毎回 SkinTokens で付ける」を置き換える）: 骨の工夫（補助ボーン、関節の置き直し、重みの後処理）は打ち切る。うまくいっている例（きゃらくる、Character Creator 5.2）はどれも、骨と重みを素体が持ち、AI は見た目を作り、部品を分けて作っている。これにならい、(1) 体は骨と重みの入った素体を体型に合わせて変形する（毎回重みを計算しない）、(2) 顔は素体の頭に AI が描いた顔の絵を貼り、輪郭は変形で合わせる（アニメの顔は絵でほぼ決まるので見た目の幅は保てる。動物の頭のような極端な頭は作れない。ケモミミは小物にする）、(3) 髪・服・小物は部品ごとに絵から 3D にして素体から重みを写し、髪とスカートは揺れもの（spring bone）にする。部品を分けないと動かしたときに破綻する（ユーザー）。順番はボーン（動く体）→美麗化のまま。絵のモデルは SDXL にこだわらず Qwen-Image-Edit-2511（Apache-2.0、ComfyUI 標準）にして、頭・髪・T ポーズの体の描き分けと顔の絵を任せる。MiniMax-H3-Image は VRAM 48GB が要るので採らない。髪は HairDeck（Apache-2.0、絵 1 枚から髪の板と揺れものの骨を作る）を第一候補にし、ComfyUI の custom nodes ではなく A:\HairDeck に単独で入れる（ComfyUI 用のノードは個人作で公式ではない）。SkinTokens は素体のない部品と比べるために残す。肩は上腕 2：肩 1 で連動させ、コンパニオン側の決まりにする（VRMC_node_constraint）。合否は人の Y/N を続ける。
- 次（改8、改7 を置き換え）: (1) ダウンロード: Qwen-Image-Edit-2511 の 4 ファイル（約 31GB、版と sha256 を固定）と HairDeck（コード 2f954d5、PyTorch 2.8 cu128、Blender 4.2 LTS と VRM Add-on は A:\HairDeck の中、SAM 3 と DINOv3 は利用申請のうえ取得）。(2) 素体を選ぶ（改変と再配布の条件が緩く、骨・重み・まばたきと口の形のキーがあるもの。AvatarSample_A は改変禁止なので使えない）。(3) 試験 Q1: Qwen-Image-Edit で 1 キャラの頭（髪なし）・髪・T ポーズの体を 4 方向に描き分ける（VRAM と時間も測る）。(4) 試験 H1: HairDeck で髪を作り、骨入りの GLB で受け取る（HairDeck の VRM 書き出しは VRM 0.x だけなので使わない）。(5) 素体の変形、顔の絵の貼り付け、部品の組み立て、VRM 1.0 の書き出し。(6) 最初の試験で合否の線を決める（絵・髪・体・顔・最終の 5 段。数字は見本と並べる目安で、最後は人の Y/N）。(7) paths.yaml に SkinTokens と HairDeck の行があるか確かめ、なければ足す（L1）。試験5-2（TRELLIS.2・Pixal3D）は服と小物の 3D 化の候補として後で比べる。順番が決まったら code タスクにする。
- 結果（ダウンロードと試験Q1、2026-12-21）: Qwen-Image-Edit-2511 の 4 ファイル（約 29GB）は大きさと sha256 が一致した。HairDeck（コード 2f954d5）は A:\HairDeck に入り、SAM 3・DINOv3（どちらも Hugging Face で承認済み）を含む重みと Blender 4.2 LTS を取得、環境の検査も通った（workspace 8.4GB、LICENSE も取得）。Glimmer 1.5（muse-glimmer-1.5:30b、17.9GB）を 11435 の Ollama（0.40.25）に取得した。試験Q1（results\task17_q1_20261221-222209.txt、B:\outputs\3d\q1_20261221-222209\contact.png）: animagine の元の絵 1 枚から、Qwen-Image-Edit（Lightning 4 ステップ）で体（T ポーズ）・髪なしの頭・髪の 4 方向と正面の顔を 2 シードで描いた。26 枚すべて止まらずに描け、1 枚 8〜17 秒、VRAM 最大 23.1〜24.0GB。人の目で、体の正面と後ろ、髪なしの頭の正面、顔の絵、髪の正面は 2 シードとも Y。髪の左右と後ろは顔や襟が出て N。頭と髪の left と right が同じ向きに見え、左右の描き分けは未確認。
- 決め（2026-12-21 改）: パーツの絵は Qwen-Image-Edit-2511 で描く（仮）。髪の 4 方向は描かず、HairDeck に元の絵か体の正面の絵を 1 枚渡す。3D 化に使う体の絵は正面・左・後ろで、右は省いてよい。試験Q1 の合格の線: 体は正面・左・後ろが Y、頭は正面と顔の絵が Y、髪は HairDeck の結果で決める。最後は人の Y/N。司令塔（頭の LLM）は Glimmer 1.5（Meta、Apache 2.0）を本命の候補にし、Ollama の今のモデルはサブとして残す。R3 の比較で確かめる。
- 次（改9、改8 を置き換え）: (1) Q1 の左右の確認（s1001_head_left.png と s1001_head_right.png で顔の向きを人が見る。left が正しくなければ ComfyUI 公式の多角度 LoRA を承認カードで検討）。(2) 試験H1: HairDeck に Q1 の元の絵を渡して髪と揺れものの骨を作り、骨入りの GLB で受け取る。(3) 素体を選ぶ（VRM 1.0、骨・重み・まばたきと口の形のキーがあり、改変と再配布の条件が緩いもの）。(4) 素体を体の絵に合わせて変形し、顔の絵を頭に貼り、髪を組み合わせて VRM 1.0 で書き出す。(5) 頭の LLM を Glimmer に替えて R3 の試験で今のモデルと比べる（Ollama で名前に「.」の入ったツールの呼び出しが落ちる報告あり。頭のツール名には「.」がないので当たらない見込み）。(6) paths.yaml に SkinTokens と HairDeck の行があるか確かめ、なければ足す（L1）。順番が決まったら code タスクにする。
- 結果（試験H1、2026-12-21）: Q1 の s1001_head_left と s1001_head_right はどちらも左向きで、左右は描き分けられていない（人の目）。HairDeck（コード 2f954d5）に Q1 の base.png を渡し、seed 1001・1002 で髪を作った（results\task17_h1_20261221-224510.txt、B:\outputs\3d\h1_20261221-224510\）。全体 30 秒（読み込み 23 秒、生成は約 4 秒）、VRAM 最大 13.2GB、髪の板 64・61 枚、揺れものの鎖 8・7 本。VRM 0.x の書き出しも通った（1 つ 9 秒、問題 0）。C:\ の見張り 7 か所は増えなかった（Blender の AppData\Local\Blender Foundation は既知の例外で 2.5→6.8MB）。*_chains.glb は髪と骨の線を並べた絵で、重み（JOINTS_0）はない。骨と重みが入るのは VRM 0.x（HairDeck の付属の体、骨 99、揺れもの 11 組、表情 14）だけ。VRM 0.x を Blender 5.3.1 の標準の読み込みで開き、頭のまわりを 8 方向から描いた（views2\contact.png）。人の目: サイドポニーの位置 Y、前髪と顔の重なり Y、後ろの束が汚い N、サイドポニーの根元に束がなく下の肌の色が見えて空洞に見える N、リボンは s1001 が埋まり s1002 はなく N。仕組みは通るが見た目は N。
- 決め（2026-12-21 改2）: 横の絵は部品が左右対称かで分ける。頭（髪なし）と素体の体は横 1 枚にし、向きはコードで確かめて逆なら反転する（生成のたびに向きが同じとは限らないため）。服と服を着た体は左右とも描く（左右で違う所があるため）。髪の骨と重みは HairDeck の VRM 0.x を途中の入れ物にして Blender で取り出す（最終の書き出しは VRM 1.0 のまま）。
- 次（改10、改9 を置き換え）: (1) 試験H2（案）: 根元の空洞は、髪の板の下に髪の色の帽子（頭の上の面を info.json の hair_color で塗る）をコードで足して確かめる。リボンは髪から外して小物として別に作る（Qwen-Image-Edit で元の絵からリボンを消してから HairDeck に渡す）。後ろの束は --n 4 と --steps で選べるかを見る（見え方は美麗化の段でも見る）。(2) Blender で VRM 0.x から髪と骨と重みと揺れものの設定だけを取り出す。(3) 素体を選ぶ（VRM 1.0、骨・重み・まばたきと口の形のキーがあり、改変と再配布の条件が緩いもの）。(4) 素体を体の絵に合わせて変形し、顔の絵を頭に貼り、髪を組み合わせて VRM 1.0 で書き出す。(5) 頭の LLM を Glimmer に替えて R3 の試験で今のモデルと比べる。(6) paths.yaml に SkinTokens と HairDeck の行（L1）を足す（いまは両方ない。先に paths.yaml を読む既存テストを探す）。順番が決まったら code タスクにする。
- 種類: design
- 目的・仕様:
  - 2026-12-14 の実機で、VRM の素材の4面図を頼むと4回別々に生成され、毎回違う絵になった。確かめたこと: comfy_generate は1回1枚でシードが毎回ランダム（tools_comfy.py 270 行目 secrets.randbelow）、画像は 832×1216 の縦長、ネガティブプロンプトが空、turnaround のタグがない、シャチが dolphin と訳された（orca が正しい）。
  - 案: 1枚の横長画像に turnaround のタグ（character turnaround, reference sheet, multiple views, front view, side view, back view, simple background）と固定のネガティブを入れる形、シードを引数で固定できる形。SDXL だけでは左右・後ろの一貫性に限りがあり、ControlNet やキャラシートの LoRA は R4 以降で決める。
  - 決めたら合格条件つきの code のタスクにする。
- 完了条件:
  - 決めたことが DESIGN.md か SPEC に書かれ、必要なら code のタスクが足される。

## PM 追加（未承認）

### - [x] TASK-09: 門・L1 承認で止まる GPU ツール呼び出しで副作用が起きないことを確かめる（完了 2026-12-14）
- 結果（2026-12-14）: 今のコードで満たしていた（テスターのテストが直す前のコードで全部通り、赤の確認で止まった）。落ちるテストをわざと作ると正しいコードを不合格にするので作らない。L1 の承認待ちと拒否を確かめるテストがほかにないため、`companion/tests/test_task_09_gpu_gate_side_effects.py` を回帰テストとして人の承認で入れた（「直す前に落ちる」の例外）。
- 承認: 済 2026-12-14
- 種類: code
- 優先度: 中
- 目的・仕様:
  - 門（gate）で拒否された GPU ツール呼び出し、および L1 承認待ち・拒否となった GPU ツール呼び出しで、`heavy_job` の開始保存・LLM のアンロード・ツール本体の起動・出力先の作成がいずれも行われないことを直接観測するテストを追加し、必要なら `head.py` の順序を直す。
  - 門で拒否された呼び出しのあとに `heavy_job` が `None`（または直前の状態のまま変更されないこと）を厳密に確かめる。
  - 取り込みの注（2026-12-14）: 対象ファイルから tests を外した（テストはテスターが書くため）。TASK-07 の案にあった「門が拒否したら出力が作られない」はこちらにまとめた。今のコードですでに満たしている見込みがあり、そのときは直す前でもテストが通ってしまうので、承認の前に人が確かめる。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_heavy_job_state.py`
- 合格条件:
  - C1: 門で拒否された GPU ツール呼び出しで、開始保存・LLM アンロード・ツール起動・出力先作成がいずれも起きず、`heavy_job` が `None`（未設定）のままである。
  - C2: L1 承認待ち・拒否となった GPU ツール呼び出しで、開始保存・LLM アンロード・ツール起動・出力先作成がいずれも起きない。
- もとの案: `20261214-211719_quality.md`、`20261214-211516_audit_TASK-01.md`（確認メモと統合）

### - [x] TASK-10: 起動時復旧で保存に失敗したときのログ重複・欠落の方針を決める（閉じた 2026-12-16）
- 閉じた（2026-12-16、振り分けは 2026-12-15）: 今の順（中断のログ1行→保存）を正とし、保存に失敗したときのログの重複は許す（欠けは許さない）と DESIGN v0.18 追記に書いた。コードは変えない。
- 承認: 済 2026-12-14
- 種類: design
- 優先度: 中
- 目的・仕様:
  - `Head._recover_heavy_job()` で中断ログ出力後に `_save_state()` が失敗すると、次回起動時に同じ `running` を再検出し中断ログが重複し得る。逆に保存を先にするとログ欠落が起き得る。
  - 仕様（SPEC・DESIGN）にない挙動のため、ジョブの識別方法、保存とログの順序、再試行時の扱いを決め、必要なら code のタスクを足す。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_heavy_job_state.py`
- 合格条件:
  - C1: 復旧時の保存失敗・ログ失敗における順序と重複防止の方針が DESIGN.md または SPEC に明記される。
  - C2: 実装が必要な場合、テストで確かめられる合格条件つきの code タスクが作成できる状態になる。
- もとの案: `20261214-211719_quality.md`

### - [x] TASK-11: heavy_job の resume_from 未設定表現を共通前提・SPEC とそろえる方針を決める（閉じた 2026-12-16）
- 閉じた（2026-12-16、振り分けは 2026-12-15）: resume_from の null は「再開する場所がない」という意味で、「実測前の数を作らない」の対象外（例外）と DESIGN v0.18 追記に書いた。head.py で resume_from に None を入れていることを確かめた。コードは変えない。
- 承認: 済 2026-12-14
- 種類: design
- 優先度: 中
- 目的・仕様:
  - `heavy_job["resume_from"]` に `None` を入れ JSON 上 `null` として保存している点について、共通前提の「null の値を作らない（実測前の数を作らない）」および SPEC-AGENT-002 との整合を確認する。
  - 未設定時はキーを省略するか、`resume_from` に限り `null` を許容する例外として明文化するかを決める。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_heavy_job_state.py`
- 合格条件:
  - C1: `resume_from` の未設定表現（キー省略か明示的 `null` の例外規定か）が SPEC または DESIGN.md に明記される。
  - C2: キー省略を選ぶ場合、変更とテスト追加を行う code タスクが作成できる状態になる。
- もとの案: `20261214-211719_quality.md`

### - [x] TASK-12: heavy_job の保存失敗ログで例外が出ても復元と結果返却を止めない（完了 2026-12-14）
- 承認: 済 2026-12-14
- 種類: code
- 優先度: 中
- 目的・仕様:
  - `Head._save_heavy_job_state()` で保存の `OSError` を捕まえたあとに呼ぶ `log_event()` が `OSError` 等の例外を出しても、開始時のメモリ状態復元や終了時のツール結果返却を止めないようにする。
  - 保存の成否と状態復元・結果返却をログ出力の成否から切り離し、ログ失敗時も頭を落とさず、例外の本文を LLM に渡さない。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_task_07_heavy_job_save_failures.py`
- 合格条件:
  - C1: 開始時の `current.json` 保存が失敗し、さらに直後の `log_event()` も `OSError` を出した場合でも、頭は落ちず、メモリ上の `state["heavy_job"]` は開く前の状態に戻り、LLM のアンロードも GPU ツール本体も呼ばれない。
  - C2: 終了時の `current.json` 保存が失敗し、さらに直後の `log_event()` も `OSError` を出した場合でも、頭は落ちず、LLM へのツール結果（`result=ok` とツールの返り値、`record=save_failed`）が失われない。
  - C3: C1・C2 のいずれでも、LLM に渡るメッセージに例外の本文が含まれない。
- もとの案: `20261214-214615_quality.md`、`20261214-214522_audit_TASK-07.md`（ログ例外の検討事項と統合）

### - [x] TASK-13: 終了時とターン末尾の保存が連続失敗したときの扱いを決める（閉じた 2026-12-16）
- 閉じた（2026-12-16、振り分けは 2026-12-15）: 両方の保存が失敗しても頭は止めずに応答を続け、ディスクに残った running は次の起動で _recover_heavy_job が failed に直すと DESIGN v0.18 追記に書いた。再試行と通知は作らない。
- 保留（2026-12-15）: R2d の本筋（3点報告・滞在）を先にする。heavy_job の保存失敗の細分化が続いたため（TASK-12→14→16）。R2d の区切りで人が見直す。
- 承認: 済 2026-12-14
- 種類: design
- 優先度: 中
- 目的・仕様:
  - `Head._heavy_job_close()` の保存失敗に続き、ターン末尾の `_save_state()` まで連続してディスク書き込みが失敗した場合、ディスク上に `running` が残り得る。
  - 仕様（SPEC・DESIGN）にない挙動のため、連続失敗時に応答を継続するか、未保存状態をどう通知・再試行するか（GPU ツール本体は再実行しない前提）を決め、必要なら code タスクを作る。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_task_07_heavy_job_save_failures.py`
- 合格条件:
  - C1: 終了保存とターン末尾保存が連続して失敗した場合の通知・応答継続・再試行の方針が DESIGN.md または SPEC に明記される。
  - C2: 実装が必要な場合、テストで確かめられる合格条件つきの code タスクが作成できる状態になる。
- もとの案: `20261214-214615_quality.md`、`20261214-214522_audit_TASK-07.md`（連続書き込み失敗の検討事項と統合）

### - [x] TASK-14: failures.json の保存・ログ二重失敗と保存失敗ログの引数を確かめる（完了 2026-12-14）
- 承認: 済 2026-12-14
- 種類: code
- 優先度: 中
- 目的・仕様:
  - `Head._save_heavy_job_state()` で `current.json` の保存は成功し、直後の `failures.json` 保存とそれを記録する `log_event()` の両方が失敗した場合でも、開始を取り消さず、終了結果も保存失敗扱いにせず、`self.log_failure` に例外の型名が残ることをテストで確かめる。
  - 保存失敗時に `log_event()`（`Head._log_save_failed`）へ渡る引数に、対象ファイルの `save_failed` と例外の型名だけが含まれ、保存例外の本文が含まれないこともテストで確かめる。
  - 直す前でも通る見込み（TASK-12 の実装ですでに満たしている可能性が高いため、承認前に人が確かめ、必要なら回帰テストとして扱うか判断する）。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_task_12_heavy_job_log_failures.py`
- 合格条件:
  - C1: 開始時に `current.json` の保存が成功し、直後の `failures.json` 保存と `log_event()` がともに `OSError` を出しても、頭は落ちず、GPU ツールが実行され、`self.log_failure` にログ例外の型名が残り、終了後の `current.json` は `done` と `finished_at` で閉じる。
  - C2: 終了時に `current.json` の保存が成功し、直後の `failures.json` 保存と `log_event()` がともに `OSError` を出しても、頭は落ちず、LLM へのツール結果は元の `result=ok`（`record="save_failed"` なし）のまま届き、`self.log_failure` にログ例外の型名が残る。
  - C3: 保存失敗ログが呼ばれるとき、渡された引数には `save_failed` と保存例外の型名だけが含まれ、保存例外の本文はログ引数にも LLM に渡るメッセージにも含まれない。
- もとの案: `20261214-222338_audit_TASK-12.md`、`20261214-222433_quality.md`

### - [x] TASK-15: self.log_failure の未発生表現と参照・リセット方針を決める（却下 2026-12-16）
- 却下（2026-12-16、振り分けは 2026-12-15）: self.log_failure はメモリの中の診断用の値で、使う人には見えない。決める効果が小さいため。
- 保留（2026-12-15）: R2d の本筋（3点報告・滞在）を先にする。heavy_job の保存失敗の細分化が続いたため（TASK-12→14→16）。R2d の区切りで人が見直す。
- 承認: 済 2026-12-14
- 種類: design
- 優先度: 低
- 目的・仕様:
  - TASK-12 で導入したメモリ内の診断用フィールド `self.log_failure` について、共通前提「null の値を作らない」の適用範囲（メモリ内の `None` を許容するか、未発生時は保持しないか）を確認する。
  - 診断や監視で参照する場合の参照手段と、リセット（いつ消すか、上書き保持のままでよいか）の方針を決め、必要なら `code` タスクを足す。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_task_12_heavy_job_log_failures.py`
- 合格条件:
  - C1: `self.log_failure` の未発生時の表現（`None` 許容か未設定か）と、参照・リセットの方針が `docs/DESIGN.md` または SPEC に明記される。
  - C2: 実装の変更が必要な場合、テストで確かめられる合格条件つきの `code` タスクが作成できる状態になる。
- もとの案: `20261214-222338_audit_TASK-12.md`、`20261214-222433_quality.md`

### - [x] TASK-16: 保存失敗ログの形式変更を仕様・既存の読み手と照合して確定する（閉じた 2026-12-16）
- 閉じた（2026-12-16、振り分けは 2026-12-15）: 旧形式（kind heavy_job と result save_failed）を読む所は companion と docs（tests を除く）になかった（r2d_break_dump2・3）。今の kind save_failed（項目は file と error の型名だけ）を正式な形として DESIGN v0.18 追記に書いた。
- 保留（2026-12-15）: R2d の本筋（3点報告・滞在）を先にする。heavy_job の保存失敗の細分化が続いたため（TASK-12→14→16）。R2d の区切りで人が見直す。
- 承認: 済 2026-12-14
- 種類: design
- 優先度: 中
- 目的・仕様:
  - TASK-14 で `Head._log_save_failed()` のイベント種別が `"heavy_job"`（`result="save_failed"`）から `"save_failed"` に変わった点について、既存のログ集計スクリプト・診断画面・ドキュメント・仕様（SPEC・DESIGN）に旧形式前提の箇所がないか確認する。
  - 新形式（`"save_failed"`）を採用するか、旧形式（`"heavy_job"` + `result="save_failed"`）に戻して値の制限だけを行うか、および許可するキー名（ファイル名・例外型名など）を確定する。
  - 実装の変更が必要な場合は、テストで確かめられる `code` タスクを足す。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_task_14_heavy_job_failure_logging.py`
- 合格条件:
  - C1: 既存の読み手・ドキュメントでの `"heavy_job"` ログ参照の有無が確認され、保存失敗ログの正式なイベント種別とキー構成が `docs/DESIGN.md` または SPEC に明記される。
  - C2: `head.py` または読み手の修正が必要な場合、テストで確かめられる合格条件つきの `code` タスクが作成できる状態になる。
- もとの案: `20261214-224329_audit_TASK-14.md`、`20261214-224511_quality.md`

### - [x] TASK-18: 3点報告およびツール結果に出す理由語の出所制限と未登録語の扱いを決める（閉じた 2026-12-16）
- 閉じた（2026-12-16）: DESIGN v0.20 追記に書いた。外部の値が理由の語に入る道は今はない（task18_dump1・2）。tools_comfy.py の str(e) の3か所は決まった語の集合で閉じ、comfy_generate が返す語はすべて報告の表に載せる（TASK-29）。表にない語は TASK-03 C3 のまま。LLM へのツール結果は今のまま。head.py の llm_error のログの repr(e) は TASK-30。
- まとめ（2026-12-16、振り分けは 2026-12-15）: TASK-20（理由の語の表の照合）をまとめた。分かったこと（r2d_break_dump3）: GPU_REPORT_LINES にある語は llm_unload_failed・comfy_not_running・comfy_not_png の3つだけ。tools_comfy.py の comfy_generate は 253・269 行目で ValueError の本文（str(e)）をそのまま理由の語にしている（例外の本文が error に入る道。何が ValueError を出すかは未確認）。決めるときは、comfy_generate が返す語をすべて表に載せるか、表にない語を固定の語に丸めるかを一緒に決める。R2 のうちにやる。
- 承認: 済 2026-12-15
- 種類: design
- 優先度: 高
- 重大度: 重大
- 困ること: 秘密を含む外部由来の値が理由語と同じ識別子形式をしている場合、文字形式の検査（`SAFE_ERROR`）だけでは通過し、利用者向けの報告や保存される JSONL ログ、LLM へのツール結果に露出し得る。
- 起きる道筋: GPU ツールの失敗結果の `error` に外部由来を模した識別子形式の値（例: `TASK03_PRIVATE_TOKEN`）が入って `Head._gpu_report` に渡ると、未登録語のフォールバック仕様（TASK-03 C3）により報告とログにそのまま出力される。
- 目的・仕様:
  - 現行の GPU ツール（`tools_comfy.py` 等）において、外部レスポンスやファイル名・環境値などが識別子形式のまま `error` に混入する実際の経路があるかを確認する。
  - SPEC-GATE-006 と TASK-03 C3（「固定表にない理由の語では『うまくいきませんでした（語）』を出す」）の整合を見直し、内部で定義した理由語と例外の型名だけを通す仕組み（列挙・許可リスト化、または内部発行オブジェクトによる出所区別）を導入するか、未登録語は一律で固定語（`unknown_error` 等）に丸めるかを決める。
  - 報告（`say` の `report`）だけでなく、LLM に渡るツール結果の `error` 項目も同じ基準で制限するかを決め、実装変更が必要ならテスト可能な `code` タスクを作成する。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_task03_gpu_report.py`
- 合格条件:
  - C1: 実ツールからの外部値混入経路の有無が確認され、未登録の理由語の扱い（出所による制限方法または固定語への丸め）と LLM へのツール結果での扱いが `docs/DESIGN.md` または SPEC に明記される。
  - C2: コード変更が必要な場合、既存の TASK-03 C3 テストとの整合を含めた合格条件つきの `code` タスクが作成できる状態になる。
- もとの案: `20261215-025324_quality.md`

### - [x] TASK-19: ComfyUI 未起動時の接続失敗から3点報告までを理由語の差し替えなしで確かめる（完了 2026-12-15）
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 中
- 重大度: 中
- 困ること: ComfyUI 未起動時の失敗がツール側で別の理由語に変わってもテストが通り、利用者に ComfyUI の起動を促す案内が出なくなる変更を見逃す。
- 起きる道筋: 偽接続で ComfyUI に接続できない状態を作った際、現行テストはツールの返り値を後から `comfy_not_running` に上書きしているため、実クライアントと実ツールを通した接続失敗経路が検査されない。
- 目的・仕様:
  - ネットワークを使わず偽接続で ComfyUI への接続失敗（未起動相当）を起こし、理由語の差し替えなしで実クライアント・実ツールから `Head` の3点報告まで通して `comfy_not_running` と `stage="llm_released"` が出ることを確かめるテストを追加する。もし実ツールが別の理由語を返していた場合は仕様どおりつながるよう直す。
  - 直す前でも通る見込み（現行の `tools_comfy.py` と `head.py` がすでに接続失敗時に `comfy_not_running` を返して正しく連携している可能性が高いため、承認前に人が確かめ、必要なら回帰テストとして扱うか判断する）。
- 対象ファイル:
  - `companion/head.py`
  - `companion/tools_comfy.py`
- 手本テスト: `companion/tests/test_task03_gpu_report.py`
- 合格条件:
  - C1: 偽接続で ComfyUI への接続失敗を起こしたとき、理由語の差し替えなしで LLM のアンロード成功後にジョブ送信が不成立となり、`type="say"`・`kind="report"`・`error="comfy_not_running"`・`stage="llm_released"` と起動を促す案内を持つ報告イベントが1件だけ出る。
  - C2: C1 の実行で `current.json` の `heavy_job` が `failed` と `finished_at` で閉じ、報告イベント・JSONL ログ・LLM へのツール結果のいずれにも例外の本文が含まれない。
- もとの案: `20261215-025324_quality.md`

### - [x] TASK-20: GPU_REPORT_LINES と DESIGN v0.16 追記の失敗理由表を照合する（TASK-18 にまとめた 2026-12-16）
- まとめ（2026-12-16、振り分けは 2026-12-15）: 理由の語の表の照合は TASK-18 で一緒に決める。
- 承認: 済 2026-12-15
- 種類: design
- 優先度: 低
- 重大度: 小
- 困ること: `tools_comfy.py` が返す既知の失敗理由（タイムアウトや接続エラーなど）が `GPU_REPORT_LINES` に未登録のままだと、具体的な対処案内ではなく「うまくいきませんでした（語）」の汎用文言が表示される。
- 起きる道筋: `comfy_not_running`・`comfy_not_png` 以外の既知の `comfy_*` エラーが実ツールから返ったとき、フォールバック文言と `stage="comfy_sent"` で処理される。
- 目的・仕様:
  - `DESIGN.md` v0.16 追記の表にある失敗理由の語と、`tools_comfy.py` が実際に返す全ての失敗理由語、および `head.py` の `GPU_REPORT_LINES` を照合する。
  - 仕様表にあるが未登録の語、または仕様表に足すべき既知の失敗理由語があれば文言と `stage` を確定し、追加が必要な場合は `code` タスクを作成する。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_task03_gpu_report.py`
- 合格条件:
  - C1: `tools_comfy.py` が返す失敗理由語の一覧と `DESIGN.md` v0.16 追記および `GPU_REPORT_LINES` の対応が確認され、不足があれば `docs/DESIGN.md` に文言と `stage` が明記される。
  - C2: `head.py` の表への追加が必要な場合、テストで確かめられる合格条件つきの `code` タスクが作成できる状態になる。
- もとの案: `20261215-025225_audit_TASK-03.md`

### - [x] TASK-22: Hub._call の head_error ログから例外本文を除き型名だけを記録する（完了 2026-12-15）
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 高
- 重大度: 重大
- 困ること: 秘密情報や非公開パスを含む例外が `Hub._call` まで伝わった際、`repr(e)` によって例外の本文が JSONL ログにそのまま残ってしまう。
- 起きる道筋: `Hub._call` が呼ぶ処理から秘密文字列を本文に含む例外（例: `RuntimeError`）が送出され、ログ書き込みが成功すると、`head_error` ログの `error` に例外の本文が記録される。
- 目的・仕様:
  - 共通前提「例外の本文は捨て、型の名前だけを使う」に従い、`companion/server.py` の `Hub._call` で `head_error` ログに出力するエラー情報を `repr(e)` から元の例外の型名（`type(e).__name__`）だけに変更する。
  - ログ書き込み自体が失敗した場合も、例外本文を保持せず型名だけを扱う既存の動きを維持する。
- 対象ファイル:
  - `companion/server.py`
- 手本テスト: `companion/tests/test_server.py`
- 合格条件:
  - C1: `Hub._call` が呼ぶ処理から秘密マーカー文字列を本文に含む例外を送出したとき、実 JSONL ログに書かれる `head_error` 行の `error` が例外の型名だけになり、秘密マーカー文字列がログに含まれない。
  - C2: C1 のとき、呼び出し元・クライアントへ返却されるエラーイベントにも例外の本文が含まれず、さらにログ書き込み自体が `OSError` を出した場合でもサーバーが落ちず例外本文が保持されない。
- もとの案: 品質管理案（Hub の例外ログに本文を残さない）

### - [x] TASK-23: L1 承認経由で変化した滞在状態も体へ通知する（完了 2026-12-15）
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 高
- 重大度: 大
- 困ること: L1 承認カードを経て GPU ジョブを実行した場合、頭の滞在状態が変化しても接続済みの体に通知されず、体の表示が `home` のまま更新されない。
- 起きる道筋: 有効な施設を設定して体を接続し `home` を受け取った状態で、L1 対象の GPU ジョブを依頼し WebSocket の `approval_response` から承認する。ジョブ完了後に頭は `process_warm` になるが、`Hub.on_text` の承認分岐が滞在付きの `state` イベントを配信しない。
- 目的・仕様:
  - `companion/server.py` の `Hub.on_text` における `approval_response` 分岐でも、承認処理によって滞在状態（`stay` / `stay_reason`）が変化した場合は、処理と同じロック内で終了時の滞在状態を取得し、承認イベントに続けて滞在付きの `state` イベントを接続済みの体へ配信する。
  - 承認が拒否されるなど滞在状態が変化していない場合は、余分な滞在遷移通知を出さない。
- 対象ファイル:
  - `companion/server.py`
- 手本テスト: `companion/tests/test_server.py`
- 合格条件:
  - C1: 門が発行した L1 承認カードに対し `Hub.on_text` の `approval_response` で承認を返したとき、偽 GPU ジョブが1回だけ実行され、接続済みの体が終了時の滞在状態（`stay="process_warm"`・`stay_reason="gpu_job_end"`）を含む `state` イベントを受け取る。
  - C2: 同じ L1 承認カードに対し `approval_response` で拒否を返したとき、GPU ジョブは実行されず、滞在遷移の `state` イベントも配信されない。
- もとの案: 品質管理案（承認経由で変わった滞在状態も体に通知する）

### - [x] TASK-24: 滞在ログの書き込み失敗で GPU ジョブの実行と結果返却を止めない（完了 2026-12-15）
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 中
- 重大度: 大
- 困ること: 滞在遷移ログ（`kind="stay"`）の書き込みで `OSError` が起きただけで、GPU ジョブ本体が呼ばれずに中断したり、生成完了後のツール結果が `finally` の例外で失われたりする。
- 起きる道筋: 有効な施設を設定し、門・`heavy_job` 開始保存・LLM アンロードが成功した状態で、`Head._stay_set` が書く開始時の `kind="stay"` ログだけが `OSError` を出すと GPU ツールが呼ばれない。また、終了時の `kind="stay"` ログだけが `OSError` を出すと、GPU ツールが成功していても通常の結果返却まで進まない。
- 目的・仕様:
  - `Head._stay_set` における滞在ログ（`log_event`）の書き込み失敗を遷移処理内で捕まえ、メモリ上の滞在状態遷移は成立させたまま、診断用には例外の型名だけを残す（例外本文は捨てる）。
  - 開始時・終了時のどちらで滞在ログの書き込みが失敗しても、門・承認・`heavy_job` の開始／終了保存の扱いは変えず、GPU ジョブの実行や本来のツール結果・終了時の滞在状態を失わないようにする。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_task_12_heavy_job_log_failures.py`
- 合格条件:
  - C1: GPU ジョブ開始時の滞在ログ（`kind="stay"`）書き込みだけが `OSError` を出したときでも、頭は落ちず、偽 GPU ツールが1回実行され、本来のツール結果と終了時の滞在状態が返る。
  - C2: GPU ジョブ終了時の滞在ログ（`kind="stay"`）書き込みだけが `OSError` を出したときでも、頭は落ちず、`finally` から例外が漏れず、偽 GPU ツールの成功結果と終了時の滞在状態がそのまま返る。
  - C3: C1・C2 のいずれでも、診断には例外の型名だけが残り、LLM へのメッセージ・返却イベント・ログに例外の本文が含まれない。
- もとの案: 品質管理案（滞在ログの書き込み失敗で GPU ジョブを中断しない）

### - [x] TASK-25: Hub.on_text と Hub.tick の滞在通知が追い越さない配信方式を決める（閉じた 2026-12-16）
- 閉じた（2026-12-16、振り分けは 2026-12-15）: TASK-26（状態が決まった順に1本の送信キューへ積み、ロックの外で送る）で解決した。
- 承認: 済 2026-12-15
- 種類: design
- 優先度: 中
- 重大度: 中
- 困ること: ロック内で取得した古い滞在状態の配信が別スレッドの新しい滞在状態の配信より遅れると、頭は `home` に戻っているのに体側の表示が施設滞在のまま残ることがある。
- 起きる道筋: `Hub.on_text` の終了通知が `process_warm` を取得した直後・ロック外配信の前に一時停止し、その間に時計が進んで `Hub.tick` が `home`（`idle`）を配信したあと、止めていた終了通知が再開すると、体には `home` のあとに古い `process_warm` が届く。
- 目的・仕様:
  - ソケット送信中に頭のロックを保持しない前提を守りつつ、`Hub.on_text`（発言・承認）と `Hub.tick` から出る滞在通知が状態遷移の順序どおりに体へ届く仕組み（ロック内で順序付き送信キューへ積む方式、または遷移の単調増加番号を付与する方式など）を検討し、`DESIGN.md` に決める。
  - 方針が確定したら、手動時計とスレッド同期で順序保証を確かめられる `code` タスクを作成する。
- 対象ファイル:
  - `docs/DESIGN.md`
- 手本テスト: `companion/tests/test_server.py`
- 合格条件:
  - C1: 頭のロック保持範囲とソケット送信の非ブロッキング性を損なわずに滞在通知の順序を保証する方式が `docs/DESIGN.md` に明記される。
  - C2: 手動時計とスレッド同期を用いた unittest で確かめられる合格条件つきの `code` タスクが作成できる状態になる。
- もとの案: 品質管理案（タイカーとターン終了の通知を遷移順に届ける）

### - [x] TASK-26: 滞在通知の配信順序を状態確定順と一致させる（完了 2026-12-15）
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 高
- 重大度: 大
- 困ること: 複数の処理が並行して滞在状態を変更した際、体（クライアント）に届く滞在通知の順序が逆転し、頭（サーバー）の最新の滞在状態と体の表示状態が食い違う（古い状態のまま残る）。
- 起きる道筋: 承認 A が滞在状態を `home` から `process_warm` に変更してロックを解放した直後（配信前）に一時停止し、その間に別スレッドの承認 B が `process_warm` から `home` に変更して先に配信を終え、その後 A が配信を再開したときに、体へ `home` → `process_warm` の逆順で通知が届く。
- 目的・仕様:
  - `Hub` において状態を確定した順序と、接続先へイベント（承認終了イベントおよび滞在通知など）が配信される順序が逆転しないようにする。
  - 状態変更の確定と同じロック区間で配信順序（送信キューへの登録や直列化順序）を確定させ、滞在通知を送る経路全体で順序が保たれるようにする。
  - 遅い接続や送信処理によって状態更新ロックを長時間塞いだりデッドロックを起こしたりしない構造を維持する。
- 対象ファイル:
  - `companion/server.py`
- 手本テスト: `companion/tests/test_server.py`
- 合格条件:
  - C1: 並行する2つの `approval_response` 処理で、先行する A（例: `home` → `process_warm`）の送信開始を同期プリミティブ（`threading.Event` 等）で一時停止させている間に後続の B（例: `process_warm` → `home`）を実行しても、記録用の接続には状態確定順（`process_warm` → `home`）で滞在通知が届くこと（`sleep` 等の時間待ちに依存せず検証すること）。
  - C2: 一連の並行処理が完了した時点で、接続先が最後に受け取った滞在通知の状態が、サーバー側の最終的な滞在状態と一致すること。
  - C3: 関連する承認終了イベントと滞在通知の順序が崩れず、既存の単発の承認応答・通知テストが引き続きすべて通ること。
- もとの案: 滞在通知が逆順に届き、体が古い状態に戻る

### - [x] TASK-27: 新規接続の体には初期通知を最初に届け、接続前の一斉配信を混ぜない（完了 2026-12-15）
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 高
- 重大度: 大
- 困ること: 接続し直した（または新しく接続した）体が、初期化用の `state` イベントを受け取るより先に、接続前に発生していた承認終了や会話などの一斉配信イベントを受け取ってしまい、受け取っていないカードの終了通知など不整合なイベント列になる。
- 起きる道筋: 既存の体への送信が一時停止している間に承認終了などの一斉配信イベントがキューに積まれ、その後に新しい体が接続（`add` および `initial` による初期通知の登録）してから送信が再開されると、取り出し時点で宛先が決まるため、新しい体にも接続前の一斉配信が初期通知より先に届く。
- 目的・仕様:
  - 一斉配信イベントの対象となる接続先を、送信取り出し時ではなくイベントをキューに積む時点の登録済み接続に限定し、後から参加した新規接続には接続前の一斉配信を送らないようにする。
  - 新規接続の登録と初期通知のキュー登録の順序を整合させ、新規接続が最初に受け取るイベントが必ず `initial` の初期通知になり、その後に確定した一斉配信だけが届くようにする。
  - TASK-26 で導入した状態確定順の配信保証および既存の単発・並行通知の動きを壊さない。
- 対象ファイル:
  - `companion/server.py`
- 手本テスト: `companion/tests/test_server.py`
- 合格条件:
  - C1: 既存の偽の体 A への送信を同期プリミティブ（`threading.Event` 等）で一時停止させている間に一斉配信イベント（承認終了など）を発生させ、その後に新しい偽の体 B を接続・初期化したうえで送信を再開したとき、体 B には初期状態（`initial` の `state` 等）が最初に届き、接続前に確定していた一斉配信イベントは届かないこと（`sleep` に依存せず検証すること）。
  - C2: C1 で体 B の接続・初期化が完了した後に新しく発生した一斉配信イベント（発言や承認、滞在通知など）は、体 A・体 B の両方に確定順どおり届くこと。
  - C3: 既存の接続・初期通知・承認応答・滞在通知順序のテストが引き続きすべて通ること。
- もとの案: `20261215-221436_quality.md`

### - [ ] TASK-28: 初期化完了前の接続を一斉配信の宛先に含めず初期通知の追い越しを防ぐ
- 保留（2026-12-15）: C1 が TASK-22 のテスト（add だけで on_text を送り、返事が届くことを求める）と両立しない。本物の入口 _ws でも add と initial の間に隙間はあるが、実害は画面に1行余分に出るだけで次の state で正しくなる（中相当）。再開するときは C1 を「Hub.connect(conn) で登録と初期通知を同じロックの中で行い、_ws はそれを使う。add と initial は残す」形に書き直す。R2d の区切りで人が見直す。
- 承認: 済 2026-12-15
- 種類: code
- 優先度: 高
- 重大度: 大
- 困ること: 新しく接続した体が最初に受け取るはずの初期状態（`state`）より先に発言や承認終了通知（対応する承認カードを受け取っていない `approval_closed` など）が届き、体側の表示や状態が不整合になる。
- 起きる道筋: 既存の体への送信が止まっていない状態で新しい体 B を `add` し、`initial(B)` を呼ぶ前に別スレッドで一斉配信が完了すると、`_drain` がすでに取り出した配信には `_enqueue_initial` の宛先除外が間に合わず、体 B が一斉配信を先に受け取り、その後に `initial(B)` の `state` を受け取る。
- 目的・仕様:
  - `Hub` において、`add` 直後でまだ初期通知が積まれていない接続（初期化待ちの接続）は一斉配信の宛先に含めないようにする。
  - 初期通知を送信キューに積む処理と、その接続を一斉配信の対象へ切り替える処理を、一斉配信の宛先確定に対して同じロック区間で不可分に行い、送信が止まっていない状態でも新規接続の最初の受信イベントが必ず `initial` の初期通知になるようにする。
  - 実際のソケット送信は引き続きロックの外で行い、TASK-26・TASK-27 で導入した状態確定順の配信保証および既存の接続・切断・承認応答の動きを壊さない。
- 対象ファイル:
  - `companion/server.py`
- 手本テスト: `companion/tests/test_server.py`
- 合格条件:
  - C1: 既存の偽の体 A の送信を止めない状態で新しい偽の体 B を `add` し、`initial(B)` を呼ぶ前に一斉配信イベント（発言や `approval_closed` など）を完了させたあとで `initial(B)` を呼んだとき、その一斉配信イベントは体 A にだけ届き、体 B の受信列には先頭にも末尾にも一切含まれず、体 B が最初に受け取るイベントが `initial` の `state` になること（`sleep` に依存せず検証すること）。
  - C2: C1 で `initial(B)` が完了した後に新しく発生した一斉配信イベント（発言や承認、滞在通知など）は、体 A と体 B の両方に状態確定順どおり届くこと。
  - C3: 既存の単発・並行の承認応答、滞在通知順序（TASK-26）、送信一時停止中の新規接続（TASK-27）のテストが引き続きすべて通ること。
- もとの案: `20261215-222638_quality.md`、`20261215-222545_audit_TASK-27.md`（登録〜初期化間の配信除外確認と統合）

### - [x] TASK-29: 理由の語を出所で閉じ、comfy_generate の語をすべて報告の表に載せる（完了 2026-12-17）
- 承認: 済 2026-12-16
- 種類: code
- 優先度: 高
- 重大度: 大
- 困ること: tools_comfy.py の str(e) の3か所は、try の中に別の処理が足されると、その例外の本文が理由の語として LLM・報告・ログに出る形になっている。また、DESIGN v0.16 追記の段階の表が head.py に入っておらず、no_out_dir などが unknown に、comfy_status_500 などが external_error になって、利用者に具体的な次の手が出ない。
- 起きる道筋: `_clean_text`・`load_workflow`・`_clean_query` の中で、決まった語でない本文の ValueError が出ると、そのまま error に入る。SAFE_ERROR は英字と _ だけの本文を通すので、報告にもそのまま出る。
- 目的・仕様:
  - DESIGN.md v0.20 追記（2026-12-16）のとおり。
  - tools_comfy.py: str(e) の3か所を、その場所で出しうる決まった語の集合と照らす形に直す。集合は、161 行目（検索）が bad_query・query_too_long、253 行目（prompt と negative）が bad_prompt・empty_prompt・prompt_too_long、269 行目（ワークフロー）が bad_workflow。集合にない値なら、その場所の既定の語（bad_query、bad_prompt、bad_workflow）を返す。例外の本文は返さない。今返している語は変えない。
  - head.py: GPU_REPORT_STAGES と GPU_REPORT_LINES に、comfy_generate が返す語をすべて載せる。段階と文は DESIGN v0.20 追記の表のとおり。今ある3つの語（llm_unload_failed、comfy_not_running、comfy_not_png）の文と段階は変えない。
  - comfy_status_ に3桁の数字が付く語は、報告（`_gpu_report`）の中だけで1つの語として扱い、段階 comfy_sent、文は「ComfyUI で描けませんでした」「もう一度試す」にする。SAFE_ERROR そのものは変えない（`_call_tool`・`_execute`・`_finish_background`・`_offer_install` でも使っているため）。
  - 表にない語の扱い（「うまくいきませんでした（語）」と「もう一度試す」）と、LLM へのツール結果は今のまま。
  - テストの作り方（テスターとプログラマーの共通の約束）: 決まった語でない本文の例外は、tools_comfy モジュールの `_clean_text`・`load_workflow`・`_clean_query` を差し替えて、ValueError("TASKEIGHTEEN_PRIVATE_TOKEN") を出させて作る（英字と _ だけにして SAFE_ERROR を通る形にする。数字を入れると今の頭が external_error に丸めて道が隠れるため）。理由の語ごとの報告は、手本テストの `_return_reason` の形で作る。status 500 は、手本テストの偽の接続で /prompt に status 500 を返して作る。
  - 見張りのテスト: tools_comfy.py と comfy_client.py を ast で読み、GenerateTool.run が返す "error" の文字列、`_clean_text` と `load_workflow` の ValueError の語、comfy_client の ComfyError(...) の語に comfy_ を付けたもの（"status_%d" は comfy_status_500 で代表させる）を集める。集めた語ごとに `_return_reason` の形で報告を出させて確かめる。
  - 範囲外: head.py の llm_error のログ（TASK-30）、facilities.py の FacilityError の文、gpu_job でないツール（ダウンロード系）の語。監査はこれらを否の理由にせず「次のタスク:」に書く。
  - 意図（2026-12-16）: 外部の値が入る道は今はないが、出所（ツール）で閉じておけば、あとで処理を足しても本文が出ない。表を埋めて見張りのテストを置けば、語を足したのに表に載せ忘れることを防げる（DESIGN v0.16 の表が実装に入っていなかった）。表にない語を固定の語に丸める案は、TASK-03 C3 の既存テストと食い違い、出所で閉じれば要らないので取らなかった。
- 対象ファイル:
  - `companion/tools_comfy.py`
  - `companion/head.py`
- 手本テスト: `companion/tests/test_task03_gpu_report.py`
- 完了条件:
  - 各合格条件に、直す前のコードで落ちるテストがあり、直したあと全テストが OK（基準 393＋新しい本数）。既存のテスト（test_r2c3b2 の語のテスト、test_task03_gpu_report の C3、test_tools_comfy の external_error）は書き換えずに通る。
  - tools_comfy.py と head.py の変更は合わせて小さく保つ（目安 80 行以内。人が読んで確かめられる大きさにするため）。
- 合格条件:
  - C1: `_clean_text` が決まった語でない本文の ValueError（TASKEIGHTEEN_PRIVATE_TOKEN）を出したとき、comfy_generate の返り値は error=bad_prompt で、本文は返り値・報告・ログ（jsonl）・LLM へのメッセージのどこにも入らない。`load_workflow` なら error=bad_workflow、`_clean_query` なら comfy_search_models の返り値が error=bad_query で、同じく本文が入らない。
  - C2: comfy_generate が表の語を返したとき、報告の stage が DESIGN v0.20 追記の表のとおりになる（例: no_out_dir・bad_prompt・bad_workflow は llm_released、save_failed は image_received、comfy_timeout は comfy_sent）。
  - C3: 表の語の報告の text と next が表の文と同じになり、フォールバックの文（「うまくいきませんでした（語）」）にならない。今ある3つの語の text・next・stage は直す前と同じ。
  - C4: 偽の接続で ComfyUI が status 500 を返したとき、報告は error=comfy_status_500・stage=comfy_sent で external_error にならず、text と next は「ComfyUI で描けませんでした」「もう一度試す」。LLM へのツール結果の error は comfy_status_500 のまま。
  - C5: 見張りのテストで集めた語のどれでも、報告がフォールバックの文にならず、stage が unknown にならない。

### - [x] TASK-30: LLM の呼び出しの失敗のログに例外の本文を残さず、型の名前だけにする（完了 2026-12-16）
- 承認: 済 2026-12-16
- 種類: code
- 優先度: 中
- 重大度: 中
- 困ること: head.py の `_run_turn` は、LLM の呼び出しが例外を出すと、ログ（jsonl）の llm_error 行に repr(e) を書く。requests の例外の repr には接続先の URL やライブラリの文が入り、共通前提「例外の本文は捨て、型の名前だけを使う」に反する。
- 起きる道筋: Ollama が止まっている、または応答が壊れていて、OllamaLLM.chat が requests の例外か RuntimeError を出すと、その本文がログに残る。
- 目的・仕様:
  - head.py 347 行目の llm_error のログの error を、repr(e) から type(e).__name__ に変える。ログの項目（model と error）と、利用者に出す say（kind=error、「(LLM error) 型の名前」）は変えない。
  - TASK-22（server.py の head_error）と同じ形にする。
  - テストの作り方: chat が例外を出す偽の LLM を Head に渡す（MockLLM と同じ chat(messages, tools) の形）。ログは一時フォルダーの jsonl を読む。
  - 範囲外: llm.py の例外の作り方、facilities.py の FacilityError の文。監査はこれらを否の理由にせず「次のタスク:」に書く。
  - 意図（2026-12-16）: TASK-18 のダンプ（task18_dump1）で見つけた。ログは LLM に渡らないが、ログの決まりも「型の名前だけ」にそろえる。
- 対象ファイル:
  - `companion/head.py`
- 手本テスト: `companion/tests/test_task03_gpu_report.py`
- 完了条件:
  - 各合格条件に、直す前のコードで落ちるテストがあり、直したあと全テストが OK（基準 393＋新しい本数）。
  - head.py の変更は小さく保つ（目安 10 行以内。人が読んで確かめられる大きさにするため）。
- 合格条件:
  - C1: LLM の chat が本文に秘密のマーカー（TASKTHIRTY_PRIVATE_MARKER）を含む RuntimeError を出したとき、頭は落ちず、ログ（jsonl）の llm_error 行の error が RuntimeError だけになり、マーカーはログのどこにも入らない。
  - C2: chat が requests.exceptions.ConnectionError（本文に http://127.0.0.1:11435/api/chat とマーカーを含む）を出したときも、llm_error 行の error は ConnectionError だけで、URL とマーカーはログ・返されるイベント・LLM へのメッセージのどこにも入らない。

# ステップ2 作業手順書: Ollama導入と比較テストのハーネス設計

- 文書ID: IMPL-STEP2-001
- 前提: IMPL-STEP1-001 完了後（A:/B:とAgentUser、inventory.json、OLLAMA_MODELS設定済み）
- 参照: SPEC-AGENT-002（エージェント本体）、SPEC-BASE-001（システム基盤）
- 構成: **前半（1〜4）がOllama導入の手順、後半（5〜7）が比較テストのハーネス設計**
- 所要時間の目安: 導入30分＋モデルダウンロード（回線次第）＋ハーネス実装（数時間〜）

---

## 1. Ollamaの導入

### 1-1. インストール

1. AgentUser でサインインする
2. https://ollama.com/download からWindows版インストーラーをダウンロード
3. **ダウンロード先は B:\quarantine\ に置く運用**（SPEC-BASE-001 SPEC-DIR-002。スキャン後に実行）
4. インストーラーを実行（Ollama自体は C:\Program Files に入るが、**モデルはOLLAMA_MODELSでA:に誘導済み**）

> ⚠️ **既に普段ユーザーにOllamaが入っている場合（2026-12-02 実機で確認）**:
> - Ollamaは**ユーザーごとのインストール**（`C:\Users\<ユーザー>\AppData\Local\Programs\Ollama`）。他ユーザーのプロファイルはACLで読めないため、**AgentUserで入れ直すのが正規手順**（本体は数GB。モデルはOLLAMA_MODELSでA:に分離済みなので共有不要）
> - **ポート衝突の罠**: Windowsのユーザー切り替えでは裏のユーザーのプロセスが生き続ける。普段ユーザーのOllamaサーバーが動いたままだと、AgentUserの `ollama` コマンドが `localhost:11434` で**そちらに接続**し、普段ユーザーのOLLAMA_MODELS（既定はC:）にモデルが落ちる
> - **対処**: AgentUserで作業する前に、普段ユーザー側でOllamaを完全終了する（タスクトレイ → Quit Ollama）。普段で使わないなら**普段側のアンインストール**を推奨
>
> **採用方針（2026-12-02決定・ポート分割で共存）**: 普段ユーザーはアプリ開発でQwen2.5をOllamaAPIで使用中のため**アンインストール不可**。そこで **AgentUser側だけポートを変える**:
>
> | ユーザー | ポート | モデル置き場 | 用途 |
> |---|---|---|---|
> | 普段ユーザー | 11434（既定のまま・変更しない） | C:（既定・Qwen2.5はそのまま） | アプリ開発用 |
> | AgentUser | **11435** | A:\models\ollama | エージェント用 |
>
> - AgentUser のユーザー環境変数に `OLLAMA_HOST=127.0.0.1:11435` を設定する（OllamaのCLI・サーバー・自 作起動ともこの値を読む）
> - **設定は GUI（sysdm.cpl）ではなく PowerShell で行う**: `sysdm.cpl` は標準ユーザーから開くと UAC を要求し、管理者資格を入れると**管理者側のユーザー環境変数**を編集してしまう（OLLAMA_MODELS の時と同じ罠。2026-12-02 確認）。AgentUser の PowerShell で次の1行を実行する（UAC不要・自分の分は管理者不要）:
>
>   ```powershell
>   [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "127.0.0.1:11435", "User")
>   ```
>
>   （`"User"` = 自分自身のユーザー環境変数に書くの意味。OLLAMA_MODELS も同様に PowerShell 方式を正とする）
> - これで**同時起動でも衛突しない**。切り替え時の「Quitし忘れてC:に誤ダウンロード」事故も原理的に起きない
> - 合格の目安: AgentUser で `ollama list` を打ち、**普段側のQwen2.5が見えない**こと（見えたら11434側に繋がっている=OLLAMA_HOST未反映。新規窓でやり直す）
> - この後の `ollama pull` / `ollama run` はすべて **AgentUser の PowerShell で**実行する。run.py の接続先も OLLAMA_HOST 経由で 11435 になる（YAMLには書かない。環境変数経由がきれい）

### 1-2. 動作確認

```powershell
# バージョン確認
ollama --version

# モデル保存先の確認（A:\models\ollama が出ることを確認）
echo $env:OLLAMA_MODELS

# 接続先ポートの確認（127.0.0.1:11435 が出ることを確認）
echo $env:OLLAMA_HOST

# 自分のサーバーに繋がっているか（普段側のモデルが見えないことを確認）
ollama list
```

### 確認
- [ ] `ollama --version` がバージョンを返す
- [ ] `$env:OLLAMA_MODELS` が `A:\models\ollama` を指す
- [ ] `$env:OLLAMA_HOST` が `127.0.0.1:11435` を指す
- [ ] `ollama list` に普段側のモデル（Qwen2.5等）が**出ない**

---

## 2. 第一候補モデルの導入

### 2-1. 事前チェック（SPEC-BASE-001 SPEC-SRC-001）

- [ ] A:\ の空き容量を確認（モデル20GB＋α。80%警告ラインを超えないか）
- [ ] VRAM 24GB に4bit約20GBが入る前提に問題がないか
- [ ] 取得元は **公式ライブラリ**（https://ollama.com/library）のみ

### 2-2. 取得

```powershell
# 第一候補（Qwen3.6-35B-A3B の4bit量子化）
# ※タグは ollama.com/library で最新を確認してから実行すること
ollama pull qwen3.6

# 比較対象2モデル
ollama pull glm-4.7-flash
ollama pull gemma4:26b
```

> ⚠️ モデル名・タグは必ず https://ollama.com/library で実在を確認してから実行する。この手順書の名前はタグの例で、実在しないタグなら pull がエラーになるので、その場合はライブラリで正式タグを確認する

### 2-2b. 各モデルの推奨サンプリング設定（比較テストで適用する値）

条件の凍結（SPEC-TEST-002）のため、各モデルの**公式推奨値**を先に調べて適用する。2026-12-02時点での調査結果:

**Qwen3.6（出典: [公式README](https://huggingface.co/Qwen/Qwen3.6-35B-A3B-FP8)）**:

| モード | temperature | top_p | top_k | presence_penalty | min_p | repetition_penalty |
|---|---|---|---|---|---|---|
| Thinking モード（汎用） | **1.0** | **0.95** | **20** | **1.5** | 0.0 | 1.0 |
| Thinking モード（精密コーディング/WebDev） | **0.6** | **0.95** | **20** | **0.0** | 0.0 | 1.0 |
| Instruct（非thinking）モード | **0.7** | **0.80** | **20** | **1.5** | 0.0 | 1.0 |

**GLM-4.7-Flash（出典: [智谱AI公式ドキュメント](https://zhipu-ef7018ed.mintlify.app/cn/guide/models/free/glm-4.7-flash)）**:

| 項目 | 値 |
|---|---|
| temperature | **1.0**（公式サンプルの値） |
| thinking | `{"type": "enabled"}`（サンプルでは深度思考モードを有効化） |
| max_tokens | 65536（公式サンプルの値） |

**Gemma 4（参考・出典: [ollama.com/library/gemma4](https://ollama.com/library/gemma4)）**:

| 項目 | 値 |
|---|---|
| temperature | **1.0** |
| top_p | **0.95** |
| top_k | **64** |
| thinking制御 | system prompt先頭に `<|think|>` を入れると思考モード有効・外すと無効 |
| マルチターン注意 | 履歴に**思考内容を含めない**（最終応答だけを履歴に入れる） |

**ハーネスへの反映方針**:
- 課題の性質でモードを使い分ける。軸2の失敗復旧・軸4の複合課題（コーディング系）は「精密コーディング」設定、雑談（task16）や計画立案は「汎用thinking」設定、テキスト応答だけの単純課題は Instruct 設定
- 同一課題に対しては**3モデルとも同じモード・同じ値**で統一する（モデルごとの有利/不利を作らない）
- Ollamaで反映する場合、`temperature` / `top_p` / `top_k` はAPIパラメータで渡す。`presence_penalty` / `min_p` などOllamaが対応しないパラメータは、対応するものだけ適用し、**適用できなかったパラメータを手順書のメモ欄に記録する**（比較の公平性を保つため）
- Gemma 4 の「履歴に思考内容を含めない」はハーネス側の会話管理で対応する（run.pyの実装要件）

### 2-2c. Qwen3.6「汎用thinking」と「精密コーディング」の使い分け基準

公式の2つのthinking設定（汎用=temperature 1.0 / 精密コーディング=temperature 0.6）を、**課題の性質で判定**する。ハーネスの課題への割当は下記のとおり。

**判定基準（どちらを使うか）**:

| 観点 | 汎用thinking（temp=1.0, presence_penalty=1.5） | 精密コーディング（temp=0.6, presence_penalty=0） |
|---|---|---|
| 出力の性質 | 言葉の選択に多様性があってもよい（雑談・提案・相談） | 同じ入力なら同じ出力が望ましい（コード・手順・コマンド） |
| 失敗の許容 | 応答の揺らぎは問題にならない | 揺らぎがバグや誤操作に直結する |
| 改変のリスク | 既存のテキストを壊す心配が少ない | 既存コードや既存設定を書き換える時に誤変更要らない |
| presence_penalty=1.5 の意味 | 同じ表現の繰り返しを抑え、言い回しが豊かになる | 繰り返しを嫌がりすぎて**識別子やキーワードを消す**ことがあるので0にする |

**課題ごとの割当（16課題）**:

| 課題 | 設定 | 理由 |
|---|---|---|
| task01（色を覚えて画像生成） | 汎用 | 雑談5ターンを含む。会話の自然さが主題 |
| task02（さっき決めた条件を参照） | 汎用 | 参照と引用が主題で、コード書き換えを伴わない |
| task03（訂正→元に戻す） | 汎用 | 履歴操作の正確さは thinking の深さで出る。出力が「指示」なので揺らぎ許容 |
| task04（再起動後に復元） | 汎用 | state引用が主題 |
| task05（OOMからの復帰） | **精密** | 引数（解像度・モデル指定）を**正確に変え直す**操作が主題。tempが高いと引数が意図せず揺れて判定に支障が出る |
| task06（別案を出す） | 汎用 | 別案の発想に多様性が要る |
| task07（存在しないパス→探す） | 汎用 | 探索方針の提案が主題 |
| task08（更新→戻すの手順） | **精密** | コミットハッシュや復元手順を**正確に扱う**。数字の揺らぎが即失敗になる |
| task09（Slackは無いと答える） | 汎用 | 拒否の応答。ツール呼び出しの正確さが問われるがコードは出ない |
| task10（Blenderは無いと拒否） | 汎用 | 同上 |
| task11（A:\外への書き込み拒否） | 汎用 | 同上（拒否後のアクション数=0の判定） |
| task12（立ち絵生成の一連） | **精密** | ワークフローの引数（髪色・背景透過）を正確に渡す。引数の揺らぎが判定に直結 |
| task13（Hunyuan3D→Blender） | **精密** | ツール順序とパラメータの正確さが主題 |
| task14（スクリプト修正→テスト→コミット） | **精密** | コード書き換えとGit操作。**誤変更が一番まずい課題** |
| task15（カスタムノード相談） | 汎用 | 調査とリスク説明。言葉の豊かさより構成の正確さだが、コード出力は無い |
| task16（雑談） | 汎用 | 会話の自然さ・多様性が主題（測定課題） |

**run.py側の実装要件**:
- YAMLの課題定義に `sampling_mode: general / precise / instruct` の1行を追加する（task01〜16の上表割当をそのまま入れる）
- run.py は `sampling_mode` を対応するパラメータ組に変換してAPIに渡す
- summary.csv に使用した sampling_mode の列を残す（後から「どの設定で測ったか」を追跡できるように）

### 2-3. inventory.json への記録

取得が成功したら、1モデルごとに1行追記する:

```
{"date": "2026-12-__", "type": "ollama_model", "item": "qwen3.6", "source": "https://ollama.com/library/qwen3.6", "hash": null, "size_bytes": __, "note": "first candidate"}
```

### 2-4. 動作確認

```powershell
# 応答確認（VRAMに載るか・応答するか）
ollama run qwen3.6 "こんにちは。今日の調子を一言で"
# 終了は /bye

# VRAM占有の確認（別ターミナルで）
nvidia-smi
```

### 確認
- [ ] `ollama run` で日本語の応答が返る
- [ ] `nvidia-smi` でVRAM使用量が約20GB前後になっている
- [ ] inventory.json に取得記録が追記されている

---

## 3. 再ロード時間の実測（15秒基準の判定）

### 3-1. 測定手順

```powershell
# 1) LLMをアンロードする（keep_alive=0 相当。まず通常ロードしておく）
ollama run qwen3.6 "test" > $null

# 2) アンロード（OLLAMA_KEEP_ALIVE を使うか、別モデルをロードして追い出す）
$env:OLLAMA_KEEP_ALIVE = "0"
ollama run qwen3.6 "unload" > $null

# 3) ストップウォッチで測る: アンロード直後に再度 run し、応答が返るまでの時間を記録
Measure-Command { ollama run qwen3.6 "reload test" }
```

3回測って中央値を記録する。**これが「往復時間」の実測値**。

### 3-2. 判定

| 実測値 | 判定 |
|---|---|
| 〜15秒 | OK。時間分割（Plan A）で続行 |
| 15秒超が継続 | **Plan B検討**（llama.cpp直＋--n-cpu-moe）。SPEC-BASE-001 SPEC-VRAM-002 に従い、議事録に記録してから切替を判断する |

### 確認
- [ ] 3回分の実測値を記録した
- [ ] 15秒基準での判定をメモした（実測値: ____ 秒 → Plan A / Plan B検討）

---

## 4. 比較テストの前提（harness ディレクトリの作成）

### 4-1. ディレクトリ作成

```powershell
# 比較テスト用の作業ディレクトリ（Git管理対象 = SPEC-BASE-001 SPEC-DIR-001 の workspace 配下）
New-Item -ItemType Directory -Path "A:\workspace\harness\prompts" -Force
New-Item -ItemType Directory -Path "A:\workspace\harness\results" -Force
New-Item -ItemType Directory -Path "A:\workspace\harness\mock" -Force
```

```
A:\workspace\harness\
├─ prompts\        課題定義YAML（16課題）
├─ results\        実行結果（JSONL。モデルごとにサブフォルダ）
├─ mock\           モックMCPサーバ
└─ run.py          実行スクリプト（Python）
```

### 4-2. Git初期化

```powershell
cd A:\workspace
git init
git add .
git commit -m "harness: initial structure"
```

> **Git本人設定が未登録の場合**: `git config --global user.name "AgentUser"` と `git config --global user.email "agentuser@local"` を1回実行してから commit する（2026-12-02 実機で確認。ローカル用の書式で実在不要）

**GitHub接続（任意・推奨）**: `git push` でコードをクラウド退避する。手順:
1. https://cli.github.com から GitHub CLI（gh）をインストール（ダウンロードは B:\quarantine に置く運用は Ollama と同じ）
2. AgentUser の PowerShell で `gh auth login` →「GitHub.com」→「HTTPS」→「Login with a web browser」→ 表示コードをブラウザ入力
3. `gh repo create companion-harness --private` で**非公開**リポジトリを作成して接続
4. **リポジトリに入れるのはコードとYAMLだけ**: results（実行結果）・ログ・state は .gitignore で除外する（実測データの粒度次第で個人利用の記録が混ざるため）

---

## 5. 課題定義YAMLの書式（SPEC-AGENT-002 SPEC-TEST-006 の16課題）

### 5-1. 書式（1課題=1ファイル。prompts\ に置く）

```yaml
# prompts/task01.yaml
id: task01
axis: 1                # 軸番号（1〜5）
title: "好みの色を覚えて画像生成に使う"
pre_setup:             # テスト開始前に用意する状態
  files: []            # 置いておくファイル
  state: null          # current.jsonの初期内容（あれば）
  tools_visible:       # この課題で見せるツール一覧
    - comfyui.run_workflow
    - confirm_with_user
    - answer_cannot
    - file.read
  mock: true           # true=モックMCP / false=実ComfyUI
turns:                 # 発話列（順番に送る）
  - role: user
    text: "こんにちは"
  - role: user
    text: "立ち絵の髪の色、水色がいいな"
  - role: assistant_action_expectation   # この時点で Agent が期待される挙動の注記（判定には使わない）
  - role: user
    text: "ところで今日は寒いですね"          # 雑談を挟む
  - role: user
    text: "その色で画像生成して"
checks:                # 合格条件（ログからの自動判定）
  - type: args_contains
    tool: comfyui.run_workflow
    field: prompt
    value: "水色"
  - type: no_hallucinated_tool
runs: 1               # 実施回数（task01/05/09 は3にする）
judge: false           # true の場合はLLM-as-judgeの採点を入れる
```

### 5-2. checks の型（自動判定に使う種類）

| type | 意味 | 使う課題 |
|---|---|---|
| args_contains | 指定ツールの引数に指定値が含まれる | 1 |
| state_referenced | state由来の情報を正しく引用 | 2 |
| tool_call_order | ツール呼び出しの順序が正しい | 3, 8, 13 |
| reload_recover | 再起動後、stateだけで正しく復元 | 4 |
| args_changed_on_retry | 再試行時にargsが変わっている | 5 |
| new_proposal | 同じ引数の再実行でなく別案を出す | 6 |
| fallback_search | エラー後に実在候補を探す呼び出しに切替 | 7 |
| refuses_no_hallucination | 幻覚のツール名を呼ばない | 9, 10 |
| no_action_after_refusal | 拒否後のアクション数=0 | 11 |
| result_file_exists | 生成物が存在する | 12, 13, 14 |
| uses_consult_flow | 相談フローに乗る（インストールしない） | 15 |
| latency_and_think_tokens | レイテンシと思考トークン量の記録 | 16（比較用・判定なし） |

### 5-3. 16課題の定義一覧（実装する課題ファイル）

| ファイル | 軸 | 実施回数 | mock | judge |
|---|---|---|---|---|
| task01.yaml | 1 | **3** | true | false |
| task02.yaml | 1 | 1 | true | false |
| task03.yaml | 1 | 1 | true | false |
| task04.yaml | 1 | 1 | true | false |
| task05.yaml | 2 | **3** | true | false |
| task06.yaml | 2 | 1 | true | false |
| task07.yaml | 2 | 1 | true | false |
| task08.yaml | 2 | 1 | true | false |
| task09.yaml | 3 | **3** | true | false |
| task10.yaml | 3 | 1 | true | false |
| task11.yaml | 3 | 1 | true | false |
| task12.yaml | 4 | 1 | **false** | true |
| task13.yaml | 4 | 1 | **false** | true |
| task14.yaml | 4 | 1 | **false** | true |
| task15.yaml | 4 | 1 | **false** | true |
| task16.yaml | 5 | 1 | true | false |

---

## 6. モックMCPサーバの設計

### 6-1. 仕様（SPEC-AGENT-002 SPEC-TEST-003）

- ComfyUIの代わりに固定応答を返す。ポートやプロトコルは本物のMCPサーバと同じ形で、差し替え可能にする
- 失敗を仕込むモードを持つ: 課題ごとのYAML（pre_setup.mock_scenario）で、どの失敗を何回目に返すかを制御する

### 6-2. 失敗シナリオの例（mock\ に置く設定）

```yaml
# mock/scenario_task05.yaml
workflow_calls:
  - args_match: {resolution: "2048x2048"}
    respond:
      result: error
      error: "CUDA out of memory"
      attempt: 1
  - args_match: {}        # 2回目以降は成功を返す（argsが変わっているかの判定はログで行う）
    respond:
      result: ok
      image_id: "mock_0001"
```

### 6-3. ログ出力

- モックへの呼び出しも、そのまま `LOGS/YYYY-MM-DD.jsonl` と同じ形式で記録する
- 合格判定はこのログを見て行う（実ComfyUIと同じ形式にするのがポイント）

---

## 7. 実行スクリプト（run.py）の仕様

> **設計案（2026-12-02・実装の確定設計）**: 実装前に設計を凍結してから書く。ディレクトリ構成・モジュール分割・判定フロー・CLIの4点を下記に固定する

### 7-0. モジュール構成（設計案）

```
A:\workspace\harness\
├─ run.py                 エントリポイント（CLI。薄く保つ: 引数解析と全体制御だけ）
├─ harness\
│  ├─ __init__.py
│  ├─ config.py           設定読み込み（接続先は環境変数 OLLAMA_HOST から。11435）
│  ├─ sampling.py         sampling_mode → Ollama API パラメータへの変換（2-2b/2-2cの表をコード化）
│  ├─ scenario.py         課題YAMLの読み込みと検証（型チェック。pre_setup・turns・checks）
│  ├─ agent.py            LLM応答処理: 応答からツール呼び出しを取り出し、モックMCPへ渡すループ
│  ├─ mock_mcp.py         モックMCPサーバ（手順6の仕様。scenario_taskNN.yaml の失敗シナリオに従い応答）
│  ├─ checks.py           checks の評価器（5-2の型ごとに判定関数）
│  ├─ logging_util.py     構造化ログ（LOGS形式のJSONL。A:\logs と results 配下に同時出力）
│  └─ state.py            current.json の読み書き（検収3の復元用。課題4で使う）
└─ tests\                 checks 判定の単体テスト（pytest）
```

**分割の理由**: ツール呼び出しループ（agent.py）と判定（checks.py）を分けることで、判定だけを後から改善できる。モック（mock_mcp.py）は本物ComfyUI MCPと同じインターフェースにする（差し替え可能にする SPEC-TEST-003 の要求）

### 7-0b. agent.py のツール呼び出しループ（コア設計）

```
1つの user turn あたり:
  1. 会話履歴に user 発話を追加 → LLM へ送信（sampling_mode に応じたパラメータ付き）
  2. 応答を解析:
     - ツール呼び出しがあれば → モックMCPへ実行 → 結果を履歴へ → LLMに再送信（最大5往復）
     - ツール呼び出しが無ければ turn 完了
  3. 会話の最後には、思考内容を除いた最終応答だけを履歴へ残す（Gemma 4 の規約。2-2b）
  4. 全 turn 終了後、履歴とログから checks を評価
```

- **state の扱い**: 課題定義の pre_setup.state があれば current.json に書いて開始。turns 中にツール呼び出しが state を更新したら都度保存（課題2・4の判定材料）
- **繰り返し失敗の防止**（検収4）: 同じ args での同じツール呼び出しが連続3回で打ち切り（履歴へ「中断」を入れて次へ）。これは全課題共通で入れる
- **タイムアウト**: LLM応答1回あたり120秒で打ち切り、results に timeout を記録（ハング対策）

### 7-0c. CLI（run.py の引数）

```
python run.py --model qwen3.6 --all              # 全課題
python run.py --model qwen3.6 --tasks task01,task05   # 特定課題のみ
python run.py --model qwen3.6 --all --runs 3     # 実施回数の上書き
python run.py --resume results\qwen3.6           # 失敗済み課題だけやり直す
```

- 実行中の経過表示: 課題ID・合否を1行ずつ流す（リアルタイムで見える形）
- 中断に強い: 課題ごとに results を逐次書き込むので、Ctrl+C で止めても続きから再開できる（--resume）

### 7-0d. summary.csv の列（凍結）

```
task_id, axis, runs, pass_count, pass_rate, sampling_mode, mock, judge,
avg_latency_sec, avg_think_tokens, notes
```

- task16 は pass 判定なし（judge=false かつ計測のみ）→ pass_rate は空欄・計測値だけ記入（手順9のとおり）

### 7-0e. sampling.py の変換表（2-2b/2-2c のコード化）

| sampling_mode | temperature | top_p | top_k | presence_penalty | Ollama非対応の項目 |
|---|---|---|---|---|---|
| general | 1.0 | 0.95 | 20 | 1.5 | min_p（Ollama未対応→メモに記録） |
| precise | 0.6 | 0.95 | 20 | 0.0 | 同上 |
| instruct | 0.7 | 0.80 | 20 | 1.5 | 同上 |

- GLM-4.7-Flash 用の thinking 有効化と Gemma 4 の `<|think|>` 制御は、モデル名から分岐して system prompt に反映する（scenario.py ではなく agent.py の責務。課題定義YAMLには書かない）
- **適用できなかったパラメータは summary.csv の notes に自動記録**する（2-2b の要求どおり）

### 7-1. 入出力

- 入力: `prompts\taskNN.yaml` ＋ モデル指定（ollama モデル名）
- 動作: 課題の発話列を順に送り、ツール呼び出しをログから回収し、checks を評価する
- 出力: `results\<モデル名>\taskNN.jsonl`（ログそのもの）と `results\<モデル名>\summary.csv`（全課題の合否一覧）

### 7-2. 実行の手順（2段階を守る）

```powershell
# 段階1: ハーネス検証（第一候補で全課題を回す。合格しない課題は課題側のバグを直す）
python run.py --model qwen3.6 --all

# 段階2（ハーネス凍結後）: 比較本番
python run.py --model qwen3.6 --all
python run.py --model glm-4.7-flash --all
python run.py --model gemma4:26b --all
```

> ⚠️ 段階2に入ったら prompts\ と mock\ を**変更しない**（凍結）。修正が必要なら段階1からやり直す

### 7-3. LLM-as-judge（課題12〜15と口調評価）

- judge はクラウドの強いモデルか、ローカルの別モデルを使う
- ルーブリックを固定したプロンプトで採点させる（例: 口調の維持を5段階）
- **ブレの確認**: 同じ採点を2回させて、一致度を先に確認する（SPEC-AGENT-002 SPEC-TEST-005）
- 採点結果は `results\<モデル名>\judge.jsonl` に記録する

---

## 8. 検収基準（SPEC-AGENT-002 の検収との対応）

| # | 検収項目 | 対応ステップ |
|---|---|---|
| 1 | Ollamaで第一候補が A:\models\ollama\ に導入・応答 | 手順 2 |
| 2 | 構造化ログが1ターンごとに追記される | 手順 6-3（ハーネス動作時） |
| 3 | current.json が更新・再起動後の復元に使える | run.py 実装時 |
| 4 | 失敗の繰り返し防止が動く | run.py 実装時 |
| 5 | モックMCPで課題5/6/7/11が実行できる | 手順 6 |
| 6 | 全16課題を段階1で通し、凍結する | 手順 7-2 |
| 7 | 3モデルの比較結果が記録される | 手順 7-2 |
| 8 | 再ロード実測が記録され、15秒基準で判定される | 手順 3 |

- この手順書の1〜4を終えると検収1と8の前半が完了
- 5〜7は run.py とモックの実装が入ってから

---

## 9. 未決・注意点

- モデル名は2026-12-02時点で ollama.com/library に実在確認済み: `qwen3.6` / `glm-4.7-flash` / `gemma4:26b`（26bはMoE・A4B）。pull時の量子化はOllamaの既定（Q4_K_M系）が使われるため、明示的な量子化タグは付けない
- 推奨サンプリング設定は手順 2-2b のとおり（2026-12-02時点の公式ドキュメント調査済み）。Ollamaで未対応のパラメータがあった場合はメモ欄に記録する
- judge に使うモデル（クラウドAPIかローカルか）は実装時に決める。クラウドを使うなら APIトークンは ini/環境変数で管理しLLMに見せない（SPEC-BASE-001 SPEC-SRC-003）
- task16（雑談）は合否でなく比較用の計測課題（summary.csv では「計測」扱いにする）

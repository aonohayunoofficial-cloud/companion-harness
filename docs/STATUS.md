# STATUS - デスクトップAIコンパニオン

- 最終更新: 2026-12-07（R1 の途中）
- 現在の段階: R1 頭の骨格（進行中）
- コミット: e93c246（HANDOFF を docs\ に追加）の次のコミット「R1a」で、下の「済んだこと」の 3〜10 を入れた

## 次のチャットへ

- 読む順番: docs\HANDOFF-20261207_R0完了.md→ DESIGN.md v0.2 → この STATUS.md → SPEC-AGENT-002 v2.0
- やりとりの決まりは HANDOFF §0 のとおり。追加: クリップボード方式では「文書ブロックをコピーしたら、PowerShell には貼らずに go だけ入力」と案内する
- テストの実行: `python -m unittest discover -s A:\workspace\companion\tests -p "test_*.py"`（先に `$env:PYTHONDONTWRITEBYTECODE = '1'`）。25本 OK が今の基準

## 済んだこと

1. R0 保全（8fea13d、GitHub 同期済み）
2. D4: 門の対応表 `companion\config\paths.yaml`（17行）。17か所すべて存在し、リンク（reparse）でないことを確認済み
3. `docs\STATUS.md`（このファイル）
4. SPEC-AGENT-002 v2.0: `docs\specs\SPEC-AGENT-002_v2.0_エージェント本体仕様書.md`（403行。§1〜§7 は v1.0 から自動で写し、一致を確認済み）
5. v1.0 を `docs\archive\SPEC-AGENT-002_v1.0_エージェント本体仕様書.md` に git mv（ステージ済み）
6. `companion\config\models.yaml`: active は glm-4.7-flash。Ollama 11435 に3モデルあることを確認済み（実際の名前: gemma4:26b、glm-4.7-flash:latest、qwen3.6:latest）
7. `companion\gate.py`: 門。判定だけを行い、ツールの実行もファイルの書き込みもしない
8. `companion\store.py`: 一時ファイルからの置き換え、JSONL の追記、approvals.json
9. `companion\turn.py`: 毎ターンの並び順、思考の除去
10. テスト: `tests\test_gate.py`（17本）と `tests\test_core.py`（8本）、合計25本 OK。ジャンクションのテスト（G6、検収#3）も通過。本物の A:\state と A:\logs には触れていない

## 12-07 の決定

- R1 から R6 の順番と区切り方: DESIGN §6 のとおり
- 司令塔モデル: R1 と R2 の既定は glm-4.7-flash。開発中の待ち時間を短くするためで、司令塔を決めたわけではない（仕様の第一候補は Qwen 系のまま）。確定は R3
- R3 で比べるもの: qwen4:35b-a3b を4本目に加える。qwen3.6 は思考 off にして測り直す
- テスト: 門、状態、ログは LLM を呼ばないモックで通す。R1 の完了判定は「モックでテストが通る」と「実モデルで say イベントが返る」の2本
- D2: B:\outputs\ は L0。B:\comfy-output\ は読み取りのみ（R4 で6枚を移したら表から消す）。ComfyUI の起動オプションの変更は R4
- 門のレベル: SPEC-BASE-001 SEC-010 に合わせる。WORKSPACE、SCRIPTS、SETUP、VOICES、MEMORY、OUTPUTS は L0。TOOLS、REFAUDIO、MODELS_OLLAMA、COMFYUI_HOME、MODELS_COMFYUI、QUARANTINE は L1。削除は最低 L1

## 実装で決めたこと（SPEC-AGENT-002 §15 に書き足し待ち）

- ツール宣言に path_args を足した（引数名ごとに read、write、delete）。門はこの宣言でパスを調べる
- 表にない場所は、読むだけでも拒否する（SPEC-SEC-002）。絶対パスでなければ拒否する
- 宣言の writes にない場所への書き込みは拒否する（undeclared_write_target）
- ツールのレベルと場所のレベルが違うときは、高いほうを使う
- L2 に上げる条件: 同じツール名の失敗が3回続いたとき（引数は区別しない）。成功したら数え直し
- 引数ハッシュは sha1 の先頭12桁（v1.0 の例は4桁だが、衝突しやすいため）
- 無条件拒否の入口: 指示の出どころが user と head 以外なら拒否する。requests_token と quarantine_flagged の印があれば拒否する。具体的な検出方法は R2 以降
- 毎ターンの並び: 固定部（system、profile、project を1つの system メッセージにまとめる）→ 履歴 → 最後の user メッセージ（先頭に current.json と直近の失敗を付ける）。可変部は履歴には残さない
- タイムアウトは L1 だけ。L2 は返事があるまで待つ。秒数は未決
- 壊れた JSON は上書きせず、エラーで止める

## 実機で確かめたこと

- A:\ の空きは 370.3GB（使用率 22.4%）。Ollama は 0.40.21
- `A:\state\current.json` の今の中身は `{"repo": "A:\\workspace"}` の1項目だけ。誰が書いたかは未確認。頭が書き始める前に、扱い（残すか、項目を足すか）を決める

## R3 のメモ（Qwen4-35B-A3B、2026-12-04 公開）

- Ollama 公式は qwen4:35b-a3b（36〜37GB）。20.5B の engram（語のつながりの表）を含むため、24GB の GPU ではメモリ不足または速度半分の報告がある
- Ollama 0.40.21 で動くかは未確認。勧められている設定は OLLAMA_FLASH_ATTENTION=1 と OLLAMA_KV_CACHE_TYPE=q4_0
- 思考を切って使うには presence_penalty 1.5 が必要という報告がある。Ollama が penalty 系を捨てる問題（HANDOFF §5）と関係するので、最初に確かめる
- engram を CPU 側に置いた非公式版は使わない（SPEC-SRC-001 で公式ライブラリに限るため）。取得は L1 の承認をもらってから

## R1 の残り

1. current.json の扱いを決める
2. head.py: 会話ループ、モック、Ollama 11435、HTTP と WS（8770）、承認、ログ。G1 のログ1行と G2 のボタンでの実行は、ここで確かめる
3. console.html
4. 実モデル（glm-4.7-flash）で say イベントが返る確認
5. コミットと GitHub への送信

## 書き足し待ち

- DESIGN §5 に D15: 仕様にない区分 read_only（B:\comfy-output\、R4 まで）と head_only（STATE、LOGS、INVENTORY、BACKUP。DESIGN §2 の「状態を書くのは頭だけ」から）
- DESIGN §3: ポート 8770 を R1 で確定する
- SPEC-AGENT-002 §15: 上の「実装で決めたこと」
- SPEC-BASE-001 v1.1: D1、D3、D4、D5
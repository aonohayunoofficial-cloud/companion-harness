# 座位を「初期回転の差分」で当てる（SPEC-UI-100 改訂）

- 文書ID: IMPL-UI-101
- 版: 1.0（2026-12-04）
- 対象: `harness_ui_core_v0.21.zip`
- テスト: `python3 -m pytest harness/ui/tests -q` → **218 passed**（ソルバー13本を追加）

---

## 1. 何を変えたか

加算（`bone.rotation += 角度`）をやめ、**向きの絶対指定＋初期姿勢からの差分**に置き換えた。

| | 旧（加算） | 新（差分） |
|---|---|---|
| 指定するもの | 角度（度） | 骨の**向き**（単位ベクトル） |
| 算出 | 初期回転に足す | 初期の世界回転から「今の向き」を出し、目標への最短回転を掛け、親の新しい世界回転で割ってローカルへ戻す |
| Tポーズ以外のVRM | 腿が水平にならない | **初期姿勢に依らず同じ結果** |
| ねじれ | 加算の分だけ溜まる | 最短回転なので増えない |

```
cur    = restWorld · (0,1,0)          # 初期姿勢での骨の向き
delta  = fromTo(cur, target)          # 目標へ向ける最短回転
want   = delta · restWorld            # 目標の世界回転
local  = conj(parentWorld_new) · want # ローカルへ戻す
```

親から子へ順に処理する（`SEATED_ORDER`）。順序を守らないと、子が親の変更で引き戻される。

## 2. 初期ポーズ3種での検算（実測）

同じソルバーに、初期姿勢だけ違う3ケースを入れて**世界の向き**を測った。

| 初期姿勢 | 腿の水平（y成分） | 脛が下向き（y） | 目標一致 |
|---|---|---|---|
| Tポーズ | −0.10 ± 0.001 | −0.99 | 全骨一致 |
| Aポーズ（腕−64°/脚+38°） | −0.10 ± 0.001 | −0.99 | 全骨一致 |
| 既に座位（脚+85°/脛−82°） | −0.10 ± 0.001 | −0.99 | 全骨一致 |

**TポーズとAポーズの結果が一致すること**をテストで固定した（`test_result_is_independent_of_rest_pose`）。これが「初期ポーズがTポーズでなくても腿が水平になる」の実体。

## 3. JSとPythonが同じ答えを出すことの検証

仕様の数値（向き）はPythonだけが持つ。JSは**式だけ**を持つ。式がズレると実機で初めて壊れるので、**生成したHTMLからソルバーを抜き出してnodeで実行し、Pythonの結果と比較**するテストを入れた。

- `SeatedSolver.solve(spec, rest)` は three に依存しない純JS（クォータニオンの積・共役・回転・最短回転のみ）
- テストは `harness.scripts.gen_shell_v3.build()` の出力から `<script id="seated-solver">` を抽出し、`node` の `vm` で実行
- 3つの初期姿勢すべてで、Pythonと**1e-3以内**で一致

これで「JSに数値を書かない」規約が、テストで担保される状態になった。

## 4. 残る前提（実物で確認すること）

| 前提 | 内容 | 外れたときの直し方 |
|---|---|---|
| 正面方向 | VRM1 は `-Z`（`rotateVRM0` 後）。`FACING_Z=-1` で反映 | `window.SYSdata.vrm_forward_z=+1` |
| 骨の+Y | VRMの正規化ボーンは +Y が子の方向 | 外れるモデルは `getBoneNode` 側で要調整 |
| 到達距離 | 腕の長さは指定しない（向きだけ）。机に届かないモデルは手が浮く | 前腕の向きを下げる／椅子を寄せる |
| 実機確認 | VRM実ファイルが無いため、ソルバーの**実物適用**は未確認 | 到着時に1回目視 |

**保証できること**: 初期ポーズが何であっても、計算上は同じ向きに揃う（3姿勢で実測・JS一致も検証済み）。
**保証できないこと**: その向きが実物の骨格で「机に手が届く座位」になるか。ここは腕の長さと机の高さの関係で、ファイルを見ないと決まらない。

## 5. 変更ファイル

```
harness/ui/pose.py                         SEATED_DIRS / SEATED_ORDER / SEATED_PARENT
                                           q_mul / q_conj / q_rotate / q_from_unit_vectors
                                           solve_seated() / seated_vrm_json()
harness/ui/screens/shell_v3.template.html  <script id="seated-solver">（純JS）と loadAvatar の適用
harness/ui/tests/test_seated_solver.py     新規13本（3姿勢×3検算＋JS一致3本ほか）
harness/ui/tests/test_pose.py              旧・角度前提のテストを向き前提へ差し替え
```

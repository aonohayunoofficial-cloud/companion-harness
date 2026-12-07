# 実VRM待ちの経路 — 「差すだけで通る」か（SPEC-UI-100）

- 文書ID: IMPL-UI-100
- 版: 1.0（2026-12-04）
- 対象: `harness_ui_core_v0.20.zip`
- テスト: `python3 -m pytest harness/ui/tests -q` → **204 passed**

---

## 1. 回答

**「差すだけ」では通らない。3つの詰まりがあり、うち2つを今回塞いだ。残り1つは実物が来ないと確認できない。**

| # | 詰まり | 状態 |
|---|---|---|
| 1 | VRMを読む行が死んでいた（`window.Sysdata` の綴り誤り＋`&& null`） | **修正済み** |
| 2 | 立位Tポーズのまま机の前に直立する（座位にならない） | **実装済み・実物未確認** |
| 3 | `vrm.update(dt)` を呼んでいない（スプリングボーン・表情が動かない） | **修正済み** |
| 4 | 身長が固定スケール0.92で、生成物の寸法を無視していた | **修正済み**（meta.heightM から基準1.62mへ正規化） |
| 5 | ファイルを渡す口が `window.SYSdata` だけだった | **修正済み**（ビルド時に `--avatar` で注入可能） |

## 2. 塞いだ中身

### 座位へ据える（SPEC-UI-100）

VRMは立位で来る。そのまま置くと机の前に立つ人形になる。だから骨の角度を**数値で持ち、JSは名前で当てるだけ**にした。

| 骨 | X（前後） | 備考 |
|---|---|---|
| hips | 0（位置を下げる） | 股関節の下げ幅 **−0.309m**（座面0.45＋0.10 − 1.62×0.53） |
| spine / chest | +5 / +4 | 前傾 |
| neck / head | −3 / −4 | 顎を上げすぎない |
| upperLeg 左右 | **−88** | 腿を水平へ |
| lowerLeg 左右 | **+86** | 脛を下ろす |
| upperArm 左右 | −58（Z ±16） | 腕を前に落とす |
| lowerArm 左右 | −40（Z ±6） | 机へ向ける |

角度は `pose.py` の `SEATED_VRM` が正。JSに数値は無い。下げ幅は身長比から出すので、背の高い子でも足が浮かない。

### 正規化と警告

`vrm.meta.heightM` から `1.62 / height` を算出。基準から±16cmを超えたら `data-vrm-height="warn"` を立てる（生成物に構造を合わせない原則）。

### 呼び出し

- `three-vrm` を importmap に追加（bare specifier を自前解決しない）
- `VRM.update(1/60)` を毎フレーム
- 読めなかった場合は `window.__vrmError` に理由を残し、人型プレースホルダのまま成立

## 3. まだ保証できないこと（正直に）

**座位の骨角度が実物で正しいかは、ファイルが無いと確認できない。** 理由は3つ。

1. VRMごとに**初期ボーンの向きが違う**（VRM0 と VRM1 で軸が逆）。`rotateVRM0` で吸収しているが、実物での検証が要る
2. `getNormalizedBoneNode` の回転は**加算**で当てている。初期ポーズがTポーズでないVRMだと、腿が水平にならない可能性
3. 手が机に届くかは**腕の長さ次第**。角度は固定なので、腕の短いモデルでは浮く

したがって、ファイル到着時の手順は「差すだけ」ではなく、**1回の目視確認**を含む。

## 4. ファイル到着時の手順（3分）

```
1) python3 harness/scripts/gen_shell_v3.py --avatar ./avatar.vrm
   （または window.SYSdata.avatar_url をホスト側で渡す）
2) python3 -m http.server 8899 で配信してスクショ
   ※ gsk screenshot はローカルHTMLをサーバー経由で描くため、相対URLは不可
3) gsk understand_images に「座っているか／腿が水平か／足が床か／手が机か」を数値で答えさせる
4) ずれた骨だけ SEATED_VRM の角度を直す（JSは触らない）
```

**確認済みの範囲**: VRMが無い状態で 204本のテストが通り、描画は従来どおり（座位プレースホルダ・家具・光すべて正常、エラーオーバーレイなし）。受け口が空でも壊れないことは実測済み。

## 5. 変更ファイル

```
harness/ui/pose.py                         SEATED_VRM / hips_drop_m() / seated_vrm_json()
harness/ui/screens/shell_v3.template.html  importmap に three-vrm / seated-data / 座位適用 / VRM.update
harness/scripts/gen_shell_v3.py            --avatar 注入（__AVATAR_URL__）
harness/ui/tests/test_pose.py              座位仕様のテスト4本を追加
```

# IMPL-UI-109 VRMの実測と、壁・床のテクスチャ受け口

- 日付: 2026-12-04（v0.30 で §3 を訂正）
- 版: v0.30（253 passed。VRM 5本＋面 5本を追加）
- 対象: `harness/scripts/vrm_report.py` / `harness/ui/surface_slots.py` / `harness/scripts/gen_shell_v3.py` / `shell_v3.template.html`

## 1. VRM の実測（未解決#5 の前半を解消）

HANDOFF の未解決#5 は「`VrmReport` を作る実測側が無い」。three-vrm 側に頼らず、
**GLB のヘッダと JSON チャンクだけで測る**実装を足した。

- VRM 0.x（`extensions.VRM`）と 1.0（`extensions.VRMC_vrm`）の両方を読む
- 取る値: ボーン一覧 / 表情名 / ポリゴン数 / マテリアル数 / テクスチャ数 / 身長（2通り）/ meta
- 合否は出さない（`avatar_registry.inspect` が決める）。実測と判定を混ぜない

テストは実ファイル無しで通る。GLB を組み立てて、
- 1.0 の `humanBones` 辞書 → 15ボーン
- 0.x の `humanBones` 配列＋`presetName: BLINK/A/JOY` → 小文字化して受ける
- 拡張の無い glTF / GLB でないファイル → 明示エラー
- `as_report()` が `avatar_registry.VrmReport.of` に通り、`inspect()` が例外を出さない

を検査する（5本）。

## 2. 面テクスチャの受け口

`surface_slots.py` が5面（床・奥壁・左壁・天井・机）の差し込み口を持つ。

- 命名規則 `<slot>_<albedo|normal|roughness|ao>.<png|jpg|webp>`。サブフォルダ可
- 埋まっていない面は**単色のまま**（`M()` の色）。空のスロットで画面は壊れない
- 入った面は `map` / `normalMap` / `roughnessMap` / `aoMap` を貼る
- **テクスチャのある面は wash / warm の色掛けをしない**（albedo に二重で色を掛けない）。時間帯の光はそのまま効く
- JSON は `__SURFACE_JSON__` として HTML へ。相対URLへの変換は `to_json(url_for=...)`

単体テスト5本（空／None／命名で拾う／URL変換／未充足の一覧）。

## 3. 撮影の誤診と訂正（v0.30）

**v0.29 では「面テクスチャを貼ると画面が黒くなる（161.1 → 15.4）」と書いた。これは誤り。**

同一ページで貼る／貼らないを並べて撮り直した実測:

| 種類 | 無し | 有り | 画素差 |
|---|---|---|---|
| albedo | 15.4 | 15.4 | 0.0 |
| albedo+normal | 15.4 | 15.4 | 0.0 |
| albedo+roughness | 15.4 | 15.4 | 0.0 |
| albedo+ao | 15.4 | 15.4 | 0.0 |

テクスチャの有無で画素が変わらない以上、黒画面の原因はテクスチャではない。
15.4 は**撮影が描画の完了前に走っている**ため。v0.29 の「161.1 → 15.4」は、
壊れた新規ページと、以前に撮れていた正常な画像を比べたもので、比較の相手が違った。

**この環境の撮影では、描画結果を確認できていない。** 素材の効果は、
テクスチャ無し／有りの2ページを各2回撮り、2回目同士の差で見る（0.0 なら撮れていない）。
最終判断はユーザーPCの目視。

## 4. three.js の同梱（v0.30）

CDN 待ちを消すため r160 をローカルへ入れた。

| ファイル | バイト |
|---|---|
| `assets/vendor/three.module.js` | 1,272,972 |
| `assets/vendor/jsm/loaders/GLTFLoader.js` | 108,522 |
| `assets/vendor/jsm/utils/BufferGeometryUtils.js` | 31,906 |

importmap は `assets/vendor/` を指す。`three-vrm` だけは CDN のまま（同梱は未実施）。

## 5. 追加した確認コマンド

```
python3 harness/scripts/check_assets.py [surfaces_dir]
```
VRM の有無、面スロットの充足、家財の有無を1画面で出す（取り込み手順書 §4）。

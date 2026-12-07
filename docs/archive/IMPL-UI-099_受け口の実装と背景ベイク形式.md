# 受け口の実装確認と、背景ベイクの形式（SPEC-UI-099）

- 文書ID: IMPL-UI-099
- 版: 1.0（2026-12-04）
- 対象: `harness_ui_core_v0.19.zip`
- テスト: `python3 -m pytest harness/ui/tests -q` → **200 passed**（backdrop 分8本を追加）
- 追加: `harness/ui/backdrop.py`

---

## 1. 受け口は「通った」（実測）

生成物を入れて描画されるまでの経路を、実ファイルで通しました。判定はスクショ→画像判定＋ピクセル比較。

| 検証項目 | 方法 | 結果 |
|---|---|---|
| `.gltf` を家具スロットへ差す | `lamp` に赤い角柱の glTF を紐付け | **通った**。ランプが消え、赤い角柱が机上に立つ |
| 手続き生成との共存 | 差し替えた行以外（books / mug / laptop）はそのまま | **通った** |
| 背景ベイクの適用 | `room.backdrop` に 4096×2048 の JPEG | **通った**。壁の色が手続きの `(19,14,22)` から `(85,117,156)` へ変化 |
| 背景のグラデーション方向 | 画面上部と下部の色 | 上 `(70,102,135)` → 下 `(91,120,160)`（ベイク画像の勾配と一致） |
| アセット未投入時のフォールバック | v0.18 のスクショと比較 | **通った**。黒画面・例外なし、座位姿勢は維持 |
| VRM の読み込み経路 | `SYSdata.avatar_url` → three-vrm | 経路のみ実装。VRM実ファイル未検証 |

**検証環境の注意**: `gsk screenshot` はローカルHTMLをサーバー経由で描画するため、**相対URLのアセットは解決されない**。検証では `python3 -m http.server` を立てて `gsk get_service_url` のURLで描画した。実機（Tauri）では `file://` 相対で問題ないが、**スクショ検証は必ずHTTP経由**にすること。

## 2. 実装した3つの穴埋め

1. **シェルが外部アセットを読む** — `GLTFLoader` を接続。`asset-data`（`room_layout.assets()`）の表を見て、行にアセットがあれば手続きモデルを隠して差し替える。無ければ従来どおり
2. **配置行にアセット欄** — `room_layout` の行が `asset` を持てる。`set_asset(id, path)` / `set_backdrop(path)` / `assets()`。`FALLBACK_ASSET="procedural"` で手続きへ戻せる
3. **VRMスロットの死んだ行を修正** — `window.Sysdata`（綴り誤り）＋`&& null`（必ずnull）で、VRMは**絶対に読まれない**状態だった。`window.SYSdata.avatar_url` に修正し、three-vrm を動的import（失敗しても人型プレースホルダで成立）

## 3. 背景ベイクの形式（確定）

**equirectangular パノラマ 1枚。焼くのは albedo と AO だけ。**

| 項目 | 値 | 理由 |
|---|---|---|
| 投影 | equirectangular | カメラが回り込んでも破綻しない |
| 縦横比 | 2:1（許容 ±0.01） | 継ぎ目と歪みの前提 |
| 解像度 | 8192×4096 推奨／**4096×2048 を下限** | VRAM 180MB（スロット値と一致） |
| 色 | sRGB / JPEG q92 または WebP q90 | 照明を焼かないので HDR/EXR は不要 |
| 水平線 | 画像高さの **50%**（カメラ高さ1.44m） | カメラのピッチと一致させる |
| 継ぎ目 | 左端が右端へ連続（左右端4列の平均差 **≤6/255**） | 縦線が見えるのを防ぐ |
| 平均輝度 | 0.22〜0.80 | 暗すぎると夜専用、明るすぎると昼が白飛び |
| 左右余白 | 64px の重複 | 継ぎ目を描きやすくする |

**焼いてはいけないもの**: 光源・影・露出・**窓の穴**・家具・人物・文字。

理由は SPEC-UI-086（時間帯でアセットを差し替えない）との整合。光を焼くと、夜になるたび背景を描き直すことになる。窓を焼くと、窓の外の空色が固定される。だから窓枠と空はコード側に残し、背景は「壁・床・天井の色とAO」に限定する。

検査は `backdrop.check_image()` が行う（比率・最小幅・輝度・継ぎ目）。**目視の前に機械で落とす。**

## 4. まだ見えないもの（正直な残り）

| 残り | 理由 | 次の一手 |
|---|---|---|
| 実VRMの表示 | VRM実ファイルが無い。three-vrm のバージョン整合も未確認 | 帰宅後にVRMを1体入れて `avatar_registry.inspect()` → 読み込み |
| 家具の寸法合わせ | 生成物の高さを `h_m` で正規化する実装は入れたが、`h_m` を持つ行がまだ無い | スロット仕様に高さを入れ、`room.desk` などに適用 |
| 背景ベイクの実物 | 検証は自作のグラデーション画像 | 生成パイプラインで1枚焼く（`backdrop.brief()` を依頼文に使用） |
| 窓の扱い | 背景適用後も窓枠・空は残る設計 | パノラマに窓を焼かない前提を、生成依頼文へ明記済み |

## 5. 変更ファイル

```
harness/ui/backdrop.py                     新規（形式・依頼文・検査）
harness/ui/room_layout.py                  asset / backdrop / assets() / set_asset / set_backdrop
harness/ui/asset_registry.py               room.backdrop の説明を形式に合わせる
harness/ui/screens/shell_v3.template.html  GLTFLoader / shellGroup / asset-data / VRM修正
harness/scripts/gen_shell_v3.py            __ASSET_JSON__ の差し込み
harness/ui/tests/test_backdrop.py          新規8本
```

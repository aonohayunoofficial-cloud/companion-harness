# 本物の素材を入れる手順（VRM・壁・床・机・家財）

- 日付: 2026-12-04 / 版: v0.30
- 目的: 「本物を入れて最終調整」を、ファイルを置くだけで進められる形にする

## 1. VRM（キャラクター）

置き場所（シェルの読み込み元）:
```
A:\workspace\avatars\<好きな名前>.vrm
```
確認（置いたらまずこれ）:
```
python3 harness/scripts/vrm_report.py "A:\workspace\avatars\xxx.vrm"
```
出力は実測値だけ（合否は出さない）:
- `vrm_version` / `bones` / `expressions` / `polygons`
- `height_bbox_m`（メッシュの高さ）/ `height_head_m`（head ノードの高さ）
- `meta`（title / author / licenseName / allowedUserName / commercialUssageName）

そのまま `avatar_registry` の判定へ渡せる:
```python
from harness.scripts import vrm_report as vr
from harness.ui import avatar_registry as ar
s = vr.parse(path)
ins = ar.inspect(ar.VrmReport.of(**s.as_report()), reference_height_m=1.62)
```

必要なもの: `blink` / `aa` / `joy` の3表情、Humanoid 15ボーン（`avatar_registry.REQUIRED_BONES`）。
`polygons` が 120,000 を超えると警告、300,000 で既定不可。

## 2. 壁・床・天井・机のテクスチャ

置き場所:
```
harness/ui/screens/assets/surfaces/
```
ファイル名で判定する（サブフォルダ可）:

| スロット | ファイル名の接頭辞 | 貼り付け回数 |
|---|---|---|
| 床 | `floor_` | 6 × 6 |
| 奥の壁 | `wall_back_` | 3 × 1.6 |
| 左の壁 | `wall_left_` | 2.4 × 1.6 |
| 天井 | `ceiling_` | 2 × 2 |
| 机の天板 | `desk_` | 2 × 1 |

種類は `albedo` / `normal` / `roughness` / `ao` の4つ。例:
```
floor_albedo.png  floor_normal.png  floor_roughness.png  floor_ao.png
wall_back_albedo.png ...
```
- サイズは 512 / 1024 / 2048（2の冪）
- normal は OpenGL 規約（+Y up）
- **入っていない面は今の単色のまま**。空でも画面は壊れない
- 1枚も入れなければ見た目は v0.28 と同一

確認:
```
python3 harness/scripts/check_assets.py harness/ui/screens/assets/surfaces
```

## 3. 家財（机・小物・植物など）

`room_layout` の `DEFAULT_ROWS` に id があり、`asset_registry` のスロットへ入れる。
`<id>_<種類>` の命名で `surfaces` と衝突しないよう、家財は `assets/props/` に置く。

## 4. 取り込み後の確認（1コマンド）

```
python3 harness/scripts/check_assets.py
```
VRM の有無、面テクスチャの充足、家財の有無を表で出す。

## 5. 撮影で確かめるときの注意（2026-12-04 訂正）

**v0.29 でここに「テクスチャを貼ると画面が黒くなる」と書いたが、あれは誤診だった。撤回する。**

同一ページで「貼る／貼らない」を並べて撮った結果:

| 種類 | テクスチャ無し | 有り | 画素差 |
|---|---|---|---|
| floor albedo | 15.4 | 15.4 | 0.0 |
| albedo + normal | 15.4 | 15.4 | 0.0 |
| albedo + roughness | 15.4 | 15.4 | 0.0 |
| albedo + ao | 15.4 | 15.4 | 0.0 |

- テクスチャの有無で画素が1つも変わらない。**黒いのは texture のせいではない**
- 15.4 は**撮影が描画の完了前に走っている**ため
- 前回の「161.1 → 15.4」は、壊れた新規ページと、以前に撮れていた正常な画像を比べたもの。比較の相手が違った

対処として three.js r160 をローカルへ同梱した（`assets/vendor/`）。CDN 待ちが消え、
オフラインでも起動する。**ただし同梱後も撮影は 15.4 のまま**で、この環境の撮影では
描画結果をまだ確認できていない。

### 実素材の効果を判定する手順

1. 同じ時刻で、テクスチャ無し／有りの2ページを作る
2. それぞれ**2回**撮る（1回目でライブラリを温め、2回目を判定に使う）
3. 2回目の画像同士の平均絶対差を見る。**0.0 なら「撮れていない」**、差が出れば「効いている」
4. 最終判断はユーザーPCでの目視。撮影の数値は補助に留める

## 6. 黒画面の原因（v0.31 で解決）

§5 の「撮影が描画前に走る」という見立ては**外れ**だった。実際は JS のエラーでモジュールが止まっていた。

| エラー | 直し方 |
|---|---|
| `Identifier 'SURF' has already been declared` | 面テクスチャ側を `SURF_TEX` に改名（配置JSONの `SURF` と衝突） |
| `Failed to resolve module specifier "three"` | importmap の値を `./assets/vendor/...` に。`GLTFLoader.js` の bare import も相対へ |

直後の実測: 13:00 が **169.7**、22:30 が **45.1**。部屋・机・人物が写ることを確認。
**テクスチャは最初から無実**だった（有無で画素差 0.0）。詳細は `IMPL-UI-110`。

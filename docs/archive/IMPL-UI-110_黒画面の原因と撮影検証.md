# IMPL-UI-110 黒画面の原因（二重宣言・importmap）と、撮影で描画を確かめる手順

- 日付: 2026-12-04 / 版: v0.31（**253 passed**）
- 対象: `shell_v3.template.html` / `assets/vendor/`
- 結論: **黒画面は2つのJSエラーで、テクスチャは無実**。直したうえで、撮影で描画を判定できるようにした

## 1. 何が起きていたか

`gsk screenshot` の結果が 15.4（body の背景色だけ）になる状態が続いた。v0.29 では
「面テクスチャを貼ると黒くなる」と書いたが、これは誤り。**テクスチャの有無で画素差は 0.0** だった。

原因を特定するため、画面左上に `window.onerror` の中身を出す小さな監視を一時的に入れ、
撮影した画像を `gsk understand_images` で読ませた。読めた文字はこの2つ。

| 順 | エラー | 何が起きていたか |
|---|---|---|
| ① | `Uncaught SyntaxError: Identifier 'SURF' has already been declared` | v0.29 で面テクスチャ用に `const SURF=JSON.parse(...)` を足したが、**既に `const SURF=LAYOUT.surfaces`（配置JSON）があった**。宣言の重複でモジュール全体が評価されず、以降の描画コードが1行も走らない |
| ② | `Failed to resolve module specifier "three". Import Map: "three" matches with "three" but is blocked by a null value` | importmap の値が `assets/vendor/three.module.js`（`./` なし）。解決に失敗し、`import * as THREE from 'three'` で止まる |

①を直しただけでは②が残り、まだ黒かった。**2つとも潰して初めて描画された**。
黒画面は「描画前の撮影」ではなく、**モジュールが例外で止まっていた**のが真相。

## 2. 直したこと

1. 面テクスチャ側の変数を `SURF` → **`SURF_TEX`** に改名（宣言と `for(const id in SURF_TEX)` の両方）
2. importmap を `./assets/vendor/...` へ。あわせて `GLTFLoader.js` 内部の bare import も
   `../../three.module.js` に置換（importmap に頼らない保険）
3. three.js r160 の同梱（v0.30）はそのまま維持。CDN 待ちが無いので発火が速い

## 3. 直った証拠（実測）

同一ビルドを4時刻で撮り、画素から測った。

| 時刻 | 平均輝度 | 白飛び率 | 面std | 下35%暗部 |
|---|---|---|---|---|
| 04:30 | 74.2 | 0.02% | 45.2 | 0.518 |
| 13:00 | 161.1 | 0.00% | 26.5 | 0.002 |
| 18:30 | 97.3 | 0.00% | 56.9 | 0.503 |
| 22:30 | 45.1 | 0.01% | 38.6 | 0.806 |

- 13:00 は目標帯 160〜195 の**内側**。部屋・机・人物・ノートPC・ランプ・本・カップ・時計が写っていることを
  `gsk understand_images` で確認した（「デスクに向かって作業している人物が見えます」）
- **残る不適合は夜の暗部**。22:30 の 0.806 は閾値 0.50 を大きく超える。04:30と18:30も 0.5 前後で際どい
- 昼の std 26.5 は閾値10を満たすが、夜（38.6〜56.9）との差はまだ大きい

## 4. 撮影で描画を確かめる手順（再発防止）

1. ページをビルドして、**ローカルの http サーバ経由**で撮る（`file://` は相対 import が壊れる）
2. `gsk screenshot <url> --viewport '{"width":1280,"height":860}' --scale 1`
3. 返った URL を `gsk download` で落とし、Pillow で平均輝度を見る
4. **平均輝度が 15 前後なら「描画されていない」**（body の背景色）。白（254）なら 404 か未描画
5. 原因が読めないときは、`window.onerror` と `unhandledrejection` を画面に出す監視を一時的に入れて
   `gsk understand_images` で文字を読む。**これが最短**（今回はこれで一発だった）
6. 確認したら監視は外してビルドし直す（残すと本番の画面に出る）

## 5. 教訓

- **変数名の重複は、そのファイルの中だけでは気づけない**。HTMLに埋め込む生成物は、`node --check` 相当の
  構文検査をビルドに1本入れるべき（未実施。次回の候補）
- 「黒い」を色やテクスチャのせいにすると、原因を見失う。**まず例外を読む**

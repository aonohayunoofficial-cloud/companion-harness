# IMPL-UI-112 ローカルで開けないときの起動手順

- 版: harness v0.32（2026-12-05 22:50 追記）
- 症状: `http://harness/ui/screens/shell_v3.html` をブラウザのアドレスバーに入れて「ページに到達できない」

## 1. 原因（2つ・両方とも仕様）

### ① URL ではない
`http://harness/ui/...` はホスト名 `harness` の HTTP 要求になる。ローカルには DNS もサーバも無いので必ず失敗する。
ファイルパスをアドレスバーに入れても開けない。**HTTP サーバを1つ立てて、そこ経由で開く**のが唯一の正解。

### ② `file://` で直接開いても動かない
本UIは `<script type="module">` と importmap で `./assets/vendor/three.module.js` を読む。
`file://` では ES モジュールの取得が同一生成元ポリシーで止まる（`CORS policy` / `Failed to fetch dynamically imported module`）。
DOM は出るが three.js が読めず、キャンバスが黒いままになる。

## 2. 手順（これだけ）

`START-UI.bat` を `A:\workspace\harness` に置いて、ダブルクリックする。

中でやっていること:
1. `python` の有無を確認
2. `shell_v3.html` の位置から配信パスを自動判定（`/shell_v3.html` か `/ui/screens/shell_v3.html`）
3. 8000→8001→8002→8010→8901 の順に空きポートを探す
4. `python -m http.server <port> --bind 127.0.0.1` を起動
5. `http://127.0.0.1:<port>/...` を既定ブラウザで開く

手でやる場合:

```powershell
cd A:\workspace\harness
python -m http.server 8000
```

別のターミナル、または同じ画面でブラウザに `http://127.0.0.1:8000/ui/screens/shell_v3.html` を開く。
**このとき `A:\workspace\harness` が配信元**であること（`ui\screens` を配信元にするなら URL は `/shell_v3.html`）。

## 3. 詰まったときの見分け

| 画面 | 意味 | 対処 |
|---|---|---|
| `ERR_CONNECTION_REFUSED` | サーバが立っていない | 先に `python -m http.server` を起動 |
| 404 | 配信元とURLパスがずれている | 配信元フォルダと URL の対応を確認 |
| 黒いキャンバスのまま | モジュールが読めていない | F12 → Console。`Failed to resolve module specifier` なら importmap、`CORS` なら `file://` で開いている |
| 真っ白 | JS が例外で停止 | F12 → Console の赤字1行目を読む |
| フォントだけ違う | Google Fonts に届いていない（オフライン） | 表示は継続する。機能に影響なし |

## 4. pytest が無いと言われたとき

```
python -m pytest ui/tests -q
C:\Users\...\python.exe: No module named pytest
```

初回だけ入れる:

```powershell
python -m pip install --upgrade pip
python -m pip install pytest
```

テストは**ページを開くためには不要**。`check_assets.py` は pytest を使わないので、素材の充足確認はそのまま動く。

## 5. 記録（2026-12-05 22:50 実測）

- 画像の実測: `Expand-Archive harness_v0.32.zip` → `cd harness` → `python -m pytest ui/tests -q` は `No module named pytest`。
- `python scripts/check_assets.py` は正常動作。5面すべて「単色のまま」、VRM は `A:\workspace\avatars` が見えない、props は空。
  → **受け口は生きている**（v0.32 の想定どおり。素材が未着なだけ）。

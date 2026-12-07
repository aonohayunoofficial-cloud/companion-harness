# IMPL-UI-113 ComfyUI portable（2.0GB）が落ち切らないとき

- 事象: 2026-12-05 23:36「ダウンロードがなぜか完了しない」
- 対象: `ComfyUI_windows_portable_nvidia.7z`（v0.47.0・2026-12-02 公開）

## 1. まず大きさを知る

| 版 | サイズ |
|---|---|
| `..._nvidia.7z`（これを入れる） | **2,010.3 MB** |
| `..._nvidia_cu126.7z` | 1,906.9 MB |
| `..._amd.7z` / `..._intel.7z` | 1,645.4 / 1,469.1 MB |

2GB は「小さいファイル」ではない。20Mbps の回線で約13分、8Mbps なら約34分。**ブラウザは途中で切れても再開しない**（最初からやり直し）。これが「完了しない」の正体になりやすい。

## 2. GitHub の配布は2段リダイレクト

`github.com/.../releases/download/...` は 302 で `objects.githubusercontent.com` へ飛ぶ。ブラウザの拡張（広告ブロッカー・社内プロキシ・Defender の通信検査）がこの2本目を止めると、進捗が0のまま、または途中で止まる。

## 3. 確実な方法（再開できる）

`GET-COMFYUI.ps1` を任意のフォルダに置いて実行する。Windows 10 1803 以降は `curl.exe` が標準で入っている。

```powershell
powershell -ExecutionPolicy Bypass -File .\GET-COMFYUI.ps1
```

- `-C -` が**続きから取得**。途中で切れても、もう一度実行すれば残りだけ落とす
- `--retry 5 --retry-all-errors` で一時切断を自動再開
- `--speed-limit 10240 --speed-time 60` は「60秒間 10KB/s を下回ったら切って再試行」の指定。無応答のまま固まるのを防ぐ
- 終了時に取得バイト数と期待サイズを比べ、足りなければ「もう一度実行」と出す
- 完了時に SHA256 を表示する（記録用）

## 4. 速くしたい場合

```powershell
winget install aria2.aria2
powershell -ExecutionPolicy Bypass -File .\GET-COMFYUI-aria2.ps1
```

8接続で分割取得する。`-c` で再開可。

## 5. それでも駄目なときの順番

| 試すこと | 理由 |
|---|---|
| 別の回線（テザリング）で1回だけ試す | 社内プロキシ・学校回線の遮断かを切り分けられる |
| ブラウザの拡張を全部切る／シークレットで再試行 | 広告ブロッカーが `objects.githubusercontent.com` を止める例がある |
| `..._nvidia_cu126.7z` に変える（1.9GB） | 100MB 小さい。CUDA 12.6 版で 4090 は動く |
| ComfyUI Desktop を使う | インストーラーは小さく、モデルは後から落とす。ただし中身の構成が Portable と違う |
| 別PC・別時間帯で落として USB で運ぶ | 2GB は持ち運べる大きさ |

## 6. 落ちた後の確認（ここを飛ばさない）

```powershell
Get-Item .\ComfyUI_windows_portable_nvidia.7z | Select-Object Length
Get-FileHash .\ComfyUI_windows_portable_nvidia.7z -Algorithm SHA256
```

サイズが 2,010.3 MB（約 2,108,000,000 バイト）に届いていなければ**壊れた7z**として展開に失敗する。展開は**7-Zip で右クリック → 展開**（Windows 標準の解凍は 4GB 超の7zを扱えない）。

展開後の起動は `run_nvidia_gpu.bat` → `http://127.0.0.1:8188`。

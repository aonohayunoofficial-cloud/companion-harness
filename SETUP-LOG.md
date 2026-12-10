## 記録 2026-12-06 01:44  setup-comfyui

- アーカイブ: ComfyUI_windows_portable_nvidia.7z
- サイズ: 2107960067 バイト / 期待値一致: True
- SHA256: 8AB3F3F22161689436BEFE60FCC127A306577AB4EEC3B524D0EF6ECD1AED8153
- 展開先: A:\ComfyUI
- run_nvidia_gpu.bat: True / python_embeded: True
- checkpoint: 0 個 (0 GB)
- 7-Zip: C:\Program Files\7-Zip\7z.exe

## 記録 2026-12-06 01:49  checkpoint

- ファイル: sd_xl_base_1.0.safetensors
- 置き場所: A:\ComfyUI\ComfyUI\models\checkpoints\sd_xl_base_1.0.safetensors
- サイズ: 6938078334 バイト (6.46 GB)
- SHA256: 31E35C80FC4829D14F90153F4C74CD59C90B779F6AFE05A74CD6120B893F7E5B
- 取得元: https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors


## 2026-12-06 02:00 S3a ComfyUI Cold/Warm 実測

checkpoint: sd_xl_base_1.0.safetensors (6938078334 バイト)
解像度 1024x1024 / steps 25 / cfg 7.0 / dpmpp_2m karras / SDXL base

| 種別 | 生成秒 平均 | 最小 | 最大 | 件数 |
|---|---|---|---|---|
| Cold（起動直後・モデル読込込み） | 6.33 | 6.06 | 6.78 | 3 |
| Warm（載った後） | 3.53 | 3.51 | 3.56 | 3 |

CSV: A:\workspace\results\comfy_cold_warm.csv
画像: B:\comfy-output

## 2026-12-06 02:31 GPT-SoVITS 導入

- **展開先: A:\workspace\tools\GPT-SoVITS**
- アーカイブ: GPT-SoVITS-v5-20261005.7z (10869111823 バイト / 10.12 GB) → A:\workspace\downloads\GPT-SoVITS-v5-20261005.7z
- 7-Zip: C:\Program Files\7-Zip\7z.exe
- go-webui.bat: True / GPT_SoVITS: True / runtime: True / ffmpeg: True
- 起動: A:\workspace\tools\GPT-SoVITS\go-webui.bat
- WebUI: http://127.0.0.1:9880 （起動後に表示されるURLを使う）
- 参照音声の置き場: A:\workspace\refaudio\（5秒で zero-shot）

## 2026-12-06 03:50 CosyVoice 導入

- **リポジトリ: A:\workspace\tools\CosyVoice**
- **モデル: A:\workspace\tools\CosyVoice\pretrained_models\Fun-CosyVoice3-0.5B**（Fun-CosyVoice3-0.5B-2512 / 9.08GB）
- **Conda 環境: cosyvoice (python 3.10)** / conda: C:\Users\AgentUser\miniconda3\Scripts\conda.exe
- git: C:\Program Files\Git\cmd\git.exe
- モデル取得: True
- 参照音声: A:\workspace\refaudio\（5秒以上・1人・雑音なし）
- README の起動例: python3 webui.py --port 50000 --model_dir pretrained_models/CosyVoice-300M / docker run -d --runtime=nvidia -p 50000:50000 cosyvoice:v1.0 /bin/bash -c "cd /opt/CosyVoice/CosyVoice/runtime/python/grpc && python3 server.py --port 50000 --max_conc 4 --model_dir iic/CosyVoice-300M && sleep infinity" / docker run -d --runtime=nvidia -p 50000:50000 cosyvoice:v1.0 /bin/bash -c "cd /opt/CosyVoice/CosyVoice/runtime/python/fastapi && python3 server.py --port 50000 --model_dir iic/CosyVoice-300M && sleep infinity"

## 2026-12-06 14:25  verify-cosyvoice.ps1 (v17)
- out: A:\workspace\voices\cosy_test_01.wav (360.1 KB) / sec: 3.84
- chosen: ja_prefix / tokens: 92 / first: 0.24s
- exit: 0

## 2026-12-06 14:36  verify-aivis.ps1
- engine: http://127.0.0.1:10101 version=1.3.1
- speakers: 2 / styles: 10
- out: A:\workspace\voices\aivis_test_id888753760.wav (259.3 KB) speaker=888753760

## 2026-12-06 14:37  verify-gptsovits.ps1
- root: A:\workspace\tools\GPT-SoVITS
- webui: http://127.0.0.1:9874
- new_ports: 9874

## 2026-12-06 15:20  make-refaudio.ps1 (v2)
- speaker: 888753760 / まお / ノーマル
- out: A:\workspace\refaudio\ref_ja_aivis_888753760.wav (640.9 KB / 7.44 秒)
- txt: A:\workspace\refaudio\ref_ja_aivis_888753760.txt

## 2026-12-06 15:28  make-audition.ps1
- only: both / speaker: 888753760
- out: A:\workspace\voices -> 20 本 (B=10 C=10)

## 2026-12-06 15:38  probe-aivis.ps1
- out: A:\workspace\voices\probe
- made: 16 本
- text: ちょっと準備するね。プロンプト、これで合ってる？

## 2026-12-06 15:45  voice_service.ps1
- engine: http://127.0.0.1:10101 version="1.3.1"
- svc: http://127.0.0.1:10102 (port 10102)
- cache: A:\workspace\voices\cache
- warm: 0.1 / 0.11 / 0.11

## 2026-12-06 15:46  voice_service.ps1
- engine: http://127.0.0.1:10101 version=1.3.1
- svc: http://127.0.0.1:10102 (ver 3)
- cache: A:\workspace\voices\cache
- synth: 1.37 / 1.33 / 1.56  hit: 0.091

## 2026-12-06 15:49  make-lines.ps1
- json: A:\workspace\lines.json (31 行) / out: A:\workspace\voices\lines
- spk=888753760 speed=0.95 inton=1
- wav: 31 本 / 4.9 MB / 43 秒
- exit: 0

## 2026-12-06 16:01  listen-lines.ps1
- url: http://127.0.0.1:10103/listen.html
- dir: A:\workspace\voices\lines (31 wav)

## 2026-12-06 16:04  listen-lines.ps1
- url: http://127.0.0.1:10103/listen.html
- dir: A:\workspace\voices\lines (31 wav)

## 2026-12-06 16:09  organize-workspace.ps1
- moved: 23 件
- 移動先: setup\ scripts\ scripts\py\ docs\ data\ results\

## 2026-12-06 16:37  get-surfaces.ps1
- preset: room / slot:  / asset:  / res: 2K
- out: A:\workspace\assets\surfaces (16 枚)

## 2026-12-06 16:40  vrm-inspect.ps1
- file: A:\workspace\assets\vrm\6726855578360438601.vrm
- public: A:\workspace\harness\ui\screens\assets\vrm\6726855578360438601.vrm
- exit: 0


## 2026-12-06 16:49  get-surfaces.ps1
- preset: room / slot:  / asset:  / res: 2K
- out: A:\workspace\harness\ui\screens\assets\surfaces (16 枚)

## 2026-12-07 21:09  backup
- dst: B:\backup\20261207-2109
- src: A:\workspace (excl downloads, tools) / A:\state / A:\logs / A:\memory / A:\inventory.json
- total: 0.13 GB

## 2026-12-10 21:06  R2c-3c で増えたもの（まとめて記録）
- A:\secrets\civitai_token.txt を作った（32 文字、ASCII）。権限は継承なしで AgentUser:(R) のみ。持ち主は AgentUser。
- A:\state\failures.json を、サーバーを止めた状態で手で直した（blocked の1件を消し、streaks.comfy_download_model を 0 に）。控えは B:\backup\manual-20261210-2036\failures.json。理由は HANDOFF 2026-12-10 §11。
- B:\backup\20261210-2041\inventory.json は、頭が inventory.json を配列にする前に作った控え（元の sha256 と一致を確認済み）。
- C:\Users\AgentUser\Desktop\companion_start.bat を作った（1855 バイト、ASCII、CRLF）。全文は HANDOFF 2026-12-10 §13。
- B:\quarantine\civitai_403131.safetensors（6,938,325,776 バイト）が残っている。消すのは後で作る L1 の手順で行う。

## 2026-12-10 21:20 R2c-3c-6 隔離フォルダーの片付け（コードのみ）
- A:\workspace\companion に R2c-3c-6 のパッチ（head.py、tools_comfy.py、console.html、config\head.yaml、tests\test_tools_comfy.py、新規 tests\test_r2c3c6.py）。テスト 299 本 OK。記録は results\r2c3c6_tests_20261210.txt。
- PC の設定・フォルダーの変更はなし。B:\quarantine の civitai_403131.safetensors はまだ残っている（本番確認で消す予定）。
- .md の控えは results\ に（*.<日時>-r2c3c6.bak）。

## 2026-12-10 21:23 隔離フォルダーの片付け（本番、civitai_403131 を削除）
- 本番確認で B:\quarantine\civitai_403131.safetensors（6938325776 バイト）を頭が削除した（L1 承認、ごみ箱は通らない）。checkpoints のコピーは残っている。元のファイルは Civitai の version 403131 から落とし直せる。
- B:\quarantine の残り：OllamaSetup.exe、python-manager-26.4.msix。
- コードの変更はなし（065b3e1 のまま）。.md の控えは results\（*.<日時>-r2c3c6run.bak）。

## 2026-12-10 21:34 文書だけ：SPEC-AGENT-002 v2.2、DESIGN v0.7
- PC の設定・フォルダーの変更はなし。docs\specs\ の SPEC-AGENT-002 v2.1 を docs\archive\ に移し、v2.2 を docs\specs\ に置いた
- .md の控えは results\（*.<日時>-v22.bak）

## 2026-12-10 21:49 R2c-3c-7 入れていないダウンロードを消す（コードのみ）
- A:\workspace\companion に R2c-3c-7 のパッチ（head.py、tools_comfy.py、console.html、config\head.yaml、tests\test_tools_comfy.py、新規 tests\test_r2c3c7.py）。テスト 316 本 OK。記録は results\r2c3c7_tests_20261210.txt
- PC の設定・フォルダーの変更はなし。.md の控えは results\（*.<日時>-r2c3c7.bak）

## 2026-12-10 22:07 GPT-SoVITS の調査（表示だけ）
- A:\workspace\tools\GPT-SoVITS を読むだけで調べた。PC の設定・フォルダーの変更はなし。9871〜9880 の待ち受けはなし
- tts_infer.yaml の基準：2486 バイト、更新 2026-10-05 16:05:51、sha256 F279B97341E531255B6FABC664A9ED3ACED4247E40136D8F00E2DADA4BC6009F（試験で書き換わったら比べる）
- .md の控えは results\（*.<日時>-sovits.bak）

## 2026-12-11 01:08 GPT-SoVITS 9880 の試験（手で起動して止めた）
- A:\workspace\tools\GPT-SoVITS の api_v2.py を手で起動（127.0.0.1:9880）、/tts を1回、Ctrl+C で止めた。待ち受けは残っていない
- GPT-SoVITS が起動中に tts_infer.yaml を書き換えた（v5dev / v5turbo の節が足された。2486 → 3196 バイト、sha256 07D1350432735D45C956149FE8398841C1048C9F1104A41469D673A543C83563）。戻していない。元は results\tts_infer.yaml.20261211-010243.bak
- 試験の音声は results\sovits_test_20261211-010403.wav（235564 バイト）。.md の控えは results\（*.<日時>-sovitstest.bak）

## 2026-12-11 01:17 文書だけ：自分から話しかける条件の数値
- PC の設定・フォルダーの変更はなし。DESIGN v0.11、HANDOFF §23、STATUS に書いた
- .md の控えは results\（*.<日時>-proactive.bak）

## 2026-12-11 01:25 文書だけ：段ボールの中身一覧は R6 に先送り
- PC の設定・フォルダーの変更はなし。DESIGN v0.12、HANDOFF §24、STATUS に書いた
- .md の控えは results\（*.<日時>-boxdefer.bak）

# GPT-SoVITS WebUI 日本語ガイド（A:\workspace\tools\GPT-SoVITS）

## 1. 日本語UIで起動し直す（推奨）

同梱の `go-webui.bat` は末尾が `zh_CN` 固定なので中国語UIになります。
`ja_JP` の翻訳ファイルは上流に存在するので、**1文字変えるだけ**で日本語になります。

**置き場所**: `A:\workspace\tools\GPT-SoVITS\go-webui-ja.bat`

```bat
@echo off
set "SCRIPT_DIR=%~dp0"
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
cd /d "%SCRIPT_DIR%"
set "PATH=%SCRIPT_DIR%\runtime;%PATH%"
runtime\python.exe -I webui.py ja_JP
pause
```

起動:

```powershell
A:\workspace\tools\GPT-SoVITS\go-webui-ja.bat
```

※ 中国語UIのまま進めても、下の対応表で操作できます。

---

## 2. 中国語UI ⇔ 日本語の対応（使う場所だけ）

### タブ

| 中国語 | 日本語 | 何をする所 |
|---|---|---|
| 1A- 文本分词与特征提取 | テキスト分割と特徴抽出 | **使わない**（学習用） |
| 1B- 微调模型信息 | ファインチューニング情報 | **使わない**（学習用） |
| 1C- 推理 | **推論（ここだけ使う）** | 参照音声から声を作る |
| 0a- 音频自动切分 | 音声の自動分割 | 使わない |
| 0b- ASR 语音识别 | 音声認識（ASR） | 参照音声の書き起こしに使える |
| 1Ba- SoVITS 训练 | SoVITS 学習 | 使わない |
| 1Bb- GPT 训练 | GPT 学習 | 使わない |

### 1C（推論）タブの中身

| 中国語 | 日本語 | 既定値 / 目安 |
|---|---|---|
| GPT模型列表 | GPTモデル一覧 | `pretrained_models/s1v3.ckpt` |
| SoVITS模型列表 | SoVITSモデル一覧 | `pretrained_models/s2Gv3.pth` |
| 刷新模型路径 | モデル一覧を更新 | 押すだけ |
| 启用并行推理版本 | 並列推論を有効化 | オフのまま |
| 参考音频 | **参照音声** | `A:\workspace\refaudio\` の1本（3〜10秒） |
| 参考音频的文本 | **参照音声の書き起こし** | 下のボタンで自動入力可 |
| 参考音频的语种 | 参照音声の言語 | `ja` を選ぶ |
| 需要合成的文本 | **合成したいテキスト** | 読み上げたい文 |
| 合成文本的语种 | 合成テキストの言語 | `ja` |
| 1-B 参考音声的ASR | 参照音声のASR | 押すと書き起こしが入る |
| 合成语音 | **音声を合成** | 押すと下にプレイヤーが出る |

### つまずきやすい所

- **「参考音频的文本」が空だとエラー**になります。必ず ASR か手入力で埋める
- 参照音声は **3〜10秒・1人の声・BGMなし** が最も安定
- 出力は `output/` 配下に出ます。試聴用に `A:\workspace\voices\` へコピーすると管理しやすい
- モデルが赤く警告される場合は、`GPT_SoVITS/pretrained_models/` に `s1v3.ckpt` `s2Gv3.pth` があるか確認

---

## 3. 参照音声の置き場所

```
A:\workspace\refaudio\
```

**3〜10秒の日本語1本**を置いてください（BGMなし・1人・はっきり）。
英語の `cross_lingual_prompt.wav` は CosyVoice 用なので、GPT-SoVITS には
**日本語の声**の方が向いています。

---

## 4. この後の流れ（§1 試聴）

3エンジンが揃ったので、`audition_10x4_20261204.xlsx` の
**10本 × 4エンジン**（A=GPT-SoVITS / B=CosyVoice / C=AivisSpeech / D=SBV2）に進みます。

- CosyVoice の1本目: `A:\workspace\voices\cosy_test_01.wav`
- AivisSpeech の1本目: `A:\workspace\voices\aivis_test_id<ID>.wav`
- GPT-SoVITS の1本目: WebUI で「音声を合成」→ `output/` から `A:\workspace\voices\` へ

"""voice_registry — 音声の差し替え（エンジン／声／読み方）の参照実装

目的:
    「声を変える」を、コードを触らずに設定画面から行えるようにする。エンジン・声・
    読み方はデータ（VoiceProfile）で持ち、台本の行ID→wav の対応だけを固定する。
    差し替えは世代単位で行い、失敗したら前の世代に戻せる形にする。

意図:
    音声の差し替えを「ファイルを上書きする操作」にしない。85本を上書きしている途中で
    失敗すると、半分だけ新しい声の状態が残り、どの声が正しいか分からなくなる。
    そこで「別ディレクトリに作り切る → 検査 → ポインタを1回だけ切り替える」という
    順序にし、切替はアトミックにする。戻せるように直近3世代を保持する（VRMの
    差し替えUIと同じ考え方）。

前提:
    - 実際の合成は Adapter が行う。この層はエンジンを知らない（登録制）
    - ファイル名にエンジン名・声名を入れない（SPEC-UI-074）。名前はマニフェストが持つ
    - 公開モードでは、商用利用が確認できていない声を有効化できない（ライセンス門）

参照:
    SPEC-CHAR-004 v1.15 §5 / SPEC-UI-040 / 074 / 080 / 081
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass, replace, field, asdict
from pathlib import Path
from typing import Callable, Protocol


class VoiceError(Exception):
    """差し替えが成立しないときのエラー。

    意図:
        UIに渡すのは例外の種類ではなく「何が起きたか／原因／次にどうするか」の3点。
        SPEC-UI-063-A の3点報告を、音声側でも同じ形で出せるようにしてある。

    See:
        SPEC-UI-063-A / 081
    """

    def __init__(self, what: str, why: str, next_step: str):
        """3点を保持する。

        Args:
            what: 何が起きたか（1行）。
            why: 原因（ログの実文言があれば添える）。
            next_step: 利用者が次に取れる行動（1行）。

        See:
            SPEC-UI-063-A
        """
        super().__init__(what)
        self.what = what
        self.why = why
        self.next_step = next_step

    def report(self) -> list[str]:
        """3点報告を並びで返す。

        Returns:
            [何が起きた, 原因, 次にどうする] の3要素。

        意図:
            文字列を組み立てる場所を1箇所にして、吹き出し・ログ・通知で文面が
            ずれないようにする。

        See:
            SPEC-UI-063-A
        """
        return [self.what, self.why, self.next_step]


@dataclass
class EngineInfo:
    """エンジン1つの性質（合成そのものは Adapter が持つ）。

    意図:
        「どのエンジンが商用可か」をコードに散らさない。導入時に確認した値を
        データとして持ち、公開モードの門番がここだけを見る。
        コードのライセンスとモデル（重み）のライセンスは別物なので分けて持つ。
        片方だけ見て「商用OK」と判断するのが、一番よくある間違いになる。

    See:
        SPEC-UI-081「ライセンスの門」
    """

    id: str
    name: str
    code_license: str          # コードのライセンス（MIT / Apache-2.0 / LGPL-3.0 / AGPL-3.0）
    model_license: str         # 重みのライセンス（モデルごとに異なる場合は代表値）
    commercial: str            # "ok" / "conditional" / "no" / "unknown"
    copyleft: bool = False     # True なら、アプリを配布するときにソース公開義務が及ぶ
    credit_required: bool = False
    needs_ref_audio: bool = False
    license_note: str = ""
    source_url: str = ""
    checked_on: str = ""


# モデル（重み）側のライセンス。エンジンより細かく、商用可否とクレジット要否を持つ。
# ここに無いものは「未確認」として扱う（推測で通さない）。
MODEL_LICENSES: dict[str, tuple[str, bool, str]] = {
    # id: (commercial, credit_required, note)
    "mit": ("ok", False, "MIT。著作権表示を残せば商用可"),
    "apache-2.0": ("ok", False, "Apache-2.0。商用可（NOTICE の保持）"),
    "cc0": ("ok", False, "CC0。商用可・クレジット任意"),
    "cc-by-sa-4.0": ("conditional", True, "CC BY-SA 4.0。商用可だが継承とクレジットが必要"),
    "acml": ("ok", False, "ACML 1.0。禁止事項に該当しなければ法人・商用も可。クレジット任意"),
    "acml-nc": ("no", False, "ACML-NC 1.0。非営利限定。商用は不可"),
    "amitaro": ("conditional", True, "あみたろ声素材工房の規約。商用可・クレジット必須・禁止用途あり"),
    "custom": ("unknown", False, "モデル個別のカスタムライセンス。モデルページで確認が必要"),
    "non-commercial": ("no", False, "無償版は非商用。商用は別ライセンス（配布物にも使えない）"),
}

# 2026-12-04 に一次情報で確認した値。**確認できていないものは unknown のまま置く**。
DEFAULT_ENGINES: dict[str, EngineInfo] = {
    "voicevox": EngineInfo(
        id="voicevox", name="VOICEVOX",
        code_license="LGPL-3.0", model_license="individual", commercial="conditional",
        credit_required=True,
        license_note="ソフト規約とキャラ個別規約の二段構え。公開時はクレジット表記が必要",
        source_url="https://voicevox.hiroshiba.jp/term/", checked_on="2026-12-04"),
    "aivis": EngineInfo(
        id="aivis", name="AivisSpeech",
        code_license="LGPL-3.0", model_license="acml", commercial="conditional",
        license_note="本体は LGPL-3.0 で商用可。ただし音声の条件はモデル次第（ACML=可／ACML-NC=不可／CC0=可／カスタム=個別）",
        source_url="https://github.com/Aivis-Project/ACML/blob/master/ACML-1.0.md",
        checked_on="2026-12-04"),
    "sbv2": EngineInfo(
        id="sbv2", name="Style-Bert-VITS2",
        code_license="AGPL-3.0", model_license="agpl-3.0", commercial="conditional",
        copyleft=True,
        license_note="コードは AGPL-3.0。**アプリを配布する場合はソース公開義務が及ぶ**（個人利用は可）。既定モデルは JVNV=CC BY-SA 4.0、あみたろ=商用可・クレジット必須",
        source_url="https://github.com/litagin02/Style-Bert-VITS2/blob/master/docs/TERMS_OF_USE.md",
        checked_on="2026-12-04"),
    "gpt-sovits": EngineInfo(
        id="gpt-sovits", name="GPT-SoVITS",
        code_license="MIT", model_license="mit", commercial="ok",
        needs_ref_audio=True,
        license_note="コード・重みとも MIT。**参照音声の権利は別**（本人か許諾済みのみ）",
        source_url="https://github.com/RVC-Boss/GPT-SoVITS/blob/main/LICENSE",
        checked_on="2026-12-04"),
    "index-tts": EngineInfo(
        id="index-tts", name="IndexTTS-2",
        code_license="Apache-2.0", model_license="non-commercial", commercial="conditional",
        needs_ref_audio=True,
        license_note="無償版は個人利用。商用は別ライセンス（公式FAQ）",
        source_url="https://indextts-2.com/faq", checked_on="2026-12-04"),
    "cosyvoice": EngineInfo(
        id="cosyvoice", name="CosyVoice",
        code_license="Apache-2.0", model_license="apache-2.0", commercial="ok",
        needs_ref_audio=True,
        license_note="コード・重みとも Apache-2.0（CosyVoice2-0.5B / Fun-CosyVoice3 を確認）。参照音声の権利は別",
        source_url="https://github.com/FunAudioLLM/CosyVoice/blob/main/LICENSE",
        checked_on="2026-12-04"),
    "piper": EngineInfo(
        id="piper", name="Piper",
        code_license="MIT", model_license="individual", commercial="conditional",
        license_note="コードは MIT。声（モデル）ごとに条件が異なるため、使う声の出所とライセンスを個別確認",
        source_url="https://github.com/OHF-Voice/piper1-gpl",
        checked_on="2026-12-04"),
}



@dataclass(frozen=True)
class BuildProfile:
    """ビルドの種類。「誰に渡すか」だけを持つ。

    意図:
        フル版（自分用）と配布版（他人に渡す）を、同じコードの別ビルドとして扱う。
        mode を実行時の設定にすると、配布版で「うっかり personal に戻す」事故が起きる。
        ビルドに焼き込めば、配布物が自分用の判定で動くことはない。

    See:
        SPEC-UI-081「ビルド単位のライセンス門」/ ARCH-001 §7
    """

    id: str            # "full" / "dist"
    name: str
    mode: str          # "personal" / "distribute"
    description: str


BUILD_PROFILES: dict[str, BuildProfile] = {
    "full": BuildProfile(
        id="full", name="フル版", mode="personal",
        description="自分のPCで使う。全エンジンを候補にできる。SBV2 / IndexTTS-2 も可"),
    "dist": BuildProfile(
        id="dist", name="配布版", mode="distribute",
        description="他人に配布する。コピーレフトと非商用のエンジンを外す"),
}

# ビルドから外す理由。UIにそのまま出す（黙って消さない）。
EXCLUDE_REASONS: dict[str, str] = {
    "copyleft": "コードがコピーレフト。配布するとアプリ全体のソース公開義務が及ぶ",
    "non_commercial": "重みが非商用。配布物の音声を商用利用できない",
}


def engines_for_build(profile_id: str, engines: dict[str, EngineInfo] | None = None
                      ) -> dict[str, EngineInfo]:
    """そのビルドで使えるエンジンだけを返す。

    Args:
        profile_id: "full" か "dist"。
        engines: 元のエンジン表。省略時は既定テーブル。

    Returns:
        使えるエンジンの辞書（元の表は変更しない）。

    Raises:
        VoiceError: 知らないビルド名。

    意図:
        除外を1箇所に集める。エンジンを足したときに「配布版だけ外す」を
        書き忘れると、配布物に AGPL が混ざる。表から機械的に導く。

    See:
        SPEC-UI-081「3つの利用モード」
    """
    profile = BUILD_PROFILES.get(profile_id)
    if profile is None:
        raise VoiceError("知らないビルドです", f"profile={profile_id}",
                         "full か dist を指定してください")
    table = engines or DEFAULT_ENGINES
    if profile.mode == "personal":
        # 浅いコピーだと、呼び出し側が needs_ref_audio を書き換えたとき
        # 既定テーブルまで汚れる（テストで実際に起きた）。1件ずつ複製する。
        return {k: replace(v) for k, v in table.items()}
    return {k: replace(v) for k, v in table.items()
            if not _excluded_in_dist(v)}


def _excluded_in_dist(info: EngineInfo) -> bool:
    """配布版で外すエンジンか。

    意図:
        「コードがコピーレフト」と「重みが非商用」は別の理由だが、どちらも配布で詰む。
        判定を1箇所にして、除外の一覧と候補の絞り込みがずれないようにする。

    See:
        SPEC-UI-081「ビルド単位のライセンス門」
    """
    if info.copyleft:
        return True
    if info.commercial == "no":
        return True
    return MODEL_LICENSES.get(info.model_license, ("",))[0] == "no"


def excluded_for_build(profile_id: str, engines: dict[str, EngineInfo] | None = None
                       ) -> list[tuple[str, str, str]]:
    """そのビルドで外れるエンジンと、その理由を返す。

    Args:
        profile_id: "full" か "dist"。
        engines: 元のエンジン表。

    Returns:
        (engine_id, 表示名, 理由) のリスト。UIの「この版では使えません」に出す。

    意図:
        黙って候補から消すと、ユーザーは「なぜ SBV2 が無いのか」を調べ直すことになる。
        理由をデータとして返し、画面にそのまま出せるようにする。

    See:
        SPEC-UI-081「配布版の候補」
    """
    table = engines or DEFAULT_ENGINES
    out: list[tuple[str, str, str]] = []
    for eid, info in table.items():
        if info.copyleft:
            out.append((eid, info.name, EXCLUDE_REASONS["copyleft"]))
        elif info.commercial == "no" or MODEL_LICENSES.get(info.model_license, ("",))[0] == "no":
            out.append((eid, info.name, EXCLUDE_REASONS["non_commercial"]))
    return out if BUILD_PROFILES.get(profile_id, BUILD_PROFILES["full"]).mode == "distribute" else []


@dataclass
class VoiceProfile:
    """「どの声で、どう読むか」の1組。

    意図:
        エンジン・声・読み方を1つの単位にまとめる。3つを別々の設定にすると、
        「エンジンだけ変えたら参照音声が前のまま」という不整合が起きる。

    See:
        SPEC-UI-081「3層に分ける」
    """

    voice_id: str
    engine: str
    model: str = ""              # 学習済みモデル／話者モデルのパスかID
    speaker: str = ""            # 話者ID・スタイル名（VOICEVOX等）
    model_license: str = ""      # 重みのライセンスID（acml / acml-nc / cc-by-sa-4.0 等）
    ref_audio: str = ""          # ゼロショットの参照音声（本人か許諾済みのみ）
    ref_text: str = ""           # 参照音声の書き起こし
    speed: float = 1.0
    pitch: float = 0.0
    intonation: float = 1.0
    consent: str = "未確認"      # self / licensed / 未確認
    commercial_ok: bool = False
    note: str = ""

    def validate(self, engines: dict[str, EngineInfo], public_mode: bool = False,
                 mode: str | None = None) -> None:
        """この声を有効化してよいか検査する。

        Args:
            engines: 登録済みエンジン。
            public_mode: 旧API。True なら mode="publish" と同じ。
            mode: "personal"（自分のPCで使う）/ "publish"（音声を公開する）/
                "distribute"（アプリ自体を配布する）。

        Raises:
            VoiceError: 参照音声が無い／権利が未確認／商用不可なのに公開／
                AGPLのコードを配布しようとしている。

        意図:
            検査を1箇所に集める。UIの各所で個別に確認すると、画面を増やすたびに
            抜けが出る。特に参照音声の権利は、後から追跡できないと取り返しがつかない。
            「音声を公開する」と「アプリを配布する」は別の行為なので分ける。
            AGPL は音声の出力ではなく**ソフトの配布**に効くため、ここを混ぜると
            「AGPLのエンジンは音声も使えない」という誤った結論になる。

        See:
            SPEC-UI-081「参照音声の権利」「ライセンスの門」
        """
        mode = mode or ("publish" if public_mode else "personal")
        info = engines.get(self.engine)
        if info is None:
            raise VoiceError("このエンジンは未登録です",
                             f"engine={self.engine}",
                             "設定画面でエンジンを選び直すか、アダプタを追加してください")
        if info.needs_ref_audio and not self.ref_audio:
            raise VoiceError("参照音声が選ばれていません",
                             f"{info.name} はゼロショット型で参照音声が必須です",
                             "5〜15秒の参照音声を選んでください")
        if info.needs_ref_audio and self.consent == "未確認":
            raise VoiceError("参照音声の権利が未確認です",
                             "本人の声か、利用許諾を得た声であることを記録してください",
                             "設定画面で「本人の声」「許諾済み」のどちらかを選んでください")

        # モデル側のライセンスが分かっているなら、自己申告より優先する。
        # 「商用OK」と書いただけで ACML-NC のモデルを通せてはいけない。
        model = MODEL_LICENSES.get(self.model_license)
        model_commercial = model[0] if model else None
        credit = info.credit_required or (model[1] if model else False)
        if model_commercial == "no":
            raise VoiceError("このモデルは商用利用できません",
                             f"{self.model_license}: {model[2]}",
                             "ACML か CC0 のモデルに切り替えてください")
        if model_commercial == "unknown" and mode != "personal":
            raise VoiceError("モデルのライセンスが未確認です",
                             f"{self.model_license}: {model[2]}",
                             "モデルページのライセンスを確認し、設定に記録してください")

        if mode in ("publish", "distribute"):
            if not self.commercial_ok:
                raise VoiceError("この声は公開モードでは使えません",
                                 f"{info.name} の商用条件が未確認、または不可です（{info.commercial}）",
                                 "商用可のエンジン／声に切り替えるか、公開を取りやめてください")
            if info.commercial == "unknown":
                raise VoiceError("このエンジンの商用条件が未確認です",
                                 f"{info.name} の一次情報がまだ確認できていません",
                                 "確認できるまで公開には使わず、別のエンジンにしてください")
            if credit:
                self.note = (self.note + " / クレジット表記が必要").strip(" /")

        if mode == "distribute" and info.copyleft:
            raise VoiceError("このエンジンはアプリを配布できません",
                             f"{info.name} のコードは {info.code_license}（コピーレフト）。"
                             "配布するとアプリ全体のソース公開義務が及ぶ",
                             "配布するなら MIT / Apache-2.0 / LGPL のエンジンへ。"
                             "個人利用のままなら問題ありません")


class Adapter(Protocol):
    """合成の実体。エンジンごとに1つ実装する。

    意図:
        この層が知るのは「本文と声の設定を渡すと wav のバイト列が返る」ことだけ。
        HTTP か CLI か Python ライブラリかはアダプタの内側に閉じる。

    See:
        SPEC-UI-074「アダプタ方式」
    """

    def synthesize(self, text: str, profile: VoiceProfile) -> bytes:
        """1本を合成する。

        Args:
            text: 読み上げる本文。
            profile: 声と読み方。

        Returns:
            wav のバイト列。

        Raises:
            Exception: 合成に失敗した場合（呼び出し側が3点報告に変換する）。

        意図:
            戻り値をバイト列にしているのは、保存名をこの層が決めるため。エンジン側に
            ファイルを書かせると、命名規則がエンジンごとに散る。

        See:
            SPEC-UI-081
        """
        ...


@dataclass
class Manifest:
    """1世代ぶんの「行ID → wav」の対応。

    意図:
        ファイル名に声の情報を入れない代わりに、ここへ engine / voice_id を残す。
        「この声はどれで作ったか」を後から説明できるようにするため。

    See:
        SPEC-UI-074 / 081
    """

    generation: str
    voice_id: str
    engine: str
    created_at: float = 0.0
    files: dict[str, str] = field(default_factory=dict)   # line_id -> 相対パス
    missing: list[str] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)   # line_id -> 採用/NG理由

    def to_json(self) -> str:
        """保存用のJSON文字列にする。

        意図:
            dataclass をそのまま渡さず明示的に並べる。古い世代を読むときに
            新フィールドの欠落で落ちないようにするため。

        Returns:
            UTF-8で読めるJSON文字列。

        See:
            SPEC-UI-081
        """
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


class AudioStore:
    """世代ディレクトリの作成・切替・巻き戻しを扱う。

    意図:
        「作る」と「切り替える」を別メソッドに分けている。作りながら切り替えると、
        途中で失敗したときに半端な声が有効になる。UIは build → preview → activate の
        順で呼ぶ。

    See:
        SPEC-UI-081「アトミック切替」
    """

    def __init__(self, root: str | Path, engines: dict[str, EngineInfo] | None = None,
                 keep: int = 3, build: str = "full"):
        """保存場所と保持世代数を決める。

        Args:
            root: 音声のルート（例: A:\\audio）。
            engines: 登録済みエンジン。省略時は既定テーブル。
            keep: 保持する世代数（既定3。VRMの差し替えと同じ）。
            build: "full"（自分用）か "dist"（配布用）。判定モードと候補が変わる。

        See:
            SPEC-UI-081「ビルド単位のライセンス門」
        """
        self.root = Path(root)
        self.build_id = build
        self.mode = BUILD_PROFILES[build].mode
        # 配布版では、そもそも候補に入れない。選択肢に出してから断るより事故が少ない。
        self.engines = engines_for_build(build, engines)
        self.keep = keep
        self._adapters: dict[str, Adapter] = {}
        self.root.mkdir(parents=True, exist_ok=True)

    def register(self, engine_id: str, adapter: Adapter) -> None:
        """エンジンの実装を登録する。

        Args:
            engine_id: エンジンID（VoiceProfile.engine と一致させる）。
            adapter: 合成の実装。

        意図:
            登録制にしているのは、エンジンを増やすときにこのファイルを触らないため。
            未登録のまま有効化しようとしたら、3点報告で「アダプタが無い」と言う。

        See:
            SPEC-UI-081
        """
        self._adapters[engine_id] = adapter

    # ---- 世代の作成 ------------------------------------------------------
    def build(self, profile: VoiceProfile, lines: dict[str, str],
              public_mode: bool = False, mode: str | None = None) -> Manifest:
        """全行を新しい世代ディレクトリへ作り切る。

        Args:
            profile: 使う声。
            lines: 行ID → 本文。
            public_mode: 公開前提か（ライセンス門に渡す）。
            mode: personal / publish / distribute。public_mode より優先。

        Returns:
            作った世代のマニフェスト（まだ有効化しない）。

        Raises:
            VoiceError: 検査に落ちた／アダプタが無い。
            RuntimeError: 合成に失敗した行がある（作った分は残す）。

        意図:
            失敗しても世代ディレクトリは消さない。85本のうち80本できていれば、
            残り5本だけ作り直せる。消すと最初からやり直しになる。

        See:
            SPEC-UI-081 / SPEC-UI-063-A
        """
        profile.validate(self.engines, public_mode=public_mode, mode=mode or ("publish" if public_mode else self.mode))
        adapter = self._adapters.get(profile.engine)
        if adapter is None:
            info = self.engines[profile.engine]
            raise VoiceError("このエンジンの実装がまだ入っていません",
                             f"{info.name} のアダプタが未登録です",
                             "別のエンジンで試すか、アダプタを追加してください")

        gen = self._next_generation_id()
        gen_dir = self.root / gen
        gen_dir.mkdir(parents=True, exist_ok=True)
        manifest = Manifest(generation=gen, voice_id=profile.voice_id,
                            engine=profile.engine, created_at=time.time())
        failed: list[str] = []
        for line_id, text in lines.items():
            try:
                data = adapter.synthesize(text, profile)
            except Exception:  # noqa: BLE001 - 失敗の種類はUIの判断に使わない
                failed.append(line_id)
                manifest.missing.append(line_id)
                continue
            name = f"{line_id}.wav"
            (gen_dir / name).write_bytes(data)
            manifest.files[line_id] = name

        (gen_dir / "manifest.json").write_text(manifest.to_json(), encoding="utf-8")
        if failed:
            raise VoiceError(
                f"{len(failed)}本だけ作れませんでした（{len(lines) - len(failed)}本は完成）",
                "失敗: " + ", ".join(failed[:5]) + ("…" if len(failed) > 5 else ""),
                "もう一度ビルドするか、この世代のまま失敗分だけ再生成してください")
        return manifest

    def preview(self, profile: VoiceProfile, lines: dict[str, str],
                public_mode: bool = False) -> list[tuple[str, str]]:
        """5本だけ試聴用に作る（有効化しない）。

        Args:
            profile: 試す声。
            lines: 行ID → 本文。呼び出し側が段階ごとに1本選ぶ。
            public_mode: 公開前提か。

        Returns:
            [(行ID, wavパス)] の並び。

        意図:
            85本を作る前に5本で確かめる。文言とエンジンを同時に決める順序
            （SPEC-UI-080）を、UIの操作として強制するため。

        See:
            SPEC-UI-080 / 081「まず5本」
        """
        profile.validate(self.engines, public_mode=public_mode, mode="publish" if public_mode else self.mode)
        adapter = self._adapters.get(profile.engine)
        if adapter is None:
            info = self.engines[profile.engine]
            raise VoiceError("このエンジンの実装がまだ入っていません",
                             f"{info.name} のアダプタが未登録です",
                             "別のエンジンで試すか、アダプタを追加してください")
        out_dir = self.root / "_preview"
        out_dir.mkdir(parents=True, exist_ok=True)
        result = []
        for line_id, text in lines.items():
            try:
                data = adapter.synthesize(text, profile)
            except Exception as e:  # noqa: BLE001
                raise VoiceError("試聴を作れませんでした", f"{line_id}: {e}",
                                 "参照音声やモデルのパスを確認してください") from e
            path = out_dir / f"{line_id}.wav"
            path.write_bytes(data)
            result.append((line_id, str(path)))
        return result

    # ---- 切替と巻き戻し --------------------------------------------------
    def activate(self, manifest: Manifest, allow_merge: bool = True) -> Manifest:
        """世代を有効化し、直近3世代だけ残す。

        Args:
            manifest: build が返したマニフェスト。
            allow_merge: 欠けた行を前の世代から補うか。

        Returns:
            有効化したマニフェスト（補完があれば missing が更新される）。

        Raises:
            VoiceError: 補完しても欠けが残る（無音になる行がある）。

        意図:
            切替の直前に「全行にファイルがあるか」を検査する。1行でも欠けたまま
            有効化すると、その行だけ無音になり「声が途切れる」不具合になる。
            前世代から補えるなら補い、補えなければ切替を中止して旧世代を残す。

        See:
            SPEC-UI-081 / SPEC-UI-078「無音の禁止」
        """
        gen_dir = self.root / manifest.generation
        current = self._active_manifest()
        # マニフェストの申告だけでなく、実ファイルの有無も見る。ビルド後に
        # ディスクから消えた行を「ある」と信じると、その行だけ無音になる。
        broken = [lid for lid, rel in manifest.files.items()
                  if not (gen_dir / rel).exists() or (gen_dir / rel).stat().st_size == 0]
        # 台本の行は世代をまたいで同じ。判定に使う行集合は、壊れた行を除く**前**に取る。
        expected = set(manifest.files) | set(manifest.missing)
        if current is not None:
            expected |= set(current.files)
        for line_id in broken:
            manifest.files.pop(line_id, None)
        targets = sorted(expected - set(manifest.files))
        still_missing = []
        for line_id in targets:
            src = None
            if allow_merge and current is not None:
                rel = current.files.get(line_id)
                if rel:
                    src = self.root / current.generation / rel
            if src and src.exists():
                data = src.read_bytes()
                if data:
                    (gen_dir / f"{line_id}.wav").write_bytes(data)
                    manifest.files[line_id] = f"{line_id}.wav"
                    manifest.notes[line_id] = "前世代から補完"
                    continue
            still_missing.append(line_id)

        if still_missing:
            raise VoiceError(
                f"{len(still_missing)}行が無音になります",
                "補完できなかった行: " + ", ".join(still_missing[:5]),
                "その行だけ再生成するか、ビルドをやり直してください（今の声は有効なままです）")
        manifest.missing = []
        (gen_dir / "manifest.json").write_text(manifest.to_json(), encoding="utf-8")

        (self.root / "active.txt").write_text(manifest.generation, encoding="utf-8")
        self._prune()
        return manifest

    def rollback(self) -> Manifest:
        """1つ前の世代へ戻す。

        Returns:
            戻した先のマニフェスト。

        Raises:
            VoiceError: 戻す先が無い。

        意図:
            戻す操作を「ファイルを書き戻す」ではなく「ポインタを戻す」で行う。
            書き戻すと、戻した世代と今の世代が混ざる。

        See:
            SPEC-UI-081
        """
        gens = self._generations()
        active = self._active_generation()
        if active is None or len(gens) < 2:
            raise VoiceError("戻せる声がありません",
                             "有効な世代が1つだけです",
                             "先に別の声を作って有効化してください")
        idx = gens.index(active)
        if idx == 0:
            raise VoiceError("戻せる声がありません", "これが最も古い世代です",
                             "設定画面で声を選び直してください")
        prev = self._read_manifest(gens[idx - 1])
        if prev is None:
            raise VoiceError("前の世代を読めません", "manifest.json が壊れています",
                             "別の世代を選ぶか、作り直してください")
        (self.root / "active.txt").write_text(prev.generation, encoding="utf-8")
        return prev

    # ---- 1行だけ作り直す ------------------------------------------------
    def rerecord(self, line_id: str, profile: VoiceProfile, text: str,
                 public_mode: bool = False) -> Manifest:
        """現在の世代を複製し、1行だけ新しい声に差し替える。

        Args:
            line_id: 差し替える行。
            profile: 新しい声。
            text: その行の本文。
            public_mode: 公開前提か。

        Returns:
            新しい世代のマニフェスト（有効化済み）。

        Raises:
            VoiceError: 検査・合成・切替のいずれかに失敗。

        意図:
            NG回収を1行単位で行うため。85本を作り直すのは、直した1本の確認に
            数分かかることを意味する。複製して1本だけ置換し、切替は同じ経路を通す。

        See:
            SPEC-UI-074「文単位で再生成」 / 081
        """
        profile.validate(self.engines, public_mode=public_mode, mode="publish" if public_mode else self.mode)
        adapter = self._adapters.get(profile.engine)
        if adapter is None:
            raise VoiceError("このエンジンの実装がまだ入っていません",
                             f"{profile.engine} のアダプタが未登録です",
                             "別のエンジンで試すか、アダプタを追加してください")
        current = self._active_manifest()
        if current is None:
            raise VoiceError("有効な声がありません", "先にビルドしてください",
                             "設定画面で声を作ってください")

        new_gen = self._next_generation_id()
        new_dir = self.root / new_gen
        shutil.copytree(self.root / current.generation, new_dir)
        try:
            data = adapter.synthesize(text, profile)
        except Exception as e:  # noqa: BLE001
            shutil.rmtree(new_dir, ignore_errors=True)
            raise VoiceError("1行の作り直しに失敗しました", f"{line_id}: {e}",
                             "参照音声やモデルを確認し、もう一度試してください") from e
        (new_dir / f"{line_id}.wav").write_bytes(data)

        manifest = Manifest(generation=new_gen, voice_id=profile.voice_id,
                            engine=profile.engine, created_at=time.time(),
                            files=dict(current.files), notes=dict(current.notes))
        manifest.files[line_id] = f"{line_id}.wav"
        manifest.notes[line_id] = f"再生成（{profile.voice_id}）"
        (new_dir / "manifest.json").write_text(manifest.to_json(), encoding="utf-8")
        return self.activate(manifest)

    # ---- 内部 ------------------------------------------------------------
    def _generations(self) -> list[str]:
        """世代ディレクトリを古い順に返す。"""
        gens = [p.name for p in self.root.iterdir()
                if p.is_dir() and p.name.startswith("v") and (p / "manifest.json").exists()]
        return sorted(gens)

    def _next_generation_id(self) -> str:
        """次の世代IDを採番する。"""
        gens = self._generations()
        n = 1
        if gens:
            n = int(gens[-1][1:]) + 1
        return f"v{n:04d}"

    def _active_generation(self) -> str | None:
        """有効な世代IDを返す。"""
        p = self.root / "active.txt"
        if not p.exists():
            return None
        name = p.read_text(encoding="utf-8").strip()
        return name or None

    def _active_manifest(self) -> Manifest | None:
        """有効な世代のマニフェストを返す。"""
        gen = self._active_generation()
        return self._read_manifest(gen) if gen else None

    def _read_manifest(self, gen: str) -> Manifest | None:
        """指定世代のマニフェストを読む。"""
        p = self.root / gen / "manifest.json"
        if not p.exists():
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
        return Manifest(generation=d["generation"], voice_id=d["voice_id"],
                        engine=d["engine"], created_at=d.get("created_at", 0.0),
                        files=d.get("files", {}), missing=d.get("missing", []),
                        notes=d.get("notes", {}))

    def _prune(self) -> None:
        """保持数を超えた古い世代を消す（有効な世代は消さない）。

        意図:
            ディスクを空けるのは古い世代だけ。有効な世代を消すと無音になるため、
            消す前に必ずIDを比較する。

        See:
            SPEC-UI-081
        """
        active = self._active_generation()
        gens = self._generations()
        for gen in gens[:-self.keep] if len(gens) > self.keep else []:
            if gen == active:
                continue
            shutil.rmtree(self.root / gen, ignore_errors=True)


def profile_from_dict(d: dict) -> VoiceProfile:
    """YAML/JSONの辞書から VoiceProfile を作る。

    Args:
        d: voice_id / engine などを含む辞書。

    Returns:
        VoiceProfile。未知のキーは無視する。

    意図:
        設定ファイルに将来キーが増えても読めるようにする。厳密にすると、
        1項目足しただけで既存の声が読めなくなる。

    See:
        SPEC-UI-081
    """
    allowed = {f for f in VoiceProfile.__dataclass_fields__}
    return VoiceProfile(**{k: v for k, v in d.items() if k in allowed})

"""avatar_registry — VRMの差し替え（検査・登録・世代・巻き戻し）の参照実装

目的:
    キャラクターを後から入れ替えられるようにする。読み込み・自動検査・ライセンス記録・
    既定の指定・アトミックな切替と巻き戻しを、1つの層にまとめる。

意図:
    「.vrm を上書きする」を差し替えの手段にしない。上書きは失敗した瞬間に
    どのファイルが正しいか分からなくなる。代わりに「登録（コピー）→ 検査 → 適用」を
    分け、適用のたびに世代を残して直近3体へ1クリックで戻せるようにする。
    検査の実測（ボーン・表情・ポリゴン）は three-vrm 側で行い、ここは判定だけを持つ。
    実測と判定を混ぜると、同じVRMが画面とバッチで違う合否になる。

前提:
    - VRMの解析は 3D 側（three-vrm）。ここへは VrmReport として渡す
    - 不合格でも登録はできる（テスト用）。既定にはできない
    - 元ファイルは動かさない。オブジェクトは content-addressed でコピーする

参照:
    SPEC-CHAR-004 v1.17 / SPEC-UI-072 / 052 / 063-A / 検収基準 37〜39
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


REFERENCE_HEIGHT_M = 1.45
"""基準の身長。AvatarSample の実測に合わせた仮値（REF-VRM-001 で置き換える）。"""

SIZE_TOLERANCE = 0.10
"""±10% まではスケールで黙って吸収する。超えたら警告する。"""

POLY_WARN = 120_000
"""これを超えたら警告。VRM＋背景で 300〜500MB に収める予算の目安（SPEC-UI-062）。"""

POLY_BLOCK = 300_000
"""これを超えたら既定不可。背景と合わせて ComfyUI の取り分を侵食する。"""

REQUIRED_BONES = (
    "hips", "spine", "head",
    "leftUpperArm", "leftLowerArm", "leftHand",
    "rightUpperArm", "rightLowerArm", "rightHand",
    "leftUpperLeg", "leftLowerLeg", "leftFoot",
    "rightUpperLeg", "rightLowerLeg", "rightFoot",
)
"""VRM Humanoid の必須15ボーン。ここが欠けるとモーション資産が死ぬ（骨格のズレは不可）。"""

EXPRESSION_KEYS = ("blink", "aa", "joy")
"""必要な表情3種（瞬き／口パク／笑顔）。"""

EXPRESSION_ALIASES = {
    "blink": "blink",
    "aa": "aa", "a": "aa",
    "joy": "joy", "happy": "joy", "smile": "joy",
}
"""VRM 0.x と 1.0 で名前が違う。1.0 の happy を joy として受ける。"""

LICENSE_LABELS = {
    "source_url": "出典URL",
    "license_type": "ライセンス種別",
    "acquired_at": "取得日",
}


class AvatarError(Exception):
    """適用・既定指定が成立しないときのエラー。

    意図:
        UIに渡すのは「何が／なぜ／次に」の3点（SPEC-UI-063-A）。例外の型で分岐させず、
        そのまま画面に出せる形で持たせる。

    See:
        SPEC-UI-063-A
    """

    def __init__(self, what: str, why: str, next_step: str):
        """3点を保持する。

        Args:
            what: 何が起きたか（1行）。
            why: 原因（検査結果やログの実文言）。
            next_step: 次に取れる行動を1つ。

        See:
            SPEC-UI-063-A
        """
        super().__init__(what)
        self.what = what
        self.why = why
        self.next_step = next_step

    def to_dict(self) -> dict[str, str]:
        """画面に出す3点を辞書で返す。

        意図:
            例外を握った側が str() だけ出すと理由が消える。3点をそのまま運ぶ。

        See:
            SPEC-UI-063-A
        """
        return {"what": self.what, "why": self.why, "next_step": self.next_step}


@dataclass(frozen=True)
class Finding:
    """検査で見つかった1件。

    意図:
        block と warn を分ける。block は既定不可、warn は「許容するが黙らない」。
        貫通は warn、骨格は block（SPEC-UI-072 の表と同じ切り分け）。

    See:
        SPEC-UI-072
    """

    code: str
    level: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """保存・表示用の辞書にする。

        意図:
            レジストリにそのまま書ける形にしておき、読み直しで型を戻すだけにする。

        See:
            SPEC-UI-072
        """
        return {"code": self.code, "level": self.level, "message": self.message}


@dataclass(frozen=True)
class VrmReport:
    """3D側で実測したVRMの素性。

    意図:
        ここには「測った値」だけを置く。合否は inspect() が決める。
        実測と判定を分けると、画面のプレビューと登録時の判定が同じ結論になる。

    See:
        SPEC-UI-072「実装メモ」
    """

    bones: frozenset[str]
    expressions: frozenset[str]
    polygons: int
    vrm_version: str = "1.0"
    height_m: float | None = None

    @classmethod
    def of(cls, bones: Any, expressions: Any, polygons: int,
           vrm_version: str = "1.0", height_m: float | None = None) -> "VrmReport":
        """素のリストから正規化した実測値を作る。

        Args:
            bones: ボーン名のリスト（大小文字は問わない）。
            expressions: 表情名のリスト（VRM 1.0 の happy も受ける）。
            polygons: 全 Mesh の index 合計。
            vrm_version: "0.x" / "1.0" / 不明ならそのまま。
            height_m: 頭頂の高さ（メートル）。取れなければ None。

        意図:
            呼び出し側に正規化を任せると、画面とバッチで大小文字の扱いが揃わない。
            VRM 1.0 の happy を joy に寄せるのもここ1か所で行う。

        See:
            SPEC-UI-072
        """
        b = frozenset(str(x).strip().casefold() for x in bones)
        e = frozenset(EXPRESSION_ALIASES.get(str(x).strip().casefold(),
                                            str(x).strip().casefold())
                      for x in expressions)
        return cls(bones=b, expressions=e, polygons=int(polygons),
                   vrm_version=str(vrm_version), height_m=height_m)


@dataclass
class Inspection:
    """検査の結論。

    意図:
        「既定にできるか」を findings から導く。フラグを別に持つと、警告を足したときに
        片方だけ更新されて食い違う。

    See:
        SPEC-UI-072「合否の見せ方」
    """

    findings: list[Finding]
    scale: float
    height_m: float | None
    polygons: int
    vrm_version: str
    reference_height_m: float = REFERENCE_HEIGHT_M

    @property
    def blocks(self) -> list[Finding]:
        """既定を止める指摘だけを返す。

        意図:
            画面の赤い行と、既定ボタンの disabled を同じ配列から作る。

        See:
            SPEC-UI-072
        """
        return [f for f in self.findings if f.level == "block"]

    @property
    def warnings(self) -> list[Finding]:
        """許容するが黙らない指摘を返す。

        意図:
            貫通・身長差・ポリゴン過多は登録を止めない。止めないが消さない。

        See:
            SPEC-UI-072
        """
        return [f for f in self.findings if f.level == "warn"]

    @property
    def ok(self) -> bool:
        """既定にできる検査結果か。

        意図:
            合否の単一の入口。呼び出し側が findings を数え直さない。

        See:
            SPEC-UI-072
        """
        return not self.blocks

    def summary(self) -> str:
        """1行の結論を返す。

        意図:
            不合格の理由は1行で出す（SPEC-UI-072）。最初の block をそのまま使う。

        See:
            SPEC-UI-072
        """
        if self.blocks:
            return self.blocks[0].message
        return (f"検査OK（{self.polygons // 1000}千ポリゴン / VRM {self.vrm_version}"
                f" / 身長 {self.height_m:.2f}m）" if self.height_m
                else f"検査OK（{self.polygons // 1000}千ポリゴン / VRM {self.vrm_version}）")

    def to_dict(self) -> dict[str, Any]:
        """保存用の辞書にする。

        意図:
            再起動後に検査結果を再計算しない（3Dを読み込まずに一覧を出せる）。

        See:
            SPEC-UI-072
        """
        return {
            "ok": self.ok,
            "scale": round(self.scale, 3),
            "height_m": self.height_m,
            "polygons": self.polygons,
            "vrm_version": self.vrm_version,
            "findings": [f.to_dict() for f in self.findings],
        }


def inspect(report: VrmReport, reference_height_m: float = REFERENCE_HEIGHT_M) -> Inspection:
    """実測値から合否とスケールを決める。

    Args:
        report: 3D側で測った素性。
        reference_height_m: 基準の身長（シーンの机・カメラに合わせる）。

    意図:
        「骨格のズレは不可／貫通は許容」をコードに固定する。判断を画面側に置くと、
        同じVRMでも入口によって合否が変わる。

    See:
        SPEC-UI-072 / 検収基準 38
    """
    findings: list[Finding] = []

    missing = [b for b in REQUIRED_BONES if b.casefold() not in report.bones]
    if missing:
        head = " / ".join(missing[:4]) + ("…" if len(missing) > 4 else "")
        findings.append(Finding("BONES_MISSING", "block",
                                f"Humanoid ボーンが{len(missing)}本足りません: {head}"))

    missing_expr = [k for k in EXPRESSION_KEYS if k not in report.expressions]
    if missing_expr:
        names = {"blink": "瞬き(blink)", "aa": "口パク(aa)", "joy": "笑顔(joy/happy)"}
        findings.append(Finding("EXPRESSION_MISSING", "block",
                                "表情が足りません: " + " / ".join(names[k] for k in missing_expr)))

    if report.polygons > POLY_BLOCK:
        findings.append(Finding("POLY_BLOCK", "block",
                                f"ポリゴンが多すぎます（{report.polygons:,}）。"
                                f"{POLY_BLOCK:,} 以下にしてください"))
    elif report.polygons > POLY_WARN:
        findings.append(Finding("POLY_WARN", "warn",
                                f"ポリゴン多め（{report.polygons:,}）。背景と合わせてVRAMを確認"))

    if report.vrm_version not in ("0.x", "1.0"):
        findings.append(Finding("VERSION_UNKNOWN", "warn",
                                f"VRM版が判定できません（{report.vrm_version}）。0.x か 1.0 か確認"))

    scale = 1.0
    if not report.height_m or report.height_m <= 0:
        findings.append(Finding("HEIGHT_UNKNOWN", "warn",
                                "身長が取れません。カメラのルックアットで合わせます"))
    else:
        scale = reference_height_m / report.height_m
        gap = report.height_m / reference_height_m - 1
        if abs(gap) > SIZE_TOLERANCE:
            findings.append(Finding("HEIGHT_GAP", "warn",
                                    f"身長差 {gap:+.0%}。自動で {scale:.2f} 倍に補正します"
                                    "（±10%超のため見た目を確認）"))

    return Inspection(findings=findings, scale=round(scale, 3), height_m=report.height_m,
                      polygons=report.polygons, vrm_version=report.vrm_version,
                      reference_height_m=reference_height_m)


@dataclass(frozen=True)
class LicenseRecord:
    """VRMの出典記録。

    意図:
        「あとでINVENTORYに書く」を許すと書かれない。登録時に3項目を要求し、
        未入力なら既定キャラにできない形で止める（SPEC-UI-072 のライセンス記録）。

    See:
        SPEC-UI-072 / SPEC-UI-051
    """

    source_url: str = ""
    license_type: str = ""
    acquired_at: str = ""

    def missing_fields(self) -> list[str]:
        """未入力の項目名を返す。

        意図:
            既定ボタンの理由に「何が足りないか」を出させる。空文字の判定を散らさない。

        See:
            SPEC-UI-072
        """
        return [LICENSE_LABELS[k] for k in LICENSE_LABELS
                if not str(getattr(self, k)).strip()]

    @property
    def complete(self) -> bool:
        """3項目が揃っているか。

        意図:
            既定可否の条件を1か所に置く。

        See:
            SPEC-UI-072
        """
        return not self.missing_fields()

    def to_dict(self) -> dict[str, str]:
        """保存用の辞書にする。

        意図:
            レジストリのJSONとそのまま往復させる。

        See:
            SPEC-UI-072
        """
        return {"source_url": self.source_url, "license_type": self.license_type,
                "acquired_at": self.acquired_at}


class AvatarStore:
    """登録・適用・巻き戻しを扱う。

    意図:
        「登録」と「適用」を分ける。適用はポインタを1回だけ書き換える（アトミック）。
        適用のたびに世代を残し、直近3体を1クリックで戻せるようにする。

    See:
        SPEC-UI-072 / 検収基準 39
    """

    def __init__(self, root: str | Path, keep: int = 3,
                 reference_height_m: float = REFERENCE_HEIGHT_M):
        """保存場所と保持世代数を決める。

        Args:
            root: アバターのルート（例: A:\\workspace\\avatars）。
            keep: 保持する世代数（既定3）。
            reference_height_m: シーンの基準身長。

        See:
            SPEC-UI-072
        """
        self.root = Path(root)
        self.keep = keep
        self.reference_height_m = reference_height_m
        (self.root / "objects").mkdir(parents=True, exist_ok=True)
        (self.root / "gens").mkdir(parents=True, exist_ok=True)

    # ---- 登録 -----------------------------------------------------------
    def register(self, vrm_path: str | Path, report: VrmReport,
                 name: str | None = None, license: LicenseRecord | None = None,
                 avatar_id: str | None = None) -> dict[str, Any]:
        """VRMをコピーして登録する（元ファイルは動かさない）。

        Args:
            vrm_path: 選択された .vrm。
            report: 3D側で測った素性。
            name: 表示名。省略時はファイル名。
            license: 出典記録。省略時は空（既定にはできない）。
            avatar_id: 固定ID。省略時は内容ハッシュから作る。

        Raises:
            AvatarError: 実ファイルが無いとき。

        意図:
            同じVRMを2回登録しても増えないよう、内容ハッシュでIDを決める。
            不合格でも登録する（テスト用）。止めるのは「既定にする」だけ。

        See:
            SPEC-UI-072
        """
        src = Path(vrm_path)
        if not src.is_file():
            raise AvatarError("ファイルが見つかりません", str(src),
                              "パスを確認して、もう一度選んでください")
        aid = avatar_id or f"vrm-{hashlib.sha1(src.read_bytes()).hexdigest()[:8]}"
        dest = self.root / "objects" / f"{aid}{src.suffix or '.vrm'}"
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)

        result = inspect(report, self.reference_height_m)
        lic = license or LicenseRecord()
        record = {
            "avatar_id": aid,
            "name": name or src.stem,
            "file": str(dest),
            "inspection": result.to_dict(),
            "license": lic.to_dict(),
            "default": False,
            "registered_at": _now(),
        }
        registry = self._read_registry()
        registry = [r for r in registry if r["avatar_id"] != aid] + [record]
        self._write_registry(registry)
        return record

    def get(self, avatar_id: str) -> dict[str, Any]:
        """登録済み1件を取り出す。

        Raises:
            AvatarError: 未登録のIDのとき。

        意図:
            未登録は「無い」ではなく「もう一度登録して」と返す（3点報告）。

        See:
            SPEC-UI-072
        """
        for r in self._read_registry():
            if r["avatar_id"] == avatar_id:
                return r
        raise AvatarError("登録されていません", f"id={avatar_id}",
                          "一覧から選び直すか、VRMを登録してください")

    def list_all(self) -> list[dict[str, Any]]:
        """登録済みの一覧を返す。

        意図:
            既定を先頭に固定し、画面の並びを毎回変えない（探す手間を減らす）。

        See:
            SPEC-UI-072
        """
        rows = self._read_registry()
        return sorted(rows, key=lambda r: (not r.get("default"), r["name"]))

    # ---- 既定 -----------------------------------------------------------
    def set_default(self, avatar_id: str) -> dict[str, Any]:
        """既定キャラを切り替える（検査とライセンスの門を通す）。

        Args:
            avatar_id: 既定にする登録。

        Raises:
            AvatarError: 検査に block がある／ライセンスが未入力のとき。

        意図:
            「登録はできるが既定にはできない」を、理由つきで止める。
            止め方は3点報告（何が／なぜ／次に）。

        See:
            SPEC-UI-072
        """
        record = self.get(avatar_id)
        blocks = [f for f in record["inspection"]["findings"] if f["level"] == "block"]
        if blocks:
            raise AvatarError("既定にできません", blocks[0]["message"],
                              "骨格と表情を直したVRMを登録し直してください")
        lic = LicenseRecord(**record["license"])
        if not lic.complete:
            raise AvatarError("既定にできません",
                              "ライセンス記録が未入力: " + " / ".join(lic.missing_fields()),
                              "出典URL・ライセンス種別・取得日を入れてください")
        registry = self._read_registry()
        for r in registry:
            r["default"] = r["avatar_id"] == avatar_id
        self._write_registry(registry)
        return self.get(avatar_id)

    # ---- 適用・世代 -----------------------------------------------------
    def activate(self, avatar_id: str, state: str = "idle") -> dict[str, Any]:
        """いま使うアバターを切り替える（再起動なし・状態は保持）。

        Args:
            avatar_id: 適用する登録。
            state: 適用中だった状態（idle / working など）。そのまま引き継ぐ。

        Raises:
            AvatarError: 登録が無いとき、または実ファイルが消えているとき。

        意図:
            状態を引数で受け取り、そのまま新しい世代に書く。シーンの再構築をしないので
            「作業中に差し替えたら作業が止まる」が起きない。戻すための世代も同時に残す。

        See:
            SPEC-UI-072「適用」「ロールバック」/ 検収基準 37
        """
        record = self.get(avatar_id)
        if not Path(record["file"]).is_file():
            raise AvatarError("VRMの実ファイルがありません", record["file"],
                              "登録し直してください（元ファイルは動かしていません）")
        return self._commit(record, state, "activate")

    def rollback(self) -> dict[str, Any]:
        """直前の世代へ戻す。

        Raises:
            AvatarError: 世代が1つしかないとき。

        意図:
            戻すのも「適用」と同じ経路にする。special case を作ると、戻したあとの
            世代一覧や状態の引き継ぎが崩れる。

        See:
            SPEC-UI-072 / 検収基準 39
        """
        gens = self.history(limit=2)
        if len(gens) < 2:
            raise AvatarError("戻せません", "適用した世代が1つだけです",
                              "先に別のアバターを適用してください")
        prev = gens[1]
        record = self.get(prev["record"]["avatar_id"])
        return self._commit(record, prev.get("state", "idle"), "rollback")

    def current(self) -> dict[str, Any] | None:
        """いま有効なアバターを返す（未適用なら None）。

        意図:
            画面のヘッダーはここだけを見る。適用前は None を返し、勝手に既定を
            当てない（何が有効か分からない状態を可視化する）。

        See:
            SPEC-UI-072
        """
        path = self.root / "current.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def history(self, limit: int | None = None) -> list[dict[str, Any]]:
        """新しい順の世代を返す。

        Args:
            limit: 返す件数（省略時は全件）。

        意図:
            巻き戻しの候補と、画面のチップを同じ配列から作る。

        See:
            SPEC-UI-072
        """
        gens = sorted((p for p in (self.root / "gens").iterdir() if p.is_dir()),
                      reverse=True)
        rows = []
        for p in gens:
            f = p / "avatar.json"
            if not f.is_file():
                continue
            data = json.loads(f.read_text(encoding="utf-8"))
            data["generation"] = p.name
            rows.append(data)
        return rows[:limit] if limit else rows

    # ---- 内部 -----------------------------------------------------------
    def _commit(self, record: dict[str, Any], state: str, reason: str) -> dict[str, Any]:
        """世代を1つ作り、ポインタを書き換える。

        意図:
            書く順序を固定する（世代 → current.json）。逆にすると、current が
            存在しない世代を指す瞬間ができる。

        See:
            SPEC-UI-072
        """
        num = len(list((self.root / "gens").glob("gen-*"))) + 1
        gen = self.root / "gens" / f"gen-{num:04d}"
        gen.mkdir(parents=True, exist_ok=True)
        (gen / "avatar.json").write_text(
            json.dumps({"record": record, "state": state, "reason": reason},
                       ensure_ascii=False, indent=2), encoding="utf-8")

        current = {
            "avatar_id": record["avatar_id"],
            "name": record["name"],
            "file": record["file"],
            "scale": record["inspection"]["scale"],
            "state": state,
            "reason": reason,
            "generation": gen.name,
            "activated_at": _now(),
            "restart_required": False,
            "warnings": [f["message"] for f in record["inspection"]["findings"]
                         if f["level"] == "warn"],
        }
        (self.root / "current.json").write_text(
            json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        self._prune()
        return current

    def _prune(self) -> None:
        """保持数を超えた古い世代を消す。

        意図:
            世代はディスクを食う。3体で固定し、無制限に増やさない。

        See:
            SPEC-UI-072
        """
        gens = sorted((p for p in (self.root / "gens").iterdir() if p.is_dir()))
        for old in gens[:-self.keep] if len(gens) > self.keep else []:
            shutil.rmtree(old, ignore_errors=True)

    def _read_registry(self) -> list[dict[str, Any]]:
        """レジストリを読む。

        意図:
            ファイルが無い初回は空で始める（初期化処理を呼ばせない）。

        See:
            SPEC-UI-072
        """
        path = self.root / "avatars.json"
        if not path.is_file():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_registry(self, rows: list[dict[str, Any]]) -> None:
        """レジストリを書く。

        意図:
            `.part` に書いてから置き換える。書き込み中に落ちても一覧が壊れない。

        See:
            SPEC-UI-072
        """
        path = self.root / "avatars.json"
        tmp = path.with_suffix(".json.part")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def _now() -> str:
    """現在時刻をISO形式で返す。

    意図:
        記録の時刻形式を1か所に揃える（並べ替えと表示で使い回す）。

    See:
        SPEC-UI-072
    """
    return datetime.now().isoformat(timespec="seconds")

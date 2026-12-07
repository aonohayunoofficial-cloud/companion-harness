"""asset_registry — 生成AIで作る「肉」（背景・家具・小物・モーション・枠）の受け口

目的:
    骨（エージェント本体）を先に作り、そのエージェント自身に背景・家具・小物・動きを
    生成させて差し込む。そのための「スロット（穴）」と「検査」「世代」「出所記録」を持つ。

意図:
    スロットを先に切るのが本体。スロットには「何が入るか」ではなく「守るべき制約」
    （VRAM・ポリゴン・高さ・ループ）を書く。制約を書かずに生成させると、上手い絵が
    来た代わりに机の高さが変わり、カメラと当たり判定が全部ずれる。肉が骨を動かす。
    そこで「制約を満たすものだけスロットに入る」形にし、検査を通らないものは
    プレースホルダのまま据え置く。アプリは常に動く。

前提:
    - 生成そのものは行わない。ComfyUI／Hunyuan3D などが作ったファイルと実測を受け取る
    - 実測は生成側（または読み込み側）が行う。ここは判定と記録だけ
    - 空のスロットはプレースホルダで解決する（無い状態を作らない）

参照:
    SPEC-CHAR-004 v1.19 / SPEC-UI-082 / 053 / 062 / 067
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

SCENE_VRAM_BUDGET_MB = 500
"""シーン全体（背景＋机＋小物＋キャラ）の上限。ComfyUI の取り分を侵食しない。"""

DEFAULT_LICENSE_LABELS = {
    "license_type": "ライセンス種別",
    "source_url": "出典URL",
}
"""外から持ち込んだ素材に必要な記録（生成物には不要）。"""

GENERATED_LABELS = {
    "model": "生成モデル",
    "prompt": "プロンプト",
    "seed": "シード",
}
"""生成物に必要な記録。再現できない生成物は、直せない素材になる。"""


class AssetError(Exception):
    """スロットに入れられないときのエラー。

    意図:
        UIに出すのは「何が／なぜ／次に」の3点（SPEC-UI-063-A）。素材の差し替えでも
        失敗の見せ方を変えない。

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
            str() だけだと理由が落ちる。3点をそのまま運ぶ。

        See:
            SPEC-UI-063-A
        """
        return {"what": self.what, "why": self.why, "next_step": self.next_step}


@dataclass(frozen=True)
class Slot:
    """生成物を受け取る穴。

    意図:
        「どこに何が入るか」ではなく「何を守るか」を持つ。制約が先、素材が後。
        制約なしのスロットは、生成AIの出力に骨の寸法を決めさせることになる。

    See:
        SPEC-UI-082
    """

    id: str
    kind: str
    label: str
    description: str
    vram_mb: float = 0.0
    polygons: int | None = None
    height_m: float | None = None
    loop: bool | None = None
    placeholder: str = ""
    fill: str = "generated"

    def to_dict(self) -> dict[str, Any]:
        """保存・表示用の辞書にする。

        意図:
            スロット表をJSONに落として、画面とバッチで同じ表を読む。

        See:
            SPEC-UI-082
        """
        return {"id": self.id, "kind": self.kind, "label": self.label,
                "description": self.description, "vram_mb": self.vram_mb,
                "polygons": self.polygons, "height_m": self.height_m,
                "loop": self.loop, "placeholder": self.placeholder, "fill": self.fill}


SLOTS: tuple[Slot, ...] = (
    Slot("room.backdrop", "scene", "部屋の背景",
         "壁・床・天井のみの equirect 2:1。albedo+AO だけ焼く（光・影・窓穴は焼かない）",
         vram_mb=180, placeholder="placeholder_backdrop"),
    Slot("room.desk", "prop", "机", "作業机。天板の高さは固定（カメラが合わせる）",
         polygons=24000, height_m=0.72, placeholder="placeholder_desk"),
    Slot("room.prop.small", "prop", "小物一式", "文房具・カップなど。数点をまとめて1束",
         polygons=18000, placeholder="placeholder_props"),
    Slot("room.box.warn", "prop", "警告段ボール", "Aドライブの逼迫を知らせる箱。開閉する",
         polygons=9000, placeholder="placeholder_box_warn"),
    Slot("motion.idle", "motion", "待機モーション", "呼吸と重心移動。ループする",
         loop=True, placeholder="placeholder_motion"),
    Slot("motion.fidget", "motion", "あたふた", "3方向。箱を漁る・慌てる・戻る",
         loop=False, placeholder="placeholder_motion"),
    Slot("ui.frame", "frame", "ウィンドウ枠", "Tauriの枠。透過・最前面・角丸",
         placeholder="placeholder_frame"),
)
"""骨が最初に切る穴。ここに生成物が入る。"""


@dataclass(frozen=True)
class AssetReport:
    """生成側が返す実測値。

    意図:
        「測った値」だけを置き、合否は inspect() が決める。実測と判定を混ぜると、
        プレビューと適用で違う結論になる（VRMの検査と同じ理由）。

    See:
        SPEC-UI-082
    """

    width: int | None = None
    height: int | None = None
    channels: int = 4
    has_alpha: bool = False
    polygons: int | None = None
    height_m: float | None = None
    loop: bool | None = None
    root_motion: bool = False
    bones: frozenset[str] = frozenset()

    @classmethod
    def texture(cls, width: int, height: int, channels: int = 4,
                has_alpha: bool = False) -> "AssetReport":
        """テクスチャ・パノラマの実測値を作る。

        Args:
            width: 幅（px）。
            height: 高さ（px）。
            channels: チャンネル数（RGB=3 / RGBA=4）。
            has_alpha: 透過を持つか。

        意図:
            背景・パノラマ・枠を同じ形で測る。生成側ごとに測り方を変えない。

        See:
            SPEC-UI-082
        """
        return cls(width=width, height=height, channels=channels, has_alpha=has_alpha)

    @classmethod
    def prop(cls, polygons: int, height_m: float | None = None) -> "AssetReport":
        """家具・小物の実測値を作る。

        Args:
            polygons: 三角形数。
            height_m: ワールド座標での高さ（メートル）。

        意図:
            高さを必ず持たせるのは、机の天板とカメラの高さが連動しているため。
            測れない場合は None で返し、配置時に手で合わせる（黙って0にしない）。

        See:
            SPEC-UI-082
        """
        return cls(polygons=polygons, height_m=height_m)

    @classmethod
    def motion(cls, loop: bool, root_motion: bool = False,
               bones: Any = ()) -> "AssetReport":
        """モーションの実測値を作る。

        Args:
            loop: ループするクリップか。
            root_motion: ルート（腰）に移動が焼かれているか。
            bones: 動かすボーン名のリスト。

        意図:
            ループとルートモーションの2つは、見た目では分からず再生して初めて壊れる。
            生成物を受け取る時点で必ず測る項目にする。

        See:
            SPEC-UI-082
        """
        return cls(loop=loop, root_motion=root_motion,
                   bones=frozenset(str(b).strip().casefold() for b in bones))

    def vram_mb(self) -> float:
        """この素材が占めるVRAMを概算する。

        意図:
            上限判定を「枚数」ではなく「MB」で行う。4096の4枚と8192の1枚は同じに見えて
            4倍違う。ミップマップ込みで 4/3 倍して見積もる。

        See:
            SPEC-UI-082
        """
        if not self.width or not self.height:
            return 0.0
        return self.width * self.height * self.channels * (4 / 3) / (1024 ** 2)


@dataclass(frozen=True)
class Finding:
    """検査で見つかった1件。

    意図:
        block はスロットに入れない、warn は入れるが黙らない。この2段だけにする。

    See:
        SPEC-UI-082
    """

    code: str
    level: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """保存用の辞書にする。

        意図:
            レジストリにそのまま書ける形にする。

        See:
            SPEC-UI-082
        """
        return {"code": self.code, "level": self.level, "message": self.message}


@dataclass(frozen=True)
class Inspection:
    """検査の結論。

    意図:
        ok を findings から導く。フラグを別に持つと、警告を足したときに食い違う。

    See:
        SPEC-UI-082
    """

    findings: list[Finding]
    vram_mb: float = 0.0

    @property
    def blocks(self) -> list[Finding]:
        """スロットに入れられない指摘を返す。

        意図:
            ボタンの disabled と赤い行を同じ配列から作る。

        See:
            SPEC-UI-082
        """
        return [f for f in self.findings if f.level == "block"]

    @property
    def warnings(self) -> list[Finding]:
        """入れるが黙らない指摘を返す。

        意図:
            予算の余裕が少ない等は止めない。止めないが消さない。

        See:
            SPEC-UI-082
        """
        return [f for f in self.findings if f.level == "warn"]

    @property
    def ok(self) -> bool:
        """スロットに入れられるか。

        意図:
            合否の単一の入口。

        See:
            SPEC-UI-082
        """
        return not self.blocks

    def summary(self) -> str:
        """1行の結論を返す。

        意図:
            不合格の理由は1行で出す（SPEC-UI-072 と同じ見せ方）。

        See:
            SPEC-UI-082
        """
        if self.blocks:
            return self.blocks[0].message
        return f"検査OK（{self.vram_mb:.0f}MB" + (f"・警告{len(self.warnings)}件）" if self.warnings else "）")

    def to_dict(self) -> dict[str, Any]:
        """保存用の辞書にする。

        意図:
            再起動後に再検査しない（素材を読み込まずに一覧を出せる）。

        See:
            SPEC-UI-082
        """
        return {"ok": self.ok, "vram_mb": round(self.vram_mb, 1),
                "findings": [f.to_dict() for f in self.findings]}


def inspect(slot: Slot, report: AssetReport) -> Inspection:
    """スロットの制約に対して実測を判定する。

    Args:
        slot: 入れる穴（制約を持つ）。
        report: 生成側が測った値。

    意図:
        制約の解釈を1か所に置く。生成のたびに「どう判定するか」を書き直すと、
        同じ素材が入口によって通ったり止まったりする。

    See:
        SPEC-UI-082
    """
    findings: list[Finding] = []

    if slot.kind in ("scene", "texture", "frame"):
        if not report.width or not report.height:
            findings.append(Finding("NO_SIZE", "block",
                                    "解像度が取れません。画像として読めていない可能性があります"))
        else:
            mb = report.vram_mb()
            if slot.vram_mb and mb > slot.vram_mb * 1.05:
                findings.append(Finding("VRAM_OVER", "block",
                                        f"VRAMが上限超え（{mb:.0f}MB / 上限 {slot.vram_mb:.0f}MB）。"
                                        "解像度を下げるか分割してください"))
            elif slot.vram_mb and mb > slot.vram_mb * 0.9:
                findings.append(Finding("VRAM_TIGHT", "warn",
                                        f"VRAMが上限の9割（{mb:.0f}MB / {slot.vram_mb:.0f}MB）。"
                                        "他の素材を足す余裕がありません"))
            else:
                mb = mb if slot.vram_mb else mb
    else:
        mb = 0.0

    if slot.kind == "prop":
        if report.polygons is None:
            findings.append(Finding("NO_POLY", "block", "ポリゴン数が取れません"))
        elif slot.polygons and report.polygons > slot.polygons * 1.1:
            findings.append(Finding("POLY_OVER", "block",
                                    f"ポリゴン超過（{report.polygons:,} / 目安 {slot.polygons:,}）。"
                                    "削減してから入れてください"))
        if slot.height_m and report.height_m:
            gap = report.height_m / slot.height_m - 1
            if abs(gap) > 0.03:
                findings.append(Finding("HEIGHT_GAP", "block",
                                        f"高さが合いません（{report.height_m:.2f}m / 基準 {slot.height_m:.2f}m）。"
                                        "カメラと当たり判定がずれます"))
        elif slot.height_m and not report.height_m:
            findings.append(Finding("HEIGHT_UNKNOWN", "warn",
                                    "高さが未測定。配置時に天板の高さを手で合わせます"))

    if slot.kind == "motion":
        if report.loop is not None and slot.loop is not None and report.loop != slot.loop:
            findings.append(Finding("LOOP_MISMATCH", "block",
                                    "ループ設定が違います（待機はループ、あたふたは単発）"))
        if report.root_motion:
            findings.append(Finding("ROOT_MOTION", "block",
                                    "腰に移動が焼かれています。その場で再生すると滑ります"))

    return Inspection(findings=findings, vram_mb=mb)


@dataclass(frozen=True)
class Provenance:
    """素材の出所。生成物と持ち込みで要求が違う。

    意図:
        「あとでINVENTORYに書く」を許すと書かれない。生成物には再現に必要な3点
        （モデル・プロンプト・シード）、持ち込みには権利の2点を要求する。

    See:
        SPEC-UI-053 / 082
    """

    source: str = "generated"
    model: str = ""
    prompt: str = ""
    seed: str = ""
    workflow: str = ""
    license_type: str = ""
    source_url: str = ""
    generated_at: str = ""

    def missing(self) -> list[str]:
        """未記録の項目名を返す。

        意図:
            「何が足りないか」を名指しして止める。空文字判定を散らさない。

        See:
            SPEC-UI-082
        """
        if self.source == "external":
            return [v for k, v in DEFAULT_LICENSE_LABELS.items()
                    if not str(getattr(self, k)).strip()]
        return [v for k, v in GENERATED_LABELS.items()
                if not str(getattr(self, k)).strip()]

    @property
    def complete(self) -> bool:
        """記録が揃っているか。

        意図:
            適用可否の条件を1か所に置く。

        See:
            SPEC-UI-082
        """
        return not self.missing()

    def to_dict(self) -> dict[str, str]:
        """保存用の辞書にする。

        意図:
            JSONと往復させる。

        See:
            SPEC-UI-082
        """
        return {"source": self.source, "model": self.model, "prompt": self.prompt,
                "seed": self.seed, "workflow": self.workflow,
                "license_type": self.license_type, "source_url": self.source_url,
                "generated_at": self.generated_at}


class AssetStore:
    """スロットへの登録・適用・巻き戻し。

    意図:
        「生成 → 検査 → 配置」を分ける。配置はスロットのポインタを1回だけ書き換える。
        スロットごとに世代を持つので、机だけ戻す・背景だけ戻すができる。

    See:
        SPEC-UI-082
    """

    def __init__(self, root: str | Path, slots: tuple[Slot, ...] = SLOTS,
                 keep: int = 3):
        """保存場所と保持世代数を決める。

        Args:
            root: 素材のルート（例: A:\\workspace\\assets）。
            slots: スロット表。省略時は既定表。
            keep: スロットごとに保持する世代数（既定3）。

        See:
            SPEC-UI-082
        """
        self.root = Path(root)
        self.slots = {s.id: s for s in slots}
        self.keep = keep
        (self.root / "objects").mkdir(parents=True, exist_ok=True)

    def slot(self, slot_id: str) -> Slot:
        """スロットを引く。

        Raises:
            AssetError: 未定義のスロットのとき。

        意図:
            未定義は「無い」ではなく「先にスロットを切って」と返す。

        See:
            SPEC-UI-082
        """
        s = self.slots.get(slot_id)
        if not s:
            raise AssetError("スロットがありません", f"id={slot_id}",
                             "SLOTS に穴を先に定義してください")
        return s

    def register(self, slot_id: str, file_path: str | Path, report: AssetReport,
                 provenance: Provenance, asset_id: str | None = None) -> dict[str, Any]:
        """生成物を登録する（検査はするが、まだ配置しない）。

        Args:
            slot_id: 入れる穴。
            file_path: 生成されたファイル。
            report: 実測値。
            provenance: 出所の記録。
            asset_id: 固定ID。省略時は内容ハッシュ。

        Raises:
            AssetError: 実ファイルが無いとき。

        意図:
            登録と配置を分ける。検査に落ちた素材も「作った記録」としては残す
            （どこで崩れたかの追跡に使う。SPEC-UI-053）。

        See:
            SPEC-UI-082
        """
        slot = self.slot(slot_id)
        src = Path(file_path)
        if not src.is_file():
            raise AssetError("ファイルがありません", str(src),
                             "生成の出力先を確認してください")
        aid = asset_id or f"{slot_id.replace('.', '-')}-{hashlib.sha1(src.read_bytes()).hexdigest()[:8]}"
        dest = self.root / "objects" / f"{aid}{src.suffix}"
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        result = inspect(slot, report)
        record = {
            "asset_id": aid,
            "slot": slot_id,
            "file": str(dest),
            "inspection": result.to_dict(),
            "provenance": provenance.to_dict(),
            "registered_at": _now(),
        }
        rows = self._read_registry()
        rows = [r for r in rows if r["asset_id"] != aid] + [record]
        self._write_registry(rows)
        return record

    def activate(self, asset_id: str) -> dict[str, Any]:
        """素材をスロットへ配置する。

        Args:
            asset_id: 登録済みの素材。

        Raises:
            AssetError: 未登録・検査に落ちた・出所が未記録のとき。

        意図:
            3つの門（登録済み／制約を満たす／記録が揃う）をここで一括で通す。
            通らないものは入れず、プレースホルダのまま据え置く（アプリは止めない）。

        See:
            SPEC-UI-082
        """
        record = self.get(asset_id)
        if not record["inspection"]["ok"]:
            blocks = [f for f in record["inspection"]["findings"] if f["level"] == "block"]
            raise AssetError("配置できません", blocks[0]["message"],
                             "制約に合わせて作り直してください")
        prov = Provenance(**record["provenance"])
        if not prov.complete:
            raise AssetError("配置できません",
                             "出所が未記録: " + " / ".join(prov.missing()),
                             "生成モデル・プロンプト・シード（持ち込みはライセンス）を入れてください")
        return self._commit(record)

    def resolve(self) -> dict[str, dict[str, Any]]:
        """全スロットの現状を返す（空はプレースホルダで埋める）。

        意図:
            画面と3Dはここだけを見る。「無い」状態を作らないので、生成が1つも
            終わっていなくてもアプリは起動して動く。

        See:
            SPEC-UI-082
        """
        current = self._read_current()
        out = {}
        for sid, slot in self.slots.items():
            hit = current.get(sid)
            if hit:
                out[sid] = {**hit, "placeholder": False, "label": slot.label}
            else:
                out[sid] = {"asset_id": None, "slot": sid, "file": None,
                            "placeholder": True, "placeholder_id": slot.placeholder,
                            "label": slot.label, "warnings": []}
        return out

    def rollback(self, slot_id: str) -> dict[str, Any]:
        """スロットを直前の世代へ戻す。

        Args:
            slot_id: 戻す穴。

        Raises:
            AssetError: そのスロットの世代が1つしかないとき。

        意図:
            肉付けは試行錯誤になる。1つずつ戻せないと、机を直すために背景まで作り直す
            ことになる。

        See:
            SPEC-UI-082
        """
        gens = self.history(slot_id, limit=2)
        if len(gens) < 2:
            raise AssetError("戻せません", f"{slot_id} の世代が1つだけです",
                             "先に別の素材を配置してください")
        record = self.get(gens[1]["asset_id"])
        self._prune(slot_id)
        return self._commit(record, reason="rollback")

    def history(self, slot_id: str, limit: int | None = None) -> list[dict[str, Any]]:
        """スロットの世代を新しい順で返す。

        Args:
            slot_id: 対象の穴。
            limit: 返す件数。

        意図:
            巻き戻しの候補と画面のチップを同じ配列から作る。

        See:
            SPEC-UI-082
        """
        d = self.root / "gens" / slot_id.replace(".", "_")
        if not d.is_dir():
            return []
        rows = []
        for p in sorted((x for x in d.iterdir() if x.is_dir()), reverse=True):
            f = p / "asset.json"
            if f.is_file():
                data = json.loads(f.read_text(encoding="utf-8"))
                data["generation"] = p.name
                rows.append(data)
        return rows[:limit] if limit else rows

    def budget(self) -> dict[str, Any]:
        """シーンのVRAM合計と上限を返す。

        意図:
            スロット単体は通っても、合計で予算を超えることがある。合計を1か所で見る。

        See:
            SPEC-UI-082 / 062
        """
        used = 0.0
        rows = []
        for sid, s in self.slots.items():
            if s.kind in ("scene", "texture", "frame"):
                used += s.vram_mb
                rows.append({"slot": sid, "label": s.label, "vram_mb": s.vram_mb})
        return {"used_mb": used, "limit_mb": SCENE_VRAM_BUDGET_MB,
                "ok": used <= SCENE_VRAM_BUDGET_MB, "rows": rows}

    def get(self, asset_id: str) -> dict[str, Any]:
        """登録済みの素材を1件返す。

        Raises:
            AssetError: 未登録のとき。

        意図:
            未登録は「もう一度生成して」と返す（3点報告）。

        See:
            SPEC-UI-082
        """
        for r in self._read_registry():
            if r["asset_id"] == asset_id:
                return r
        raise AssetError("登録されていません", f"id={asset_id}",
                         "生成し直すか、一覧から選び直してください")

    # ---- 内部 -----------------------------------------------------------
    def _commit(self, record: dict[str, Any], reason: str = "activate") -> dict[str, Any]:
        """世代を1つ作り、スロットのポインタを書き換える。

        意図:
            書く順序を固定する（世代 → current.json）。逆にすると、存在しない世代を
            指す瞬間ができる。

        See:
            SPEC-UI-082
        """
        sid = record["slot"]
        d = self.root / "gens" / sid.replace(".", "_")
        d.mkdir(parents=True, exist_ok=True)
        num = len([x for x in d.iterdir() if x.is_dir()]) + 1
        gen = d / f"gen-{num:04d}"
        gen.mkdir(parents=True, exist_ok=True)
        (gen / "asset.json").write_text(
            json.dumps({"asset_id": record["asset_id"], "reason": reason},
                       ensure_ascii=False, indent=2), encoding="utf-8")

        cur = self._read_current()
        cur[sid] = {
            "asset_id": record["asset_id"],
            "slot": sid,
            "file": record["file"],
            "generation": gen.name,
            "activated_at": _now(),
            "restart_required": False,
            "warnings": [f["message"] for f in record["inspection"]["findings"]
                         if f["level"] == "warn"],
        }
        path = self.root / "current.json"
        tmp = path.with_suffix(".json.part")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        self._prune(sid)
        return cur[sid]

    def _prune(self, slot_id: str) -> None:
        """保持数を超えた古い世代を消す。

        意図:
            試行錯誤で世代が増え続ける。スロットごとに3で固定する。

        See:
            SPEC-UI-082
        """
        d = self.root / "gens" / slot_id.replace(".", "_")
        if not d.is_dir():
            return
        gens = sorted(x for x in d.iterdir() if x.is_dir())
        for old in gens[:-self.keep] if len(gens) > self.keep else []:
            shutil.rmtree(old, ignore_errors=True)

    def _read_current(self) -> dict[str, Any]:
        """スロットの現状を読む。

        意図:
            初回は空で始める（初期化を呼ばせない）。

        See:
            SPEC-UI-082
        """
        path = self.root / "current.json"
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _read_registry(self) -> list[dict[str, Any]]:
        """登録の一覧を読む。

        意図:
            検査に落ちた素材も残す（失敗の追跡）。

        See:
            SPEC-UI-082
        """
        path = self.root / "assets.json"
        if not path.is_file():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_registry(self, rows: list[dict[str, Any]]) -> None:
        """登録の一覧を書く。

        意図:
            `.part` 経由で置き換える。書き込み中に落ちても一覧が壊れない。

        See:
            SPEC-UI-082
        """
        path = self.root / "assets.json"
        tmp = path.with_suffix(".json.part")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def _now() -> str:
    """現在時刻をISO形式で返す。

    意図:
        記録の時刻形式を1か所に揃える。

    See:
        SPEC-UI-082
    """
    return datetime.now().isoformat(timespec="seconds")

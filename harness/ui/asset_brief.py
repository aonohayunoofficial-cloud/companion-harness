"""asset_brief — スロットの制約から生成AIへの依頼を組み立てる

目的:
    「穴を切る → 生成 → 検査 → 配置」を1コマンドにする。スロットが持つ制約から、
    プロンプト・ネガティブ・解像度・シード・ワークフローを機械的に組み立てる。

意図:
    依頼文を手で書くと、制約が依頼文に写されない。写されないまま生成すると、
    「24kポリゴン以下」と言い忘れた机が返ってきて、毎回作り直しになる。
    制約の出所をスロット1つに固定し、依頼文はそこから導出する。
    あわせて、その生成で**外れやすい点を2つまで先に言う**（SPEC-UI-065 の先読み）。

前提:
    - 生成は行わない。依頼（Brief）を作るところまで
    - 制約は asset_registry.Slot から読む。ここに数値を書き写さない
    - 絵柄の文言はスロットごとに1か所（BRIEF_TEXT）に置く

参照:
    SPEC-CHAR-004 v1.19 / SPEC-UI-082 / 065 / 067
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .asset_registry import SLOTS, Slot

STYLE_BASE = ("clean anime background art, soft studio lighting, muted warm palette, "
              "no text, no watermark, no people")
"""全スロット共通の絵柄。ここを変えると全素材の統一感が変わる（1か所だけ）。"""

NEGATIVE_BASE = ("text, watermark, signature, logo, blurry, lowres, jpeg artifacts, "
                 "extra limbs, deformed, people, human, character")
"""全スロット共通のネガティブ。人物の混入は背景に最も多い事故。"""


@dataclass(frozen=True)
class BriefText:
    """スロットごとの文言。

    意図:
        「何を作るか」の言葉は制約と違って機械で導けない。1か所に集めて、
        絵柄を揃えたいときに全部を直せるようにする。

    See:
        SPEC-UI-082
    """

    subject: str
    detail: str = ""
    negative: str = ""
    workflow: str = "sd15_txt2img.json"
    size: tuple[int, int] | None = None
    notes: tuple[str, ...] = ()


BRIEF_TEXT: dict[str, BriefText] = {
    "room.backdrop": BriefText(
        subject="a small quiet studio room, desk by a window, warm afternoon light",
        detail="wide panorama, empty room without furniture, flat perspective, 2:1",
        negative="furniture, desk, chair, clutter",
        size=(4096, 2048),
        notes=("4096x2048 で 43MB。8192x4096 は 171MB で上限180MBの95%（警告）",
               "家具を焼き込むと机の差し替えで二重になる"),
    ),
    "room.desk": BriefText(
        subject="a simple wooden work desk, top surface only, no chair",
        detail="isometric-free, neutral PBR material, 24k triangles target",
        negative="chair, monitor, keyboard, clutter, room",
        workflow="hunyuan3d.json",
        notes=("天板の高さ 0.72m ±3% を厳守。超えるとカメラと当たり判定がずれる",
               "脚は4本・厚み6cm以下。太いとキャラの膝が抜ける"),
    ),
    "room.prop.small": BriefText(
        subject="small desk props: a mug, a pen cup, a stack of sticky notes",
        detail="one bundle, 18k triangles total, separate objects not merged",
        workflow="hunyuan3d.json",
        notes=("1束にまとめる。個別に増やすとスロットが増えて管理できない",)),
    "room.box.warn": BriefText(
        subject="a cardboard box with a hinged lid, slightly worn edges",
        detail="opens upward, 9k triangles, no labels burned in",
        workflow="hunyuan3d.json",
        notes=("ラベルはテクスチャに焼かず、UI側で貼る（文言が変わるため）",)),
    "motion.idle": BriefText(
        subject="idle breathing motion, weight shift, subtle head turn",
        detail="4 seconds, loop, no root motion",
        workflow="mixamo.json",
        notes=("ループの継ぎ目を必ず確認。最後の1フレームと最初の1フレームが一致しないと跳ねる",)),
    "motion.fidget": BriefText(
        subject="flustered fidget: reaching into a box, startled reaction, settling back",
        detail="3 variations, non-loop, 1.5s each",
        workflow="mixamo.json",
        notes=("3方向を別クリップにする。1本に繋ぐと途中で切ったとき不自然",)),
    "ui.frame": BriefText(
        subject="desktop app window frame",
        detail="Tauri native frame, rounded 12px, thin 1px border",
        workflow="",  # 生成しない（CSSで作る）
        notes=("枠は生成しない。Tauriの設定で作る（生成物を枠にすると角丸が甘い）",)),
}
"""スロットID → 文言。SLOTS と1対1であることをテストで固定する。"""


@dataclass(frozen=True)
class Brief:
    """生成AIへの依頼1件。

    意図:
        プロンプト文字列だけを渡すと、解像度やシードが会話の外に落ちる。
        依頼と検査条件を同じ構造体で持ち、生成後にそのまま突き合わせる。

    See:
        SPEC-UI-082
    """

    slot_id: str
    kind: str
    positive: str
    negative: str
    workflow: str
    size: tuple[int, int] | None
    seed: int
    constraints: dict[str, Any]
    risks: tuple[str, ...]
    notes: tuple[str, ...]

    def prompt(self, style: str = STYLE_BASE) -> str:
        """実際にワークフローへ渡すポジティブ文。

        Args:
            style: 絵柄の共通部分。既定は STYLE_BASE。

        意図:
            画面に出す文と、実際に渡す文を同じ関数から作る。表示だけ直して
            実行が古い、を防ぐ。

        See:
            SPEC-UI-082
        """
        return f"{self.positive}, {style}"

    def to_dict(self) -> dict[str, Any]:
        """保存・表示用の辞書にする。

        意図:
            依頼をJSONで残す。生成が崩れたとき、同じ依頼を引き直せるようにする。

        See:
            SPEC-UI-082
        """
        return {"slot_id": self.slot_id, "kind": self.kind,
                "positive": self.positive, "negative": self.negative,
                "workflow": self.workflow,
                "size": list(self.size) if self.size else None,
                "seed": self.seed, "constraints": self.constraints,
                "risks": list(self.risks), "notes": list(self.notes)}


def compose(slot: Slot, seed: int = 0, style: str = STYLE_BASE) -> Brief:
    """スロットから依頼を組み立てる。

    Args:
        slot: 穴（制約の出所）。
        seed: シード。0 は「未指定＝毎回違う」の意味で使わない（再現性を優先）。
        style: 絵柄の共通部分。

    Raises:
        KeyError: スロットに対応する文言が無いとき。

    意図:
        制約はスロットから、言葉は BRIEF_TEXT から。2つを混ぜないことで、
        「制約だけ変えたのに依頼文が古い」が起きない。

    See:
        SPEC-UI-082 / 065
    """
    text = BRIEF_TEXT[slot.id]
    constraints = {
        "vram_mb": slot.vram_mb or None,
        "polygons": slot.polygons,
        "height_m": slot.height_m,
        "loop": slot.loop,
        "size": list(text.size) if text.size else None,
    }
    positive = ", ".join(x for x in (text.subject, text.detail) if x)
    negative = ", ".join(x for x in (text.negative, NEGATIVE_BASE) if x)
    return Brief(slot_id=slot.id, kind=slot.kind, positive=positive,
                 negative=negative, workflow=text.workflow, size=text.size,
                 seed=seed, constraints=constraints, risks=text.notes[:2],
                 notes=text.notes)


def to_comfy_payload(brief: Brief, workflow_path: str | Path,
                     positive_node: str = "6", negative_node: str = "7",
                     seed_node: str = "3", size_node: str | None = None,
                     style: str = STYLE_BASE) -> dict[str, Any]:
    """Brief を ComfyUI の /prompt に渡せる形にする。

    Args:
        brief: 依頼。
        workflow_path: API形式のワークフローJSON。
        positive_node: ポジティブ文を入れるノードID。
        negative_node: ネガティブ文を入れるノードID。
        seed_node: シードを入れるノードID。
        size_node: 解像度を入れるノードID（空なら触らない）。
        style: 絵柄の共通部分。

    Raises:
        FileNotFoundError: ワークフローが無いとき。
        KeyError: ノードIDがワークフローに無いとき。

    意図:
        ノードIDをここで解決し、存在しなければ**黙って別の場所に入れない**。
        ワークフローを差し替えたときに気づけるように、例外で止める。

    See:
        IMPL-GEN-001 / SPEC-UI-071
    """
    path = Path(workflow_path)
    graph = json.loads(path.read_text(encoding="utf-8"))
    graph[positive_node]["inputs"]["text"] = brief.prompt(style)
    graph[negative_node]["inputs"]["text"] = brief.negative
    graph[seed_node]["inputs"]["seed"] = brief.seed
    if size_node and brief.size:
        graph[size_node]["inputs"]["width"] = brief.size[0]
        graph[size_node]["inputs"]["height"] = brief.size[1]
    return graph


def missing_briefs(slots: tuple[Slot, ...] = SLOTS) -> list[str]:
    """文言が無いスロットを返す。

    Args:
        slots: 検査する穴の一覧。

    意図:
        穴だけ切って文言を書き忘れたスロットを、生成の直前ではなくテストで見つける。

    See:
        SPEC-UI-082
    """
    return [s.id for s in slots if s.id not in BRIEF_TEXT]


def extra_briefs(slots: tuple[Slot, ...] = SLOTS) -> list[str]:
    """対応する穴が無い文言を返す。

    Args:
        slots: 現行の穴の一覧。

    意図:
        穴を消したのに文言が残ると、誰も使わない依頼が保守対象になる。

    See:
        SPEC-UI-082
    """
    ids = {s.id for s in slots}
    return [k for k in BRIEF_TEXT if k not in ids]

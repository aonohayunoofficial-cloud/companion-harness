"""surface_slots — 壁・床・天井・机の「本物のテクスチャ」を受け取る口

目的:
    いまの壁・床・机は単色（M() の albedo）で出来ている。本物の質感を入れるには
    テクスチャの差し込み口が要る。色を HTML に書かず、ファイルの有無だけで切り替える。

意図:
    スロットは「無ければ今の見た目のまま」で動く。空のスロットを理由に画面が壊れない。
    入った瞬間から PBR の map が効き、wash / warm の色調整は掛け算として残る
    （テクスチャを入れても時間帯の光は今までどおり動く）。

前提:
    - 1スロットにつき4枚まで: albedo / normal / roughness / ao
    - 画像は 2 の冪（512 / 1024 / 2048）。継ぎ目が出るので repeat を掛けて貼る
    - パスは HTML から見える場所（gen_shell_v3.py が相対URLへ変換して埋める）

参照:
    SPEC-UI-082 / 088 / IMPL-UI-109
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAP_KINDS = ("albedo", "normal", "roughness", "ao")
"""1スロットが受け取る画像の種類。法線は OpenGL 規約（+Y up）で焼く。"""


@dataclass(frozen=True)
class SurfaceSlot:
    """面1枚ぶんの差し込み口。"""

    slot_id: str
    label: str
    base_color: str
    """テクスチャが無いときに使う色（HTML 側の M() と同じ値）。"""
    repeat: tuple[float, float] = (1.0, 1.0)
    """テクスチャの貼り付け回数。床は広いので大きめ。"""
    roughness: float = 0.9
    maps: dict[str, str] = field(default_factory=dict)
    """種類 → ファイルパス（埋まっているものだけ）。"""

    def filled(self) -> bool:
        return bool(self.maps)


SLOTS: tuple[SurfaceSlot, ...] = (
    SurfaceSlot("floor", "床", "#4a4034", (6.0, 6.0), 0.95),
    SurfaceSlot("wall.back", "奥の壁", "#3a3348", (3.0, 1.6), 0.95),
    SurfaceSlot("wall.left", "左の壁", "#352e42", (2.4, 1.6), 0.95),
    SurfaceSlot("ceiling", "天井", "#2b2634", (2.0, 2.0), 0.95),
    SurfaceSlot("desk", "机の天板", "#5a4232", (2.0, 1.0), 0.8),
)

BY_ID: dict[str, SurfaceSlot] = {s.slot_id: s for s in SLOTS}


class SurfaceError(Exception):
    """スロットの指定が壊れているときのエラー。"""


def scan(root: str | Path | None) -> dict[str, SurfaceSlot]:
    """素材フォルダを走査して、埋まっているスロットを返す。

    期待する並び（サブフォルダ名は自由、ファイル名で判定する）:
        <root>/floor_albedo.png, floor_normal.png, floor_roughness.png, floor_ao.png
        <root>/wall_back_albedo.png ...
    ファイル名は `<slot_id の . を _ に置換>_<種類>.<拡張子>`。
    """
    if not root:
        return {k: v for k, v in BY_ID.items()}
    base = Path(root)
    if not base.exists():
        return {k: v for k, v in BY_ID.items()}
    found: dict[str, dict[str, str]] = {}
    for f in sorted(base.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        stem = f.stem.lower()
        for slot in SLOTS:
            key = slot.slot_id.replace(".", "_")
            for kind in MAP_KINDS:
                if stem == f"{key}_{kind}":
                    found.setdefault(slot.slot_id, {})[kind] = str(f)
    out: dict[str, SurfaceSlot] = {}
    for slot in SLOTS:
        m = found.get(slot.slot_id, {})
        out[slot.slot_id] = SurfaceSlot(slot.slot_id, slot.label, slot.base_color,
                                        slot.repeat, slot.roughness, m)
    return out


def missing(textures: dict[str, SurfaceSlot]) -> list[str]:
    """まだ埋まっていないスロットの一覧（人が読む形）。"""
    return [f"{s.slot_id}（{s.label}）" for s in textures.values() if not s.filled()]


def to_json(textures: dict[str, SurfaceSlot], url_for=None) -> str:
    """HTML へ渡す JSON。url_for があればパスを相対URLへ変換する。"""
    data: dict[str, Any] = {}
    for sid, s in textures.items():
        if not s.filled():
            continue
        data[sid] = {
            "repeat": list(s.repeat),
            "roughness": s.roughness,
            "maps": {k: (url_for(v) if url_for else v) for k, v in s.maps.items()},
        }
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def report(textures: dict[str, SurfaceSlot]) -> str:
    """取り込み状況を1画面で見るための表（check_assets が使う）。

    「—」は異常ではない。画像が無い面は base_color の単色で描画される（仕様）。
    この表は「本物の質感が何枚入ったか」の充足表であって、合否判定ではない。
    """
    lines = [f"{'スロット':<12}{'状態':<6}入っている種類"]
    for sid, s in textures.items():
        state = "あり" if s.filled() else "—"
        kinds = ", ".join(sorted(s.maps)) or "なし（単色で描画中）"
        lines.append(f"{sid:<12}{state:<6}{kinds}")
    filled = sum(1 for s in textures.values() if s.filled())
    total = len(textures)
    lines.append("")
    lines.append(f"充足 {filled}/{total} 面。『—』は欠品ではなく、色だけで描く既定の状態。")
    lines.append("埋めるには assets/surfaces/ に <面>_<種類>.png を置く（例: floor_albedo.png）。")
    return "\n".join(lines)

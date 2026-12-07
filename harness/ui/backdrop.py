"""backdrop — 背景ベイクの形式を決め、受け取った画像を機械で検算する

目的:
    部屋の壁と床を「生成して焼いた1枚」に置き換えるための形式を固定し、
    届いた画像が仕様どおりかを目視の前に落とせるようにする。

意図:
    背景を全部生成AIに任せると、時間帯で光が変わらない絵が焼かれて
    SPEC-UI-086（時間帯でアセットを差し替えない）と正面衝突する。
    だから焼くのは **albedo と AO だけ**。光源・影・露出は three 側が持つ。
    窓の穴も焼かない（窓枠と空は時間帯で変わるのでコード側に残す）。

前提:
    - パノラマは equirectangular（2:1）。水平線は画像の v=0.5（カメラ高さ1.44m）
    - 色空間は sRGB。HDR/EXR は不要（照明を焼かないため）
    - 継ぎ目は x=0 と x=w が連続していること（左右端の差分で検査する）
    - 家具・人物・小物は焼かない。壁・床・天井だけ

参照:
    SPEC-CHAR-004 v1.22 / SPEC-UI-086 / 099（背景ベイクの形式） / asset_registry.SLOTS
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WIDTH_MIN = 4096
WIDTH_RECOMMENDED = 8192
ASPECT = 2.0
"""equirectangular の縦横比（幅 = 高さ × 2）。"""

ASPECT_TOL = 0.01
SEAM_MAX = 6.0
"""左右端4列の平均差の許容（0-255）。これを超えると縦に線が見える。"""

LUMA_MIN = 0.22
LUMA_MAX = 0.80
"""平均輝度の許容。暗すぎるベイクは夜しか成立せず、明るすぎると昼が白飛びする。"""

FALLBACK = "procedural"
"""背景が無いときは手続きの壁・床で描く（画面は常に成立する）。"""


@dataclass
class BakeSpec:
    """背景ベイクの要求仕様。asset_brief から生成依頼文に混ぜる。

    意図: 形式を文章で共有すると毎回ズレる。数値はここ1箇所。
    See: to_dict() / check()
    """

    width: int = WIDTH_RECOMMENDED
    height: int = WIDTH_RECOMMENDED // 2
    margin_px: int = 64
    """左右に持たせる重複余白。継ぎ目を描きやすくする。"""

    def to_dict(self) -> dict[str, Any]:
        """依頼文と検収で同じ辞書を使う。

        意図: 生成側に渡す条件と、受け取り側の検査を1つの表から作る。
        See: check()
        """
        return {
            "format": "equirectangular",
            "aspect": ASPECT,
            "width": self.width,
            "height": self.height,
            "width_min": WIDTH_MIN,
            "margin_px": self.margin_px,
            "color": "sRGB JPEG q92 / WebP q90",
            "bake": ["albedo", "ao"],
            "do_not_bake": ["light", "shadow", "exposure", "window opening",
                            "furniture", "character", "text"],
            "horizon_v": 0.5,
            "camera_height_m": 1.44,
            "seam": "left edge must continue into right edge",
            "vram_mb": 180,
        }


def brief() -> str:
    """生成依頼文（1段落）。asset_brief に差し込む。

    意図: 依頼文を人が書き直すと条件が落ちる。仕様から機械的に作る。
    See: BakeSpec.to_dict()
    """
    s = BakeSpec()
    return (
        f"部屋の壁・床・天井だけの equirectangular パノラマを1枚。"
        f"{s.width}x{s.height}（最小 {WIDTH_MIN}）、2:1、sRGB JPEG q92。"
        "焼くのは albedo と AO のみ。光源・影・露出・窓の穴・家具・人物・文字は焼かない。"
        "水平線は画像の高さの50%（カメラ高さ1.44m）。左右端は連続させる。"
        f"左右に{s.margin_px}pxの重複余白を確保する。"
    )


def check_image(path: str | Path) -> list[str]:
    """届いた背景画像を検査し、駄目な理由を全部返す。空なら可。

    意図: 目視で「なんか暗い」と言う前に、比率・輝度・継ぎ目を機械で落とす。
    See: WIDTH_MIN / ASPECT_TOL / SEAM_MAX / LUMA_MIN
    """
    p = Path(path)
    if not p.exists():
        return [f"file: 見つからない（{p}）"]
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover - Pillow は sandbox 前提
        return ["env: Pillow が無いため検査できない"]

    with Image.open(p) as im:
        w, h = im.size
        out: list[str] = []
        if abs(w / h - ASPECT) > ASPECT_TOL:
            out.append(f"aspect: {w}x{h} は 2:1 でない（{w / h:.3f}）")
        if w < WIDTH_MIN:
            out.append(f"width: {w}px は最小 {WIDTH_MIN}px 未満")
        rgb = im.convert("RGB")
        px = rgb.load()
        step = max(1, h // 200)
        total = 0.0
        n = 0
        for y in range(0, h, step):
            for x in range(0, w, max(1, w // 200)):
                r, g, b = px[x, y]
                total += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
                n += 1
        luma = total / max(1, n)
        if luma < LUMA_MIN:
            out.append(f"luma: 平均 {luma:.2f} は暗すぎる（夜しか成立しない）")
        if luma > LUMA_MAX:
            out.append(f"luma: 平均 {luma:.2f} は明るすぎる（昼が白飛びする）")
        band = 4
        gap = 0.0
        cnt = 0
        for y in range(0, h, step):
            for k in range(band):
                a = px[k, y]
                b2 = px[w - 1 - k, y]
                gap += sum(abs(a[i] - b2[i]) for i in range(3)) / 3.0
                cnt += 1
        seam = gap / max(1, cnt)
        if seam > SEAM_MAX:
            out.append(f"seam: 左右端の差 {seam:.1f} は継ぎ目が見える（{SEAM_MAX} 以下に）")
        return out


def spec_json() -> str:
    """仕様を1行JSONで返す（HTMLや依頼文へ差し込む用）。

    意図: 形式の数値を散らかさない。
    See: BakeSpec.to_dict()
    """
    return json.dumps(BakeSpec().to_dict(), separators=(",", ":"), ensure_ascii=False)

"""vrm_report — .vrm を読んで VrmReport を作る（3D側に頼らない実測）

目的:
    「VRMの実測は three-vrm 側で行う」という前提だと、ヘッドレスやバッチでは
    何も測れない。GLB のヘッダと JSON チャンクだけで、ボーン・表情・ポリゴン・
    ライセンスは読める。読める範囲を Python 側でも押さえておく。

意図:
    合否は決めない（それは avatar_registry.inspect の仕事）。ここは「測った値」だけを返す。
    実測と判定を混ぜると、画面のプレビューと登録時の判定が食い違う。

前提:
    - VRM は glTF 2.0 のバイナリ（.glb）。JSON チャンクに VRM / VRMC_vrm 拡張が入る
    - VRM 0.x は extensions.VRM、1.0 は extensions.VRMC_vrm
    - ポリゴン数は index の合計。index が無い primitive は POSITION の頂点数で代用
    - 身長は2通り出す（bbox と head ノード）。どちらも近似で、正は three-vrm の実測

参照:
    SPEC-UI-072 / SPEC-UI-087 / REF-VRM-001
"""

from __future__ import annotations

import json
import struct
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942


class VrmParseError(Exception):
    """VRM として読めないときのエラー（理由を1文で持つ）。"""


@dataclass
class VrmStats:
    """測った値だけを持つ。合否は持たない。"""

    vrm_version: str
    bones: list[str] = field(default_factory=list)
    expressions: list[str] = field(default_factory=list)
    polygons: int = 0
    materials: int = 0
    textures: int = 0
    height_bbox_m: float | None = None
    height_head_m: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def as_report(self) -> dict[str, Any]:
        """avatar_registry.VrmReport.of へ渡せる形。"""
        return {"bones": self.bones, "expressions": self.expressions,
                "polygons": self.polygons, "vrm_version": self.vrm_version,
                "height_m": self.height_head_m or self.height_bbox_m}

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=indent)


def read_glb(path: str | Path) -> tuple[dict[str, Any], bytes]:
    """GLB を (JSONチャンク, BINチャンク) に分ける。"""
    raw = Path(path).read_bytes()
    if len(raw) < 20:
        raise VrmParseError("ファイルが小さすぎます（GLB ではありません）")
    magic, version, length = struct.unpack_from("<4sII", raw, 0)
    if magic != MAGIC:
        raise VrmParseError(f"GLB のマジックが違います: {magic!r}")
    if version != 2:
        raise VrmParseError(f"glTF 2.0 ではありません: version={version}")
    off = 12
    js: dict[str, Any] | None = None
    binary = b""
    while off + 8 <= len(raw):
        clen, ctype = struct.unpack_from("<II", raw, off)
        body = raw[off + 8: off + 8 + clen]
        if ctype == CHUNK_JSON and js is None:
            js = json.loads(body.decode("utf-8").rstrip("\x00 "))
        elif ctype == CHUNK_BIN:
            binary = body
        off += 8 + clen
    if js is None:
        raise VrmParseError("JSON チャンクがありません")
    return js, binary


def _vrm_block(js: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    """VRM 拡張を取り出す。(version_label, 拡張本体, 種類) を返す。"""
    ext = js.get("extensions") or {}
    if "VRMC_vrm" in ext:
        return "1.0", ext["VRMC_vrm"], "1.0"
    if "VRM" in ext:
        return "0.x", ext["VRM"], "0.x"
    raise VrmParseError("VRM / VRMC_vrm 拡張がありません（ただの glTF です）")


def _bones(js: dict[str, Any], block: dict[str, Any], kind: str) -> list[str]:
    human = block.get("humanoid") or {}
    nodes = js.get("nodes") or []
    if kind == "1.0":
        # humanBones は {boneName: {node: index}} の辞書
        names = list((human.get("humanBones") or {}).keys())
        return sorted(names)
    out = []
    for hb in human.get("humanBones") or []:
        name = hb.get("bone") or hb.get("node")
        if isinstance(name, int):
            name = (nodes[name].get("name") if 0 <= name < len(nodes) else None) or f"node{name}"
        if name:
            out.append(str(name))
    return sorted(out)


def _expressions(block: dict[str, Any], kind: str) -> list[str]:
    if kind == "1.0":
        return sorted((block.get("expressions") or {}).keys())
    out = []
    for g in (block.get("blendShapeMaster") or {}).get("blendShapeGroups") or []:
        name = g.get("presetName") or g.get("name")
        if name:
            out.append(str(name).lower())
    return sorted(set(out))


def _polygons(js: dict[str, Any]) -> int:
    accessors = js.get("accessors") or []
    total = 0
    for mesh in js.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            mode = prim.get("mode", 4)
            if mode != 4:          # 三角形以外は数えない
                continue
            idx = prim.get("indices")
            if isinstance(idx, int) and 0 <= idx < len(accessors):
                total += int(accessors[idx].get("count", 0)) // 3
            else:
                pos = (prim.get("attributes") or {}).get("POSITION")
                if isinstance(pos, int) and 0 <= pos < len(accessors):
                    total += int(accessors[pos].get("count", 0)) // 3
    return total


def _height(js: dict[str, Any], block: dict[str, Any]) -> tuple[float | None, float | None]:
    """身長の近似を2通り。bbox は全メッシュの POSITION min/max、head は頭ノードの平行移動。"""
    accessors = js.get("accessors") or []
    ys: list[float] = []
    for mesh in js.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            pos = (prim.get("attributes") or {}).get("POSITION")
            if isinstance(pos, int) and 0 <= pos < len(accessors):
                acc = accessors[pos]
                mn, mx = acc.get("min"), acc.get("max")
                if mn and mx and len(mn) >= 2 and len(mx) >= 2:
                    ys.extend([float(mn[1]), float(mx[1])])
    bbox = round(max(ys) - min(ys), 3) if ys else None

    head = None
    human = block.get("humanoid") or {}
    nodes = js.get("nodes") or []
    hb = human.get("humanBones") or {}
    node_idx = None
    if isinstance(hb, dict) and "head" in hb:                 # 1.0
        node_idx = (hb["head"] or {}).get("node")
    elif isinstance(hb, list):                               # 0.x
        for item in hb:
            if item.get("bone") == "head":
                node_idx = item.get("node")
    if isinstance(node_idx, int) and 0 <= node_idx < len(nodes):
        t = nodes[node_idx].get("translation") or [0, 0, 0]
        try:
            head = round(float(t[1]), 3)
        except (TypeError, ValueError):
            head = None
    return bbox, head


def parse(path: str | Path) -> VrmStats:
    """VRM を読んで実測値を返す。

    Raises:
        VrmParseError: GLB でない、または VRM 拡張が無い。
    """
    js, _bin = read_glb(path)
    version, block, kind = _vrm_block(js)
    meta = block.get("meta") or {}
    bbox, head = _height(js, block)
    warn: list[str] = []
    if head is not None and bbox is not None and abs(head - bbox) > 0.25:
        warn.append("bbox と head の身長が 0.25m 以上ずれる（ノード階層か原点を確認）")
    if not meta.get("title") and not meta.get("name"):
        warn.append("meta に名前が無い（出典が辿れない）")
    return VrmStats(
        vrm_version=version,
        bones=_bones(js, block, kind),
        expressions=_expressions(block, kind),
        polygons=_polygons(js),
        materials=len(js.get("materials") or []),
        textures=len(js.get("textures") or []),
        height_bbox_m=bbox,
        height_head_m=head,
        meta={k: meta.get(k) for k in
              ("title", "name", "author", "version", "licenseName", "licenseUrl",
               "allowedUserName", "commercialUssageName", "avatarPermission",
               "commercialUsage", "otherPermissionUrl") if k in meta},
        warnings=warn,
    )


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: python3 harness/scripts/vrm_report.py <file.vrm>")
        raise SystemExit(2)
    try:
        print(parse(sys.argv[1]).to_json())
    except VrmParseError as e:
        print(f"error: {e}")
        raise SystemExit(1)

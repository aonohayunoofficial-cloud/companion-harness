"""vrm_report のテスト。実ファイルが無くても、GLB を組み立てて読めることを確かめる。"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, "/home/user/workspace/work2/h16")
from harness.scripts import vrm_report as vr  # noqa: E402


def _glb(js: dict) -> bytes:
    """JSON チャンクだけの最小 GLB を作る。"""
    body = json.dumps(js).encode("utf-8")
    body += b" " * ((4 - len(body) % 4) % 4)
    head = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(body))
    return head + struct.pack("<II", len(body), 0x4E4F534A) + body


BONES = ["hips", "spine", "head", "leftUpperArm", "leftLowerArm", "leftHand",
         "rightUpperArm", "rightLowerArm", "rightHand", "leftUpperLeg",
         "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot"]


def _vrm1() -> dict:
    return {
        "asset": {"version": "2.0"},
        "extensions": {"VRMC_vrm": {
            "specVersion": "1.0",
            "meta": {"name": "テスト体", "authors": ["誰か"],
                     "licenseUrl": "https://example.com/l", "avatarPermission": "onlyAuthor",
                     "commercialUsage": "personalNonProfit"},
            "humanoid": {"humanBones": {b: {"node": i} for i, b in enumerate(BONES)}},
            "expressions": {"blink": {}, "aa": {}, "happy": {}},
        }},
        "nodes": [{"translation": [0, 0, 0]}, {"translation": [0, 0.9, 0]},
                  {"translation": [0, 1.35, 0]}] + [{"translation": [0, 0, 0]}] * 12,
        "accessors": [{"count": 3000, "min": [-0.3, 0.0, -0.2], "max": [0.3, 1.62, 0.2]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": None,
                                    "mode": 4}]}],
    }


def _vrm0() -> dict:
    return {
        "asset": {"version": "2.0"},
        "extensions": {"VRM": {
            "meta": {"title": "旧式", "author": "誰か", "licenseName": "CC_BY",
                     "allowedUserName": "Everyone", "commercialUssageName": "Allow"},
            "humanoid": {"humanBones": [{"bone": b, "node": i} for i, b in enumerate(BONES)]},
            "blendShapeMaster": {"blendShapeGroups": [
                {"presetName": "BLINK"}, {"presetName": "A"}, {"presetName": "JOY"}]},
        }},
        "nodes": [{"translation": [0, 0, 0]}, {"translation": [0, 0.9, 0]},
                  {"name": "head", "translation": [0, 1.40, 0]}] + [{"translation": [0, 0, 0]}] * 12,
        "accessors": [{"count": 999, "min": [-1, 0, -1], "max": [1, 1.55, 1]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "mode": 4}]}],
    }


def test_vrm1_bones_expressions_and_stats(tmp_path: Path):
    p = tmp_path / "a.vrm"
    p.write_bytes(_glb(_vrm1()))
    s = vr.parse(p)
    assert s.vrm_version == "1.0"
    assert set(BONES) <= set(s.bones)
    assert s.expressions == ["aa", "blink", "happy"]
    assert s.polygons == 1000            # POSITION 3000 / 3（indices 無し）
    assert s.height_bbox_m == pytest.approx(1.62, abs=1e-6)
    assert s.height_head_m == pytest.approx(1.35, abs=1e-6)
    assert s.meta["name"] == "テスト体"


def test_vrm0_preset_names_are_lowercased_and_meta_read(tmp_path: Path):
    p = tmp_path / "b.vrm"
    p.write_bytes(_glb(_vrm0()))
    s = vr.parse(p)
    assert s.vrm_version == "0.x"
    assert "blink" in s.expressions and "joy" in s.expressions
    assert s.meta["title"] == "旧式"
    assert s.polygons == 333
    assert s.height_head_m == pytest.approx(1.40, abs=1e-6)


def test_plain_gltf_is_rejected(tmp_path: Path):
    p = tmp_path / "c.glb"
    p.write_bytes(_glb({"asset": {"version": "2.0"}, "meshes": []}))
    with pytest.raises(vr.VrmParseError):
        vr.parse(p)


def test_non_glb_is_rejected(tmp_path: Path):
    p = tmp_path / "d.bin"
    p.write_bytes(b"not a glb file at all")
    with pytest.raises(vr.VrmParseError):
        vr.parse(p)


def test_as_report_feeds_avatar_registry(tmp_path: Path):
    """実測が avatar_registry の判定へ渡せること（形の結合を固定する）。"""
    from harness.ui import avatar_registry as ar

    p = tmp_path / "e.vrm"
    p.write_bytes(_glb(_vrm1()))
    s = vr.parse(p)
    rep = ar.VrmReport.of(**s.as_report())
    ins = ar.inspect(rep, reference_height_m=1.62)
    assert ins.ok or ins.reasons      # 判定はどちらでもよいが、例外なく通る

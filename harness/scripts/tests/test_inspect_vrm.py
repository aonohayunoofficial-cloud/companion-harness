"""inspect_vrm.py のテスト。合成GLBを作って、判定が仕様どおりかを確かめる。"""

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inspect_vrm import (  # noqa: E402
    REQUIRED_BONES, detect_version, inspect, read_glb_json,
)


def build_glb(gltf: dict) -> bytes:
    body = json.dumps(gltf).encode("utf-8")
    body += b" " * ((4 - len(body) % 4) % 4)          # 4バイト境界
    header = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(body))
    chunk = struct.pack("<II", len(body), 0x4E4F534A) + body
    return header + chunk


def vrm1(bones=None, expressions=None, polys=30_000) -> dict:
    bones = bones if bones is not None else REQUIRED_BONES
    expressions = expressions if expressions is not None else ["blink", "aa", "happy"]
    return {
        "asset": {"version": "2.0"},
        "extensions": {
            "VRMC_vrm": {
                "specVersion": "1.0",
                "humanoid": {"humanBones": {b: {"node": i} for i, b in enumerate(bones)}},
                "expressions": {"preset": {e: {} for e in expressions}},
            }
        },
        "accessors": [{"count": polys * 3}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 0}]}],
    }


def vrm0(bones=None, groups=None) -> dict:
    bones = bones if bones is not None else REQUIRED_BONES
    groups = groups if groups is not None else [
        {"presetName": "blink"}, {"presetName": "a"}, {"presetName": "joy"},
    ]
    return {
        "asset": {"version": "2.0"},
        "extensions": {
            "VRM": {
                "humanoid": {"humanBones": [{"bone": b, "node": i}
                                            for i, b in enumerate(bones)]},
                "blendShapeMaster": {"blendShapeGroups": groups},
            }
        },
        "accessors": [{"count": 9000}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 0}]}],
    }


class TestInspect(unittest.TestCase):
    def _run(self, gltf) -> dict:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.vrm"
            p.write_bytes(build_glb(gltf))
            self.assertEqual(detect_version(read_glb_json(p)),
                             "1.0" if "VRMC_vrm" in gltf["extensions"] else "0.x")
            return inspect(p)

    def test_vrm1_ok(self):
        r = self._run(vrm1())
        self.assertEqual(r["verdict"], "OK", r["reasons"])
        self.assertEqual(r["vrm_version"], "1.0")
        self.assertEqual(r["polygons"], 30_000)

    def test_vrm0_ok(self):
        r = self._run(vrm0())
        self.assertEqual(r["verdict"], "OK", r["reasons"])
        self.assertEqual(r["vrm_version"], "0.x")

    def test_missing_bone_is_ng(self):
        bones = [b for b in REQUIRED_BONES if b != "leftHand"]
        r = self._run(vrm1(bones=bones))
        self.assertEqual(r["verdict"], "NG")
        self.assertIn("leftHand", r["bones_missing"])

    def test_missing_blink_is_warn(self):
        r = self._run(vrm1(expressions=["aa", "happy"]))
        self.assertEqual(r["verdict"], "WARN")
        self.assertIn("blink", r["expressions_missing"])
        self.assertEqual(r["bones_missing"], [])

    def test_too_many_polygons_is_warn(self):
        r = self._run(vrm1(polys=300_000))
        self.assertEqual(r["verdict"], "WARN")
        self.assertTrue(any("ポリゴン過多" in x for x in r["reasons"]))

    def test_not_a_vrm(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.glb"
            p.write_bytes(build_glb({"asset": {"version": "2.0"}}))
            r = inspect(p)
            self.assertEqual(r["verdict"], "NG")

    def test_not_a_glb(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.vrm"
            p.write_bytes(b"not a glb at all")
            with self.assertRaises(ValueError):
                read_glb_json(p)


if __name__ == "__main__":
    unittest.main(verbosity=2)

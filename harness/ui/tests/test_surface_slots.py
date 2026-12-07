"""surface_slots のテスト（空でも壊れないこと／命名で拾えること）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/user/workspace/work2/h16")
from harness.ui import surface_slots as ss  # noqa: E402


def test_empty_root_keeps_all_slots_unfilled(tmp_path: Path):
    tex = ss.scan(tmp_path)
    assert set(tex) == {s.slot_id for s in ss.SLOTS}
    assert all(not s.filled() for s in tex.values())
    assert json.loads(ss.to_json(tex)) == {}


def test_none_root_is_safe():
    tex = ss.scan(None)
    assert len(tex) == len(ss.SLOTS)


def test_naming_picks_up_maps(tmp_path: Path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "floor_albedo.png").write_bytes(b"x")
    (tmp_path / "wall_back_normal.png").write_bytes(b"x")
    (tmp_path / "desk_roughness.jpg").write_bytes(b"x")
    tex = ss.scan(tmp_path)
    assert tex["floor"].maps["albedo"].endswith("floor_albedo.png")
    assert tex["wall.back"].maps["normal"].endswith("wall_back_normal.png")
    assert tex["desk"].maps["roughness"].endswith("desk_roughness.jpg")
    assert tex["ceiling"].filled() is False


def test_json_converts_urls_and_keeps_only_filled(tmp_path: Path):
    (tmp_path / "floor_albedo.png").write_bytes(b"x")
    tex = ss.scan(tmp_path)
    data = json.loads(ss.to_json(tex, url_for=lambda p: "assets/" + Path(p).name))
    assert data["floor"]["maps"]["albedo"] == "assets/floor_albedo.png"
    assert "ceiling" not in data


def test_missing_lists_unfilled_labels(tmp_path: Path):
    tex = ss.scan(tmp_path)
    names = ss.missing(tex)
    assert any("床" in n for n in names)
    assert len(names) == len(ss.SLOTS)

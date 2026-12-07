"""room_layout の検査: 可動域・重なり・通路・保存往復・書き戻しの頑健さ。"""

import json

import pytest

from harness.ui import room_layout as rl


def test_default_layout_has_no_violations():
    assert rl.default_layout().violations() == []


def test_move_clamps_to_desk():
    lay = rl.default_layout()
    row = lay.move("mug", x=99, z=-99)
    assert row["x"] == pytest.approx(1.35)
    assert row["z"] == pytest.approx(-0.48)


def test_move_wall_keeps_z_fixed():
    lay = rl.default_layout()
    row = lay.move("clock", x=1.0)
    assert row["z"] == -2.39
    assert row["x"] == 1.0


def test_move_wall_y_clamped():
    lay = rl.default_layout()
    row = lay.move("poster_a", y=9.0)
    assert row["y"] == pytest.approx(3.00)


def test_rotate_normalizes():
    lay = rl.default_layout()
    assert lay.rotate("lamp", 7.0)["ry"] <= 3.15
    assert lay.rotate("lamp", -7.0)["ry"] >= -3.15


def test_rescale_clamped():
    lay = rl.default_layout()
    assert lay.rescale("plant", 5.0)["scale"] == pytest.approx(1.45)
    assert lay.rescale("plant", 0.1)["scale"] == pytest.approx(0.70)


def test_overlap_detected():
    lay = rl.default_layout()
    lay.move("mug", x=-1.10, z=-0.42)  # ランプと同じ位置
    codes = [v.code for v in lay.violations()]
    assert "overlap" in codes


def test_floor_item_blocks_view():
    lay = rl.default_layout()
    lay.move("plant", x=0.2, z=0.5)
    assert any(v.code == "blocks_view" for v in lay.violations())


def test_floor_item_outside_corridor_ok():
    lay = rl.default_layout()
    lay.move("plant", x=1.6, z=0.5)
    assert lay.violations() == []


def test_hidden_item_is_ignored():
    lay = rl.default_layout()
    lay.remove("mug")
    lay.move("mug", x=-1.10, z=-0.42)
    assert lay.violations() == []


def test_restore_returns_item():
    lay = rl.default_layout()
    lay.remove("books")
    assert lay.get("books")["visible"] is False
    lay.restore("books")
    assert lay.get("books")["visible"] is True


def test_to_dict_carries_bounds():
    d = rl.default_layout().to_dict()
    assert d["surfaces"]["desk"]["x"] == [-1.35, 1.35]
    assert d["surfaces"]["wall"]["yRange"] == [0.90, 3.00]
    assert d["deskTopY"] == pytest.approx(0.748)
    assert d["corridor"]["z_min"] == -1.30


def test_json_roundtrip():
    lay = rl.default_layout()
    lay.move("mug", x=0.3, z=0.1)
    lay.rotate("mug", 0.4)
    back = rl.Layout.from_json(lay.to_json())
    row = back.get("mug")
    assert row["x"] == pytest.approx(0.3)
    assert row["ry"] == pytest.approx(0.4)
    assert back.violations() == []


def test_from_json_tolerates_missing_fields():
    raw = json.dumps({"rows": [{"id": "mug", "x": 0.1}]})
    lay = rl.Layout.from_json(raw)
    assert lay.get("mug")["surface"] == "desk"
    assert lay.get("mug")["z"] == pytest.approx(0.28)


def test_from_json_accepts_bare_list():
    raw = json.dumps([{"id": "plant", "x": 2.0, "z": -1.0}])
    assert rl.Layout.from_json(raw).get("plant")["surface"] == "floor"


def test_save_and_load(tmp_path):
    p = tmp_path / "room.json"
    lay = rl.default_layout()
    lay.move("plant", x=3.2, z=-1.4)
    rl.save(lay, p)
    assert not (tmp_path / "room.json.part").exists()
    assert rl.load(p).get("plant")["x"] == pytest.approx(3.2)


def test_load_missing_returns_default(tmp_path):
    lay = rl.load(tmp_path / "nope.json")
    assert lay.ids() == [r["id"] for r in rl.DEFAULT_ROWS]


def test_get_unknown_raises():
    with pytest.raises(KeyError):
        rl.default_layout().get("tv")


def test_surface_y():
    lay = rl.default_layout()
    assert rl.surface_y(lay.get("mug")) == pytest.approx(rl.DESK_TOP_Y)
    assert rl.surface_y(lay.get("plant")) == pytest.approx(0.012)
    assert rl.surface_y(lay.get("clock")) == pytest.approx(lay.get("clock")["y"])


def test_default_rows_are_copies():
    a = rl.default_layout()
    a.move("mug", x=0.0, z=0.0)
    assert rl.default_layout().get("mug")["x"] == pytest.approx(-0.55)

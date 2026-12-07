"""椅子メッシュが座面高を受け取る（IMPL-UI-103）"""
import json
import re

import pytest

from harness.ui import pose as ps
from harness.ui import room_layout as rl


def test_chair_row_is_registered_as_the_seat():
    lay = rl.Layout()
    row = lay.seat_row()
    assert row["id"] == "chair" and row["kind"] == "chair"
    assert row["seat_y"] == rl.SEAT_Y == ps.SEAT_Y


def test_seat_follows_the_inverse_fit():
    lay = rl.Layout()
    fit = ps.fit_body({"shin": 0.408})
    lay.set_seat(fit.seat_y)
    assert abs(lay.seat_row()["seat_y"] - fit.seat_y) < 1e-3


def test_seat_is_clamped_to_the_riser_range():
    lay = rl.Layout()
    assert lay.set_seat(0.10)["seat_y"] == rl.SEAT_RANGE[0]
    assert lay.set_seat(1.20)["seat_y"] == rl.SEAT_RANGE[1]


def test_chair_is_structural_and_does_not_block_the_view():
    lay = rl.Layout()
    assert lay.seat_row()["structural"] is True
    assert not [v for v in lay.violations() if v.item_id == "chair"]


def test_out_of_range_seat_is_reported_not_silently_kept():
    lay = rl.Layout()
    lay.seat_row()["seat_y"] = 0.90
    codes = [v.code for v in lay.violations() if v.item_id == "chair"]
    assert "seat_out_of_range" in codes


def test_seat_json_carries_base_range_and_item():
    d = json.loads(rl.seat_json())
    assert d["y"] == ps.SEAT_Y and d["range"] == list(rl.SEAT_RANGE) and d["item"] == "chair"


def test_shell_wires_the_chair_to_the_fit_result():
    html = open("harness/ui/screens/shell_v3.html", encoding="utf-8").read()
    assert 'name=\'chair\'' in html or 'name="chair"' in html
    assert "setSeat(fit.seatY)" in html
    m = re.search(r"<script id=\"seat-data\"[^>]*>(.*?)</script>", html, re.S)
    assert json.loads(m.group(1))["y"] == ps.SEAT_Y


def _set_seat_src():
    html = open("harness/ui/screens/shell_v3.html", encoding="utf-8").read()
    m = re.search(r"function setSeat\(y\)\{(.*?)\n\}", html, re.S)
    assert m, "setSeat not found"
    return "function setSeat(y){" + m.group(1) + "\n}"


@pytest.mark.skipif(__import__("shutil").which("node") is None, reason="node が無い")
@pytest.mark.parametrize("y", [0.45, 0.42, 0.10, 1.20])
def test_js_set_seat_moves_the_chair_and_clamps(y, tmp_path):
    (tmp_path / "run.js").write_text(
        "const chairGroup={position:{y:0}},seatTop=0.45,SEATRANGE=[0.34,0.56];\n"
        "const document={body:{dataset:{}}};\n"
        + _set_seat_src()
        + "\nsetSeat(%r);\nconsole.log(JSON.stringify({y:chairGroup.position.y,seen:document.body.dataset.seatY}));\n" % y
    )
    import subprocess
    r = subprocess.run(["node", str(tmp_path / "run.js")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    want = min(max(y, 0.34), 0.56)
    assert abs(got["y"] - (want - 0.45)) < 1e-3
    assert abs(float(got["seen"]) - want) < 1e-3

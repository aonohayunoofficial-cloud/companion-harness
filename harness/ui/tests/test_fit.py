"""骨長から「座面高」か「倍率」を逆算する（IMPL-UI-102）"""
import json
import re
import shutil
import subprocess

import pytest

from harness.ui import pose as ps


def test_reference_body_needs_no_adjustment():
    r = ps.fit_body()
    assert r.verdict == "fit" and abs(r.scale - 1) < 1e-9
    assert abs(r.foot) < 0.002 and r.hand == 0


def test_short_legs_move_the_seat_not_the_body():
    r = ps.fit_body({"shin": 0.408})  # 脛が5%短い
    assert r.verdict == "seat"
    assert r.seat_y < ps.SEAT_Y
    assert abs(r.foot) < 0.003          # 座面を下げて足は床に着く
    assert r.scale <= 1 + ps.MAX_SCALE + 1e-9


def test_extreme_legs_report_float_instead_of_hiding_it():
    r = ps.fit_body({"shin": 0.30})
    assert r.verdict == "floor"
    assert r.foot > 0.05                # 座面も倍率も振り切れ、足が浮くことを隠さない


def test_seat_can_be_forbidden():
    r = ps.fit_body({"shin": 0.30}, allow_seat=False)
    assert r.verdict == "floor" and abs(r.seat_y - ps.SEAT_Y) < 1e-9
    assert r.foot > 0


def test_short_arms_are_reported_unreachable():
    r = ps.fit_body({"upperArm": 0.20, "foreArm": 0.17})
    assert r.verdict == "unreachable" and r.hand > 0.01


def test_longer_legs_lower_the_required_scale():
    a = ps.fit_body({"shin": 0.40}).scale_required
    b = ps.fit_body({"shin": 0.45}).scale_required
    assert b < a


def test_seat_never_moves_beyond_allowance():
    r = ps.fit_body({"shin": 0.20})
    assert abs(r.seat_y - ps.SEAT_Y) <= ps.MAX_SEAT + 1e-9


def test_fit_json_is_compact_and_carries_reference_bones():
    raw = ps.fit_json()
    assert "\n" not in raw
    d = json.loads(raw)
    assert d["seatY"] == ps.SEAT_Y and d["bones"]["shin"] > 0


def _js_source():
    html = open("harness/ui/screens/shell_v3.html", encoding="utf-8").read()
    m = re.search(r'<script id="body-fit">(.*?)</script>', html, re.S)
    assert m, "body-fit script not found"
    return m.group(1)


CASES = [
    {},
    {"shin": 0.408},
    {"shin": 0.30},
    {"upperArm": 0.20, "foreArm": 0.17},
    {"shin": 0.45, "upperArm": 0.30},
]


@pytest.mark.skipif(shutil.which("node") is None, reason="node が無い")
@pytest.mark.parametrize("bones", CASES)
def test_js_fit_matches_python(bones, tmp_path):
    spec = json.loads(ps.fit_json())
    expected = ps.fit_body(bones)
    (tmp_path / "case.json").write_text(json.dumps({"spec": spec, "bones": bones}))
    (tmp_path / "fit.js").write_text(_js_source())
    runner = tmp_path / "run.js"
    runner.write_text(
        "const fs=require('fs'),vm=require('vm');\n"
        "const ctx={Math};vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(__dirname+'/fit.js','utf8'),ctx);\n"
        "const c=JSON.parse(fs.readFileSync(__dirname+'/case.json','utf8'));\n"
        "console.log(JSON.stringify(ctx.BodyFit.solve(c.spec,c.bones)));\n"
    )
    r = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["verdict"] == expected.verdict
    pairs = {"scale": "scale", "seatY": "seat_y", "bodyZ": "body_z", "foot": "foot", "hand": "hand"}
    for jk, pk in pairs.items():
        assert abs(got[jk] - getattr(expected, pk)) < 1e-3, (jk, got[jk], getattr(expected, pk))

"""pose の検算テスト。

意図: 「作業して見える」を目視だけで判定しない。座面・足・手・肘・目線を数値で固定する。
参照: SPEC-UI-096 / harness.ui.pose
"""

import math

import pytest

from harness.ui import pose as ps


def test_default_pose_passes_all_checks():
    assert ps.checks() == []


def test_pelvis_sits_on_seat():
    j = ps.build().joints
    assert j["pelvis"][1] == pytest.approx(ps.SEAT_Y + 0.02, abs=0.02)


def test_feet_touch_floor():
    j = ps.build().joints
    assert j["footL"][1] <= 0.03 and j["footR"][1] <= 0.03


def test_hands_rest_on_work_surface():
    j = ps.build().joints
    for s in ("L", "R"):
        assert ps.DESK_TOP_Y - 0.02 <= j[f"hand{s}"][1] <= ps.DESK_TOP_Y + 0.12
        assert 0.05 <= j[f"hand{s}"][0] <= 0.6, "手はノートPCの上（右寄り）に置く"


def test_arms_can_reach_and_elbows_bend_down():
    p = ps.build()
    for s in ("L", "R"):
        assert p.reach[s] <= ps.UPPER_ARM + ps.FORE_ARM
        elbow = p.joints[f"elbow{s}"][1]
        assert ps.DESK_TOP_Y - 0.18 <= elbow <= ps.DESK_TOP_Y + 0.16


def test_head_clears_desk_and_eye_height_is_seated():
    j = ps.build().joints
    assert j["head"][1] - ps.DESK_TOP_Y >= 0.20
    assert 1.05 <= j["head"][1] + 0.03 <= 1.38


def test_unreachable_hand_is_reported():
    far = {"x": 0.0, "y": ps.DESK_TOP_Y + 0.05, "z": 0.90}
    assert any("腕" in m for m in ps.checks(ps.build(hand=far)))


def test_floating_pelvis_is_reported():
    p = ps.build()
    p.joints["pelvis"] = (0.0, ps.SEAT_Y + 0.30, ps.BODY_Z)
    assert any("座面" in m for m in ps.checks(p))


def test_motions_are_layers_not_postures():
    assert set(ps.MOTIONS) == {"idle", "work", "done", "fail"}
    for name, layer in ps.MOTIONS.items():
        assert layer, name
        for m in layer:
            assert 0 < m["freq"] <= 8
            assert 0 < m["amp"] <= 0.05


def test_pose_json_is_single_line():
    raw = ps.pose_json()
    assert "\n" not in raw and '"joints"' in raw and '"motions"' in raw


def test_seated_spec_covers_both_sides():
    keys = ps.SEATED_DIRS_KEYS
    for stem in ("UpperLeg", "LowerLeg", "Foot", "UpperArm", "LowerArm", "Hand"):
        assert f"left{stem}" in keys and f"right{stem}" in keys


def test_seated_json_is_single_line_with_dirs():
    raw = ps.seated_vrm_json()
    assert "\n" not in raw and "hipsDropM" in raw and "dirs" in raw

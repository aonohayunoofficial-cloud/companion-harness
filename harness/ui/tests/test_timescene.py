"""timescene の検査: 境界・連続性・SYSdataの解釈・表の形。"""

import json
from datetime import datetime

import pytest

from harness.ui import timescene as ts


def test_phase_boundaries():
    assert ts.phase_at(0) == "late_night"
    assert ts.phase_at(269) == "late_night"
    assert ts.phase_at(270) == "dawn"
    assert ts.phase_at(389) == "dawn"
    assert ts.phase_at(390) == "morning"
    assert ts.phase_at(659) == "morning"
    assert ts.phase_at(660) == "day"
    assert ts.phase_at(959) == "day"
    assert ts.phase_at(960) == "evening"
    assert ts.phase_at(1109) == "evening"
    assert ts.phase_at(1110) == "night"
    assert ts.phase_at(1349) == "night"
    assert ts.phase_at(1350) == "late_night"


def test_phase_is_cyclic():
    assert ts.phase_at(1440) == ts.phase_at(0)
    assert ts.sample(1440).phase == ts.sample(0).phase


def test_lamp_on_at_night_off_at_noon():
    assert ts.sample(120).lamp_intensity >= 0.7
    assert ts.sample(780).lamp_intensity <= 0.1


def test_stars_only_in_dark():
    assert ts.sample(120).stars >= 0.6
    assert ts.sample(780).stars == 0.0


def test_day_is_brighter_than_night():
    assert ts.sample(780).sun_intensity > ts.sample(120).sun_intensity * 3
    assert ts.sample(780).ambient_intensity > ts.sample(120).ambient_intensity


def test_interpolation_endpoints_are_exact():
    for kf in ts.KEYFRAMES:
        got = ts.sample(kf["minute"])
        assert got.sun_intensity == kf["sun_intensity"], kf["minute"]
        assert got.lamp_intensity == kf["lamp_intensity"], kf["minute"]


def test_interpolation_is_continuous_across_boundary():
    """境界をまたいでも色が飛ばない（ここが「画像差し替え」との差）。"""
    before = ts.sample(269.9).sky_bottom
    after = ts.sample(270.1).sky_bottom
    assert max(abs(a - b) for a, b in zip(before, after)) < 0.01


def test_colors_are_normalized():
    for m in range(0, 1440, 37):
        l = ts.sample(m)
        for c in (l.sky_top, l.sky_bottom, l.sun_color, l.ambient_color):
            assert all(0.0 <= v <= 1.0 for v in c)


def test_from_sysdata_iso_with_offset():
    dt = ts.from_sysdata({"local_time": "2026-12-04T23:10:00+09:00"})
    assert (dt.hour, dt.minute) == (23, 10)


def test_from_sysdata_hour_minute():
    dt = ts.from_sysdata({"hour": 6, "minute": 45})
    assert (dt.hour, dt.minute) == (6, 45)


def test_from_sysdata_bad_payload_falls_back_to_now():
    dt = ts.from_sysdata({"local_time": "not-a-time"})
    assert isinstance(dt, datetime)
    dt2 = ts.from_sysdata({"hour": 99})
    assert isinstance(dt2, datetime)


def test_from_sysdata_minute_clamped():
    dt = ts.from_sysdata({"hour": 5, "minute": 999})
    assert dt.minute == 59


def test_lighting_now_uses_payload():
    l = ts.lighting_now({"hour": 12, "minute": 0})
    assert l.phase == "day"


def test_dusk_hands_over_from_ceiling_to_lamp():
    """18:30 は天井灯、22:30 からランプ。光源の主役が入れ替わる。

    意図: 「暗くなるほどランプが強くなる」という単純な単調性は、天井灯を入れた時点で
    成り立たない。守るべきは「18:30 にランプが消え、天井灯が点く」という引き継ぎ。
    See: SPEC-UI-086 / IMPL-UI-108
    """
    dusk = [ts.sample(m) for m in (960, 1020, 1080, 1110)]
    assert [d.ceiling for d in dusk] == sorted(d.ceiling for d in dusk)
    assert ts.sample(1110).lamp_intensity == 0.0
    assert ts.sample(1110).ceiling == 1.0
    late = [ts.sample(m).lamp_intensity for m in (1110, 1170, 1230, 1350)]
    assert late == sorted(late)


def test_sample_table_shape():
    table = ts.sample_table(15)
    assert table["step"] == 15
    assert len(table["rows"]) == 97
    assert table["rows"][0]["t"] == 0
    assert table["rows"][-1]["t"] == 1440
    assert table["rows"][0]["skyTop"] == table["rows"][-1]["skyTop"]


def test_sample_table_rejects_bad_step():
    with pytest.raises(ValueError):
        ts.sample_table(7)


def test_table_json_is_single_line_json():
    raw = ts.table_json(30)
    assert "\n" not in raw
    assert len(json.loads(raw)["rows"]) == 49


def test_phase_labels_cover_all_phases():
    used = {p for _, p in ts.PHASES}
    assert used == set(ts.PHASE_LABELS)


def test_ceiling_off_during_day():
    """昼（11:00〜14:00）は天井灯も消灯。補間の谷に値が湧かないこと。"""
    for m in (660, 720, 780, 840, 900):
        assert ts.sample(m).ceiling == 0.0
    assert ts.sample(960).ceiling > 0.0

"""backdrop の検査テスト。

意図: 比率・輝度・継ぎ目の3つは、目視より機械の方が確実に落とせる。
参照: SPEC-UI-099 / harness.ui.backdrop
"""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from harness.ui import backdrop as bd


def _panorama(path: Path, w=4096, h=2048, color=(120, 110, 130)) -> Path:
    Image.new("RGB", (w, h), color).save(path, quality=92)
    return path


def test_good_panorama_passes(tmp_path):
    p = _panorama(tmp_path / "ok.jpg")
    assert bd.check_image(p) == []


def test_wrong_aspect_is_reported(tmp_path):
    p = _panorama(tmp_path / "16x9.jpg", w=4096, h=2304)
    assert any("aspect" in m for m in bd.check_image(p))


def test_too_small_is_reported(tmp_path):
    p = _panorama(tmp_path / "small.jpg", w=2048, h=1024)
    assert any("width" in m for m in bd.check_image(p))


def test_too_dark_is_reported(tmp_path):
    p = _panorama(tmp_path / "dark.jpg", color=(12, 12, 14))
    assert any("luma" in m and "暗" in m for m in bd.check_image(p))


def test_visible_seam_is_reported(tmp_path):
    p = tmp_path / "seam.jpg"
    im = Image.new("RGB", (4096, 2048), (120, 110, 130))
    d = ImageDraw.Draw(im)
    d.rectangle([4080, 0, 4095, 2048], fill=(0, 0, 0))
    im.save(p, quality=92)
    assert any("seam" in m for m in bd.check_image(p))


def test_missing_file_is_reported(tmp_path):
    assert bd.check_image(tmp_path / "nope.jpg")[0].startswith("file:")


def test_spec_locks_the_things_that_break_time_of_day():
    spec = bd.BakeSpec().to_dict()
    assert spec["aspect"] == 2.0
    assert spec["width_min"] >= 4096
    assert "light" in spec["do_not_bake"] and "window opening" in spec["do_not_bake"]
    assert spec["horizon_v"] == 0.5


def test_brief_is_one_line_and_carries_numbers():
    b = bd.brief()
    assert "\n" not in b
    assert "8192x4096" in b and "2:1" in b and "albedo" in b

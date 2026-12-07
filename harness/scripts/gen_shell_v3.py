"""gen_shell_v3 — 時間→光の表をHTMLへ差し込む（パレットの正はPython側だけ）

目的: timescene.py の補間表を shell_v3.html に埋め込み、色の二重定義をなくす。
意図: 差分確認用に、指定時刻へ固定した複製も同時に出力する。
前提: テンプレートは同ディレクトリの screens/shell_v3.template.html。
参照: SPEC-UI-086 / IMPL-UI-086
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.ui import room_layout as rl  # noqa: E402
from harness.ui import timescene as ts  # noqa: E402
from harness.ui import pose as ps  # noqa: E402
from harness.ui import surface_slots as su  # noqa: E402

SCREENS = ROOT / "harness/ui/screens"
SURFACE_ROOT = ROOT / "harness/ui/screens/assets/surfaces"
def build(preset=None, avatar=None) -> str:
    """テンプレートへ光の表・家具配置・プリセット時刻を差し込んだHTML文字列を返す。

    意図: 色も座標もここで1回だけ差し込む。JSに定数を二重定義しない。
    See: harness.ui.timescene / harness.ui.room_layout
    """
    data = json.loads(ts.table_json(15))
    for row in data["rows"]:
        lit = ts.sample(row["t"])
        row["wash"], row["warm"], row["vig"] = lit.wash, lit.warm, lit.vig
        row["ceiling"] = lit.ceiling
    data["labels"] = ts.PHASE_LABELS
    html = (SCREENS / "shell_v3.template.html").read_text(encoding="utf-8")
    html = html.replace("__TIMESCENE_JSON__", json.dumps(data, separators=(",", ":")))
    html = html.replace("__LAYOUT_JSON__", rl.default_layout().to_json())
    html = html.replace("__POSE_JSON__", ps.pose_json())
    html = html.replace("__ASSET_JSON__", json.dumps(rl.default_layout().assets(),
                                                     separators=(",", ":")))
    html = html.replace("__SEATED_JSON__", ps.seated_vrm_json())
    html = html.replace("__FIT_JSON__", ps.fit_json())
    html = html.replace("__SEAT_JSON__", rl.seat_json())
    html = html.replace("__SURFACE_JSON__", su.to_json(su.scan(SURFACE_ROOT)))
    html = html.replace("__AVATAR_URL__", json.dumps(avatar) if avatar else "null")
    html = html.replace("__PRESET__", "null" if preset is None else str(float(preset)))
    return html

if __name__ == "__main__":
    import argparse
    out = SCREENS / "shell_v3.html"
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    for hour, name in ((3, "late"), (6.5, "dawn"), (13, "day"), (18.6, "night")):
        p = Path(f"/tmp/shot_{name}.html")
        p.write_text(build(hour * 60), encoding="utf-8")
        print("preset", name, p)

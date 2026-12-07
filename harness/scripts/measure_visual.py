"""7時刻の見た目を機械で測り、合否つきのCSVを書く（SPEC-UI-086 の検証）。

意図: 「6/10」のような主観値を捨て、同じ7時刻を誰が測っても同じ数字になる列を作る。
      目視は最後の1回だけ（3段検査の3段目）に残す。
前提: python3 -m http.server 8899 --directory /tmp が動いていて、第1引数の BASE と一致すること。
See: IMPL-UI-105 / IMPL-UI-106 / 視覚判定_20261204.csv
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "/home/user/workspace/work2/h16")
from harness.scripts import gen_shell_v3 as g  # noqa: E402
from harness.ui import timescene as ts  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else ""
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "/home/user/workspace/work2/視覚判定_20261204.csv")
POINTS = [(270, "04:30", "dawn"), (390, "06:30", "morning"), (660, "11:00", "day"),
          (780, "13:00", "day"), (960, "16:00", "evening"), (1110, "18:30", "night"),
          (1350, "22:30", "late_night")]

# 閾値。昼は「明るい」と「白飛び」を分けて判定する。
DAY_RANGE = (160.0, 195.0)   # 中央60%の平均輝度
MAX_CLIP = 0.10              # 全画面で 250 以上の画素の割合（%）
MIN_STD = 10.0               # 面コントラスト
NIGHT_MIN_LUM = 30.0
NIGHT_MAX_DARK = 0.50        # 室内（下35%）で 32 未満の割合（=暗すぎない上限）
# 夜の暗さの「下限」。暗部が0でも上の上限判定は通ってしまう穴を塞ぐ（v1.28 で追加）
# 04:30 は夜明けで deliberately 明るいので下限を課さない（0.0）。下限は「真夜中」にだけ置く。
NIGHT_MIN_DARK = {"22:30": 0.15, "04:30": 0.0}


def shot(minute: int, tries: int = 3) -> tuple[str, str]:
    p = Path(f"/tmp/vs_{minute}.html")
    p.write_text(g.build(minute), encoding="utf-8")
    last = ""
    for _ in range(tries):
        out = subprocess.run(["gsk", "screenshot", f"{BASE}/{p.name}",
                              "--viewport", '{"width":1280,"height":860}', "--scale", "2"],
                             capture_output=True, text=True).stdout
        try:
            url = re.search(r"https://\S+", json.loads(out)["data"]["result"]).group(0)
        except Exception:
            last = out[:200]
            continue
        png = f"/tmp/vs_{minute}.png"
        subprocess.run(["gsk", "download", url, "--save", png], capture_output=True, text=True)
        if Path(png).exists():
            return url, png
    raise RuntimeError(f"{minute}: screenshot failed {last}")


def measure(png: str) -> dict[str, float]:
    a = np.asarray(Image.open(png).convert("RGB")).astype(float).mean(axis=2)
    h, w = a.shape
    c = a[int(h * .20):int(h * .80), int(w * .20):int(w * .80)]  # HUD とビネット端を避ける
    bh, bw = c.shape[0] // 3, c.shape[1] // 3
    blocks = [c[i * bh:(i + 1) * bh, j * bw:(j + 1) * bw].mean() for i in range(3) for j in range(3)]
    inside = a[int(h * .55):int(h * .90), int(w * .12):int(w * .88)]
    return {"mean_lum": round(float(c.mean()), 1),
            "clip": round(float((a >= 250).mean() * 100), 2),
            "p99": round(float((np.percentile(a, 99.5) + 1) / (np.median(a) + 1)), 2),
            "std": round(float(np.std(blocks)), 1),
            "dark": round(float((inside < 32).mean()), 3)}


def verdict(rows: list[dict]) -> dict[str, bool]:
    m = {r["t"]: r for r in rows}
    day = [m["11:00"], m["13:00"]]
    return {
        "昼の明るさ(160-195)": all(DAY_RANGE[0] <= d["mean_lum"] <= DAY_RANGE[1] for d in day),
        "白飛び率(全時刻<=0.10%)": all(r["clip"] <= MAX_CLIP for r in rows),
        "面のコントラスト(std>=10)": all(r["std"] >= MIN_STD for r in rows),
        "夜の明るさ(>=30 かつ 室内暗部<=0.50)": all(m[t]["mean_lum"] >= NIGHT_MIN_LUM
                                                  and m[t]["dark"] <= NIGHT_MAX_DARK
                                                  for t in ("22:30", "04:30")),
        "夜の暗さ(室内暗部>=下限)": all(m[t]["dark"] >= NIGHT_MIN_DARK[t]
                                     for t in ("22:30", "04:30")),
        "明暗の順序": (m["04:30"]["mean_lum"] < m["06:30"]["mean_lum"] < m["11:00"]["mean_lum"]
                       and m["16:00"]["mean_lum"] > m["18:30"]["mean_lum"] > m["22:30"]["mean_lum"]),
        "昼のランプ消灯": all(m[t]["lamp"] == 0 for t in ("11:00", "13:00")),
    }


def main() -> None:
    rows = []
    for mi, hm, ph in POINTS:
        url, png = shot(mi)
        r = {"t": hm, "minute": mi, "phase": ph, **measure(png),
             "lamp": round(ts.sample(mi).lamp_intensity, 3),
             "ceil": round(ts.sample(mi).ceiling, 3), "url": url}
        rows.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    res = verdict(rows)
    total = "PASS" if all(res.values()) else "FAIL"
    print("\n=== 判定 ===")
    for k, v in res.items():
        print(("PASS" if v else "FAIL"), k)
    print("総合", total)
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["時刻", "分", "時間帯", "室内平均輝度", "白飛び率(%)", "最輝部÷中央値",
                    "面コントラスト(std)", "暗部比率(<32・室内)", "ランプ強度", "天井灯強度", "画像URL"])
        for r in rows:
            w.writerow([r["t"], r["minute"], r["phase"], r["mean_lum"], r["clip"], r["p99"],
                        r["std"], r["dark"], r["lamp"], r["ceil"], r["url"]])
        w.writerow([])
        w.writerow(["判定項目", "結果"])
        for k, v in res.items():
            w.writerow([k, "PASS" if v else "FAIL"])
        w.writerow(["総合", total])
    print("wrote", OUT, OUT.stat().st_size)
    sys.exit(0 if total == "PASS" else 1)


if __name__ == "__main__":
    main()

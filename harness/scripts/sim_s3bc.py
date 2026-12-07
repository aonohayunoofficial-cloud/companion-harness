"""S3b/S3c の結合シミュレーション（実測ではない）。

目的:
    実機のComfyUIが無くても、4枚連続・1枚失敗→再試行・実況の上限が
    1本のタイムラインとして矛盾なく流れることを確認する。

意図:
    CSVは「シミュレーション」と明記して出す。実測値と混ざると、待ち時間の設計を
    誤った数字で固めてしまう。時間は可変クロックで進め、実際には待たない。

前提:
    - harness/ui を import path に置く
    - 出力は results/s3bc_simulated_timeline.csv

参照:
    SPEC-UI-069 / 071
"""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]              # harness/
sys.path.insert(0, str(ROOT / "ui"))

from batch_runner import BatchRunner  # noqa: E402
from commentary import CommentaryEngine, load_lines  # noqa: E402
from line_engine import DrawEngine  # noqa: E402


class Clock:
    """手で進める時計。

    意図:
        実時間を待たずに、4枚で数十秒ぶんのタイムラインを作るため。
        シミュレーションと実測を混ぜないよう、この値はCSVにSIMULATEDと明記する。

    See:
        SPEC-UI-069
    """

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class SimComfy:
    """進捗を実況へ流し、決めた1枚だけ1回失敗する偽ComfyUI。

    意図:
        失敗→再試行→残り3枚の流れを1本で再現する。実機のOOMを起こさずに、
        「できた分は残る」と「失敗した枚だけやり直す」を確認するため。

    See:
        SPEC-UI-063-A / SPEC-UI-069
    """

    def __init__(self, clock, commentary, fail_first="p2"):
        self.clock = clock
        self.commentary = commentary
        self.fail_first = fail_first
        self.failed = False
        self.rows = []
        self.index = 0

    def _say(self, u):
        if u:
            self.rows.append((round(self.clock(), 2), self.index, u.stage, u.text))

    def generate(self, prompt):
        """1枚ぶんの進捗を流し、指定枚だけ1回失敗する。

        Args:
            prompt: 生成するプロンプト。

        Returns:
            保存先パス（シミュレーション上の文字列）。

        Raises:
            RuntimeError: fail_first の初回だけ。

        意図:
            進捗の刻みを固定しているのは、実況の段階変化を再現可能にするため。
            乱数で刻むと、同じCSVが二度と出せず差分比較ができない。

        See:
            SPEC-UI-071
        """
        self.index += 1
        # 進捗: 投入 → 下書き → 色 → 仕上げ。各段階で2〜3秒進む
        self._say(self.commentary.on_progress(self.index, None, now=self.clock()))
        self.clock.t += 2
        self._say(self.commentary.on_progress(self.index, 0.12, now=self.clock()))
        self.clock.t += 5
        self._say(self.commentary.on_progress(self.index, 0.45, now=self.clock()))
        self.clock.t += 6
        self._say(self.commentary.on_progress(self.index, 0.82, now=self.clock()))
        self.clock.t += 4

        if prompt == self.fail_first and not self.failed:
            self.failed = True
            self._say(self.commentary.on_failed(self.index))
            raise RuntimeError("simulated oom")

        self._say(self.commentary.on_done(self.index, total=4))
        self.clock.t += 1
        return f"/outputs/{prompt}.png"


def main() -> None:
    """シミュレーションを走らせ、CSVと要約を出す。

    意図:
        テストとは別に、実際のイベント列を目で追える形で残すため。合否はテストが
        持ち、ここは「どんな順で喋ったか」を確認する場所にする。

    See:
        SPEC-UI-071
    """
    clock = Clock()
    book = load_lines(str(ROOT / "ui" / "lines_narrate.yaml"))
    commentary = CommentaryEngine(DrawEngine(book, random.Random(42)))
    backend = SimComfy(clock, commentary)
    runner = BatchRunner(backend, clock=clock)
    events = runner.start(["p1", "p2", "p3", "p4"])

    out = ROOT.parent / "results" / "s3bc_simulated_timeline.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["# SIMULATED — 実測ではない"])
        w.writerow(["t_sec", "image", "kind", "stage_or_line", "text"])
        for t, idx, stage, text in backend.rows:
            w.writerow([t, idx, "commentary", stage, text])
        for e in events:
            w.writerow([round(clock(), 2), e.image_index, e.kind, "", e.message])

    print(f"utterances={len(backend.rows)} batch_events={len(events)} "
          f"done={runner.state.done} level={runner.stay.level.value}")
    for e in events:
        print(f"  {e.kind}: {e.message}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

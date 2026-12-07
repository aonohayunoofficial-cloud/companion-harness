"""S3b（連続生成・滞在・中断再開）の検収テスト。

SPEC-UI-068 / 069 / 070 のうち、実機を待たずに確かめられるものを走らせる。
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from batch_runner import (  # noqa: E402
    BatchRunner, Event, StayLevel, StayManager, load_resume,
)


class FakeBackend:
    """決めた回数だけ失敗する偽バックエンド。"""

    def __init__(self, fail_plan=None):
        self.calls = []
        self.fail_plan = dict(fail_plan or {})

    def generate(self, prompt):
        self.calls.append(prompt)
        left = self.fail_plan.get(prompt, 0)
        if left > 0:
            self.fail_plan[prompt] = left - 1
            raise RuntimeError("oom")
        return f"/outputs/{prompt}.png"


class RunnerTest(unittest.TestCase):

    def test_four_images_one_trip(self):
        be = FakeBackend()
        runner = BatchRunner(be, clock=lambda: 0.0)
        events = runner.start(["p1", "p2", "p3", "p4"])
        kinds = [e.kind for e in events]
        self.assertEqual(kinds.count("progress"), 4)
        self.assertEqual(kinds.count("report"), 1)
        self.assertEqual([e.message for e in events if e.kind == "progress"][-1],
                         "4/4 できた")
        self.assertEqual(be.calls, ["p1", "p2", "p3", "p4"], "余計な再生成がある")
        self.assertEqual(runner.stay.level, StayLevel.STAY)

    def test_failed_image_retries_once_only(self):
        be = FakeBackend({"p2": 1})
        runner = BatchRunner(be, clock=lambda: 0.0)
        events = runner.start(["p1", "p2", "p3"])
        self.assertEqual(be.calls.count("p2"), 2)
        self.assertEqual([e.kind for e in events].count("failed"), 0)
        self.assertEqual(runner.state.done, 3)

    def test_persistent_failure_keeps_partial(self):
        be = FakeBackend({"p2": 99})
        runner = BatchRunner(be, clock=lambda: 0.0)
        events = runner.start(["p1", "p2", "p3"])
        self.assertEqual(be.calls.count("p2"), 2, "3回以上試している")
        self.assertEqual([e.kind for e in events].count("failed"), 1)
        self.assertEqual(runner.state.done, 2)
        self.assertEqual(runner.state.failed, ["p2"])

    def test_interrupt_stops_after_current_image(self):
        holder = {}

        class Interrupting(FakeBackend):
            def generate(self, prompt):
                path = super().generate(prompt)
                holder["runner"].request_interrupt()
                return path

        be = Interrupting()
        runner = BatchRunner(be, clock=lambda: 0.0)
        holder["runner"] = runner
        events = runner.start(["p1", "p2", "p3"])
        self.assertEqual(be.calls, ["p1"], "生成中の1枚を捨てている")
        self.assertEqual([e.kind for e in events].count("interrupted"), 1)
        self.assertEqual(runner.state.remaining, ["p2", "p3"])

    def test_resume_reads_remaining_only(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.current.json"
            path.write_text(json.dumps(
                {"batch": {"total": 4, "done": 2, "remaining": ["p3", "p4"]}}),
                encoding="utf-8")
            self.assertEqual(load_resume(path), ["p3", "p4"])
            path.write_text(json.dumps(
                {"batch": {"total": 4, "done": 4, "remaining": []}}),
                encoding="utf-8")
            self.assertEqual(load_resume(path), [], "完了済みでも続きを聞いている")
            self.assertEqual(load_resume(Path(d) / "none.json"), [])


class StayTest(unittest.TestCase):

    def test_idle_five_minutes_returns_home_silently(self):
        stay = StayManager()
        stay.to_stay(now=0.0)
        self.assertIsNone(stay.tick(299.0))
        ev = stay.tick(300.0)
        self.assertIsNotNone(ev)
        self.assertEqual(stay.level, StayLevel.HOME)
        self.assertEqual(ev.message.split("|")[0], "", "無操作なのに喋っている")

    def test_three_conversation_turns_return_home(self):
        stay = StayManager()
        stay.to_stay(now=0.0)
        self.assertIsNone(stay.on_conversation(1.0))
        self.assertIsNone(stay.on_conversation(2.0))
        ev = stay.on_conversation(3.0)
        self.assertIsNotNone(ev)
        self.assertEqual(stay.level, StayLevel.HOME)

    def test_no_arrival_event_on_second_image(self):
        stay = StayManager()
        self.assertIsNotNone(stay.to_working(0.0))
        self.assertIsNone(stay.to_working(1.0), "2枚目でも到着演出が出ている")

    def test_other_job_yields_immediately(self):
        stay = StayManager()
        stay.to_working(0.0)
        ev = stay.to_home("other_job", now=1.0, announce=False)
        self.assertEqual(stay.level, StayLevel.HOME)
        self.assertEqual(ev.kind, "stay")


if __name__ == "__main__":
    unittest.main()

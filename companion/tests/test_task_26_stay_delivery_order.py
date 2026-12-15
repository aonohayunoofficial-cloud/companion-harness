"""TASK-26: 承認で確定した滞在状態が、体への配信で逆転しないことを確かめる。"""

import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402
from server import Hub  # noqa: E402


TIMEOUT = 10.0
TOOL = "tools.update"
HOME = {"stay": "home", "stay_reason": "startup"}
WARM = {"stay": "process_warm", "stay_reason": "gpu_job_end"}
RETURNED_HOME = {"stay": "home", "stay_reason": "idle_timeout"}


class RecordingBody:
    """実際の送信口で受信順を記録し、指定した承認の初回送信だけを止める。"""

    def __init__(self):
        """受信待ちと送信再開を別々に扱い、停止中も別の送信を観測できるようにする。"""
        self._condition = threading.Condition()
        self._received = []
        self.pause_card = None
        self.send_entered = threading.Event()
        self.resume_send = threading.Event()
        self.pause_timed_out = threading.Event()

    def send_json(self, event):
        """承認 A は記録前に止め、記録用のロックは待機中に保持しない。"""
        wire = json.loads(json.dumps(event))
        if (
            self.pause_card is not None
            and wire.get("type") == "approval_closed"
            and wire.get("id") == self.pause_card
        ):
            self.send_entered.set()
            if not self.resume_send.wait(4 * TIMEOUT):
                self.pause_timed_out.set()
                return False
        with self._condition:
            self._received.append(wire)
            self._condition.notify_all()
        return True

    def snapshot(self):
        """後続の受信で、すでに取り出した観測結果が変わらないようにする。"""
        with self._condition:
            return list(self._received)

    def wait_for(self, predicate):
        """受信を合図に待ち、タイムアウトは通知欠落やデッドロックの検出にだけ使う。"""
        with self._condition:
            if not self._condition.wait_for(lambda: predicate(self._received), TIMEOUT):
                raise AssertionError(f"必要なイベントが届かなかった: {self._received!r}")
            return list(self._received)


class StayDeliveryOrderTests(unittest.TestCase):
    """門と Hub は実物を使い、ツールの副作用と体への送信だけを制御する。"""

    def setUp(self):
        """異なる L1 カードから、互いに識別できる滞在状態を確定できるようにする。"""
        tmp = Path(tempfile.mkdtemp(prefix="task26_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "out"):
            (tmp / name).mkdir()

        table = tmp / "paths.yaml"
        allowed = (str(tmp / "out") + os.sep).replace("'", "''")
        table.write_text(
            "version: 1\nrules:\n  delete_min_level: L1\npaths:\n"
            f"  - {{name: TOOLS, path: '{allowed}', write: L1}}\n",
            encoding="utf-8",
        )
        self.path_a = str(tmp / "out" / "first.txt")
        self.path_b = str(tmp / "out" / "second.txt")
        self.transitions = {self.path_a: WARM, self.path_b: RETURNED_HOME}
        self.committed = {path: threading.Event() for path in self.transitions}
        self.applied = []
        self.residency = HOME.copy()

        cfg = {
            "paths": {
                "state_dir": str(tmp / "state"),
                "logs_dir": str(tmp / "logs"),
                "memory_dir": str(tmp / "memory"),
                "project": None,
            },
            "paths_table": str(table),
            "system_prompt_file": str(ROOT / "prompts" / "system.md"),
            "approval": {"l1_timeout_s": 120},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
        }
        tool = {
            "decl": {
                "name": TOOL,
                "level": "L1",
                "external": False,
                "writes": ["TOOLS"],
                "path_args": {"path": "write"},
            },
            "description": "Change simulated residency without writing a file",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            "run": self._run_tool,
        }
        script = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {"name": TOOL, "arguments": {"path": path}},
                }],
            }
            for path in (self.path_a, self.path_b)
        ]
        self.head = Head(cfg, MockLLM(script), "mock", {TOOL: tool})
        # Hub のスナップショット取得・イベント生成・配信には手を入れない。
        self.enterContext(patch.object(self.head, "stay_fields", new=self._stay_fields))
        self.hub = Hub(self.head, str(tmp / "console.html"))
        self.addCleanup(self.hub.stop)
        self.body = RecordingBody()
        self.hub.add(self.body)
        self.addCleanup(self.hub.remove, self.body)
        self.hub.initial(self.body)
        self.body.wait_for(lambda events: any(self._stay(event) == HOME for event in events))

    def _stay_fields(self):
        """確定済みの値を返し、次の遷移が以前のスナップショットを書き換えないようにする。"""
        return self.residency.copy()

    def _run_tool(self, args):
        """承認されたツールだけが滞在を変え、送信とは独立して確定を知らせる。"""
        path = args["path"]
        self.residency = self.transitions[path].copy()
        self.applied.append(path)
        self.committed[path].set()
        return {"result": "ok"}

    @staticmethod
    def _stay(event):
        """思考中フラグだけの state を、滞在通知と取り違えないようにする。"""
        if event.get("type") == "state" and "stay" in event:
            return {key: event[key] for key in ("stay", "stay_reason") if key in event}
        return {}

    def _ask(self, text):
        """実際に体へ配信されたカードから、承認応答に使う ID を取り出す。"""
        start = len(self.body.snapshot())
        self.hub.on_text(json.dumps({"type": "user_message", "text": text}))
        received = self.body.wait_for(lambda events: any(
            event.get("type") == "approval_request" for event in events[start:]
        ))
        cards = [event for event in received[start:] if event.get("type") == "approval_request"]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["level"], "L1")
        return cards[0]["id"]

    def _approve_in_thread(self, card_id):
        """送信が止まっても別の応答を実行でき、スレッド内の例外をテストに戻せるようにする。"""
        done = Future()

        def respond():
            """WebSocket と同じ JSON 入力を Hub に渡し、処理の結果を通知する。"""
            try:
                self.hub.on_text(json.dumps({
                    "type": "approval_response", "id": card_id, "approved": True,
                }))
            except BaseException as exc:
                done.set_exception(exc)
            else:
                done.set_result(True)

        worker = threading.Thread(target=respond, name=f"approval-{card_id}", daemon=True)
        worker.start()
        return worker, done

    def _join(self, worker):
        """再開後にも止まったままの応答スレッドを見逃さない。"""
        worker.join(TIMEOUT)
        self.assertFalse(worker.is_alive(), f"{worker.name} が終了しなかった")

    def _relevant(self, events, card_ids):
        """無関係な通知を除き、カード終了と滞在通知の相対順だけを検査する。"""
        relevant = []
        for event in events:
            if event.get("type") == "approval_closed" and event.get("id") in card_ids:
                relevant.append(("closed", event["id"], event.get("result")))
            else:
                stay = self._stay(event)
                if stay:
                    relevant.append(("stay", stay))
        return relevant

    def test_concurrent_approvals_deliver_in_commit_order(self):
        """C1・C2・C3: A の送信停止中に B を確定させ、カードの順序と体の最終表示が古い状態に戻らないことを確かめる。"""
        card_a = self._ask("最初の更新を依頼する")
        card_b = self._ask("次の更新を依頼する")
        self.assertNotEqual(card_a, card_b)
        self.assertEqual(self.applied, [])
        start = len(self.body.snapshot())
        self.body.pause_card = card_a

        workers = []
        try:
            worker_a, done_a = self._approve_in_thread(card_a)
            workers.append(worker_a)
            self.assertTrue(self.body.send_entered.wait(TIMEOUT), "A の送信停止点に到達しなかった")
            self.assertEqual(self.applied, [self.path_a])

            worker_b, done_b = self._approve_in_thread(card_b)
            workers.append(worker_b)
            self.assertTrue(
                self.committed[self.path_b].wait(TIMEOUT),
                "遅い送信が B の状態更新を塞いだ",
            )

            # B の配信要求まで進めてから A を再開する。単に B のツールが
            # 動いた時点で再開すると、旧実装でも偶然 A が先に届き得る。
            done_b.result(timeout=TIMEOUT)
        finally:
            self.body.resume_send.set()
            for worker in workers:
                self._join(worker)

        done_a.result(timeout=TIMEOUT)
        self.assertFalse(self.body.pause_timed_out.is_set())
        self.assertEqual(self.applied, [self.path_a, self.path_b])

        seen = self.body.wait_for(
            lambda events: len(self._relevant(events[start:], {card_a, card_b})) >= 4,
        )[start:]
        delivered_stays = [stay for event in seen if (stay := self._stay(event))]
        self.assertEqual(delivered_stays, [WARM, RETURNED_HOME])
        self.assertEqual(delivered_stays[-1], self.head.stay_fields())
        self.assertEqual(self._relevant(seen, {card_a, card_b}), [
            ("closed", card_a, "approved"),
            ("stay", WARM),
            ("closed", card_b, "approved"),
            ("stay", RETURNED_HOME),
        ])

    def test_single_approval_still_delivers_close_then_stay(self):
        """C3: 並行処理がなくても、既存の承認終了・ツール結果・滞在通知が体へ届くことを確かめる。"""
        card = self._ask("更新を一つだけ依頼する")
        self.assertEqual(self.applied, [])
        start = len(self.body.snapshot())
        worker, done = self._approve_in_thread(card)
        self.addCleanup(self._join, worker)
        done.result(timeout=TIMEOUT)

        def completed(events):
            """承認・滞在の組だけでなく、既存のツール結果も受け取るまで待つ。"""
            response = events[start:]
            return len(self._relevant(response, {card})) >= 2 and any(
                event.get("type") == "say" and event.get("kind") == "tool_result"
                for event in response
            )

        seen = self.body.wait_for(completed)[start:]
        self.assertEqual(self.applied, [self.path_a])
        self.assertEqual(self._relevant(seen, {card}), [
            ("closed", card, "approved"),
            ("stay", WARM),
        ])


if __name__ == "__main__":
    unittest.main()

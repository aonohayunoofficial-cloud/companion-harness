"""TASK-23: L1 承認後の滞在通知を、ソケットを開かずに検証する。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402
from server import Hub  # noqa: E402


class RecordingBody:
    """体への送信口で受け取った JSON を、送信時点の内容で記録する。"""

    def __init__(self):
        """接続ごとに受信履歴を分ける。"""
        self.events = []

    def send_json(self, event):
        """Hub が実際に送った値だけを記録し、送信成功を返す。"""
        self.events.append(json.loads(json.dumps(event)))
        return True


class L1StayNotificationTests(unittest.TestCase):
    """本物の Head・門・Hub を使い、GPU と滞在情報の入力側だけを偽装する。"""

    def setUp(self):
        """既存の門の設定は読み取り専用で使い、実行時の保存先を隔離する。"""
        tmp = tempfile.mkdtemp(prefix="l1_stay_", dir=HERE)
        self.addCleanup(shutil.rmtree, tmp)
        dirs = {}
        for name in ("state", "logs", "memory"):
            dirs[f"{name}_dir"] = os.path.join(tmp, name)
            os.mkdir(dirs[f"{name}_dir"])

        self.ran = []
        self.residency = {"stay": "home", "stay_reason": "startup"}
        self.tool_name = "test.gpu_job"
        # 門が判定する論理上の書き込み先。偽ジョブはこのパスを開かない。
        self.target = r"A:\workspace\tools\task23_gpu.txt"
        cfg = {
            "paths": {**dirs, "project": None},
            "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {
                "max_tool_rounds": 5,
                "history_max_messages": 40,
                "timeout_s": 5,
            },
        }
        tools = {
            self.tool_name: {
                "decl": {
                    "name": self.tool_name,
                    "level": "L1",
                    "external": False,
                    "writes": ["TOOLS"],
                    "path_args": {"path": "write"},
                },
                "description": "Run a fake GPU job without writing a file",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                },
                "run": self._run_fake_gpu,
            },
        }
        llm = MockLLM([{
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "function": {
                    "name": self.tool_name,
                    "arguments": {"path": self.target},
                },
            }],
        }])
        head = Head(cfg, llm, "mock", tools)
        self.hub = Hub(head, os.path.join(tmp, "console.html"))
        self.addCleanup(self.hub.stop)

        # 施設の内部 API に依存せず、Hub が読む滞在スナップショットを代替する。
        # 承認処理・イベント生成・配信は置き換えない。
        snapshot = patch.object(self.hub, "_stay", new=self._stay_snapshot)
        snapshot.start()
        self.addCleanup(snapshot.stop)

        self.body = RecordingBody()
        self.hub.add(self.body)
        self.addCleanup(self.hub.remove, self.body)
        self.hub.initial(self.body)
        self.assertTrue(any(
            event.get("type") == "state" and event.get("stay") == "home"
            for event in self.body.events
        ), self.body.events)

    def _stay_snapshot(self):
        """後から滞在が変わっても、すでに取得した値は変わらないようにする。"""
        return self.residency.copy()

    def _run_fake_gpu(self, args):
        """承認後にツールが呼ばれたときだけ、GPU 終了時の滞在を再現する。"""
        self.ran.append(args["path"])
        self.residency.update(stay="process_warm", stay_reason="gpu_job_end")
        return {"result": "ok"}

    def _request_approval(self):
        """実際に体へ届いた L1 カードを使い、応答前の未実行を確認する。"""
        start = len(self.body.events)
        self.hub.on_text(json.dumps({
            "type": "user_message",
            "text": "テスト用の GPU ジョブを実行して",
        }))
        cards = [
            event for event in self.body.events[start:]
            if event.get("type") == "approval_request"
        ]
        self.assertEqual(len(cards), 1, self.body.events[start:])
        self.assertEqual(cards[0]["level"], "L1")
        self.assertEqual(self.ran, [], "承認カードへの応答前にジョブが実行された")
        return cards[0]["id"]

    def _respond(self, card_id, approved):
        """初期通知やカード発行時のイベントを除き、応答後の配信だけを返す。"""
        start = len(self.body.events)
        self.hub.on_text(json.dumps({
            "type": "approval_response",
            "id": card_id,
            "approved": approved,
        }))
        return self.body.events[start:]

    def test_approved_l1_job_broadcasts_final_stay_to_connected_body(self):
        """C1: 承認でジョブが一度だけ動き、カードの終了後に体が GPU 終了時の滞在を受け取ることを確かめる。"""
        card_id = self._request_approval()

        events = self._respond(card_id, approved=True)

        self.assertEqual(self.ran, [self.target])
        closed = [
            index for index, event in enumerate(events)
            if event.get("type") == "approval_closed"
            and event.get("id") == card_id
            and event.get("result") == "approved"
        ]
        self.assertTrue(closed, events)
        self.assertTrue(any(
            event.get("type") == "state"
            and event.get("stay") == "process_warm"
            and event.get("stay_reason") == "gpu_job_end"
            for event in events[closed[0] + 1:]
        ), f"承認終了後に GPU 終了時の滞在が届かなかった: {events!r}")

    def test_denied_l1_job_does_not_broadcast_stay(self):
        """C2: 拒否が処理されてもジョブは動かず、滞在が変わらない体に余分な滞在通知が届かないことを確かめる。"""
        card_id = self._request_approval()

        events = self._respond(card_id, approved=False)

        self.assertTrue(any(
            event.get("type") == "approval_closed"
            and event.get("id") == card_id
            for event in events
        ), f"拒否したカードの終了が届かなかった: {events!r}")
        self.assertEqual(self.ran, [])
        # thinking だけを更新する通常の state は、滞在通知とは区別する。
        stay_events = [
            event for event in events
            if event.get("type") == "state"
            and ("stay" in event or "stay_reason" in event)
        ]
        self.assertEqual(stay_events, [])


if __name__ == "__main__":
    unittest.main()

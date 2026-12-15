"""TASK-27: ソケットを使わず、Hub が各接続に実際に渡すイベント列を検証する。"""

from concurrent.futures import Future
from copy import deepcopy
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402
from server import Hub  # noqa: E402


WAIT = 5
PAUSE = {"type": "say", "text": "task27: A の送信を停止"}
FENCE = {"type": "say", "text": "task27: 配信確認の目印"}


class FakeBody:
    """送信先に渡ったペイロードを保存し、指定された送信だけを停止できる。"""

    def __init__(self, pause_on=None):
        self.pause_on = pause_on
        self.entered = threading.Event()
        self.release = threading.Event()
        self.fence_received = threading.Event()
        self._lock = threading.Lock()
        self._received = []

    def send_json(self, event):
        """送信の入口で停止し、再開後に受信した内容をその場で保存する。"""
        if event == self.pause_on:
            self.entered.set()
            self.release.wait()
        with self._lock:
            self._received.append(deepcopy(event))
        if event == FENCE:
            self.fence_received.set()
        return True

    def received(self):
        """送信中の追記と競合せず、観測時点までの受信列を返す。"""
        with self._lock:
            return list(self._received)


class Task27DeliveryTests(unittest.TestCase):
    def setUp(self):
        """実際の承認経路を使い、ツールによる書き込みと外部接続は行わない。"""
        tmp = tempfile.mkdtemp(prefix="task27_", dir=HERE)
        self.addCleanup(shutil.rmtree, tmp)
        paths = {}
        for name in ("state", "logs", "memory"):
            path = os.path.join(tmp, name)
            os.mkdir(path)
            paths[name + "_dir"] = path
        paths["project"] = None
        cfg = {
            "paths": paths,
            "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {
                "max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5,
            },
        }
        self.ran = []
        self.tool_path = r"A:\workspace\tools\task27.txt"

        def record_update(args):
            """承認後に渡された引数だけを記録し、対象ファイルには触れない。"""
            self.ran.append(args["path"])
            return {"result": "ok"}

        tools = {"tools.update": {
            "decl": {
                "name": "tools.update", "level": "L1", "external": False,
                "writes": ["TOOLS"], "path_args": {"path": "write"},
            },
            "description": "update",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            "run": record_update,
        }}
        script = [{
            "role": "assistant", "content": "",
            "tool_calls": [{"function": {
                "name": "tools.update", "arguments": {"path": self.tool_path},
            }}],
        }]
        head = Head(cfg, MockLLM(script), "mock", tools)
        self.hub = Hub(head, os.path.join(ROOT, "console.html"))
        self.addCleanup(self.hub.stop)
        self.a = FakeBody(pause_on=PAUSE)
        self.b = FakeBody()
        self._connect(self.a)

    def _connect(self, body):
        """接続処理と同じく、登録してから初期通知を要求する。"""
        self.hub.add(body)
        self.hub.initial(body)

    def _open_approval(self):
        """実際に A に届いたカードの ID を使い、架空の応答先を作らない。"""
        self.hub.on_text(json.dumps({"type": "user_message", "text": "update"}))
        cards = [event for event in self.a.received()
                 if event["type"] == "approval_request"]
        self.assertEqual(len(cards), 1, cards)
        self.assertEqual(cards[0]["level"], "L1")
        self.assertEqual(self.ran, [])
        return cards[0]["id"]

    def _approve(self, card_id):
        """承認の確定と配信はモックせず、Hub の受信処理に任せる。"""
        self.hub.on_text(json.dumps({
            "type": "approval_response", "id": card_id, "approved": True,
        }))

    def _start_worker(self, action):
        """ワーカー内の例外をテスト本体に戻し、配信失敗を見逃さない。"""
        result = Future()

        def run():
            """呼び出しの終了と成否を、待機側から観測できるようにする。"""
            try:
                action()
            except BaseException as exc:
                result.set_exception(exc)
            else:
                result.set_result(None)

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        return worker, result

    def _while_a_is_paused(self, action):
        """A が送信に入ってから別スレッドでイベントを積み、必ず停止を解除する。"""
        sender, send_result = self._start_worker(lambda: self.hub.broadcast([PAUSE]))
        producer = None
        try:
            self.assertTrue(self.a.entered.wait(WAIT), "A の送信が始まらなかった")
            producer, produce_result = self._start_worker(action)
            produce_result.result(timeout=WAIT)
        finally:
            self.a.release.set()
            sender.join(WAIT)
            if producer is not None:
                producer.join(WAIT)
            self.assertFalse(sender.is_alive(), "停止解除後も送信処理が終わらない")
            if producer is not None:
                self.assertFalse(producer.is_alive(), "イベント登録処理が終わらない")
        send_result.result(timeout=WAIT)

    def _received_through_fence(self):
        """終了通知の不在を、未配信なだけの途中時点で判定しない。"""
        self.hub.broadcast([FENCE])
        self.assertTrue(self.a.fence_received.wait(WAIT), "A に配信確認が届かなかった")
        self.assertTrue(self.b.fence_received.wait(WAIT), "B に配信確認が届かなかった")
        return self.a.received(), self.b.received()

    def _assert_initial_first(self, received):
        """後続に state があればよいのではなく、最初の受信内容を確認する。"""
        self.assertTrue(received, "初期通知を含め、何も届かなかった")
        self.assertEqual(
            (received[0].get("type"), received[0].get("model")),
            ("state", "mock"),
            received,
        )

    def test_c1_excludes_approval_closed_before_b_registered(self):
        """C1: A の送信中に確定した承認終了を B に混ぜず、登録境界でも B の初期状態を先に届けるため。"""
        card_id = self._open_approval()
        at_registration = {"type": "say", "text": "task27: 登録と初期通知の間"}

        def queue_then_connect():
            """承認確定を B の登録より前に置き、登録と初期通知の境目にも配信を入れる。"""
            self._approve(card_id)
            self.hub.add(self.b)
            self.hub.broadcast([at_registration])
            self.hub.initial(self.b)

        self._while_a_is_paused(queue_then_connect)
        a_events, b_events = self._received_through_fence()
        a_closed = [event for event in a_events
                    if event["type"] == "approval_closed" and event.get("id") == card_id]
        self.assertEqual([event.get("result") for event in a_closed], ["approved"])
        self.assertIn(at_registration, a_events)
        self._assert_initial_first(b_events)
        self.assertFalse(any(
            event["type"] == "approval_closed" and event.get("id") == card_id
            for event in b_events
        ), b_events)

    def test_c2_delivers_post_initial_broadcasts_in_order_to_both(self):
        """C2: B の初期化後に確定した複数の配信を、A と B の双方が同じ順に受け取るため。"""
        before = {"type": "say", "text": "task27: 接続前の発言"}
        after = [
            {"type": "say", "text": "task27: 接続後 30"},
            {"type": "say", "text": "task27: 接続後 10"},
            {"type": "say", "text": "task27: 接続後 20"},
        ]

        def queue_around_connection():
            """古い配信と新しい二組の配信を、A が停止している同じ区間に積む。"""
            self.hub.broadcast([before])
            self._connect(self.b)
            self.hub.broadcast(after[:1])
            self.hub.broadcast(after[1:])

        self._while_a_is_paused(queue_around_connection)
        a_events, b_events = self._received_through_fence()
        self._assert_initial_first(b_events)
        tracked = [before, *after, FENCE]
        self.assertEqual([event for event in a_events if event in tracked], tracked)
        self.assertEqual([event for event in b_events if event in tracked], [*after, FENCE])

    def test_c3_replays_pending_card_and_preserves_notification_order(self):
        """C3: 初期状態と保留カードの再通知、承認応答、滞在通知を含む配信順が接続追加で壊れないため。"""
        self._assert_initial_first(self.a.received())
        card_id = self._open_approval()
        old = {"type": "say", "text": "task27: 再通知してはいけない過去の発言"}
        # 滞在の発生ロジックではなく、滞在通知と承認応答を混ぜたときの配信順を調べる。
        stay_before = {"type": "stay", "task27_marker": "承認確定前"}
        stay_after = {"type": "stay", "task27_marker": "承認確定後"}

        def connect_and_respond():
            """保留中に B を初期化し、承認応答の前後に滞在通知を積む。"""
            self.hub.broadcast([old])
            self._connect(self.b)
            self.hub.broadcast([stay_before])
            self._approve(card_id)
            self.hub.broadcast([stay_after])

        self._while_a_is_paused(connect_and_respond)
        a_events, b_events = self._received_through_fence()
        self._assert_initial_first(b_events)
        self.assertIn(old, a_events)
        self.assertNotIn(old, b_events)
        self.assertEqual(self.ran, [self.tool_path])

        for name, events in (("A", a_events), ("B", b_events)):
            with self.subTest(body=name):
                order = []
                for event in events:
                    if event in (stay_before, stay_after):
                        order.append(event["task27_marker"])
                    elif event.get("id") == card_id:
                        if event["type"] == "approval_request":
                            order.append(("request", event.get("level")))
                        elif event["type"] == "approval_closed":
                            order.append(("closed", event.get("result")))
                self.assertEqual(order, [
                    ("request", "L1"),
                    "承認確定前",
                    ("closed", "approved"),
                    "承認確定後",
                ])

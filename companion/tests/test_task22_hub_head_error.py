"""TASK-22: Hub のエラー処理が例外本文を外へ出さないことを検査する。

日付: 2026-12-15
意図: 実際の Hub と Head を使い、JSONL とクライアントへの送信を確認する。
教訓: ログが書けなかった場合も、ロガーに渡す情報は型名だけに絞る。
"""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parent
sys.path.insert(0, str(ROOT))

from head import Head
from llm import MockLLM
from server import Hub


class CallbackFailure(RuntimeError):
    """固定の RuntimeError ではなく、実際の例外の型名が使われるかを調べる。"""


class RecordingConnection:
    """ソケットを開かず、クライアントに渡された JSON を記録する。"""

    def __init__(self):
        self.frames = []

    def send_json(self, obj):
        """送信後に元の辞書が変わっても、送信時の内容を保持する。"""
        self.frames.append(json.loads(json.dumps(obj, ensure_ascii=False)))
        return True


class TestTask22HubHeadError(unittest.TestCase):
    def setUp(self):
        """ログと状態の書き込みを、ケースごとの一時フォルダーに閉じる。"""
        tmp = Path(tempfile.mkdtemp(prefix="task22_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "outputs"):
            (tmp / name).mkdir()
        self.logs = tmp / "logs"

        table = tmp / "paths.yaml"
        outputs = tmp / "outputs"
        table.write_text(
            "version: 1\n"
            "rules:\n  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{outputs}\\', write: L0}}\n",
            encoding="utf-8",
        )
        cfg = {
            "paths": {
                "state_dir": str(tmp / "state"),
                "logs_dir": str(self.logs),
                "memory_dir": str(tmp / "memory"),
                "project": None,
            },
            "paths_table": str(table),
            "system_prompt_file": str(ROOT / "prompts" / "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {
                "max_tool_rounds": 5,
                "history_max_messages": 40,
                "timeout_s": 5,
            },
        }
        self.recovery_reply = "次の発言を受け取りました。"
        llm = MockLLM([{"role": "assistant", "content": self.recovery_reply}])
        self.head = Head(cfg, llm, "mock", {})
        self.hub = Hub(self.head, str(ROOT / "console.html"))

    def _read_logs(self):
        """モックの呼び出し記録ではなく、実際に保存された JSONL を読む。"""
        texts = [
            path.read_text(encoding="utf-8")
            for path in sorted(self.logs.rglob("*.jsonl"))
        ]
        rows = [
            json.loads(line)
            for text in texts
            for line in text.splitlines()
            if line.strip()
        ]
        return "\n".join(texts), rows

    def _assert_safe_error_events(self, events, *markers):
        """単にイベントを捨てる実装を通さず、返却列全体の漏えいも調べる。"""
        self.assertTrue(
            any(
                event.get("type") == "error"
                or (event.get("type"), event.get("kind")) == ("say", "error")
                for event in events
            ),
            "利用者にエラーイベントが届いていない",
        )
        encoded = json.dumps(events, ensure_ascii=False)
        for marker in markers:
            self.assertNotIn(marker, encoded)

    def test_head_error_jsonl_contains_only_the_original_exception_type(self):
        """C1・C2: 実 JSONL には元の型名だけを残し、呼び出し元へのエラーイベントにも本文を返さないため。"""
        _, initial_rows = self._read_logs()
        expected_types = [
            row["error"] for row in initial_rows if row.get("kind") == "head_error"
        ]
        markers = []
        for error_type in (RuntimeError, CallbackFailure):
            with self.subTest(exception_type=error_type.__name__):
                marker = f"TASK22_CALLBACK_{uuid4().hex}"
                markers.append(marker)

                def fail():
                    """利用者の入力ではなく、処理の内部から秘密付きの例外を出す。"""
                    raise error_type(f"非公開の診断情報: {marker}")

                events = self.hub._call(fail)
                raw, rows = self._read_logs()
                expected_types.append(error_type.__name__)
                self.assertEqual(
                    [row["error"] for row in rows if row.get("kind") == "head_error"],
                    expected_types,
                )
                for secret in markers:
                    self.assertNotIn(secret, raw)
                self._assert_safe_error_events(events, *markers)

    def test_client_receives_safe_error_and_hub_survives_log_oserror(self):
        """C2: 記録の成否にかかわらずクライアントへ本文を出さず、記録失敗後も次の発言を処理するため。"""
        conn = RecordingConnection()
        self.hub.add(conn)
        real_log_event = self.head.log_event

        for fail_write in (False, True):
            with self.subTest(log_write_fails=fail_write):
                callback_marker = f"TASK22_CALLBACK_{uuid4().hex}"
                log_marker = f"TASK22_LOG_WRITE_{uuid4().hex}"
                conn.frames.clear()
                _, before_rows = self._read_logs()
                before_count = sum(row.get("kind") == "head_error" for row in before_rows)

                def fail_turn(_text):
                    """Hub の通常の受信経路から、エラー処理に到達させる。"""
                    raise CallbackFailure(f"処理側の非公開本文: {callback_marker}")

                def write_log(kind, **payload):
                    """head_error の書き込みだけを失敗させ、他のログ処理は維持する。"""
                    if fail_write and kind == "head_error":
                        raise OSError(f"書き込み側の非公開本文: {log_marker}")
                    return real_log_event(kind, **payload)

                stdout, stderr = io.StringIO(), io.StringIO()
                with (
                    patch.object(self.head, "handle_user_message", side_effect=fail_turn),
                    patch.object(self.head, "log_event", side_effect=write_log) as logger,
                    redirect_stdout(stdout),
                    redirect_stderr(stderr),
                ):
                    self.hub.on_text(json.dumps({
                        "type": "user_message",
                        "text": "テストの発言",
                    }))

                # ファイルが書けない場合も、書き込みの入口に本文を渡してはいけない。
                attempts = [
                    call.kwargs
                    for call in logger.call_args_list
                    if (call.args[0] if call.args else call.kwargs.get("kind"))
                    == "head_error"
                ]
                self.assertEqual(len(attempts), 1)
                self.assertEqual(attempts[0]["error"], CallbackFailure.__name__)
                self._assert_safe_error_events(conn.frames, callback_marker, log_marker)

                raw, rows = self._read_logs()
                after_count = sum(row.get("kind") == "head_error" for row in rows)
                self.assertEqual(after_count, before_count + (0 if fail_write else 1))
                for output in (
                    raw,
                    stdout.getvalue(),
                    stderr.getvalue(),
                    json.dumps(attempts, ensure_ascii=False),
                ):
                    self.assertNotIn(callback_marker, output)
                    self.assertNotIn(log_marker, output)

        # 別の Hub を作らず、書き込み失敗を受けた接続で次の発言を処理する。
        conn.frames.clear()
        self.hub.on_text(json.dumps({"type": "user_message", "text": "次の発言"}))
        self.assertTrue(
            any(
                (event.get("type"), event.get("kind"), event.get("text"))
                == ("say", "reply", self.recovery_reply)
                for event in conn.frames
            ),
            "ログの書き込み失敗後、同じ Hub と接続で通常の応答が返らない",
        )


if __name__ == "__main__":
    unittest.main()

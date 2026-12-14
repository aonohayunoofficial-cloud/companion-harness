"""TASK-19: 接続拒否から利用者への起動案内とジョブの終了までを回帰検査する。

意図: HTTP 接続だけを偽にし、実クライアント・実ツール・Head を通す。
教訓: ツール結果の理由語を上書きすると、接続拒否から理由語への変換の退行を見逃す。
"""

import errno
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from comfy_client import ComfyClient
from head import Head
from llm import MockLLM
from tools_comfy import make_tools

CHECKPOINT = "task19_fixture.safetensors"
TEST_TIME = datetime(2026, 12, 15, 10, tzinfo=timezone(timedelta(hours=9)))


class RefusedConnection:
    """HTTP リクエストの送信時に、未起動相当の接続拒否を起こす。"""

    def __init__(self, trace, private_marker):
        self.trace = trace
        self.private_marker = private_marker

    def request(self, method, path, body=None, headers=None):
        """実クライアントが送信を試みたことを記録し、HTTP 応答は返さない。"""
        self.trace.append((method, path))
        raise ConnectionRefusedError(
            errno.ECONNREFUSED, f"接続拒否の診断本文: {self.private_marker}"
        )

    def getresponse(self):
        """接続が成立していないため、応答を読める状態にはしない。"""
        raise AssertionError("接続を拒否したリクエストに HTTP 応答はない")

    def close(self):
        """実クライアントの後片付けに対応する。ソケットは開いていない。"""


class RecordingLLM(MockLLM):
    """ツール要求と次の返事を返し、アンロード成功を送信試行と同じ順序表に残す。"""

    def __init__(self, trace):
        super().__init__(
            [
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "comfy_generate",
                                "arguments": {"prompt": "a paper boat", "shape": "square"},
                            }
                        }
                    ],
                },
                {"role": "assistant", "content": "結果を確認しました。"},
            ]
        )
        self.trace = trace

    def unload(self):
        """アンロード失敗ではなく、アンロード後の接続失敗を検査する。"""
        self.trace.append(("llm", "unload_ok"))
        return True


class TestTask19ComfyConnectionRefused(unittest.TestCase):
    def setUp(self):
        """各テストを独立させ、状態・ログ・出力先を tests 配下に閉じる。"""
        tmp = Path(tempfile.mkdtemp(prefix="task19_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "checkpoints", "outputs"):
            (tmp / name).mkdir()
        (tmp / "checkpoints" / CHECKPOINT).write_bytes(b"checkpoint fixture")

        outputs = tmp / "outputs"
        table = tmp / "paths.yaml"
        # 出力先は実際の門で L0 と判定させ、門の拒否と接続拒否を区別する。
        table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{outputs}\\', write: L0}}\n",
            encoding="utf-8",
        )

        self.logs = tmp / "logs"
        cfg = {
            "paths": {
                "state_dir": str(tmp / "state"),
                "logs_dir": str(self.logs),
                "memory_dir": str(tmp / "memory"),
                "project": None,
            },
            "paths_table": str(table),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {
                "checkpoints_dir": str(tmp / "checkpoints"),
                "images_dir": str(outputs / "images"),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }

        self.trace = []
        # 例外の型や理由語と区別でき、本文が一部だけ漏れても検出できる印を使う。
        self.private_marker = f"TASK19_PRIVATE_{uuid4().hex}"
        self.llm = RecordingLLM(self.trace)
        client = ComfyClient(
            8188,
            sleep=lambda _: None,
            conn_factory=lambda: RefusedConnection(self.trace, self.private_marker),
        )
        self.head = Head(cfg, self.llm, "mock", make_tools(cfg, client=client), lambda: TEST_TIME)

    def _run_refused_turn(self):
        """送信前に別の理由で止まったターンを、接続拒否の検査から除く。"""
        events = self.head.handle_user_message("紙の舟の絵を描いて")
        self.assertIn(("POST", "/prompt"), self.trace)
        self.assertEqual(self.trace[0], ("llm", "unload_ok"))
        reports = [event for event in events if event.get("kind") == "report"]
        self.assertEqual(len(reports), 1, events)
        report = reports[0]
        self.assertEqual(report["type"], "say")
        self.assertEqual(report["error"], "comfy_not_running")
        self.assertEqual(report["stage"], "llm_released")
        return report

    def _tool_message(self):
        """Head の内部履歴ではなく、次の LLM 呼び出しに届いたツール結果を読む。"""
        self.assertGreaterEqual(len(self.llm.calls), 2)
        messages = [
            msg for msg in self.llm.calls[1]["messages"] if msg.get("role") == "tool"
        ]
        self.assertEqual(len(messages), 1)
        return messages[0]

    def _read_log_rows(self):
        """report 行以外への漏えいも検出するため、実際の JSONL を全行読む。"""
        return [
            json.loads(line)
            for path in sorted(self.logs.rglob("*.jsonl"))
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def test_connection_refusal_reports_how_to_start_comfyui(self):
        """C1: アンロード後の実送信経路で接続が拒否され、起動案内が一度だけ出ることを確かめる。"""
        report = self._run_refused_turn()

        # 文面全体や、案内を text と next のどちらに置くかは固定しない。
        guidance = "\n".join((report["text"], report["next"]))
        self.assertIn("ComfyUI", guidance)
        self.assertRegex(
            guidance,
            r"(?:起動|立ち上げ)(?:して|する|し[、た]|ください|[。！\n]|$)",
        )
        result = json.loads(self._tool_message()["content"])
        self.assertEqual(result["result"], "error")
        self.assertEqual(result["error"], "comfy_not_running")

    def test_connection_refusal_closes_job_without_leaking_exception_body(self):
        """C2: 再起動時に失敗ジョブが実行中と扱われず、例外本文も三つの出力先に漏れないことを確かめる。"""
        report = self._run_refused_turn()

        current = Path(self.head.current.path)
        self.assertEqual(current.name, "current.json")
        job = json.loads(current.read_text(encoding="utf-8"))["heavy_job"]
        self.assertEqual(job["status"], "failed")
        self.assertIsInstance(job["finished_at"], str)
        self.assertTrue(job["finished_at"].strip())

        rows = self._read_log_rows()
        self.assertTrue(
            any(row.get("kind") == "say" and row.get("say_kind") == "report" for row in rows),
            "報告が実際に JSONL に残っていない",
        )
        tool_message = self._tool_message()
        for destination, payload in (
            ("報告イベント", report),
            ("JSONL の全行", rows),
            ("LLM に渡ったツール結果", tool_message),
        ):
            with self.subTest(destination=destination):
                self.assertNotIn(self.private_marker, json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()

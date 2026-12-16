"""TASK-30: LLM の例外本文を捨て、型名だけをログと利用者向け通知に残す。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from requests.exceptions import ConnectionError

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from head import Head
from llm import MockLLM

PRIVATE_MARKER = "TASKTHIRTY_PRIVATE_MARKER"
PRIVATE_URL = "http://127.0.0.1:11435/api/chat"
MODEL = "task30-fixture-model"
FOLLOW_UP_REPLY = "次のターンには応答できました。"


class FailOnceLLM(MockLLM):
    """最初の chat だけ失敗させ、失敗後に実際に渡る履歴も観測できるようにする。"""

    def __init__(self, error):
        """実サービスに接続せず、注入する例外と後続ターンの正常応答を用意する。"""
        super().__init__([{"role": "assistant", "content": FOLLOW_UP_REPLY}])
        self.error = error
        self.received_messages = []

    def chat(self, messages, tools=None):
        """Head が後で履歴を変更しても、呼び出し時点の入力を検査できるようにする。"""
        self.received_messages.append(deepcopy(messages))
        if len(self.received_messages) == 1:
            raise self.error
        return super().chat(messages, tools=tools)


class TestTask30LLMError(unittest.TestCase):
    def _prepare(self, error):
        """実際の Head とログ出力を使い、書き込み先は tests 配下に隔離する。"""
        tmp = Path(tempfile.mkdtemp(prefix="task30_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "checkpoints", "outputs"):
            (tmp / name).mkdir()

        paths_table = tmp / "paths.yaml"
        paths_table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{tmp / 'outputs'}{os.sep}', write: L0}}\n",
            encoding="utf-8",
        )
        cfg = {
            "paths": {
                "state_dir": str(tmp / "state"),
                "logs_dir": str(tmp / "logs"),
                "memory_dir": str(tmp / "memory"),
                "project": None,
            },
            "paths_table": str(paths_table),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {
                "checkpoints_dir": str(tmp / "checkpoints"),
                "images_dir": str(tmp / "outputs" / "images"),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        llm = FailOnceLLM(error)
        return Head(cfg, llm, MODEL, tools={}), llm, tmp / "logs"

    def _read_logs(self, log_dir):
        """対象行だけでなく、別の行への漏えいも調べるため全 JSONL を読む。"""
        texts = [
            path.read_text(encoding="utf-8")
            for path in sorted(log_dir.rglob("*.jsonl"))
        ]
        self.assertTrue(texts, "実際の JSONL ログが作成されていない")
        rows = [
            json.loads(line)
            for text in texts
            for line in text.splitlines()
            if line.strip()
        ]
        return texts, rows

    def _assert_error_outputs(self, rows, events, error_type):
        """本文を消すだけでログ行や既存の利用者向け通知まで消していないか確かめる。"""
        errors = [row for row in rows if row.get("kind") == "llm_error"]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["model"], MODEL)
        self.assertEqual(errors[0]["error"], error_type)
        self.assertTrue(
            any(
                event.get("type") == "say"
                and event.get("kind") == "error"
                and event.get("text") == f"(LLM error) {error_type}"
                for event in events
            ),
            "利用者向けの型名だけのエラー通知がない",
        )

    def _assert_no_secrets(self, surface, payload, *secrets):
        """全項目を調べ、JSON のエスケープで隠れた文字列も見逃さないようにする。"""
        text = json.dumps(payload, ensure_ascii=False)
        for secret in secrets:
            self.assertNotIn(secret, text, f"{surface} に例外本文の一部が残っている")

    def test_runtime_error_logs_only_type_name(self):
        """C1: 本文付き RuntimeError でもターンが例外で落ちず、型名以外をログに残さないため。"""
        head, llm, log_dir = self._prepare(
            RuntimeError(f"応答を解釈できませんでした。\n{PRIVATE_MARKER}")
        )

        events = head.handle_user_message("今日の予定を教えて。")

        self.assertTrue(llm.received_messages, "chat が呼ばれていない")
        texts, rows = self._read_logs(log_dir)
        self._assert_error_outputs(rows, events, "RuntimeError")
        self._assert_no_secrets("JSONL の原文と全レコード", (texts, rows), PRIVATE_MARKER)

    def test_connection_error_does_not_leak_url_or_marker(self):
        """C2: 接続例外の URL とマーカーがログ・返却イベント・次の LLM 入力へ漏れないため。"""
        head, llm, log_dir = self._prepare(
            ConnectionError(f"接続できませんでした: {PRIVATE_URL}\n{PRIVATE_MARKER}")
        )

        error_events = head.handle_user_message("応答してください。")

        calls_after_error = len(llm.received_messages)
        self.assertGreater(calls_after_error, 0, "失敗する chat が呼ばれていない")
        texts, rows = self._read_logs(log_dir)
        self._assert_error_outputs(rows, error_events, "ConnectionError")
        secrets = (PRIVATE_URL, PRIVATE_MARKER)
        self._assert_no_secrets("失敗直後の JSONL", (texts, rows), *secrets)
        self._assert_no_secrets("失敗ターンの返却イベント", error_events, *secrets)

        # 再度 chat まで進め、失敗後の履歴が実際の LLM 入力に混入していないか見る。
        reply_events = head.handle_user_message("もう一度お願いします。")

        self.assertGreater(len(llm.received_messages), calls_after_error)
        self.assertTrue(
            any(
                event.get("type") == "say"
                and event.get("kind") == "reply"
                and event.get("text") == FOLLOW_UP_REPLY
                for event in reply_events
            ),
            "後続ターンの正常な応答が返っていない",
        )
        self._assert_no_secrets("LLM に実際に渡ったメッセージ", llm.received_messages, *secrets)
        self._assert_no_secrets("後続ターンの返却イベント", reply_events, *secrets)
        self._assert_no_secrets("後続ターン後の JSONL", self._read_logs(log_dir), *secrets)


if __name__ == "__main__":
    unittest.main()

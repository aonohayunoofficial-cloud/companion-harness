"""TASK-12: 保存失敗を記録するログも失敗する場合に、復元と会話継続を確かめる。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import head as head_module
import tools_comfy
from comfy_client import ComfyClient
from llm import MockLLM


TOOL = "comfy_generate"
REPLY = "ツールの応答を確認しました。"
NOW = datetime(2026, 12, 14, 16, 30, tzinfo=timezone(timedelta(hours=9)))


class RecordingLLM(MockLLM):
    """会話の入力を記録し、モデルのアンロードを通信なしで観測する。"""

    def __init__(self, trace):
        """一度のツール要求の後に返事を用意し、会話が最後まで進むかを見分ける。"""
        super().__init__([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {
                        "name": TOOL,
                        "arguments": {
                            "prompt": "a blue circle",
                            "shape": "square",
                        },
                    },
                }],
            },
            {"role": "assistant", "content": REPLY},
        ])
        self.trace = trace

    def unload(self):
        """アンロードの有無を、GPU ツール本体の呼び出しとは別に記録する。"""
        self.trace.append("unload")
        return True


class TestHeavyJobLogFailures(unittest.TestCase):
    def _make_case(self):
        """実際のツール登録と保存先を使い、GPU 実行だけを偽の結果に置き換える。"""
        tmp = Path(tempfile.mkdtemp(prefix="task12_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for directory in ("state", "logs", "memory", "checkpoints", "out"):
            (tmp / directory).mkdir()

        table = tmp / "paths.yaml"
        allowed = (str(tmp / "out") + os.sep).replace("'", "''")
        table.write_text(
            "version: 1\nrules:\n  delete_min_level: L1\npaths:\n"
            f"  - {{name: OUTPUTS, path: '{allowed}', write: L0}}\n",
            encoding="utf-8",
        )
        cfg = {
            "paths": {
                "state_dir": str(tmp / "state"),
                "logs_dir": str(tmp / "logs"),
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
            "comfy": {
                "checkpoints_dir": str(tmp / "checkpoints"),
                "images_dir": str(tmp / "out" / "images"),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        trace = []
        returned = []

        def no_connection(*args, **kwargs):
            """実行境界を越える想定外の接続も、外部に到達させない。"""
            raise AssertionError("このテストでは ComfyUI に接続しない")

        def gpu_run(*args, **kwargs):
            """その呼び出し固有の値を返し、後で LLM に届いた値と比較する。"""
            result = {"result": "ok", "detail": {"receipt": uuid4().hex}}
            returned.append(deepcopy(result))
            trace.append("gpu:return")
            return result

        llm = RecordingLLM(trace)
        client = ComfyClient(8188, sleep=lambda _: None, conn_factory=no_connection)
        tools = tools_comfy.make_tools(cfg, client=client)
        tools[TOOL] = {**tools[TOOL], "run": gpu_run}
        agent = head_module.Head(cfg, llm, "mock", tools, lambda: NOW)
        return SimpleNamespace(agent=agent, llm=llm, trace=trace, returned=returned)

    def _turn_with_double_failure(self, case, matches_job):
        """対象の保存と直後のログだけを落とし、ほかの呼び出しは実処理に通す。"""
        real_write = case.agent.current.write
        real_log = case.agent.log_event
        save_body = f"private_current_write_detail_{uuid4().hex}"
        log_body = f"private_event_log_detail_{uuid4().hex}"
        failed_jobs = []
        log_failures = []

        def write(state, *args, **kwargs):
            """書き込み回数ではなくジョブの内容で開始と終了を区別する。"""
            job = state.get("heavy_job")
            if not failed_jobs and isinstance(job, dict) and matches_job(job):
                failed_jobs.append(deepcopy(job))
                case.trace.append("current:raise")
                raise OSError(save_body)
            return real_write(state, *args, **kwargs)

        def log_event(*args, **kwargs):
            """保存失敗後の最初のログだけを落とし、通常のログを巻き込まない。"""
            if failed_jobs and not log_failures:
                log_failures.append((args, kwargs))
                case.trace.append("log:raise")
                raise OSError(log_body)
            return real_log(*args, **kwargs)

        self.assertEqual(Path(case.agent.current.path).name, "current.json")
        with (
            patch.object(case.agent.current, "write", side_effect=write),
            patch.object(case.agent, "log_event", side_effect=log_event),
        ):
            events = case.agent.handle_user_message("青い円を描いて")

        self.assertEqual(len(failed_jobs), 1, "対象の保存に障害が入っていない")
        self.assertEqual(len(log_failures), 1, "保存失敗直後のログに障害が入っていない")
        self.assertLess(case.trace.index("current:raise"), case.trace.index("log:raise"))

        # 漏えい検査が、LLM への送信自体が途切れた場合に空振りしないようにする。
        self.assertGreaterEqual(len(case.llm.calls), 2)
        tool_messages = [
            message
            for call in case.llm.calls[1:]
            for message in call["messages"]
            if message.get("role") == "tool"
        ]
        self.assertTrue(tool_messages, "ツール応答が LLM に届いていない")
        self.assertTrue(any(
            event.get("type") == "say" and event.get("text") == REPLY
            for event in events
        ), "ツール応答を受けた後の返事が返っていない")

        # ツール応答だけでなく、LLM に実際に渡った全メッセージを検査する。
        sent = json.dumps(
            [call["messages"] for call in case.llm.calls], ensure_ascii=False,
        )
        self.assertNotIn(save_body, sent, "保存例外の本文が LLM に漏れた")
        self.assertNotIn(log_body, sent, "ログ例外の本文が LLM に漏れた")
        return tool_messages

    def test_open_restores_state_when_current_write_and_failure_log_raise(self):
        """C1・C3: 開始を記録できないときは GPU を動かさず、元の状態に戻して両方の例外本文を伏せる。"""
        previous = {
            "target": TOOL,
            "task": "tool",
            "status": "done",
            "started_at": (NOW - timedelta(minutes=4)).isoformat(timespec="seconds"),
            "finished_at": (NOW - timedelta(minutes=3)).isoformat(timespec="seconds"),
        }
        for has_previous in (False, True):
            with self.subTest(has_previous=has_previous):
                case = self._make_case()
                if has_previous:
                    case.agent.state["heavy_job"] = deepcopy(previous)
                    case.agent.current.write(case.agent.state)
                else:
                    self.assertNotIn("heavy_job", case.agent.state)

                self._turn_with_double_failure(
                    case, lambda job: job.get("status") == "running",
                )

                self.assertNotIn("unload", case.trace)
                self.assertEqual(case.returned, [], "開始保存に失敗したのに GPU 本体が呼ばれた")
                if has_previous:
                    self.assertEqual(case.agent.state["heavy_job"], previous)
                else:
                    self.assertNotIn("heavy_job", case.agent.state)

    def test_close_keeps_tool_result_when_current_write_and_failure_log_raise(self):
        """C2・C3: GPU の成功と終了記録の失敗を区別し、元の返り値を両例外の本文なしで LLM に届ける。"""
        case = self._make_case()
        messages = self._turn_with_double_failure(
            case, lambda job: "finished_at" in job,
        )

        self.assertEqual(len(case.returned), 1)
        self.assertLess(case.trace.index("gpu:return"), case.trace.index("current:raise"))
        result = json.loads(messages[-1]["content"])
        self.assertEqual(result.get("result"), "ok")
        self.assertEqual(result.get("record"), "save_failed")
        for key, expected in case.returned[0].items():
            self.assertIn(key, result)
            self.assertEqual(result[key], expected, key)


if __name__ == "__main__":
    unittest.main()

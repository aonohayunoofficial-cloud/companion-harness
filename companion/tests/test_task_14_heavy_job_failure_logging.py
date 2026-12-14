"""TASK-14: 副記録の二重障害と、保存失敗ログに渡す情報の範囲を検証する。"""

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
REPLY = "処理結果を確認しました。"
NOW = datetime(2026, 12, 14, 17, 45, tzinfo=timezone(timedelta(hours=9)))


class LocalLLM(MockLLM):
    """実モデルを使わず、GPU 実行前のアンロード要求を受け付ける。"""

    def unload(self):
        """アンロードを成功させ、保存障害とモデル接続障害を混同しない。"""
        return True


class TestHeavyJobFailureLogging(unittest.TestCase):
    """本物の保存と会話経路を通し、書き込み・ログ・GPU の境界でだけ障害を制御する。"""

    def _new_turn(self):
        """テストごとに作業領域を分離し、実際の重いツール登録を使う。"""
        tmp = Path(tempfile.mkdtemp(dir=HERE, prefix="task14_"))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "checkpoints", "out"):
            (tmp / name).mkdir()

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

        llm = LocalLLM([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {
                        "name": TOOL,
                        "arguments": {"prompt": "a green star", "shape": "square"},
                    },
                }],
            },
            {"role": "assistant", "content": REPLY},
        ])
        trace = []
        returned = []

        def no_connection(*args, **kwargs):
            """想定外の経路でも本物の ComfyUI に接続させない。"""
            raise AssertionError("このテストでは ComfyUI に接続しない")

        def gpu_run(*args, **kwargs):
            """呼び出しごとに異なる返り値を作り、固定の成功応答と区別する。"""
            result = {"result": "ok", "detail": {"receipt": uuid4().hex}}
            returned.append(deepcopy(result))
            trace.append("gpu")
            return result

        client = ComfyClient(8188, sleep=lambda _: None, conn_factory=no_connection)
        tools = tools_comfy.make_tools(cfg, client=client)
        tools[TOOL] = {**tools[TOOL], "run": gpu_run}
        agent = head_module.Head(cfg, llm, "mock", tools, lambda: NOW)
        return SimpleNamespace(
            agent=agent,
            llm=llm,
            current=Path(agent.current.path),
            trace=trace,
            returned=returned,
        )

    def _disk_job(self, case):
        """メモリの状態ではなく、実際に書き込まれたジョブを読む。"""
        if not case.current.is_file():
            return {}
        return json.loads(case.current.read_text(encoding="utf-8")).get("heavy_job") or {}

    def _run_with_write_fault(self, case, *, filename, status, save_error, log_error=None):
        """対象の保存だけを一度落とし、その直後の実際のログ引数を捕まえる。"""
        real_current_write = case.agent.current.write
        real_atomic_write = head_module.atomic_write_json
        real_log_event = case.agent.log_event
        failed_jobs = []
        log_calls = []

        def fail_write(job):
            """障害を入れた時点の状態を控え、後続の保存による変更と区別する。"""
            failed_jobs.append(deepcopy(job))
            case.trace.append("save_failed")
            raise save_error

        def current_write(state, *args, **kwargs):
            """主記録の試験では、指定フェーズの書き込みそのものだけを拒否する。"""
            job = state.get("heavy_job") or {}
            if filename == "current.json" and not failed_jobs and job.get("status") == status:
                fail_write(job)
            return real_current_write(state, *args, **kwargs)

        def atomic_write(path, *args, **kwargs):
            """副記録の試験では、同じフェーズの主記録がディスクにある時だけ拒否する。"""
            if filename == "failures.json" and not failed_jobs and Path(path).name == filename:
                job = self._disk_job(case)
                if job.get("status") == status:
                    fail_write(job)
            return real_atomic_write(path, *args, **kwargs)

        def log_event(kind, **payload):
            """保存失敗直後の呼び出しを記録し、指定された場合だけログ出力も落とす。"""
            if failed_jobs and not log_calls:
                log_calls.append((kind, deepcopy(payload)))
                case.trace.append("log")
                if log_error is not None:
                    raise log_error
            return real_log_event(kind, **payload)

        with (
            patch.object(case.agent.current, "write", side_effect=current_write),
            patch.object(head_module, "atomic_write_json", side_effect=atomic_write),
            patch.object(case.agent, "log_event", side_effect=log_event),
        ):
            events = case.agent.handle_user_message("緑の星を描いて")

        self.assertEqual(len(failed_jobs), 1, "指定の保存に障害が入っていない")
        self.assertEqual(failed_jobs[0].get("target"), TOOL)
        self.assertEqual(len(log_calls), 1, "保存失敗後にログが呼ばれていない")
        kind, payload = log_calls[0]
        self.assertEqual(kind, "save_failed")
        self.assertTrue(
            any(value in (filename, Path(filename).stem) for value in payload.values()),
            "ログが障害を入れた保存先を示していない",
        )
        self.assertTrue(any(
            event.get("type") == "say" and event.get("text") == REPLY
            for event in events
        ), "ツール応答の後まで会話が継続していない")

        # 履歴の内部状態ではなく、ツール要求に応答して実際に送られた入力を使う。
        self.assertGreaterEqual(len(case.llm.calls), 2)
        messages = case.llm.calls[1]["messages"]
        tool_messages = [message for message in messages if message.get("role") == "tool"]
        self.assertTrue(tool_messages, "ツール結果が LLM に届いていない")
        return json.loads(tool_messages[-1]["content"]), log_calls[0]

    def test_open_runs_gpu_after_secondary_save_and_log_both_fail(self):
        """C1: 開始の主記録が確定済みなら、副記録とログが落ちても GPU を動かしてジョブを閉じる。"""
        for log_type in (OSError, PermissionError):
            with self.subTest(log_type=log_type.__name__):
                case = self._new_turn()
                self._run_with_write_fault(
                    case,
                    filename="failures.json",
                    status="running",
                    save_error=OSError(f"private_open_save_{uuid4().hex}"),
                    log_error=log_type(f"private_open_log_{uuid4().hex}"),
                )

                self.assertEqual(len(case.returned), 1)
                self.assertLess(case.trace.index("log"), case.trace.index("gpu"))
                self.assertEqual(case.agent.log_failure, log_type.__name__)
                job = self._disk_job(case)
                self.assertEqual(job.get("status"), "done")
                self.assertTrue(job.get("finished_at"), "終了時刻がディスクに残っていない")

    def test_close_preserves_success_after_secondary_save_and_log_both_fail(self):
        """C2: 終了の主記録が確定済みなら、副記録とログの障害をツール結果の保存失敗にすり替えない。"""
        for log_type in (OSError, PermissionError):
            with self.subTest(log_type=log_type.__name__):
                case = self._new_turn()
                result, _ = self._run_with_write_fault(
                    case,
                    filename="failures.json",
                    status="done",
                    save_error=OSError(f"private_close_save_{uuid4().hex}"),
                    log_error=log_type(f"private_close_log_{uuid4().hex}"),
                )

                self.assertEqual(len(case.returned), 1)
                self.assertLess(case.trace.index("gpu"), case.trace.index("save_failed"))
                self.assertEqual(case.agent.log_failure, log_type.__name__)
                self.assertEqual(result.get("result"), "ok")
                self.assertNotEqual(result.get("record"), "save_failed")
                for key, expected in case.returned[0].items():
                    self.assertIn(key, result)
                    self.assertEqual(result[key], expected, key)

    def test_save_failure_log_arguments_and_llm_input_exclude_exception_body(self):
        """C3: 主記録と副記録のどちらでも、保存先と例外の型だけを記録し、本文は LLM にも渡さない。"""
        for filename in ("current.json", "failures.json"):
            for status, error_type in (("running", OSError), ("done", PermissionError)):
                with self.subTest(filename=filename, status=status):
                    case = self._new_turn()
                    body = f"private_save_body_{uuid4().hex}"
                    _, (kind, payload) = self._run_with_write_fault(
                        case,
                        filename=filename,
                        status=status,
                        save_error=error_type(body),
                    )

                    self.assertNotIn(body, repr((kind, payload)), "ログ引数に保存例外の本文がある")
                    # キー名やファイル名の拡張子の有無ではなく、余計な値がないことを確認する。
                    fields = list(payload.values())
                    self.assertIn(error_type.__name__, fields)
                    fields.remove(error_type.__name__)
                    self.assertIn(fields, ([filename], [Path(filename).stem]))

                    sent = json.dumps(
                        [call["messages"] for call in case.llm.calls], ensure_ascii=False,
                    )
                    self.assertNotIn(body, sent, "LLM 入力に保存例外の本文がある")


if __name__ == "__main__":
    unittest.main()

"""TASK-24: 滞在ログだけの障害で GPU の実行や結果返却が止まらないことを確かめる。"""

import io
import json
import logging
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import head as head_module
import tools_comfy
from comfy_client import ComfyClient
from llm import MockLLM


TOOL = "comfy_generate"
REPLY = "画像生成ツールの結果を受け取りました。"
NOW = datetime(2026, 12, 15, 14, 0, tzinfo=timezone(timedelta(hours=9)))


class OfflineLLM(MockLLM):
    """実際の LLM 入力を記録しつつ、アンロードも通信なしで成功させる。"""

    def __init__(self, trace):
        """GPU の要求と、その結果を受けた後の返事を一つずつ用意する。"""
        super().__init__([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {
                        "name": TOOL,
                        "arguments": {"prompt": "an orange triangle", "shape": "square"},
                    },
                }],
            },
            {"role": "assistant", "content": REPLY},
        ])
        self.trace = trace

    def unload(self):
        """障害注入の対象がアンロードではないことを呼び出し順で判別する。"""
        self.trace.append("unload")
        return True


class StayLogFailureTests(unittest.TestCase):
    """門・滞在遷移・ジョブ保存を実際に通して、ログだけの障害を切り分ける。"""

    def _shipped_settings(self):
        """施設名や施設 YAML の形を仮定せず、同梱の頭の設定を読み取る。"""
        candidates = []
        for directory in (ROOT / "config", ROOT):
            for path in sorted((*directory.glob("*.yaml"), *directory.glob("*.yml"))):
                cfg = head_module.load_config(str(path))
                if not isinstance(cfg, dict):
                    continue
                paths = cfg.get("paths")
                if not isinstance(paths, dict) or not isinstance(cfg.get("llm"), dict):
                    continue
                keys = (*cfg, *paths)
                has_facility_setting = any("facilit" in str(key).lower() for key in keys)
                candidates.append((has_facility_setting, cfg))
        self.assertTrue(candidates, "同梱の頭の設定が見つからない")
        return max(candidates, key=lambda item: item[0])[1]

    def _exercise(self, failing_phase):
        """開始または終了の滞在ログを一度だけ落とし、実際の返却先を検査する。"""
        tmp = Path(tempfile.mkdtemp(prefix="task24_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "checkpoints", "out"):
            (tmp / name).mkdir()

        table = tmp / "paths.yaml"
        output_prefix = (str(tmp / "out") + os.sep).replace("'", "''")
        table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{output_prefix}', write: L0}}\n",
            encoding="utf-8",
        )

        shipped = self._shipped_settings()
        cfg = {
            **shipped,
            "paths": {
                **shipped["paths"],
                "state_dir": str(tmp / "state"),
                "logs_dir": str(tmp / "logs"),
                "memory_dir": str(tmp / "memory"),
                "project": None,
            },
            "paths_table": str(table),
            "system_prompt_file": str(ROOT / "prompts" / "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {
                **(shipped.get("comfy") or {}),
                "checkpoints_dir": str(tmp / "checkpoints"),
                "images_dir": str(tmp / "out" / "images"),
                "search_limit": 3,
            },
        }

        trace = []
        jobs_at_execution = []
        produced = []
        receipt = uuid4().hex

        def reject_connection(*args, **kwargs):
            """想定外にクライアント経由で実行されても、ソケットを開かせない。"""
            raise AssertionError("ComfyUI への接続はこのテストでは禁止")

        def run_gpu(*args, **kwargs):
            """保存済みの開始状態を観測し、呼び出し固有の成功結果を返す。"""
            current = json.loads(Path(agent.current.path).read_text(encoding="utf-8"))
            jobs_at_execution.append(current.get("heavy_job", {}))
            produced.append({"result": "ok", "detail": {"receipt": receipt}})
            trace.append("gpu_return")
            return {"result": "ok", "detail": {"receipt": receipt}}

        client = ComfyClient(8188, sleep=lambda _: None, conn_factory=reject_connection)
        tools = tools_comfy.make_tools(cfg, client=client)
        tools[TOOL] = {**tools[TOOL], "run": run_gpu}
        llm = OfflineLLM(trace)
        agent = head_module.Head(cfg, llm, "mock", tools, lambda: NOW)

        marker = f"private_stay_log_detail_{uuid4().hex}"
        failures = []
        real_log_event = agent.log_event

        def log_event(kind, **payload):
            """GPU の前後で対象を選び、他のログや保存に障害を波及させない。"""
            phase = (
                "end" if "gpu_return" in trace
                else "start" if "unload" in trace
                else "before_unload"
            )
            if kind == "stay" and phase == failing_phase and not failures and len(llm.calls) == 1:
                failures.append(phase)
                trace.append(f"stay_log_failed:{phase}")
                raise OSError(marker)
            return real_log_event(kind, **payload)

        # ファイルに加え、診断の出力先が標準ストリームや logging でも検査する。
        stdout = io.StringIO()
        stderr = io.StringIO()
        logged = io.StringIO()
        handler = logging.StreamHandler(logged)
        root_logger = logging.getLogger()
        root_logger.addHandler(handler)
        try:
            with (
                redirect_stdout(stdout),
                redirect_stderr(stderr),
                patch.object(agent, "log_event", side_effect=log_event),
            ):
                events = agent.handle_user_message("オレンジ色の三角形を描いて")
        finally:
            root_logger.removeHandler(handler)
            handler.close()

        self.assertEqual(failures, [failing_phase], "対象の滞在ログに障害が入っていない")
        failure_step = f"stay_log_failed:{failing_phase}"
        if failing_phase == "start":
            self.assertEqual(trace, ["unload", failure_step, "gpu_return"])
        else:
            self.assertEqual(trace, ["unload", "gpu_return", failure_step])

        self.assertEqual(len(produced), 1, "GPU ツールは一度だけ実行される")
        self.assertEqual(jobs_at_execution[0].get("status"), "running")
        current = json.loads(Path(agent.current.path).read_text(encoding="utf-8"))
        self.assertTrue(current.get("heavy_job", {}).get("finished_at"), "終了が保存されていない")
        stay = agent.stay_fields()
        self.assertEqual(stay.get("stay"), "process_warm")
        self.assertEqual(stay.get("stay_reason"), "gpu_job_end")

        # 本来の結果は、偽ツールの呼び出し履歴ではなく LLM への実入力で確認する。
        sent = [call["messages"] for call in llm.calls]
        self.assertGreaterEqual(len(sent), 2, "ツール実行後の LLM 呼び出しがない")
        tool_messages = [message for message in sent[-1] if message.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 1)
        result = json.loads(tool_messages[0]["content"])
        for key, value in produced[0].items():
            self.assertEqual(result.get(key), value, key)
        self.assertTrue(any(
            event.get("type") == "say" and event.get("text") == REPLY
            for event in events
        ), "ツール結果を受けた後の返事が返っていない")

        log_files = [
            path.read_text(encoding="utf-8", errors="replace")
            for path in (tmp / "logs").rglob("*")
            if path.is_file()
        ]
        diagnostics = "\n".join([*log_files, logged.getvalue(), stdout.getvalue(), stderr.getvalue()])
        self.assertRegex(diagnostics, r"\bOSError\b", "診断に例外の型名が残っていない")
        for destination, content in (
            ("LLM へのメッセージ", json.dumps(sent, ensure_ascii=False)),
            ("返却イベント", json.dumps(events, ensure_ascii=False)),
            ("ログ・診断出力", diagnostics),
        ):
            with self.subTest(destination=destination):
                self.assertFalse(marker in content, f"{destination}に例外本文が含まれている")

    def test_start_stay_log_failure_preserves_execution_and_result(self):
        """C1・C3: 開始ログだけが壊れても GPU を一度動かし、元の結果と終了時の滞在を本文漏えいなしで返す。"""
        self._exercise("start")

    def test_end_stay_log_failure_preserves_successful_result(self):
        """C2・C3: 終了ログの例外が finally から漏れず、成功結果と終了時の滞在を本文漏えいなしで返す。"""
        self._exercise("end")


if __name__ == "__main__":
    unittest.main()

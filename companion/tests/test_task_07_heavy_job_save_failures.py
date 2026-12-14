"""TASK-07: 重いジョブの保存だけを一度失敗させ、実際の応答と復旧を確かめる。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import head as head_module
import tools_comfy
from comfy_client import ComfyClient, PNG_SIG
from llm import MockLLM


TOOL = "comfy_generate"
MODEL = "test_task07.safetensors"
PROMPT_ID = "10203040-5060-7080-90ab-cdef12345678"
REPLY = "今回の処理結果を確認しました。"
NOW = datetime(2026, 12, 14, 14, 20, 30, tzinfo=timezone(timedelta(hours=9)))


class SyntheticGpuRunError(Exception):
    """書き込みの OSError と区別できる、ツール本体の例外。"""


class RecordingLLM(MockLLM):
    """本物のモデルを降ろさず、降載が呼ばれた位置を記録する。"""

    def __init__(self, trace):
        super().__init__([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {
                        "name": TOOL,
                        "arguments": {"prompt": "a yellow triangle", "shape": "square"},
                    },
                }],
            },
            {"role": "assistant", "content": REPLY},
        ])
        self.trace = trace

    def unload(self):
        """降載より先に保存の成否が判明したかを比較できるようにする。"""
        self.trace.append("unload")
        return True


class FakeComfyConnection:
    """実クライアントからの要求を記録し、通信せずに生成結果を返す。"""

    def __init__(self, trace):
        self.trace = trace
        self.response = None

    def request(self, method, path, body=None, headers=None):
        """要求が実際に接続境界へ届いたことを、応答より先に記録する。"""
        route = path.split("?", 1)[0]
        self.trace.append((method, route))
        content_type = "application/json"
        if (method, route) == ("POST", "/prompt"):
            payload = {"prompt_id": PROMPT_ID, "number": 1, "node_errors": {}}
        elif method == "GET" and route == "/history/" + PROMPT_ID:
            payload = {
                PROMPT_ID: {
                    "status": {"status_str": "success", "completed": True},
                    "outputs": {
                        "9": {"images": [{
                            "filename": "task07_00001_.png",
                            "subfolder": "",
                            "type": "output",
                        }]},
                    },
                },
            }
        elif (method, route) == ("GET", "/view"):
            content_type = "image/png"
            payload = PNG_SIG + b"task07-image-fixture"
        elif method == "POST" and route in {"/free", "/interrupt"}:
            content_type = "text/plain"
            payload = b""
        else:
            raise AssertionError(f"予期しない偽接続への要求: {method} {route}")

        if not isinstance(payload, bytes):
            payload = json.dumps(payload).encode("utf-8")
        stream = BytesIO(payload)
        self.response = SimpleNamespace(
            status=200,
            read=stream.read,
            getheader=lambda name, default=None: (
                content_type if name.lower() == "content-type" else default
            ),
        )

    def getresponse(self):
        """実クライアントに応答を読ませ、結果の生成処理は差し替えない。"""
        return self.response

    def close(self):
        """偽接続には閉じるべき外部資源がない。"""


class TestHeavyJobSaveFailures(unittest.TestCase):
    def _make_case(self, *, observe_result=False, run_error=None):
        """本物の門を通し、実行境界だけをケースに応じて観測・差し替えする。"""
        tmp = Path(tempfile.mkdtemp(prefix="task07_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "ck", "out"):
            (tmp / name).mkdir()
        (tmp / "ck" / MODEL).write_bytes(b"test-checkpoint")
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
                "checkpoints_dir": str(tmp / "ck"),
                "images_dir": str(tmp / "out" / "images"),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        trace = []
        returned = []
        llm = RecordingLLM(trace)
        client = ComfyClient(
            8188, sleep=lambda _: None,
            conn_factory=lambda: FakeComfyConnection(trace),
        )
        tools = tools_comfy.make_tools(cfg, client=client)
        if observe_result or run_error is not None:
            entry = dict(tools[TOOL])
            real_run = entry["run"]

            def run(*args, **kwargs):
                """Head の加工前の結果を控えるか、run から直接例外を投げる。"""
                if run_error is not None:
                    trace.append("run:raise")
                    raise run_error
                result = real_run(*args, **kwargs)
                returned.append(deepcopy(result))
                trace.append("run:return")
                return result

            entry["run"] = run
            tools[TOOL] = entry
        agent = head_module.Head(cfg, llm, "mock", tools, lambda: NOW)
        return SimpleNamespace(
            agent=agent, llm=llm, trace=trace, returned=returned,
            current=Path(agent.current.path), logs=tmp / "logs",
        )

    def _read_current(self, case):
        """メモリではなく、次の起動が読む状態ファイルを確認する。"""
        return json.loads(case.current.read_text(encoding="utf-8"))

    def _fail_current_once(self, case, matches, marker):
        """対象の内容を最初に見たときだけ失敗させ、以降は実際に保存する。"""
        real_write = case.agent.current.write
        fault = SimpleNamespace(attempts=[], committed=[])

        def write(state, *args, **kwargs):
            """失敗した書き込みと、後からディスクに通った書き込みを区別する。"""
            job = deepcopy(state.get("heavy_job"))
            if not fault.attempts and isinstance(job, dict) and matches(job):
                fault.attempts.append(job)
                case.trace.append("current:failed")
                raise OSError(marker)
            result = real_write(state, *args, **kwargs)
            fault.committed.append(job)
            return result

        return patch.object(case.agent.current, "write", side_effect=write), fault

    def _run_turn(self, case):
        """LLM に送ったツール結果と、その先の返事が実際に届いたことを確かめる。"""
        events = case.agent.handle_user_message("黄色い三角形を描いて")
        self.assertGreaterEqual(len(case.llm.calls), 2)
        message = case.llm.calls[1]["messages"][-1]
        self.assertEqual(message["role"], "tool")
        self.assertTrue(any(
            event.get("type") == "say" and event.get("text") == REPLY
            for event in events
        ), "ツールの結果を受けた後の返事が届いていない")
        return json.loads(message["content"])

    def _assert_closed_on_disk(self, case, status):
        """ターン終了時に running が残らず、終了時刻も保存されたと確認する。"""
        job = self._read_current(case)["heavy_job"]
        self.assertEqual(job["status"], status)
        self.assertEqual(job["finished_at"], NOW.isoformat(timespec="seconds"))

    def _assert_no_exception_body(self, case, *markers):
        """例外本文の目印を、実際の LLM 入力・ログ・状態ファイルから探す。"""
        messages = json.dumps(
            [call["messages"] for call in case.llm.calls], ensure_ascii=False,
        )
        surfaces = [("LLM", messages), ("current.json", case.current.read_text(encoding="utf-8"))]
        surfaces.extend(
            (f"ログ {path.name}", path.read_text(encoding="utf-8"))
            for path in case.logs.rglob("*")
            if path.is_file()
        )
        for name, text in surfaces:
            for marker in markers:
                self.assertNotIn(marker, text, f"{name} に例外本文が漏れた")

    def test_open_current_failure_preserves_absence_or_previous_job(self):
        """C1: 開始を保存できなければ GPU を動かさず、以前の状態を保って会話を続ける。"""
        previous = {
            "target": TOOL,
            "task": "tool",
            "status": "done",
            "started_at": (NOW - timedelta(minutes=2)).isoformat(timespec="seconds"),
            "finished_at": (NOW - timedelta(minutes=1)).isoformat(timespec="seconds"),
            "resume_from": None,
        }
        for has_previous in (False, True):
            with self.subTest(has_previous=has_previous):
                case = self._make_case()
                if has_previous:
                    case.agent.state["heavy_job"] = deepcopy(previous)
                    case.agent.current.write(case.agent.state)
                    self.assertEqual(self._read_current(case)["heavy_job"], previous)
                else:
                    self.assertNotIn("heavy_job", case.agent.state)
                    self.assertNotIn("heavy_job", self._read_current(case))

                marker = f"private_open_write_detail_{has_previous}_9f27"
                injection, fault = self._fail_current_once(
                    case, lambda job: job.get("status") == "running", marker,
                )
                with injection:
                    result = self._run_turn(case)

                self.assertEqual(len(fault.attempts), 1)
                self.assertNotIn("unload", case.trace)
                self.assertFalse(any(isinstance(step, tuple) for step in case.trace))
                self.assertEqual(result.get("result"), "error")
                self.assertEqual(result.get("error"), "state_save_failed")
                # ターン末尾の保存でも、失敗した開始記録が復活してはいけない。
                self.assertFalse(any(
                    (job or {}).get("status") == "running" for job in fault.committed
                ))
                for state in (case.agent.state, self._read_current(case)):
                    if has_previous:
                        self.assertEqual(state["heavy_job"], previous)
                    else:
                        self.assertNotIn("heavy_job", state)
                self._assert_no_exception_body(case, marker)

    def test_failures_json_error_after_open_does_not_block_generation(self):
        """C2: current.json の開始記録が保存済みなら、副記録の失敗で生成を止めない。"""
        case = self._make_case()
        marker = "private_failures_write_detail_60c1"
        real_atomic_write = head_module.atomic_write_json
        failed_with = []

        def atomic_write(path, *args, **kwargs):
            """ディスクに running があるときの failures.json だけを一度失敗させる。"""
            if Path(path).name == "failures.json" and not failed_with:
                job = self._read_current(case).get("heavy_job") or {}
                if job.get("status") == "running":
                    failed_with.append(job)
                    case.trace.append("failures:failed")
                    raise OSError(marker)
            return real_atomic_write(path, *args, **kwargs)

        with patch.object(head_module, "atomic_write_json", side_effect=atomic_write):
            result = self._run_turn(case)

        self.assertEqual(len(failed_with), 1)
        self.assertEqual(failed_with[0]["target"], TOOL)
        self.assertIn("unload", case.trace)
        self.assertIn(("POST", "/prompt"), case.trace)
        self.assertLess(case.trace.index("failures:failed"), case.trace.index("unload"))
        self.assertLess(case.trace.index("unload"), case.trace.index(("POST", "/prompt")))
        self.assertEqual(result.get("result"), "ok")
        self._assert_closed_on_disk(case, "done")
        self._assert_no_exception_body(case, marker)

    def test_close_current_failure_preserves_successful_tool_result(self):
        """C3: 生成成功と保存失敗を区別し、生成結果を失わずターン末尾に記録を閉じる。"""
        case = self._make_case(observe_result=True)
        marker = "private_success_close_detail_c8d4"
        injection, fault = self._fail_current_once(
            case, lambda job: "finished_at" in job, marker,
        )
        with injection:
            result = self._run_turn(case)

        self.assertEqual(len(case.returned), 1)
        original = case.returned[0]
        self.assertEqual(original["result"], "ok")
        self.assertEqual(len(fault.attempts), 1)
        self.assertLess(case.trace.index("run:return"), case.trace.index("current:failed"))
        self.assertEqual(result.get("result"), "ok")
        self.assertEqual(result.get("record"), "save_failed")
        # screen は画面イベント用。LLM 向けの残りの結果項目は保持する。
        for key, value in original.items():
            if key != "screen":
                self.assertIn(key, result)
                self.assertEqual(result[key], value, key)
        self._assert_closed_on_disk(case, "done")
        self._assert_no_exception_body(case, marker)

    def test_close_current_failure_does_not_mask_run_exception(self):
        """C4: run と閉じる保存が両方失敗しても、先の例外の型を保ち、本文を漏らさない。"""
        run_marker = "private_gpu_run_detail_b31e"
        save_marker = "private_failed_close_detail_28ad"
        run_error = SyntheticGpuRunError(run_marker)
        case = self._make_case(run_error=run_error)
        injection, fault = self._fail_current_once(
            case, lambda job: "finished_at" in job, save_marker,
        )
        with injection:
            result = self._run_turn(case)

        self.assertEqual(case.trace.count("run:raise"), 1)
        self.assertEqual(len(fault.attempts), 1)
        self.assertLess(case.trace.index("run:raise"), case.trace.index("current:failed"))
        self.assertEqual(result.get("result"), "error")
        self.assertEqual(result.get("error"), type(run_error).__name__)
        self.assertEqual(result.get("record"), "save_failed")
        self._assert_closed_on_disk(case, "failed")
        self._assert_no_exception_body(case, run_marker, save_marker)


if __name__ == "__main__":
    unittest.main()

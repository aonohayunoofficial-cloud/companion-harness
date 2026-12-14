"""TASK-03: 利用者への報告と、従来どおりの LLM・ログへの出力を確認する。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import comfy_client as cc
import tools_comfy as tc
from head import Head
from llm import MockLLM

TOOL = "comfy_generate"
CHECKPOINT = "task03_fixture.safetensors"
PROMPT_ID = "e52a0f8a-45b7-4921-926e-5f15431db24c"
FOLLOW_UP = "画像生成とは別の、LLM の返事です。"
EXTERNAL_TEXT = "TASK03_EXTERNAL_TEXT_CANARY"
EXCEPTION_TEXT = "TASK03_EXCEPTION_BODY_CANARY"
PRIVATE_FILENAME = "task03_private_path_canary.png"
NOW = datetime(2026, 12, 15, 10, tzinfo=timezone(timedelta(hours=9)))


class FakeResponse:
    """実クライアントが読む HTTP 応答の部分だけを提供する。"""

    def __init__(self, status, content_type, body):
        self.status = status
        self.content_type = content_type
        self.body = body

    def getheader(self, name, default=None):
        return self.content_type if name.lower() == "content-type" else default

    def read(self, n=-1):
        return self.body if n is None or n < 0 else self.body[:n]


class FakeComfyConnection:
    """ネットワークを使わず、実ツールに成功・非 PNG の両方を返す。"""

    def __init__(self, image, requests):
        self.image = image
        self.requests = requests

    def request(self, method, path, body=None, headers=None):
        self.requests.append((method, path))
        if (method, path) == ("POST", "/prompt"):
            payload = {"prompt_id": PROMPT_ID, "number": 1, "node_errors": {}}
        elif (method, path) == ("GET", "/history/" + PROMPT_ID):
            payload = {
                PROMPT_ID: {
                    "status": {"status_str": "success", "completed": True},
                    "outputs": {
                        "9": {
                            "images": [
                                {
                                    "filename": "task03_fixture.png",
                                    "subfolder": "",
                                    "type": "output",
                                }
                            ]
                        }
                    },
                }
            }
        elif method == "GET" and path.startswith("/view?"):
            self.response = FakeResponse(200, "image/png", self.image)
            return
        elif (method, path) in {("POST", "/free"), ("POST", "/interrupt")}:
            self.response = FakeResponse(200, "text/plain", b"")
            return
        else:
            self.response = FakeResponse(404, "text/plain", b"")
            return
        self.response = FakeResponse(
            200, "application/json", json.dumps(payload).encode("utf-8")
        )

    def getresponse(self):
        return self.response

    def close(self):
        pass


class ScriptedLLM(MockLLM):
    """実際のツール結果を記録しつつ、LLM を降ろせるかだけを制御する。"""

    def __init__(self, name, unload_ok):
        super().__init__(
            [
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": name,
                                "arguments": {"prompt": "an orange fox", "shape": "square"},
                            }
                        }
                    ],
                },
                {"role": "assistant", "content": FOLLOW_UP},
            ]
        )
        self.unload_ok = unload_ok
        self.unload_calls = 0

    def unload(self):
        self.unload_calls += 1
        return self.unload_ok


class ReportProbeError(RuntimeError):
    """型名と例外本文を区別できるようにするためのテスト用例外。"""


class TestTask03GPUReport(unittest.TestCase):
    def _prepare(
        self, *, png=False, unload_ok=True, gpu_job=True, tool_wrapper=None,
        outside_gate=False,
    ):
        """ケースごとに状態とログを分離し、書き込み先を tests 配下に閉じる。"""
        tmp = Path(tempfile.mkdtemp(prefix="task03_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "checkpoints", "outputs"):
            (tmp / name).mkdir()
        (tmp / "checkpoints" / CHECKPOINT).write_bytes(b"fixture")
        table = tmp / "paths.yaml"
        table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{tmp / 'outputs'}\\', write: L0}}\n",
            encoding="utf-8",
        )
        images = tmp / ("outside" if outside_gate else "outputs/images")
        cfg = {
            "paths": {
                "state_dir": str(tmp / "state"),
                "logs_dir": str(tmp / "logs"),
                "memory_dir": str(tmp / "memory"),
                "project": None,
            },
            "paths_table": str(table),
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {
                "checkpoints_dir": str(tmp / "checkpoints"),
                "images_dir": str(images),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        self.tmp = tmp
        self.private_path = str(tmp / "outputs" / PRIVATE_FILENAME)
        self.requests = []
        image = (
            cc.PNG_SIG + b"task03 image"
            if png
            else f"not PNG: {EXTERNAL_TEXT} {self.private_path}".encode("utf-8")
        )
        client = cc.ComfyClient(
            8188, sleep=lambda _: None,
            conn_factory=lambda: FakeComfyConnection(image, self.requests),
        )
        tools = tc.make_tools(cfg, client=client)
        entry = dict(tools[TOOL])
        name = TOOL
        if not gpu_job:
            # 実登録の引数・門の設定は残し、別名の非 GPU ツールとして登録する。
            name = "task03_non_gpu_probe"
            entry["gpu_job"] = False
            del tools[TOOL]
        if tool_wrapper is not None:
            self._wrap_handler(entry, tool_wrapper)
        tools[name] = entry
        self.llm = ScriptedLLM(name, unload_ok)
        return Head(cfg, self.llm, "mock", tools, lambda: NOW)

    def _wrap_handler(self, entry, wrapper):
        """門や Head の結果処理は残し、登録済みツールの実行境界だけを差し替える。"""
        candidates = [key for key, value in entry.items() if callable(value)]
        generator_type = getattr(tc, "GenerateTool", ())
        owned = [
            key
            for key in candidates
            if isinstance(entry[key], generator_type)
            or isinstance(getattr(entry[key], "__self__", None), generator_type)
        ]
        handlers = owned or candidates
        self.assertEqual(len(handlers), 1, "生成ツールの実行ハンドラーを特定できない")
        key = handlers[0]
        original = entry[key]

        @wraps(original)
        def invoke(*args, **kwargs):
            return wrapper(original, *args, **kwargs)

        entry[key] = invoke

    def _return_reason(self, reason):
        """実ツールの失敗形式を保ち、分類対象の理由の語だけを変更する。"""
        def change_reason(original, *args, **kwargs):
            failure = original(*args, **kwargs)
            return {**failure, "error": reason}

        return change_reason

    def _raise_private_exception(self, _original, *_args, **_kwargs):
        """本文・外部の文・パスを含む例外を実ツールの境界から上げる。"""
        raise ReportProbeError(
            f"{EXCEPTION_TEXT}: {EXTERNAL_TEXT}\n{self.private_path}"
        )

    def _run(self, head):
        """実際のユーザーターンから返ったイベントを検査対象にする。"""
        return head.handle_user_message("オレンジ色のキツネを描いて")

    def _reports(self, events):
        """type が間違った report も、件数の検査から逃さない。"""
        return [event for event in events if event.get("kind") == "report"]

    def _one_report(self, events):
        """一つの失敗に対し、利用者向けの say が一つだけであることを確認する。"""
        reports = self._reports(events)
        self.assertEqual(len(reports), 1, events)
        self.assertEqual(reports[0]["type"], "say")
        return reports[0]

    def _tool_result(self):
        """履歴の内部状態ではなく、実際に次の LLM 呼び出しに渡った内容を読む。"""
        self.assertGreaterEqual(len(self.llm.calls), 2)
        tools = [
            msg for msg in self.llm.calls[1]["messages"] if msg.get("role") == "tool"
        ]
        self.assertEqual(len(tools), 1)
        return json.loads(tools[0]["content"])

    def _report_log_rows(self):
        """ログ用メソッドはモックせず、一時ログディレクトリの JSONL を読む。"""
        rows = []
        for path in (self.tmp / "logs").rglob("*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    if row.get("kind") == "say" and row.get("say_kind") == "report":
                        rows.append(row)
        return rows

    def _assert_no_private_data(self, payload):
        """全項目を調べ、Windows パスの JSON エスケープでも漏れを見逃さない。"""
        encoded = json.dumps(payload, ensure_ascii=False)
        for private in (
            EXCEPTION_TEXT, EXTERNAL_TEXT, self.private_path, PRIVATE_FILENAME,
            str(self.tmp),
        ):
            self.assertNotIn(json.dumps(private, ensure_ascii=False)[1:-1], encoded)

    def test_non_png_reports_once_then_yields_llm_reply(self):
        """C1: 非 PNG の報告を一度だけ先に出し、LLM の通常返答も失わないため。"""
        events = self._run(self._prepare())
        report = self._one_report(events)
        self.assertEqual(report["error"], "comfy_not_png")
        self.assertEqual(report["stage"], "comfy_sent")
        for field in ("text", "next"):
            with self.subTest(field=field):
                self.assertIsInstance(report[field], str)
                self.assertTrue(report[field].strip())
        replies = [
            (i, event)
            for i, event in enumerate(events)
            if event.get("type") == "say" and event.get("kind") == "reply"
        ]
        self.assertTrue(replies, events)
        self.assertGreater(replies[0][0], events.index(report))
        self.assertTrue(any(reply["text"] == FOLLOW_UP for _, reply in replies))

    def test_stage_distinguishes_unload_failure_from_comfy_unavailable(self):
        """C2: LLM を降ろす前の失敗と、降ろした後の失敗を混同しないため。"""
        with self.subTest(reason="llm_unload_failed"):
            events = self._run(self._prepare(unload_ok=False))
            self.assertGreater(self.llm.unload_calls, 0)
            report = self._one_report(events)
            self.assertEqual((report["error"], report["stage"]),
                             ("llm_unload_failed", "not_started"))

        with self.subTest(reason="comfy_not_running"):
            events = self._run(
                self._prepare(tool_wrapper=self._return_reason("comfy_not_running"))
            )
            report = self._one_report(events)
            self.assertEqual((report["error"], report["stage"]),
                             ("comfy_not_running", "llm_released"))

    def test_unknown_reasons_use_fixed_fallback_and_exact_prefix_rule(self):
        """C3: 未登録語の文言を固定し、似ているだけの接頭辞を区別するため。"""
        for reason, stage in (
            ("report_probe_unknown", "unknown"),
            ("comfy_report_probe_unknown", "comfy_sent"),
            ("comfyx_report_probe_unknown", "unknown"),
        ):
            with self.subTest(reason=reason):
                events = self._run(self._prepare(tool_wrapper=self._return_reason(reason)))
                report = self._one_report(events)
                self.assertEqual(report["error"], reason)
                self.assertEqual(report["stage"], stage)
                self.assertEqual(report["text"], f"うまくいきませんでした（{reason}）")
                self.assertEqual(report["next"], "もう一度試す")

    def test_report_does_not_expose_external_data_or_exception_body(self):
        """C4: 外部応答の失敗でもツールの例外でも、報告から生データを漏らさないため。"""
        for wrapper in (None, self._raise_private_exception):
            with self.subTest(raises=wrapper is not None):
                events = self._run(self._prepare(tool_wrapper=wrapper))
                report = self._one_report(events)
                self._assert_no_private_data(report)
                if wrapper is None:
                    self.assertEqual(report["error"], "comfy_not_png")
                else:
                    self.assertIsInstance(report["error"], str)
                    self.assertRegex(report["error"], r"\A[A-Za-z_][A-Za-z_0-9]*\Z")

    def test_only_eligible_gpu_failures_produce_reports(self):
        """C5: 成功・非 GPU 失敗・開始前の保存失敗を報告せず、対象の失敗まで隠さないため。"""
        with self.subTest(case="gpu_success"):
            events = self._run(self._prepare(png=True))
            self.assertEqual(self._tool_result()["result"], "ok")
            self.assertEqual(self._reports(events), [])

        with self.subTest(case="non_gpu_failure"):
            invoked = []

            def fail(_original, *_args, **_kwargs):
                invoked.append(True)
                raise ReportProbeError("非 GPU ツールの失敗")

            events = self._run(self._prepare(gpu_job=False, tool_wrapper=fail))
            self.assertTrue(invoked, "門で止まった呼び出しでは非 GPU 失敗を検査できない")
            self.assertEqual(self._tool_result()["result"], "error")
            self.assertEqual(self._reports(events), [])

        with self.subTest(case="heavy_job_open_save_failure"):
            head = self._prepare()
            with patch.object(head, "_save_heavy_job_state", return_value=False) as save:
                events = self._run(head)
            save.assert_called()
            self.assertIn("state_save_failed", self._tool_result().values())
            self.assertEqual(self.requests, [])
            self.assertEqual(self._reports(events), [])

        with self.subTest(case="gate_denial"):
            events = self._run(self._prepare(outside_gate=True))
            self.assertEqual(self._tool_result()["result"], "denied")
            self.assertEqual(self.requests, [])
            self.assertEqual(self._reports(events), [])

        with self.subTest(case="eligible_failure_positive_control"):
            # 陰性例だけでは、修正前の「報告を一切出さない」実装も通ってしまう。
            self._one_report(self._run(self._prepare()))

    def test_report_preserves_llm_tool_result_and_writes_one_safe_log_row(self):
        """C6: 報告が従来のツール結果を変えず、例外本文のない say ログを一行だけ残すため。"""
        with self.subTest(case="known_tool_error"):
            self._run(self._prepare())
            self.assertEqual(self._tool_result(), {"result": "error", "error": "comfy_not_png"})
            rows = self._report_log_rows()
            self.assertEqual(len(rows), 1, rows)
            self._assert_no_private_data(rows[0])

        with self.subTest(case="tool_exception"):
            self._run(self._prepare(tool_wrapper=self._raise_private_exception))
            result = self._tool_result()
            self.assertEqual(set(result), {"result", "error"})
            self.assertEqual(result["result"], "error")
            self._assert_no_private_data(result)
            rows = self._report_log_rows()
            self.assertEqual(len(rows), 1, rows)
            self._assert_no_private_data(rows[0])


if __name__ == "__main__":
    unittest.main()

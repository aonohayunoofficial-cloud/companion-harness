"""Tests for TASK-01: heavy_job lifecycle in current.json around gpu_job tools.

Intent:
- Verify SPEC-JOB-001 / BHV-061 / BHV-063: before unloading the LLM and running a
  gpu_job tool (comfy_generate), Head writes state["heavy_job"] with status="running"
  to current.json via atomic save, then closes it as "done" or "failed" with
  finished_at when the job ends.
- Verify crash recovery on Head startup: a leftover status="running" in current.json
  transitions to "failed" with finished_at persisted and one heavy_job recovery log
  record written.
- Verify boundaries and safety (SPEC-GATE-006): non-gpu_job tools never write heavy_job,
  gate-denied gpu_job calls do not leave running records, and exception messages from
  failing tools never leak into LLM tool messages.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import comfy_client as cc  # noqa: E402
import tools_comfy as tc  # noqa: E402
from head import Head  # noqa: E402
from llm import MockLLM  # noqa: E402

PID = "11111111-2222-3333-4444-555555555555"
PNG = cc.PNG_SIG + b"heavy-job-test-png"
DONE = {
    PID: {
        "status": {"status_str": "success", "completed": True},
        "outputs": {
            "9": {
                "images": [
                    {"filename": "companion_00001_.png", "subfolder": "", "type": "output"}
                ]
            }
        },
    }
}
MODEL = "model_hj.safetensors"
JST = timezone(timedelta(hours=9))


class StepClock:
    """Deterministic clock that can advance on demand so started_at and finished_at differ."""

    def __init__(self, start=None):
        self.t = start or datetime(2026, 12, 13, 10, 0, 0, tzinfo=JST)

    def advance(self, seconds: int = 1):
        self.t = self.t + timedelta(seconds=seconds)
        return self.t

    def iso_sec(self) -> str:
        return self.t.isoformat(timespec="seconds")

    def __call__(self):
        return self.t


class Resp:
    def __init__(self, status, ctype, body):
        self.status = status
        self._ct = ctype
        self._b = body

    def getheader(self, name, default=None):
        return self._ct if name.lower() == "content-type" else default

    def read(self, n=-1):
        return self._b if n is None or n < 0 else self._b[:n]


class Conn:
    def __init__(self, srv):
        self.srv = srv
        self.r = None

    def request(self, method, path, body=None, headers=None):
        if self.srv.raise_on_request is not None:
            self.srv.snapshot_disk()
            self.srv.clock.advance(3)
            raise self.srv.raise_on_request
        self.r = Resp(*self.srv.answer(method, path))

    def getresponse(self):
        return self.r

    def close(self):
        pass


class InspectingFakeComfy:
    """Fake ComfyUI server that snapshots current.json while comfy_generate is running."""

    def __init__(self, current_json_path: str, clock: StepClock, view=None, raise_on_request=None):
        self.current_json_path = current_json_path
        self.clock = clock
        self.view = view or (200, "image/png", PNG)
        self.raise_on_request = raise_on_request
        self.during_prompt_disk = None

    def snapshot_disk(self):
        if os.path.exists(self.current_json_path):
            self.during_prompt_disk = json.loads(
                Path(self.current_json_path).read_text(encoding="utf-8")
            )

    def answer(self, method, path):
        if path == "/prompt":
            self.snapshot_disk()
            self.clock.advance(5)
            body = json.dumps({"prompt_id": PID, "number": 1, "node_errors": {}}).encode("utf-8")
            return 200, "application/json", body
        if path == "/history/" + PID:
            return 200, "application/json", json.dumps(DONE).encode("utf-8")
        if path.startswith("/view?"):
            return self.view
        if path in ("/interrupt", "/free"):
            return 200, "text/plain", b""
        return 404, "text/plain", b""

    def conn(self):
        return Conn(self)


class ObservingUnloadLLM(MockLLM):
    """Mock LLM that snapshots current.json at the exact moment unload() is called."""

    def __init__(self, script, current_json_path: str, clock: StepClock, unload_ok: bool = True):
        super().__init__(script)
        self.current_json_path = current_json_path
        self.clock = clock
        self.unload_ok = unload_ok
        self.unload_calls = 0
        self.disk_at_unload = None

    def unload(self):
        self.unload_calls += 1
        if os.path.exists(self.current_json_path):
            self.disk_at_unload = json.loads(
                Path(self.current_json_path).read_text(encoding="utf-8")
            )
        self.clock.advance(2)
        return self.unload_ok


def tool_call_msg(name: str, args: dict) -> dict:
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": name, "arguments": args}}],
    }


def heavy_job_logs(records: list) -> list:
    return [r for r in records if "heavy_job" in json.dumps(r, ensure_ascii=False)]


class TestHeavyJobLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hj_", dir=HERE)
        for d in ("state", "logs", "memory", "ck", "out"):
            os.mkdir(os.path.join(self.tmp, d))
        Path(self.tmp, "ck", MODEL).write_bytes(b"weights")
        self.out = os.path.join(self.tmp, "out")
        self.images = os.path.join(self.out, "images")
        table = os.path.join(self.tmp, "paths.yaml")
        Path(table).write_text(
            "version: 1\nrules:\n  delete_min_level: L1\npaths:\n"
            "  - {name: OUTPUTS, path: '%s\\', write: L0}\n" % self.out,
            encoding="utf-8",
        )
        self.cfg = {
            "paths": {
                "state_dir": os.path.join(self.tmp, "state"),
                "logs_dir": os.path.join(self.tmp, "logs"),
                "memory_dir": os.path.join(self.tmp, "memory"),
                "project": None,
            },
            "paths_table": table,
            "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
            "approval": {"l1_timeout_s": 60},
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {
                "checkpoints_dir": os.path.join(self.tmp, "ck"),
                "images_dir": self.images,
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        self.current_path = os.path.join(self.tmp, "state", "current.json")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def read_current_disk(self) -> dict:
        return json.loads(Path(self.current_path).read_text(encoding="utf-8"))

    def read_logs(self) -> list:
        logs_dir = self.cfg["paths"]["logs_dir"]
        records = []
        if not os.path.exists(logs_dir):
            return records
        for fname in sorted(os.listdir(logs_dir)):
            for line in Path(logs_dir, fname).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    records.append(json.loads(line))
        return records

    def test_comfy_generate_writes_running_before_unload_and_done_after(self):
        """何を確かめるか: comfy_generate 実行時、LLM の unload() が呼ばれる前の時点で current.json に status='running' の heavy_job が保存され、実行中も running が維持され、正常終了後に status='done' と finished_at が保存され、state_dir に .tmp ファイルが残らないこと。
        なぜ要るか: SPEC-JOB-001 / BHV-061 / BHV-063 により、LLM を降ろす途中や重いジョブの途中でプロセスが落ちても再起動時に異常終了を検知できるようにし、rename による置き換え保存を保証するため。"""
        clock = StepClock(datetime(2026, 12, 13, 12, 0, 0, tzinfo=JST))
        t_start = clock.iso_sec()
        srv = InspectingFakeComfy(self.current_path, clock)
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=srv.conn)
        llm = ObservingUnloadLLM(
            [
                tool_call_msg("comfy_generate", {"prompt": "mountain sunrise", "shape": "square"}),
                {"role": "assistant", "content": "Generated your mountain image."},
            ],
            self.current_path,
            clock,
            unload_ok=True,
        )
        head = Head(self.cfg, llm, "mock", tc.make_tools(self.cfg, client=client), clock)
        head.handle_user_message("draw a mountain sunrise")

        # 1) Before/at unload: current.json on disk must already hold heavy_job in "running"
        self.assertEqual(llm.unload_calls, 1)
        self.assertIsNotNone(llm.disk_at_unload)
        hj_unload = llm.disk_at_unload.get("heavy_job")
        self.assertIsInstance(hj_unload, dict)
        self.assertEqual(hj_unload.get("target"), "comfy_generate")
        self.assertEqual(hj_unload.get("task"), "tool")
        self.assertEqual(hj_unload.get("started_at"), t_start)
        self.assertIsNone(hj_unload.get("resume_from"))
        self.assertEqual(hj_unload.get("status"), "running")
        self.assertNotIn("finished_at", hj_unload)

        # 2) During ComfyUI /prompt execution: still "running" on disk
        self.assertIsNotNone(srv.during_prompt_disk)
        self.assertEqual(srv.during_prompt_disk["heavy_job"]["status"], "running")
        self.assertEqual(srv.during_prompt_disk["heavy_job"]["target"], "comfy_generate")

        # 3) After completion: both head.state and current.json have status="done" and finished_at
        expected_finish = clock.iso_sec()
        disk_after = self.read_current_disk()
        hj_done = disk_after.get("heavy_job")
        self.assertIsInstance(hj_done, dict)
        self.assertEqual(hj_done.get("target"), "comfy_generate")
        self.assertEqual(hj_done.get("task"), "tool")
        self.assertEqual(hj_done.get("started_at"), t_start)
        self.assertIsNone(hj_done.get("resume_from"))
        self.assertEqual(hj_done.get("status"), "done")
        self.assertEqual(hj_done.get("finished_at"), expected_finish)
        self.assertNotEqual(hj_done["started_at"], hj_done["finished_at"])
        self.assertEqual(head.state.get("heavy_job"), hj_done)

        # Ensure no leftover .tmp files in state_dir
        tmp_files = [f for f in os.listdir(self.cfg["paths"]["state_dir"]) if f.endswith(".tmp")]
        self.assertEqual(tmp_files, [])

    def test_comfy_tool_error_marks_heavy_job_failed(self):
        """何を確かめるか: comfy_generate がエラー結果（不正な PNG 応答など）を返したとき、current.json の heavy_job が status='failed' かつ finished_at 付きで閉じられること。
        なぜ要るか: SPEC-JOB-001 / BHV-063 により、ツールが失敗で終わった場合も running のまま残さず failed として記録を閉じる約束を守るため。"""
        clock = StepClock(datetime(2026, 12, 13, 13, 0, 0, tzinfo=JST))
        t_start = clock.iso_sec()
        srv = InspectingFakeComfy(
            self.current_path, clock, view=(200, "image/png", b"NOT-A-PNG-PAYLOAD")
        )
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=srv.conn)
        llm = ObservingUnloadLLM(
            [
                tool_call_msg("comfy_generate", {"prompt": "broken picture", "shape": "square"}),
                {"role": "assistant", "content": "Image generation failed."},
            ],
            self.current_path,
            clock,
            unload_ok=True,
        )
        head = Head(self.cfg, llm, "mock", tc.make_tools(self.cfg, client=client), clock)
        head.handle_user_message("make a broken picture")

        self.assertEqual(llm.disk_at_unload["heavy_job"]["status"], "running")
        disk_after = self.read_current_disk()
        hj = disk_after.get("heavy_job")
        self.assertIsInstance(hj, dict)
        self.assertEqual(hj.get("target"), "comfy_generate")
        self.assertEqual(hj.get("task"), "tool")
        self.assertEqual(hj.get("started_at"), t_start)
        self.assertEqual(hj.get("status"), "failed")
        self.assertEqual(hj.get("finished_at"), clock.iso_sec())
        self.assertEqual(head.state.get("heavy_job"), hj)

    def test_unload_failure_marks_heavy_job_failed_without_running_tool(self):
        """何を確かめるか: LLM を降ろす処理（unload）が False を返して失敗したときでも、すでに書かれた heavy_job が status='failed' と finished_at で閉じられ、ツール本体は呼ばれないこと。
        なぜ要るか: タスク仕様「LLM を降ろす前に heavy_job を書いて保存する」「失敗には LLM を降ろせなかった場合も含む」（SPEC-JOB-001 / BHV-061）を厳密に確かめるため。"""
        clock = StepClock(datetime(2026, 12, 13, 14, 0, 0, tzinfo=JST))
        t_start = clock.iso_sec()
        srv = InspectingFakeComfy(self.current_path, clock)
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=srv.conn)
        llm = ObservingUnloadLLM(
            [
                tool_call_msg("comfy_generate", {"prompt": "forest", "shape": "square"}),
                {"role": "assistant", "content": "Could not unload LLM."},
            ],
            self.current_path,
            clock,
            unload_ok=False,
        )
        head = Head(self.cfg, llm, "mock", tc.make_tools(self.cfg, client=client), clock)
        head.handle_user_message("draw a forest")

        # Must have been "running" on disk BEFORE unload() returned False
        self.assertEqual(llm.unload_calls, 1)
        self.assertIsNotNone(llm.disk_at_unload)
        self.assertEqual(llm.disk_at_unload.get("heavy_job", {}).get("status"), "running")
        self.assertEqual(llm.disk_at_unload["heavy_job"]["started_at"], t_start)

        # ComfyUI must not have been called because unload failed
        self.assertIsNone(srv.during_prompt_disk)

        # After failure, current.json must be closed with status="failed" and finished_at
        disk_after = self.read_current_disk()
        hj = disk_after.get("heavy_job")
        self.assertIsInstance(hj, dict)
        self.assertEqual(hj.get("target"), "comfy_generate")
        self.assertEqual(hj.get("status"), "failed")
        self.assertEqual(hj.get("started_at"), t_start)
        self.assertEqual(hj.get("finished_at"), clock.iso_sec())
        self.assertEqual(head.state.get("heavy_job"), hj)

    def test_comfy_connection_exception_marks_failed_and_hides_exception_body_from_llm(self):
        """何を確かめるか: 本物の comfy_generate 実行中に偽の ComfyUI 接続（Conn.request）が RuntimeError(秘密の文字列) を投げたとき、heavy_job が status='failed' と finished_at で閉じられ、かつ秘密の文字列が LLM へのメッセージに出ないこと。
        なぜ要るか: SPEC-JOB-001（ツールの例外時も failed と finished_at で閉じる）と SPEC-GATE-006（例外の本文を LLM に渡さない安全の約束）の両方を検証するため。"""
        clock = StepClock(datetime(2026, 12, 13, 15, 0, 0, tzinfo=JST))
        secret_detail = "SECRET_GPU_PATH_C:\\Users\\Alice\\private_vram_dump_999"
        srv = InspectingFakeComfy(
            self.current_path, clock, raise_on_request=RuntimeError(secret_detail)
        )
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=srv.conn)
        llm = ObservingUnloadLLM(
            [
                tool_call_msg("comfy_generate", {"prompt": "stormy sea", "shape": "square"}),
                {"role": "assistant", "content": "Generation failed safely."},
            ],
            self.current_path,
            clock,
            unload_ok=True,
        )
        head = Head(self.cfg, llm, "mock", tc.make_tools(self.cfg, client=client), clock)
        head.handle_user_message("draw a stormy sea")

        disk_after = self.read_current_disk()
        hj = disk_after.get("heavy_job")
        self.assertIsInstance(hj, dict)
        self.assertEqual(hj.get("status"), "failed")
        self.assertIsNotNone(hj.get("finished_at"))
        self.assertEqual(head.state.get("heavy_job"), hj)

        # SPEC-GATE-006: LLM must NOT receive the exception's message text
        for c in llm.calls:
            serialized = json.dumps(c["messages"], ensure_ascii=False)
            self.assertNotIn(secret_detail, serialized)
            self.assertNotIn("private_vram_dump", serialized)

    def test_startup_recovers_running_heavy_job_to_failed_and_logs_once(self):
        """何を確かめるか: current.json に status='running' の heavy_job が残った状態で Head を起動したとき、status='failed' と finished_at が保存され、新しいログ行のうち heavy_job に触れたものがちょうど1つ記録されること。また3回目の起動ではすでに failed のため finished_at を上書きせず heavy_job に触れた新しいログも増えないこと。
        なぜ要るか: SPEC-JOB-001 / BHV-063 のクラッシュ回復仕様（途中で落ちた running ジョブを起動時に failed にしてログを1行残す）と、再起動時の冪等性を確かめるため。"""
        init_clock = StepClock(datetime(2026, 12, 13, 16, 0, 0, tzinfo=JST))
        srv = InspectingFakeComfy(self.current_path, init_clock)
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=srv.conn)
        tools = tc.make_tools(self.cfg, client=client)
        Head(self.cfg, MockLLM([]), "mock", tools, init_clock)

        # Simulate a crash during heavy_job by writing status="running" into current.json
        crashed_started = "2026-12-13T16:05:00+09:00"
        state_data = self.read_current_disk()
        state_data["heavy_job"] = {
            "target": "comfy_generate",
            "task": "tool",
            "started_at": crashed_started,
            "resume_from": None,
            "status": "running",
        }
        Path(self.current_path).write_text(json.dumps(state_data), encoding="utf-8")

        logs_before = self.read_logs()

        # Second boot: recover leftover "running" heavy_job
        recovery_clock = StepClock(datetime(2026, 12, 13, 16, 10, 30, tzinfo=JST))
        expected_recovered_at = recovery_clock.iso_sec()
        head_restarted = Head(self.cfg, MockLLM([]), "mock", tools, recovery_clock)

        disk_recovered = self.read_current_disk()
        hj = disk_recovered.get("heavy_job")
        self.assertIsInstance(hj, dict)
        self.assertEqual(hj.get("target"), "comfy_generate")
        self.assertEqual(hj.get("task"), "tool")
        self.assertEqual(hj.get("started_at"), crashed_started)
        self.assertIsNone(hj.get("resume_from"))
        self.assertEqual(hj.get("status"), "failed")
        self.assertEqual(hj.get("finished_at"), expected_recovered_at)
        self.assertEqual(head_restarted.state.get("heavy_job"), hj)

        logs_after_second = self.read_logs()
        new_logs_second = logs_after_second[len(logs_before):]
        hj_logs_second = heavy_job_logs(new_logs_second)
        self.assertEqual(
            len(hj_logs_second), 1, f"Expected 1 heavy_job recovery log, got: {new_logs_second}"
        )

        # Third boot: already "failed", must NOT overwrite finished_at or add heavy_job recovery log
        later_clock = StepClock(datetime(2026, 12, 13, 17, 0, 0, tzinfo=JST))
        Head(self.cfg, MockLLM([]), "mock", tools, later_clock)
        disk_third = self.read_current_disk()
        self.assertEqual(disk_third["heavy_job"]["status"], "failed")
        self.assertEqual(disk_third["heavy_job"]["finished_at"], expected_recovered_at)

        logs_after_third = self.read_logs()
        new_logs_third = logs_after_third[len(logs_after_second):]
        self.assertEqual(heavy_job_logs(new_logs_third), [])

    def test_non_gpu_tool_and_gate_denied_do_not_leave_heavy_job_running(self):
        """何を確かめるか: gpu_job でない既存の組み込みツール（list_tools）を実行したときに heavy_job が書かれず、また門（gate）で拒否された comfy_generate でも running の heavy_job が残らないこと。
        なぜ要るか: タスク仕様「gpu_job でないツールでは heavy_job を書かない」および境界条件（門で止められた呼び出しで running の記録を残さないこと）を確かめるため。"""
        clock = StepClock(datetime(2026, 12, 13, 18, 0, 0, tzinfo=JST))
        srv = InspectingFakeComfy(self.current_path, clock)
        client = cc.ComfyClient(8188, sleep=lambda s: None, conn_factory=srv.conn)
        tools = tc.make_tools(self.cfg, client=client)

        # 1) Non-gpu_job built-in tool: list_tools (from ALWAYS_SCHEMAS / built-in head tools)
        llm_plain = MockLLM(
            [
                tool_call_msg("list_tools", {}),
                {"role": "assistant", "content": "Listed available tools."},
            ]
        )
        head_plain = Head(self.cfg, llm_plain, "mock", tools, clock)
        head_plain.handle_user_message("what tools do you have?")

        # Confirm the tool actually ran and returned a tool message to the LLM
        self.assertEqual(len(llm_plain.calls), 2)
        self.assertEqual(llm_plain.calls[1]["messages"][-1]["role"], "tool")

        disk_after_plain = self.read_current_disk()
        self.assertIsNone(disk_after_plain.get("heavy_job"))
        self.assertIsNone(head_plain.state.get("heavy_job"))

        # 2) Gate-denied gpu_job (images_dir outside path table): must never leave status="running"
        outside_dir = os.path.join(self.tmp, "outside_outputs")
        self.cfg["comfy"]["images_dir"] = outside_dir
        tools_denied = tc.make_tools(self.cfg, client=client)
        llm_denied = ObservingUnloadLLM(
            [
                tool_call_msg("comfy_generate", {"prompt": "blocked cat", "shape": "square"}),
                {"role": "assistant", "content": "Denied by gate."},
            ],
            self.current_path,
            clock,
            unload_ok=True,
        )
        head_denied = Head(self.cfg, llm_denied, "mock", tools_denied, clock)
        head_denied.handle_user_message("draw outside outputs")

        disk_after_denied = self.read_current_disk()
        hj_denied = disk_after_denied.get("heavy_job")
        self.assertNotEqual((hj_denied or {}).get("status"), "running")
        self.assertNotEqual((head_denied.state.get("heavy_job") or {}).get("status"), "running")


if __name__ == "__main__":
    unittest.main()

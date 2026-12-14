# === FILE: companion/tests/test_task_09_gpu_gate_side_effects.py ===
"""TASK-09: 門の拒否と L1 承認の前後で、GPU ジョブの副作用を直接観測する。"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import tools_comfy
from comfy_client import ComfyClient
from head import Head
from llm import MockLLM


TOOL = "comfy_generate"
NOW = datetime(2026, 12, 14, 16, 0, tzinfo=timezone(timedelta(hours=9)))


class TestGpuGateSideEffects(unittest.TestCase):
    """実際の門と承認カードを使い、停止した呼び出しの各境界を観測する。"""

    def _prepare(self, *, write_level, outside=False):
        """許可表だけで拒否と L1 を作り、門の判定自体は差し替えない。"""
        tmp = Path(tempfile.mkdtemp(prefix="task09_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "ck", "out"):
            (tmp / name).mkdir()
        (tmp / "ck" / "task09_model.safetensors").write_bytes(b"test-checkpoint")

        allowed = (str(tmp / "out") + os.sep).replace("'", "''")
        table = tmp / "paths.yaml"
        table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{allowed}', write: {write_level}}}\n",
            encoding="utf-8",
        )
        self.images = tmp / "blocked-images" if outside else tmp / "out" / "images"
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
                "images_dir": str(self.images),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }

        self.llm = MockLLM([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {
                        "name": TOOL,
                        "arguments": {"prompt": "a green triangle", "shape": "square"},
                    },
                }],
            },
            {"role": "assistant", "content": "処理結果を確認しました。"},
        ])
        self.unload = Mock(return_value=True)
        self.llm.unload = self.unload

        # 順序が壊れて接続まで来ても、ネットワークには出さない。
        self.connect = Mock(side_effect=RuntimeError("unexpected_comfy_connection"))
        client = ComfyClient(8188, sleep=lambda _: None, conn_factory=self.connect)
        tools = tools_comfy.make_tools(cfg, client=client)
        entry = dict(tools[TOOL])
        self.assertTrue(entry.get("gpu_job"))
        real_run = entry["run"]
        self.run_calls = []

        @wraps(real_run)
        def observed_run(*args, **kwargs):
            """接続より前に失敗する誤起動も見逃さないよう、run の入口を記録する。"""
            self.run_calls.append(TOOL)
            return real_run(*args, **kwargs)

        entry["run"] = observed_run
        tools[TOOL] = entry
        self.head = Head(cfg, self.llm, "mock", tools, lambda: NOW)
        self.current_path = Path(self.head.current.path)
        self.saved_jobs = []
        self.created_output_dirs = []
        self._assert_no_side_effects("呼び出し前")

        real_write = self.head.current.write
        real_mkdir = os.mkdir
        output = os.path.normcase(os.path.abspath(self.images))

        def observe_write(state, *args, **kwargs):
            """後で上書きされた開始記録も検出できるよう、保存時点の値を控える。"""
            job = deepcopy(state.get("heavy_job"))
            result = real_write(state, *args, **kwargs)
            if job is not None:
                self.saved_jobs.append(job)
            return result

        def observe_mkdir(path, *args, **kwargs):
            """最後に消された場合も検出できるよう、出力先の作成をその場で記録する。"""
            result = real_mkdir(path, *args, **kwargs)
            if os.path.normcase(os.path.abspath(os.fsdecode(path))) == output:
                self.created_output_dirs.append(output)
            return result

        self.enterContext(patch.object(self.head.current, "write", new=observe_write))
        self.enterContext(patch.object(os, "mkdir", new=observe_mkdir))

    def _assert_no_side_effects(self, phase):
        """ターン末尾の状態だけでなく、途中の保存・起動・作成も検査する。"""
        self.assertEqual(self.saved_jobs, [], f"{phase}: heavy_job が保存された")
        self.assertEqual(self.unload.call_count, 0, f"{phase}: LLM がアンロードされた")
        self.assertEqual(self.run_calls, [], f"{phase}: ツール本体が起動した")
        self.assertEqual(self.connect.call_count, 0, f"{phase}: ComfyUI に接続しようとした")
        self.assertEqual(self.created_output_dirs, [], f"{phase}: 出力先が作成された")
        self.assertFalse(self.images.exists(), f"{phase}: 出力先が存在する")

        self.assertIsNone(self.head.state.get("heavy_job"), f"{phase}: メモリに記録が残った")
        saved = json.loads(self.current_path.read_text(encoding="utf-8"))
        self.assertIsNone(saved.get("heavy_job"), f"{phase}: current.json に記録が残った")

    def _approval_id(self, event):
        """イベントの識別子ではなく、拒否操作に渡すカードの識別子を取り出す。"""
        for key in ("approval_id", "aid"):
            if event.get(key):
                return event[key]
        for key in ("approval", "card"):
            card = event.get(key)
            if isinstance(card, dict):
                aid = self._approval_id(card)
                if aid:
                    return aid
        return event.get("id")

    def test_gate_denial_has_no_gpu_side_effects(self):
        """C1: 許可表外の出力先が実際に拒否され、一瞬でもジョブが開始されないことを確かめる。"""
        self._prepare(write_level="L0", outside=True)
        self.head.handle_user_message("緑の三角形を描いて")

        # ツール呼び出しが無視されたのではなく、門で拒否されたことを確かめる。
        self.assertGreaterEqual(len(self.llm.calls), 2)
        message = self.llm.calls[1]["messages"][-1]
        self.assertEqual(message["role"], "tool")
        result = json.loads(message["content"])
        self.assertEqual(result.get("result"), "denied")
        self.assertEqual(result.get("reason"), "outside_path_table")
        self._assert_no_side_effects("門の拒否後")

    def test_l1_pending_and_rejected_have_no_gpu_side_effects(self):
        """C2: 承認待ちと明示的な拒否後を別々に観測し、どちらでも処理が始まらないことを確かめる。"""
        self._prepare(write_level="L1")
        self.head.handle_user_message("緑の三角形を描いて")

        # パスの拒否とは違い、実際に承認可能なカードが保留されている必要がある。
        pending = self.head.pending_events()
        self.assertEqual(len(pending), 1, "L1 の承認カードが保留されていない")
        aid = self._approval_id(pending[0])
        self.assertTrue(aid, "保留中のカードに拒否操作用の識別子がない")
        self._assert_no_side_effects("L1 承認待ち")

        self.head.handle_approval(aid, approved=False)
        self.assertNotIn(aid, [self._approval_id(e) for e in self.head.pending_events()])
        self._assert_no_side_effects("L1 拒否後")


if __name__ == "__main__":
    unittest.main()

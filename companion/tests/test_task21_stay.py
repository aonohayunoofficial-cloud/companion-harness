"""TASK-21: 滞在の遷移、永続化しないこと、体への通知を検査する。

日付: 2026-12-15
意図: 実際の Head、門、Hub を通し、時計・LLM・GPU 実行・送信先だけを制御する。
教訓: 複数施設の検査では、ファイル名と id をそろえてから候補の件数を検査する。
"""

import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parent
sys.path.insert(0, str(ROOT))

from head import Head
from llm import MockLLM
from server import Hub
from tools_comfy import GenerateTool, make_tools

TOOL = "comfy_generate"
REPLY = "依頼を確認しました。"
START = {"stay": "home", "stay_reason": "start"}
RUNNING = {"stay": "model_warm", "stay_reason": "gpu_job_start"}
WARM = {"stay": "process_warm", "stay_reason": "gpu_job_end"}
IDLE = {"stay": "home", "stay_reason": "idle"}
CONVERSATION = {"stay": "home", "stay_reason": "conversation"}
JOB_LOG = [
    ("model_warm", "gpu_job_start"),
    ("process_warm", "gpu_job_end"),
]
REPLY_EVENTS = [("say", "reply")]
REPORT_EVENTS = [("say", "report"), *REPLY_EVENTS]


class ManualClock:
    """待機せずに、ジョブの開始・終了と最後の操作を別の時刻にする。"""

    def __init__(self):
        self.now = datetime(2026, 12, 15, 14, tzinfo=timezone(timedelta(hours=9)))

    def __call__(self):
        return self.now

    def advance(self, seconds):
        """期限の直前と一致を同じ時計で再現する。"""
        self.now += timedelta(seconds=seconds)


class StayLLM(MockLLM):
    """実 LLM を使わず、アンロードを試みたかとその成否を区別する。"""

    def __init__(self, script, unload_ok=True):
        super().__init__(script)
        self.unload_ok = unload_ok
        self.unloads = 0

    def unload(self):
        """アンロードが原因で止まる経路を作る。"""
        self.unloads += 1
        return self.unload_ok


class RecordingConnection:
    """ソケットを使わず、体に送られた JSON を送信時点の値で保持する。"""

    def __init__(self):
        self.frames = []

    def send_json(self, obj):
        """送信後の辞書の変更に影響されないよう、JSON にして記録する。"""
        self.frames.append(json.loads(json.dumps(obj, ensure_ascii=False)))
        return True


class LegacyHeadView:
    """従来の偽の頭を再現するため、滞在 API だけを公開しない。"""

    def __init__(self, head):
        self.head = head

    def __getattr__(self, name):
        """滞在以外の動作は実際の Head に任せる。"""
        if name in {"stay_fields", "stay_tick"}:
            raise AttributeError(name)
        return getattr(self.head, name)


class TestTask21Stay(unittest.TestCase):
    def _facility_source(self):
        """施設名や定義の全項目を決め打ちせず、既存の有効な定義を使う。"""
        for path in sorted((ROOT / "facilities").iterdir()):
            if not path.is_file() or path.suffix.lower() not in {".yaml", ".yml"}:
                continue
            doc = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
            if isinstance(doc, dict) and doc.get("installed") is True:
                self.assertEqual(doc["id"], path.stem)
                return path, doc
        self.fail("facilities/ に installed: true の施設定義がない")

    def _write_facilities(self, case, mode):
        """施設ローダーを通し、滞在条件と必要な識別子だけを変える。"""
        if mode == "absent":
            return
        source, original = self._facility_source()
        directory = case.tmp / "facilities"
        directory.mkdir()
        case.cfg["facilities_dir"] = str(directory)
        for index in range(2 if mode == "two" else 1):
            doc = copy.deepcopy(original)
            if index:
                # 別施設として読み込めるよう、ファイル名と id の両方を変える。
                doc["id"] = f"second_{original['id']}"
            stay = dict(doc.get("stay") or {})
            stay.update(
                idle_return_sec=case.idle_seconds + index,
                turn_limit=case.turn_limit + index,
            )
            if mode == "bad_idle":
                stay["idle_return_sec"] = "未計測"
            elif mode == "bad_limit":
                stay["turn_limit"] = "未計測"
            doc["stay"] = stay

            fixture = directory / f"{doc['id']}{source.suffix}"
            fixture.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
            for key in ("id", "name", "label", "title"):
                value = doc.get(key)
                if isinstance(value, str) and value:
                    case.facility_names.add(value)

    def _case(self, *, facility="one", outcome="ok", gate="L0", idle=11, limit=3):
        """各ケースを独立させ、アプリのファイル出力先を tests 配下に閉じる。"""
        tmp = Path(tempfile.mkdtemp(prefix="task21_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("state", "logs", "memory", "checkpoints", "outputs"):
            (tmp / name).mkdir()
        (tmp / "checkpoints" / "task21_fixture.safetensors").write_bytes(b"fixture")

        outputs = tmp / "outputs"
        table = tmp / "paths.yaml"
        path_level = "L1" if gate == "L1" else "L0"
        # 許可・拒否・要承認の判断は偽ツールでなく実際の門に任せる。
        table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{outputs}\\', write: {path_level}}}\n",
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
            "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5},
            "comfy": {
                "checkpoints_dir": str(tmp / "checkpoints"),
                "images_dir": str(tmp / "outside" if gate == "denied" else outputs / "images"),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        case = SimpleNamespace(
            cfg=cfg,
            tmp=tmp,
            clock=ManualClock(),
            idle_seconds=idle,
            turn_limit=limit,
            current=tmp / "state" / "current.json",
            facility_names=set(),
            runs=[],
            marker="TASK21_PRIVATE_EXCEPTION_BODY",
            private_file=tmp / "private_gpu_diagnostic.txt",
        )
        self._write_facilities(case, facility)

        def fake_run(_tool, args):
            """実行に入った瞬間の状態を記録し、外部サービスなしで成否を返す。"""
            fields = getattr(case.head, "stay_fields", lambda: {})
            case.runs.append((fields(), self._current(case)))
            case.clock.advance(4)
            if outcome == "exception":
                raise RuntimeError(f"{case.marker}: {case.private_file}")
            if outcome == "error":
                return {"result": "error", "error": "comfy_not_png"}
            return {"result": "ok"}

        case.fake_run = fake_run
        # 実登録の gpu_job 印・引数の制限・門の情報を保つ。
        with patch.object(GenerateTool, "run", case.fake_run):
            case.tools = make_tools(cfg)
            case.head = Head(cfg, StayLLM([]), "mock", case.tools, case.clock)
        return case

    def _script(self, case, *, gpu=False, text="紙の舟", unload_ok=True):
        """応答をターンごとに設定し、呼び出し履歴をそのターンに限定する。"""
        script = [{"role": "assistant", "content": REPLY}]
        if gpu:
            script.insert(0, {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {
                        "name": TOOL,
                        "arguments": {"prompt": text, "shape": "square"},
                    },
                }],
            })
        case.llm = StayLLM(script, unload_ok)
        case.head.llm = case.llm

    def _turn(self, case, *, gpu=False, text="紙の舟", unload_ok=True):
        """公開入口を使い、ツール実行と返却イベントを分けて観測する。"""
        self._script(case, gpu=gpu, text=text, unload_ok=unload_ok)
        with patch.object(GenerateTool, "run", case.fake_run):
            return case.head.handle_user_message(text)

    def _current(self, case):
        """再起動時に読む実ファイルを調べる。"""
        return json.loads(case.current.read_text(encoding="utf-8"))

    def _rows(self, case, kind):
        """ログ関数を差し替えず、実ファイルの JSONL を読む。"""
        rows = []
        for path in sorted((case.tmp / "logs").rglob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    if row.get("kind") == kind:
                        rows.append(row)
        return rows

    def _transitions(self, case):
        """時刻などの共通項目とは別に、遷移の順序と件数を検査する。"""
        return [(row["level"], row["reason"]) for row in self._rows(case, "stay")]

    def _tool_result(self, case):
        """実際に次の LLM 呼び出しへ渡ったツール結果を読む。"""
        self.assertGreaterEqual(len(case.llm.calls), 2)
        message = case.llm.calls[1]["messages"][-1]
        self.assertEqual(message["role"], "tool")
        return json.loads(message["content"])

    def _signature(self, events):
        """本文を固定せず、Head が返すイベントの種類と順序を調べる。"""
        return [(event["type"], event.get("kind")) for event in events]

    def _approval_id(self, case):
        """本物の保留カードから ID を取得し、L1 を飛ばさない。"""
        pending = case.head.pending_events()
        self.assertEqual(len(pending), 1, pending)
        event = pending[0]
        records = [event, *(v for v in event.values() if isinstance(v, dict))]
        for key in ("approval_id", "aid", "id"):
            for record in records:
                if isinstance(record.get(key), str) and record[key]:
                    return record[key]
        self.fail("保留カードに承認 ID がない")

    def _respond_to_approval(self, case, approved):
        """承認への返事を公開入口に渡し、実際の承認経路を通す。"""
        aid = self._approval_id(case)
        with patch.object(GenerateTool, "run", case.fake_run):
            return case.head.handle_approval(aid, approved)

    def _connect(self, head):
        """HTTP サーバーもタイカーも起動せず、接続時の送信を観測する。"""
        hub = Hub(head, str(ROOT / "console.html"))
        conn = RecordingConnection()
        hub.add(conn)
        hub.initial(conn)
        return hub, conn

    def _hub_turn(self, hub, case, *, gpu=False):
        """実際の受信入口を通し、既存の入力形式の違いは滞在の条件にしない。"""
        text = "紙の舟を描いて"
        self._script(case, gpu=gpu, text=text)
        with patch.object(GenerateTool, "run", case.fake_run):
            for kind in ("user", "user_message", "user_text", "message", "chat", "text"):
                hub.on_text(json.dumps({"type": kind, "text": text, "content": text}))
                if case.llm.calls:
                    return
            hub.on_text(text)
        self.assertTrue(case.llm.calls, "Hub の受信からユーザーターンが呼ばれなかった")

    def _states(self, conn):
        """say などと分け、実際に送られた state だけを数える。"""
        return [frame for frame in conn.frames if frame.get("type") == "state"]

    def _assert_state(self, state, expected):
        """既存の state 項目を固定せず、追加された二つの値を検査する。"""
        self.assertEqual({key: state[key] for key in expected}, expected)

    def _assert_idle_boundary(self, case):
        """期限の直前・一致・帰宅後で、戻り値とログの差分を検査する。"""
        before = self._transitions(case)
        self.assertEqual(case.head.stay_fields(), WARM)
        case.clock.advance(case.idle_seconds - 1)
        self.assertIs(case.head.stay_tick(), False)
        self.assertEqual(case.head.stay_fields(), WARM)
        self.assertEqual(self._transitions(case), before)

        case.clock.advance(1)
        self.assertIs(case.head.stay_tick(), True)
        expected = before + [("home", "idle")]
        self.assertEqual(case.head.stay_fields(), IDLE)
        self.assertEqual(self._transitions(case), expected)

        case.clock.advance(case.idle_seconds)
        self.assertIs(case.head.stay_tick(), False)
        self.assertEqual(case.head.stay_fields(), IDLE)
        self.assertEqual(self._transitions(case), expected)

    def test_gpu_success_and_error_log_actual_start_and_end(self):
        """C1: 実行中は model_warm、終了後は成否を問わず process_warm とし、各遷移を一度だけ残すため。"""
        for outcome in ("ok", "error"):
            with self.subTest(outcome=outcome):
                case = self._case(outcome=outcome)
                self.assertEqual(case.head.stay_fields(), START)
                before = self._transitions(case)
                events = self._turn(case, gpu=True)
                self.assertEqual(self._tool_result(case)["result"], outcome)
                self.assertEqual(len(case.runs), 1)
                self.assertEqual(case.runs[0][0], RUNNING)
                self.assertEqual(case.head.stay_fields(), WARM)
                self.assertEqual(self._transitions(case), before + JOB_LOG)
                self.assertEqual(
                    self._signature(events),
                    REPLY_EVENTS if outcome == "ok" else REPORT_EVENTS,
                )

    def test_idle_uses_completion_or_last_user_turn(self):
        """C2: 開始時刻や直前の tick ではなく、終了時刻か最後の発言を期限の起点にするため。"""
        for user_turn, seconds in ((False, 11), (True, 17)):
            with self.subTest(user_turn=user_turn, idle_seconds=seconds):
                case = self._case(idle=seconds)
                self._turn(case, gpu=True)
                if user_turn:
                    case.clock.advance(5)
                    self._turn(case, text="さっきの絵について")
                self._assert_idle_boundary(case)

    def test_approval_reply_refreshes_idle_deadline(self):
        """C2: 承認カードを出した時刻ではなく、利用者が最後に返事した時刻から待つため。"""
        case = self._case(gate="L1")
        self._turn(case, gpu=True, text="一枚目の承認つき依頼")
        self.assertEqual(case.runs, [])
        self._respond_to_approval(case, True)
        self.assertEqual(len(case.runs), 1)

        case.clock.advance(2)
        self._turn(case, gpu=True, text="二枚目の承認つき依頼")
        case.clock.advance(4)
        self._respond_to_approval(case, False)
        self.assertEqual(len(case.runs), 1, "拒否されたジョブが実行された")
        self._assert_idle_boundary(case)

    def test_conversation_limit_and_gpu_reset(self):
        """C3: 閾値の一つ手前では帰宅せず、途中で GPU を呼べば連続発言数を数え直すため。"""
        for restart, limit in ((False, 3), (True, 4)):
            with self.subTest(restart_gpu=restart, turn_limit=limit):
                case = self._case(limit=limit)
                self._turn(case, gpu=True, text="一枚目")
                if restart:
                    self._turn(case, text="生成しない、先の発言")
                    self.assertEqual(case.head.stay_fields(), WARM)
                    self._turn(case, gpu=True, text="二枚目")
                self.assertEqual(len(case.runs), 2 if restart else 1)
                before = self._transitions(case)
                for n in range(1, limit):
                    self._turn(case, text=f"生成しない発言 {n}")
                    self.assertEqual(case.head.stay_fields(), WARM)
                    self.assertEqual(self._transitions(case), before)

                events = self._turn(case, text="生成しない最後の発言")
                self.assertEqual(case.head.stay_fields(), CONVERSATION)
                self.assertEqual(self._transitions(case), before + [("home", "conversation")])
                self.assertEqual(self._signature(events), REPLY_EVENTS)

    def test_hub_initial_end_of_turn_and_tick(self):
        """C4: 接続・ターン終了では現在値を渡し、tick では遷移があったときだけ一度送るため。"""
        case = self._case()
        hub, conn = self._connect(case.head)
        self.assertTrue(self._states(conn))
        self._assert_state(self._states(conn)[-1], START)

        conn.frames.clear()
        self._hub_turn(hub, case, gpu=True)
        self.assertEqual(len(case.runs), 1)
        replies = [
            i for i, frame in enumerate(conn.frames)
            if (frame.get("type"), frame.get("kind")) == ("say", "reply")
        ]
        self.assertTrue(replies)
        final_states = [
            frame for i, frame in enumerate(conn.frames)
            if i > replies[-1] and frame.get("type") == "state"
        ]
        self.assertTrue(final_states, conn.frames)
        self._assert_state(final_states[-1], WARM)

        conn.frames.clear()
        case.clock.advance(case.idle_seconds - 1)
        hub.tick()
        self.assertEqual(self._states(conn), [])

        case.clock.advance(1)
        hub.tick()
        states = self._states(conn)
        self.assertEqual(len(states), 1, states)
        self._assert_state(states[0], IDLE)

        conn.frames.clear()
        hub.tick()
        self.assertEqual(self._states(conn), [])

        # 滞在 API のない既存の偽の頭に対しても、接続・ターン・tick を維持する。
        legacy = self._case(facility="absent")
        old_hub, old_conn = self._connect(LegacyHeadView(legacy.head))
        self.assertTrue(self._states(old_conn))
        self.assertTrue(START.keys().isdisjoint(self._states(old_conn)[-1]))
        old_conn.frames.clear()
        self._hub_turn(old_hub, legacy)
        self.assertTrue(self._states(old_conn))
        self.assertTrue(START.keys().isdisjoint(self._states(old_conn)[-1]))
        old_conn.frames.clear()
        old_hub.tick()
        self.assertEqual(self._states(old_conn), [])

    def test_zero_or_multiple_eligible_facilities_do_not_enable_stay(self):
        """C5: 設定なし・数値条件不足・有効な候補が複数の場合は、GPU が動いても滞在を始めないため。"""
        for mode in ("absent", "bad_idle", "bad_limit", "two"):
            with self.subTest(facilities=mode):
                case = self._case(facility=mode)
                before = self._transitions(case)
                events = self._turn(case, gpu=True)
                self.assertEqual(len(case.runs), 1)
                self.assertEqual(case.runs[0][0], START)
                self.assertEqual(self._tool_result(case)["result"], "ok")
                self.assertEqual(case.head.stay_fields(), START)
                self.assertEqual(self._transitions(case), before)
                self.assertEqual(self._signature(events), REPLY_EVENTS)

    def test_jobs_that_do_not_start_keep_stay_and_event_order(self):
        """C5: 保存・アンロード・門・L1 で止まった呼び出しを実行済みとみなさず、従来の応答を保つため。"""
        for blocked in ("state_save_failed", "llm_unload_failed", "denied", "L1"):
            with self.subTest(blocked=blocked):
                gate = blocked if blocked in ("denied", "L1") else "L0"
                case = self._case(gate=gate)
                before = self._transitions(case)
                if blocked == "state_save_failed":
                    with patch.object(case.head, "_save_heavy_job_state", return_value=False) as save:
                        events = self._turn(case, gpu=True)
                    save.assert_called()
                else:
                    events = self._turn(case, gpu=True, unload_ok=blocked != "llm_unload_failed")

                self.assertEqual(case.runs, [])
                self.assertEqual(case.head.stay_fields(), START)
                self.assertEqual(self._transitions(case), before)
                signature = self._signature(events)
                if blocked == "L1":
                    self._approval_id(case)
                    self.assertEqual(case.llm.unloads, 0)
                    legacy = self._case(facility="absent", gate="L1")
                    old_events = self._turn(legacy, gpu=True)
                    self._approval_id(legacy)
                    self.assertTrue(signature)
                    self.assertEqual(signature, self._signature(old_events))
                    self.assertTrue(all(t not in {"state", "stay"} for t, _ in signature))
                elif blocked == "llm_unload_failed":
                    self.assertGreater(case.llm.unloads, 0)
                    self.assertEqual(self._tool_result(case)["error"], blocked)
                    self.assertEqual(signature, REPORT_EVENTS)
                elif blocked == "denied":
                    result = self._tool_result(case)
                    self.assertEqual(result["result"], "denied")
                    self.assertEqual(result["reason"], "outside_path_table")
                    self.assertEqual(signature, REPLY_EVENTS)
                else:
                    self.assertEqual(case.llm.unloads, 0)
                    self.assertIn(blocked, self._tool_result(case).values())
                    self.assertEqual(signature, REPLY_EVENTS)

    def _assert_not_persisted(self, node):
        """滞在の項目やレベルが、入れ子になった保存データにもないことを調べる。"""
        if isinstance(node, dict):
            self.assertTrue(START.keys().isdisjoint(node))
            for value in node.values():
                self._assert_not_persisted(value)
        elif isinstance(node, list):
            for value in node:
                self._assert_not_persisted(value)
        elif isinstance(node, str):
            self.assertNotIn(node, {"home", "process_warm", "model_warm"})

    def test_stay_is_memory_only_and_emits_only_safe_fields(self):
        """C6: 例外で終わっても滞在を保存・復元せず、ログと state に生データを載せないため。"""
        case = self._case(outcome="exception")
        # 共通のログ項目を決め打ちせず、滞在行に固有の項目を比較する。
        case.head.log_event("task21_shape_probe", level="home", reason="start")
        probe = self._rows(case, "task21_shape_probe")
        self.assertEqual(len(probe), 1)

        hub, conn = self._connect(case.head)
        conn.frames.clear()
        self._hub_turn(hub, case, gpu=True)
        self.assertEqual(self._tool_result(case)["result"], "error")
        self.assertEqual(len(case.runs), 1)
        self.assertEqual(case.head.stay_fields(), WARM)
        self.assertEqual(self._current(case)["heavy_job"]["status"], "failed")
        self._assert_not_persisted(case.runs[0][1])
        self._assert_not_persisted(self._current(case))

        rows = self._rows(case, "stay")
        self.assertEqual([(row["level"], row["reason"]) for row in rows], JOB_LOG)
        for row in rows:
            self.assertEqual(set(row), set(probe[0]))

        states = self._states(conn)
        self.assertTrue(states)
        self._assert_state(states[-1], WARM)
        legacy = self._case(outcome="exception")
        old_hub, old_conn = self._connect(LegacyHeadView(legacy.head))
        old_conn.frames.clear()
        self._hub_turn(old_hub, legacy, gpu=True)
        self.assertEqual(len(legacy.runs), 1)
        old_states = self._states(old_conn)
        self.assertTrue(old_states)
        self.assertEqual(set(states[-1]), set(old_states[-1]) | set(START))

        for destination, payload in (("滞在ログ", rows), ("state", states)):
            with self.subTest(destination=destination):
                serialized = json.dumps(payload, ensure_ascii=False)
                for secret in (case.marker, str(case.private_file), case.private_file.name, str(case.tmp)):
                    self.assertNotIn(json.dumps(secret, ensure_ascii=False)[1:-1], serialized)
                for facility_name in case.facility_names:
                    self.assertNotIn(json.dumps(facility_name, ensure_ascii=False), serialized)

        restarted = Head(case.cfg, StayLLM([]), "mock", case.tools, case.clock)
        self.assertEqual(restarted.stay_fields(), START)
        self.assertIs(restarted.stay_tick(), False)
        self.assertEqual(self._rows(case, "stay"), rows)
        self._assert_not_persisted(self._current(case))


if __name__ == "__main__":
    unittest.main()

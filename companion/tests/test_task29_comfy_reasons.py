"""TASK-29: ComfyUI の失敗理由を、ツールの出口から利用者への報告まで確認する。

依頼文には DESIGN v0.20 の全行と既存３語の原文が載っていないため、
C2/C3 の期待値はリポジトリの DESIGN.md の追記から読む。本体の報告表を
期待値には使わない。設計表を読めない場合は、推測やスキップではなく失敗にする。
"""

import ast
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from functools import wraps
from pathlib import Path
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parent
sys.path.insert(0, str(ROOT))

import comfy_client as cc
import tools_comfy as tc
from head import Head
from llm import MockLLM

GENERATE = "comfy_generate"
SEARCH = "comfy_search_models"
PRIVATE = "TASKEIGHTEEN_PRIVATE_TOKEN"
CHECKPOINT = "task29-fixture.safetensors"
PROMPT_ID = "72aaea59-32f0-4ca8-bcc0-1538abd94df0"
STAGES = {
    "not_started", "llm_released", "comfy_sent", "image_received",
}
KNOWN_STAGES = {
    "llm_unload_failed": "not_started",
    "comfy_not_running": "llm_released",
    "comfy_not_png": "comfy_sent",
    "no_out_dir": "llm_released",
    "bad_prompt": "llm_released",
    "bad_workflow": "llm_released",
    "save_failed": "image_received",
    "comfy_timeout": "comfy_sent",
}


class FixtureResponse:
    """実クライアントに HTTP ステータスと応答本体を渡すための偽応答。"""

    def __init__(self, status, content_type, body):
        """クライアントが読む３項目を、外部接続なしで用意する。"""
        self.status = status
        self.content_type = content_type
        self.body = body

    def getheader(self, name, default=None):
        """JSON と画像の応答を実クライアントが区別できるようにする。"""
        return self.content_type if name.lower() == "content-type" else default

    def read(self, n=-1):
        """クライアントの読み取り上限を偽応答でも扱えるようにする。"""
        return self.body if n is None or n < 0 else self.body[:n]


class FixtureConnection:
    """実 ComfyClient の HTTP 境界でだけ、ステータスや非 PNG を注入する。"""

    def __init__(self, prompt_status, requests):
        """接続を作り直しても、テストから到達済みの経路を確認できるようにする。"""
        self.prompt_status = prompt_status
        self.requests = requests

    def request(self, method, path, body=None, headers=None):
        """正常な制御応答を返し、指定された /prompt だけをステータス異常にする。"""
        route = (method, path)
        self.requests.append(route)
        status = 200
        if route == ("POST", "/prompt"):
            status = self.prompt_status
            payload = (
                {"prompt_id": PROMPT_ID, "number": 1, "node_errors": {}}
                if status == 200 else {"error": "fixture HTTP failure"}
            )
        elif route == ("GET", f"/history/{PROMPT_ID}"):
            payload = {
                PROMPT_ID: {
                    "status": {"status_str": "success", "completed": True},
                    "outputs": {"9": {"images": [{
                        "filename": "fixture.png", "subfolder": "", "type": "output",
                    }]}},
                }
            }
        elif method == "GET" and path.startswith("/view?"):
            # 報告表のテストでは画像保存に進まず、実ツールの失敗形式だけを得る。
            self.response = FixtureResponse(200, "image/png", b"not a PNG")
            return
        elif route in {("POST", "/free"), ("POST", "/interrupt")}:
            payload = {}
        else:
            status, payload = 404, {}
        self.response = FixtureResponse(
            status, "application/json", json.dumps(payload).encode("utf-8"),
        )

    def getresponse(self):
        """直前の要求に対応する応答だけを実クライアントに渡す。"""
        return self.response

    def close(self):
        """実ソケットを持たずにクライアントの後片付けを受ける。"""


class ToolCallingLLM(MockLLM):
    """ツールを１回選び、次の chat で本当に受け取った結果を記録させる。"""

    def __init__(self, name, arguments, *, unload_ok):
        """余分なツール呼び出しなしで失敗報告から通常応答まで進める。"""
        super().__init__([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "function": {"name": name, "arguments": arguments},
                }],
            },
            {"role": "assistant", "content": "確認しました。"},
        ])
        self.unload_ok = unload_ok

    def unload(self):
        """実モデルを降ろさず、降ろせなかった場合も再現できるようにする。"""
        return self.unload_ok


class TestTask29ComfyReasons(unittest.TestCase):
    def _turn(self, name=GENERATE, *, reason=None, prompt_status=200, unload_ok=True):
        """実登録と門を残し、ターンの出力・生のツール返り値・実ログを取得する。"""
        tmp = Path(tempfile.mkdtemp(prefix="task29_", dir=HERE))
        self.addCleanup(shutil.rmtree, tmp)
        for directory in ("state", "logs", "memory", "checkpoints", "outputs"):
            (tmp / directory).mkdir()
        (tmp / "checkpoints" / CHECKPOINT).write_bytes(b"fixture")
        table = tmp / "paths.yaml"
        output_prefix = (str(tmp / "outputs") + os.sep).replace("'", "''")
        table.write_text(
            "version: 1\n"
            "rules:\n"
            "  delete_min_level: L1\n"
            "paths:\n"
            f"  - {{name: OUTPUTS, path: '{output_prefix}', write: L0}}\n",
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
                "images_dir": str(tmp / "outputs" / "images"),
                "search_limit": 3,
                "max_nsfw_level": None,
            },
        }
        requests = []
        client = cc.ComfyClient(
            8188, sleep=lambda _: None,
            conn_factory=lambda: FixtureConnection(prompt_status, requests),
        )

        def no_search_fetch(*args, **kwargs):
            """入力検証から先へ進んでも外部検索は絶対に起こさない。"""
            self.fail("入力検証の失敗で外部検索に進んだ")

        tools = tc.make_tools(cfg, fetch=no_search_fetch, client=client)
        raw_results = []
        owner_type = tc.GenerateTool if name == GENERATE else tc.SearchTool
        self._observe_handler(tools[name], owner_type, raw_results, reason)
        args = (
            {"prompt": "a fox in a garden", "shape": "square"}
            if name == GENERATE else {"query": "fox"}
        )
        llm = ToolCallingLLM(name, args, unload_ok=unload_ok)
        head = Head(cfg, llm, "mock", tools)
        events = head.handle_user_message("登録されたツールでお願いします。")
        paths = sorted((tmp / "logs").rglob("*.jsonl"))
        self.assertTrue(paths, "実際の JSONL ログがない")
        logs = [path.read_text(encoding="utf-8") for path in paths]
        return events, llm.calls, raw_results, logs, requests

    def _observe_handler(self, entry, owner_type, results, reason):
        """本物のハンドラーを呼び、表の検査時だけ失敗理由の１フィールドを替える。"""
        candidates = [key for key, value in entry.items() if callable(value)]
        owned = [
            key for key in candidates
            if isinstance(entry[key], owner_type)
            or isinstance(getattr(entry[key], "__self__", None), owner_type)
        ]
        handlers = owned or candidates
        self.assertEqual(len(handlers), 1, "登録済み実行ハンドラーを特定できない")
        key = handlers[0]
        original = entry[key]

        @wraps(original)
        def observe(*args, **kwargs):
            """生の返り値を先に保存し、Head による正規化と取り違えないようにする。"""
            result = original(*args, **kwargs)
            results.append(dict(result))
            if reason is None:
                return result
            self.assertEqual(result.get("result"), "error")
            return {**result, "error": reason}

        entry[key] = observe

    def _report(self, events):
        """内部の分類表でなく、利用者に返った say の報告を検査する。"""
        reports = [event for event in events if event.get("kind") == "report"]
        self.assertEqual(len(reports), 1, "失敗に対応する報告が１件ではない")
        self.assertEqual(reports[0]["type"], "say")
        return reports[0]

    def _llm_tool_result(self, calls):
        """履歴属性ではなく、次の chat に実際に渡されたツールメッセージを読む。"""
        self.assertGreaterEqual(len(calls), 2, "ツール結果が次の chat に渡っていない")
        sent = [msg for msg in calls[1]["messages"] if msg.get("role") == "tool"]
        self.assertEqual(len(sent), 1)
        return json.loads(sent[0]["content"])

    def _report_for(self, reason):
        """LLM 解放失敗だけは実際の解放経路から、他は登録済み生成ツールから観測する。"""
        if reason == "llm_unload_failed":
            events, *_ = self._turn(unload_ok=False)
        else:
            events, *_ = self._turn(reason=reason)
        report = self._report(events)
        self.assertEqual(report["error"], reason)
        return report

    def _design_rows(self):
        """DESIGN v0.20 の Markdown 表を読み、本体から独立した期待値を作る。"""
        candidates = (
            ROOT / "DESIGN.md", ROOT / "docs" / "DESIGN.md",
            ROOT / "docs" / "specs" / "DESIGN.md",
            ROOT.parent / "DESIGN.md", ROOT.parent / "docs" / "DESIGN.md",
        )
        rows = {}
        for path in dict.fromkeys(candidates):
            if not path.is_file():
                continue
            active_level = None
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                heading = re.match(r"^\s*(#{1,6})\s+(.+)", line)
                if heading:
                    level = len(heading[1])
                    if re.search(r"\bv0\.20\b", heading[2]):
                        active_level = level
                    elif active_level is not None and level <= active_level:
                        active_level = None
                if active_level is None or "|" not in line:
                    continue
                cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
                for i, stage in enumerate(cells):
                    if stage not in STAGES or i < 1 or i + 2 >= len(cells):
                        continue
                    text, next_step = cells[i + 1:i + 3]
                    for reason in re.findall(r"\b[a-z][a-z_0-9]*\b", cells[i - 1]):
                        if "_" not in reason or reason.startswith("comfy_status_"):
                            continue
                        row = (stage, text, next_step)
                        if reason in rows:
                            self.assertEqual(rows[reason], row, f"設計表の行が競合: {reason}")
                        rows[reason] = row
        self.assertFalse(
            KNOWN_STAGES.keys() - rows.keys(),
            "DESIGN v0.20 の理由・段階・text・next の表を読み取れない。"
            f"不足行: {sorted(KNOWN_STAGES.keys() - rows.keys())}",
        )
        return rows

    def _source_reasons(self):
        """現行ソースの理由定数を集め、将来の追加を固定リストで見逃さない。"""
        tools_tree = ast.parse(Path(tc.__file__).read_text(encoding="utf-8-sig"))
        client_tree = ast.parse(Path(cc.__file__).read_text(encoding="utf-8-sig"))
        generate = next(
            node for node in tools_tree.body
            if isinstance(node, ast.ClassDef) and node.name == "GenerateTool"
        )
        run = next(
            node for node in generate.body
            if isinstance(node, ast.FunctionDef) and node.name == "run"
        )

        def literals(node):
            """文字列、条件式の分岐、既知の status 書式から理由候補を取り出す。"""
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                return {node.value}
            if isinstance(node, ast.IfExp):
                return literals(node.body) | literals(node.orelse)
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
                return literals(node.left)
            if isinstance(node, ast.JoinedStr) and node.values:
                if isinstance(node.values[0], ast.Constant) and node.values[0].value == "status_":
                    return {"status_%d"}
            return set()

        reasons = set()
        for node in ast.walk(run):
            if isinstance(node, ast.Return) and node.value is not None:
                for item in ast.walk(node.value):
                    if isinstance(item, ast.Dict):
                        for key, value in zip(item.keys, item.values):
                            if isinstance(key, ast.Constant) and key.value == "error":
                                reasons.update(literals(value))

        validators = [
            node for node in tools_tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in {"_clean_text", "load_workflow"}
        ]
        self.assertEqual({node.name for node in validators}, {"_clean_text", "load_workflow"})
        for validator in validators:
            for node in ast.walk(validator):
                if (
                    isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                    and isinstance(node.exc.func, ast.Name)
                    and node.exc.func.id == "ValueError" and node.exc.args
                ):
                    reasons.update(literals(node.exc.args[0]))

        for node in ast.walk(client_tree):
            if (
                isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "ComfyError" and node.args
            ):
                for reason in literals(node.args[0]):
                    reasons.add("comfy_status_500" if reason == "status_%d" else f"comfy_{reason}")

        self.assertTrue(
            {"bad_prompt", "bad_workflow", "comfy_status_500"} <= reasons,
            "入力検証・ワークフロー・HTTP ステータスの理由を AST から取得できていない",
        )
        return reasons

    def test_validation_keeps_only_reasons_allowed_at_each_origin(self):
        """C1: 英字だけの例外本文も出所で捨て、正規の失敗理由は変えないため。"""
        cases = (
            (GENERATE, "_clean_text", PRIVATE, "bad_prompt"),
            (GENERATE, "_clean_text", "empty_prompt", "empty_prompt"),
            (GENERATE, "_clean_text", "prompt_too_long", "prompt_too_long"),
            (GENERATE, "_clean_text", "bad_workflow", "bad_prompt"),
            (GENERATE, "load_workflow", PRIVATE, "bad_workflow"),
            (GENERATE, "load_workflow", "bad_workflow", "bad_workflow"),
            (SEARCH, "_clean_query", PRIVATE, "bad_query"),
            (SEARCH, "_clean_query", "query_too_long", "query_too_long"),
            (SEARCH, "_clean_query", "empty_prompt", "bad_query"),
        )
        for name, validator, body, expected in cases:
            with self.subTest(tool=name, validator=validator, body=body):
                with patch.object(tc, validator, side_effect=ValueError(body)) as injected:
                    events, calls, raw, logs, _ = self._turn(name)
                injected.assert_called()
                self.assertEqual(len(raw), 1, "実ツールの返り値を観測できていない")
                self.assertEqual((raw[0].get("result"), raw[0].get("error")), ("error", expected))
                result = self._llm_tool_result(calls)
                self.assertEqual((result.get("result"), result.get("error")), ("error", expected))
                if name == GENERATE:
                    self.assertEqual(self._report(events)["error"], expected)
                decoded_logs = [
                    json.loads(line) for log in logs for line in log.splitlines() if line.strip()
                ]
                for surface, payload in (
                    ("ツール返り値", raw), ("返却イベント", events),
                    ("JSONL", (logs, decoded_logs)),
                    ("LLM に送信されたメッセージ", [call["messages"] for call in calls]),
                ):
                    with self.subTest(surface=surface):
                        self.assertNotIn(PRIVATE, json.dumps(payload, ensure_ascii=False))

    def test_documented_reasons_use_the_documented_stage(self):
        """C2: 失敗した段階を名前の接頭辞などで一律に推測せず、設計表に合わせるため。"""
        rows = self._design_rows()
        for reason, (stage, _, _) in sorted(rows.items()):
            with self.subTest(reason=reason):
                if reason in KNOWN_STAGES:
                    self.assertEqual(stage, KNOWN_STAGES[reason])
                self.assertEqual(self._report_for(reason)["stage"], stage)

    def test_documented_reasons_have_exact_user_copy(self):
        """C3: 理由別の案内を原文どおりに出し、既存３語もフォールバックに置き換えないため。"""
        for reason, (_, text, next_step) in sorted(self._design_rows().items()):
            with self.subTest(reason=reason):
                self.assertTrue(text and next_step, "設計表の文言が空")
                report = self._report_for(reason)
                self.assertEqual((report["text"], report["next"]), (text, next_step))
                self.assertNotEqual(report["text"], f"うまくいきませんでした（{reason}）")

    def test_http_status_is_preserved_in_report_and_in_llm_result(self):
        """C4: 実クライアントが作る３桁の理由を、500 に決め打ちせず報告にも残すため。"""
        for status in (500, 404):
            with self.subTest(status=status):
                events, calls, raw, _, requests = self._turn(prompt_status=status)
                self.assertIn(("POST", "/prompt"), requests)
                reason = f"comfy_status_{status}"
                self.assertEqual(len(raw), 1)
                self.assertEqual(raw[0].get("error"), reason)
                self.assertEqual(self._llm_tool_result(calls).get("error"), reason)
                report = self._report(events)
                self.assertEqual(
                    tuple(report[key] for key in ("error", "stage", "text", "next")),
                    (reason, "comfy_sent", "ComfyUI で描けませんでした", "もう一度試す"),
                )

        for reason in ("comfy_status_50", "comfy_status_5000", "comfy_status_500x"):
            with self.subTest(invalid_reason=reason):
                events, calls, *_ = self._turn(reason=reason)
                self.assertEqual(self._llm_tool_result(calls).get("error"), reason)
                self.assertEqual(self._report(events)["error"], "external_error")

    def test_every_reason_found_in_source_has_a_specific_report(self):
        """C5: 新しい理由をソースに足して報告表への登録を忘れた場合に検出するため。"""
        for reason in sorted(self._source_reasons()):
            with self.subTest(reason=reason):
                report = self._report_for(reason)
                self.assertTrue(report["stage"] and report["text"] and report["next"])
                self.assertNotEqual(report["stage"], "unknown")
                self.assertNotEqual(report["text"], f"うまくいきませんでした（{reason}）")


if __name__ == "__main__":
    unittest.main()

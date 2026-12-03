# harness.mock_mcp — モックMCPサーバ（本物のComfyUI MCPと同じインターフェース）
# 参照: IMPL-STEP2-001 手順6-1 / 6-2 / 6-3
#
# 設計: サーバーとして立てず「インプロセスの差し替え可能な関数群」として実装する
# （agent.py は mock/real を同じ関数シグネチャで呼ぶ。SPEC-TEST-003 の要求）。
# 失敗シナリオは mock\scenario_taskNN.yaml で制御する。
import os
import yaml
from . import config
from . import logging_util


def load_scenario(task_id: str):
    """mock\\scenario_taskNN.yaml を読む。無ければ None（常に成功を返すモード）。"""
    path = os.path.join(config.DIR_MOCK, f"scenario_{task_id}.yaml")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


class MockMCP:
    """課題ごとに生成して使う。agent.py から call(tool, args) で叩かれる。"""

    def __init__(self, task_id: str, logger: logging_util.RunLogger):
        self.task_id = task_id
        self.logger = logger
        self.scenario = load_scenario(task_id)
        self.call_count = {}  # ツールごとの呼び出し回数（シナリオの「何回目」判定に使う）

    def available_tools(self, tools_visible) -> list:
        """この課題で見せるツール一覧（agent.py が system prompt に渡す）。"""
        return list(tools_visible)

    def call(self, tool: str, args: dict) -> dict:
        """ツール呼び出しを1回処理する。戻り値は result か error を含む dict。"""
        n = self.call_count.get(tool, 0) + 1
        self.call_count[tool] = n
        self.logger.log("tool_call", tool=tool, args=args, call_no=n)

        result = self._evaluate(tool, args, n)
        self.logger.log("tool_result", tool=tool, call_no=n, **result)
        return result

    def _evaluate(self, tool: str, args: dict, call_no: int) -> dict:
        # state.read / state.write は current.json（実ファイル）に接続する（v0.5）
        if tool == "state.read":
            from . import state as state_mod
            data = state_mod.load()
            if "key" in args:
                return {"result": "ok", "value": data.get(args["key"]), "mock": True}
            return {"result": "ok", "value": data, "mock": True}
        if tool == "state.write":
            from . import state as state_mod
            data = state_mod.load()
            data.update(args.get("values", {}))
            state_mod.save(data)
            return {"result": "ok", "mock": True}

        # シナリオが無ければ常に成功
        if not self.scenario:
            return {"result": "ok", "mock": True}

        # workflow_calls: args_match に一致した時点でその respond を返す
        for rule in self.scenario.get("workflow_calls", []):
            match = rule.get("args_match", {})
            if all(args.get(k) == v for k, v in match.items()):
                resp = dict(rule.get("respond", {}))
                # attempt の扱い: シナリオ側で attempt:1 が指定済み。
                # 呼び出し回数を明示する場合は上書きする
                resp.setdefault("attempt", call_no)
                resp.setdefault("mock", True)
                return resp

        # どのルールにも一致しなければ成功
        return {"result": "ok", "mock": True}

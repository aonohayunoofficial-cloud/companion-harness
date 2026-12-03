# harness.logging_util — 構造化ログ（LOGS形式のJSONL）
# 参照: SPEC-AGENT-002 SPEC-LOG / IMPL-STEP2-001 手順6-3
#
# ポイント: モックMCPへの呼び出しも実ComfyUIと同じ形式で記録する
# （合格判定はこのログを見て行う）。A:\logs\YYYY-MM-DD.jsonl と
# results\<モデル>\taskNN.jsonl の両方に同時出力する。
import json
import os
from datetime import datetime, timezone, timedelta

JST = timezone(timedelta(hours=9))


class RunLogger:
    """1課題の実行に対するロガー。行ごとに JSONL へ追記する。"""

    def __init__(self, model: str, task_id: str, results_dir: str, logs_dir: str):
        self.model = model
        self.task_id = task_id
        # results\<モデル名>\taskNN.jsonl
        os.makedirs(results_dir, exist_ok=True)
        self.result_path = os.path.join(results_dir, f"{task_id}.jsonl")
        # A:\logs\YYYY-MM-DD.jsonl（コピペ用に日付ファイルも残す）
        os.makedirs(logs_dir, exist_ok=True)
        today = datetime.now(JST).strftime("%Y-%m-%d")
        self.logs_path = os.path.join(logs_dir, f"{today}.jsonl")

    def log(self, kind: str, **payload) -> dict:
        """1行をログに書く。kind: turn / tool_call / tool_result / check / error など。"""
        entry = {
            "ts": datetime.now(JST).isoformat(timespec="milliseconds"),
            "model": self.model,
            "task_id": self.task_id,
            "kind": kind,
            **payload,
        }
        line = json.dumps(entry, ensure_ascii=False)
        for path in (self.result_path, self.logs_path):
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")
                f.flush()
        return entry

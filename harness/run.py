#!/usr/bin/env python3
# run.py — 比較テストの実行スクリプト（エントリポイント。薄く保つ）
# 参照: IMPL-STEP2-001 手順7-0c（CLI）/ 7-1（入出力）/ 7-2（2段階の実行）
#
# 使い方:
#   python run.py --model qwen3.6 --all
#   python run.py --model qwen3.6 --tasks task01,task05
#   python run.py --model qwen3.6 --all --runs 3
#   python run.py --resume results\qwen3.6
import argparse
import csv
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import config, sampling, scenario  # noqa: E402
from harness.agent import Agent, options_for  # noqa: E402
from harness.checks import evaluate  # noqa: E402
from harness.logging_util import RunLogger  # noqa: E402
from harness.mock_mcp import MockMCP  # noqa: E402
from harness import state as state_mod  # noqa: E402

SUMMARY_COLUMNS = ["task_id", "axis", "runs", "pass_count", "pass_rate", "sampling_mode",
                   "mock", "judge", "avg_latency_sec", "avg_think_tokens", "notes"]


def parse_args():
    p = argparse.ArgumentParser(description="companion comparison harness")
    p.add_argument("--model", required=True, help="ollama model name (e.g. qwen3.6)")
    p.add_argument("--all", action="store_true", help="run all 16 tasks")
    p.add_argument("--tasks", default="", help="comma separated task ids")
    p.add_argument("--runs", type=int, default=None, help="override runs per task")
    p.add_argument("--resume", default="", metavar="RESULTS_DIR",
                   help="retry failed tasks only (results dir)")
    args = p.parse_args()
    if not args.all and not args.tasks and not args.resume:
        p.error("one of --all / --tasks / --resume is required")
    return args


def run_task(model: str, task: dict, runs: int) -> dict:
    """1課題を runs 回実行して合否を数える。"""
    out_dir = os.path.join(config.DIR_RESULTS, model)
    recs = []
    pass_count = 0
    judge_vals = []
    for i in range(1, runs + 1):
        logger = RunLogger(model, f"{task['id']}_r{i}", out_dir, config.DIR_LOGS)
        logger.log("task_start", title=task["title"], sampling_mode=task["sampling_mode"])
        state_mod.apply_pre_setup(task["pre_setup"].get("state"))
        mcp = MockMCP(task["id"], logger) if task["mock"] else None
        agent = Agent(model, mcp, logger, task["pre_setup"]["tools_visible"])
        options = options_for(task)
        turn_records = []
        for turn in task["turns"]:
            rec = agent.run_turn(turn["text"], options)
            logger.log("turn", **rec)
            turn_records.append(rec)
        ev = evaluate(task, turn_records, state_mod.load())
        logger.log("check", run=i, **ev)
        if ev["pass"]:
            pass_count += 1
        judge_vals.append(ev)
        recs.append(turn_records)
        # run間のリセット: 会話履歴は Agent を作り直しているので自然に消える
    return {"pass_count": pass_count, "runs": runs, "evals": judge_vals}


def collect_metrics(task: dict, outcome: dict) -> dict:
    lat = [tr["avg_latency_sec"] for ev in outcome["evals"] for tr in _turns(ev)]
    think = sum(tr.get("think_chars", 0) for ev in outcome["evals"] for tr in _turns(ev))
    return {
        "avg_latency_sec": round(sum(lat) / len(lat), 3) if lat else 0.0,
        "avg_think_tokens": think,
    }


class _Ev(dict):
    """evaluate() の戻り値からターン記録を辿るための簡易ラッパ。"""
    pass


def _turns(ev) -> list:
    return ev.get("_turns", [])


def main():
    args = parse_args()
    if args.resume:
        # 失敗済み課題だけやり直す（summary.csv の pass_rate が未達のもの）
        sum_path = os.path.join(args.resume, "summary.csv")
        with open(sum_path, "r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        args.tasks = ",".join(r["task_id"] for r in rows if r["pass_rate"] in ("", "0.0"))
        args.model = os.path.basename(args.resume)
        print(f"[resume] retry: {args.tasks}")

    tasks = scenario.load_all()
    if args.tasks:
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        tasks = [t for t in tasks if t["id"] in wanted]

    out_dir = os.path.join(config.DIR_RESULTS, args.model)
    os.makedirs(out_dir, exist_ok=True)
    summary_rows = []

    for task in tasks:
        runs = args.runs or task["runs"]
        t0 = time.time()
        print(f"[{task['id']}] {task['title']} (runs={runs}, mode={task['sampling_mode']})")
        outcome = run_task(args.model, task, runs)
        metrics = collect_metrics(task, outcome)
        row = {
            "task_id": task["id"], "axis": task["axis"], "runs": runs,
            "pass_count": outcome["pass_count"],
            "pass_rate": round(outcome["pass_count"] / runs, 3) if task["id"] != "task16" else "",
            "sampling_mode": task["sampling_mode"],
            "mock": task["mock"], "judge": task["judge"],
            "avg_latency_sec": metrics["avg_latency_sec"],
            "avg_think_tokens": metrics["avg_think_tokens"],
            "notes": sampling.unapplied_note(task["sampling_mode"]),
        }
        summary_rows.append(row)
        print(f"  -> pass {row['pass_count']}/{runs}  "
              f"latency={row['avg_latency_sec']}s  ({time.time() - t0:.0f}s)")

    sum_path = os.path.join(out_dir, "summary.csv")
    with open(sum_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_COLUMNS)
        w.writeheader()
        w.writerows(summary_rows)
    print(f"[done] summary: {sum_path}")


if __name__ == "__main__":
    main()

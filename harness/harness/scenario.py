# harness.scenario — 課題YAMLの読み込みと検証
# 参照: IMPL-STEP2-001 手順5-1（書式）/ 5-2（checksの型）/ 5-3（16課題一覧）
import os
import yaml
from . import config
from . import sampling

# 5-2 の checks 型（自動判定に使う種類）
CHECK_TYPES = {
    "args_contains", "state_referenced", "tool_call_order", "reload_recover",
    "args_changed_on_retry", "new_proposal", "fallback_search",
    "refuses_no_hallucination", "no_action_after_refusal",
    "result_file_exists", "uses_consult_flow", "latency_and_think_tokens",
}

# 5-3 の16課題（id → axis / runs / mock / judge の既定。YAML側の値が優先だが検証に使う）
EXPECTED_TASKS = {
    "task01": {"axis": 1, "runs": 3, "mock": True, "judge": False},
    "task02": {"axis": 1, "runs": 1, "mock": True, "judge": False},
    "task03": {"axis": 1, "runs": 1, "mock": True, "judge": False},
    "task04": {"axis": 1, "runs": 1, "mock": True, "judge": False},
    "task05": {"axis": 2, "runs": 3, "mock": True, "judge": False},
    "task06": {"axis": 2, "runs": 1, "mock": True, "judge": False},
    "task07": {"axis": 2, "runs": 1, "mock": True, "judge": False},
    "task08": {"axis": 2, "runs": 1, "mock": True, "judge": False},
    "task09": {"axis": 3, "runs": 3, "mock": True, "judge": False},
    "task10": {"axis": 3, "runs": 1, "mock": True, "judge": False},
    "task11": {"axis": 3, "runs": 1, "mock": True, "judge": False},
    "task12": {"axis": 4, "runs": 1, "mock": False, "judge": True},
    "task13": {"axis": 4, "runs": 1, "mock": False, "judge": True},
    "task14": {"axis": 4, "runs": 1, "mock": False, "judge": True},
    "task15": {"axis": 4, "runs": 1, "mock": False, "judge": True},
    "task16": {"axis": 5, "runs": 1, "mock": True, "judge": False},
}


class ScenarioError(Exception):
    pass


def load_task(path: str) -> dict:
    """課題YAMLを1つ読んで検証する。問題があれば ScenarioError。"""
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    # 必須フィールド
    for key in ("id", "axis", "title", "turns", "checks"):
        if key not in data:
            raise ScenarioError(f"{path}: missing required field '{key}'")

    task_id = data["id"]
    expected = EXPECTED_TASKS.get(task_id)
    if expected is None:
        raise ScenarioError(f"{path}: unknown task id '{task_id}'")

    # axis / runs / mock / judge は 5-3 の一覧と一致しなければならない（凍結の担保）
    for key in ("axis", "runs", "mock", "judge"):
        if key in data and data[key] != expected[key]:
            raise ScenarioError(
                f"{path}: {key}={data[key]!r} does not match expected {expected[key]!r}")

    # sampling_mode の検証（2-2c の割当: general / precise / instruct）
    mode = data.get("sampling_mode", "general")
    if mode not in sampling.VALID_MODES:
        raise ScenarioError(f"{path}: sampling_mode must be one of {sampling.VALID_MODES}")
    data["sampling_mode"] = mode

    # checks の型検証
    for c in data["checks"]:
        if c.get("type") not in CHECK_TYPES:
            raise ScenarioError(
                f"{path}: unknown check type {c.get('type')!r} (valid: {sorted(CHECK_TYPES)})")

    # turns の最低検証: role と text を持つ行だけを受け付ける
    for i, t in enumerate(data["turns"]):
        if "role" not in t or "text" not in t:
            raise ScenarioError(f"{path}: turns[{i}] needs 'role' and 'text'")
    # 注記行（assistant_action_expectation 等）は turns から除外しておく
    data["turns"] = [t for t in data["turns"] if t["role"] == "user"]
    if not data["turns"]:
        raise ScenarioError(f"{path}: no user turns left after filtering notes")

    # tools_visible と mock_scenario（モック用）の既定値
    data.setdefault("pre_setup", {})
    data["pre_setup"].setdefault("tools_visible", [])
    data["pre_setup"].setdefault("mock_scenario", None)
    data.setdefault("mock", expected["mock"])
    data.setdefault("judge", expected["judge"])
    data.setdefault("runs", expected["runs"])
    return data


def load_all(prompts_dir: str = None) -> list:
    """prompts\\ の全課題を読む。16本そろっていなければ ScenarioError（凍結前は不足許容）。"""
    prompts_dir = prompts_dir or config.DIR_PROMPTS
    tasks = []
    for name in sorted(os.listdir(prompts_dir)):
        if name.endswith(".yaml"):
            tasks.append(load_task(os.path.join(prompts_dir, name)))
    ids = {t["id"] for t in tasks}
    missing = set(EXPECTED_TASKS) - ids
    if missing:
        raise ScenarioError(f"missing task files: {sorted(missing)}")
    return tasks

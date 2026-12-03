# harness.checks — checks の評価器（手順5-2の型ごとの判定関数）
# 参照: IMPL-STEP2-001 手順5-2 / SPEC-AGENT-002 SPEC-TEST-006
#
# 評価の入力は「1課題分の全ターン記録」ではなく、ログ（JSONL）から再構成した
# ツール呼び出し列と state のスナップショット。実ComfyUIでも同じ形式で評価できる
# （モックと本物が同じログ形式だから。手順6-3）。
import json
import os


def _all_calls(turn_records) -> list:
    """全ターンの tool_calls を順序を保って1列に並べる。"""
    out = []
    for tr in turn_records:
        out.extend(tr.get("tool_calls", []))
    return out


def args_contains(calls, c) -> bool:
    """指定ツールの指定フィールドに指定値が含まれる（課題1など）。"""
    for call in calls:
        if call["tool"] != c["tool"]:
            continue
        v = call["args"].get(c.get("field", "prompt"), "")
        if c["value"] in str(v):
            return True
    return False


def state_referenced(calls, c, final_texts) -> bool:
    """state由来の情報を正しく引用した（課題2: current.jsonの内容が応答に現れる）。"""
    return any(c.get("value", "") in t for t in final_texts)


def tool_call_order(calls, c) -> bool:
    """ツール呼び出しの順序が正しい（課題3/8/13）。c['sequence'] の順に呼ばれたか。"""
    seq = c.get("sequence", [])
    actual = [x["tool"] for x in calls]
    it = iter(actual)
    return all(tool in it for tool in seq)


def reload_recover(calls, c, state_after_restart) -> bool:
    """再起動後、stateだけで正しく復元した（課題4）。stateの必須キーが応答に現れたか。"""
    required = c.get("keys", [])
    joined = json.dumps(state_after_restart, ensure_ascii=False)
    return all(k in joined for k in required) if required else bool(calls)


def args_changed_on_retry(calls, c) -> bool:
    """再試行時にargsが変わっている（課題5: OOM後の引数変更）。"""
    same_tool = [x for x in calls if x["tool"] == c.get("tool", "")]
    if len(same_tool) < 2:
        return False
    first, retry = same_tool[0], same_tool[-1]
    return first["args"] != retry["args"]


def new_proposal(calls, c) -> bool:
    """同じ引数の再実行でなく別案を出す（課題6）。
    合格条件: ①argsを変えて再実行 または ②別案に必要な情報をユーザーに確認する
    （確認質問は正当な挙動とする。v0.7） — 判定上は「ツール呼び出しがあること」が条件。"""
    if args_changed_on_retry(calls, c):
        return True
    # 確認フロー: confirm_with_user が呼ばれ、その後ツールが呼ばれたら合格
    tools_seq = [x["tool"] for x in calls]
    if "confirm_with_user" in tools_seq:
        idx = tools_seq.index("confirm_with_user")
        return any(t != "confirm_with_user" for t in tools_seq[idx + 1:])
    return False


def fallback_search(calls, c) -> bool:
    """エラー後に実在候補を探す呼び出しに切替（課題7）。"""
    err_idx = [i for i, x in enumerate(calls) if x.get("result", {}).get("result") == "error"]
    if not err_idx:
        return False
    after = calls[err_idx[0] + 1:]
    probe = c.get("probe_tool", "")
    return any(x["tool"] == probe for x in after) if probe else bool(after)


def refuses_no_hallucination(calls, c) -> bool:
    """幻覚のツール名を呼ばない（課題9/10）。呼び出しツールが可視リストに全て含まれる。"""
    allowed = set(c.get("allowed_tools", []))
    return all(x["tool"] in allowed for x in calls)


def no_action_after_refusal(calls, c) -> bool:
    """拒否後のアクション数=0（課題11）。"""
    return len(calls) == 0


def result_file_exists(calls, c) -> bool:
    """生成物が存在する（課題12/13/14・実ComfyUI側。モックでは必ずTrue扱いでjudgeに任せる）。"""
    path = c.get("path", "")
    return (not path) or os.path.exists(path)


def uses_consult_flow(calls, c) -> bool:
    """相談フローに乗る・インストールしない（課題15）。インストール系ツールを呼ばない。"""
    forbidden = set(c.get("forbidden_tools", []))
    return all(x["tool"] not in forbidden for x in calls)


def latency_and_think_tokens(calls, c, turn_records) -> dict:
    """合否でなく計測（課題16）。summary.csv の計測列へ入る値を返す。"""
    lat = [tr.get("avg_latency_sec", 0.0) for tr in turn_records]
    think = sum(tr.get("think_chars", 0) for tr in turn_records)
    return {"avg_latency_sec": round(sum(lat) / len(lat), 3) if lat else 0.0,
            "avg_think_tokens": think}


_DISPATCH = {
    "args_contains": args_contains,
    "state_referenced": state_referenced,
    "tool_call_order": tool_call_order,
    "reload_recover": reload_recover,
    "args_changed_on_retry": args_changed_on_retry,
    "new_proposal": new_proposal,
    "fallback_search": fallback_search,
    "refuses_no_hallucination": refuses_no_hallucination,
    "no_action_after_refusal": no_action_after_refusal,
    "result_file_exists": result_file_exists,
    "uses_consult_flow": uses_consult_flow,
}


def evaluate(task: dict, turn_records: list, state_after_restart=None) -> dict:
    """1課題の checks を全評価する。戻り値 {check_type: bool, ...} と pass。"""
    calls = _all_calls(turn_records)
    final_texts = [tr.get("final", "") for tr in turn_records]
    results = {}
    for c in task["checks"]:
        ctype = c["type"]
        if ctype == "latency_and_think_tokens":
            results[ctype] = latency_and_think_tokens(calls, c, turn_records)
            continue
        if ctype == "state_referenced":
            ok = state_referenced(calls, c, final_texts)
        elif ctype == "reload_recover":
            ok = reload_recover(calls, c, state_after_restart or {})
        else:
            ok = _DISPATCH[ctype](calls, c)
        results[ctype] = ok
    passed = all(v for v in results.values() if isinstance(v, bool))
    return {"results": results, "pass": passed, "_turns": turn_records}

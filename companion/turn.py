"""turn.py - per-turn message order (SPEC-HEAD-003 / SPEC-LOG-001).

Order is fixed in code: one system message (system, profile, project),
then history, then the last user message with <now> (timectx), current.json and recent
failures prepended. Variable parts never come before fixed parts.
"""
from __future__ import annotations

import json
import re

THINK_RE = re.compile(r"<think>.*?</think>\s*", re.S)


def build_messages(system_prompt: str, profile_md: str, project_md: str,
                   history: list, current: dict, recent_failures: list,
                   user_text: str, now_block: str = "") -> list:
    fixed = (system_prompt
             + "\n\n<profile>\n" + profile_md + "\n</profile>"
             + "\n\n<project>\n" + (project_md or "(none)") + "\n</project>")
    variable = (now_block + "<current_json>\n" + json.dumps(current, ensure_ascii=False, sort_keys=True)
                + "\n</current_json>\n<recent_failures>\n"
                + json.dumps(recent_failures, ensure_ascii=False)
                + "\n</recent_failures>\n\n")
    msgs = [{"role": "system", "content": fixed}]
    msgs.extend(history)
    msgs.append({"role": "user", "content": variable + user_text})
    return msgs


def strip_thinking(msg: dict) -> dict:
    """Assistant message for history: no thinking field, no <think> block."""
    out = {"role": "assistant", "content": THINK_RE.sub("", msg.get("content") or "").strip()}
    if msg.get("tool_calls"):
        out["tool_calls"] = msg["tool_calls"]
    return out
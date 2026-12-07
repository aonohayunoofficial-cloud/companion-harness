"""gate.py - R1 minimal gate (SPEC-AGENT-002 v2.0 section 10).

Decides allow / approve / deny from the tool declaration and paths.yaml only.
It never runs tools and never writes files. The head persists state.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field

import yaml

LEVELS = {"L0": 0, "L1": 1, "L2": 2}
LEVEL_NAMES = {v: k for k, v in LEVELS.items()}
WRITE_CLASSES = set(LEVELS) | {"head_only", "read_only"}
OPS = {"read", "write", "delete"}
ESCALATE_AFTER = 3  # SPEC-SEC-030
ALWAYS_TOOLS = [  # SPEC-ARC-003 / SPEC-GATE-004
    {"name": "confirm_with_user", "level": "L0", "writes": [], "external": False, "path_args": {}},
    {"name": "cannot_do", "level": "L0", "writes": [], "external": False, "path_args": {}},
]


def args_hash(args: dict) -> str:
    s = json.dumps(args, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p))


class PathTable:
    """paths.yaml. Longest matching prefix wins (SPEC-GATE-002)."""

    def __init__(self, yaml_path: str):
        with open(yaml_path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        self.delete_min = d["rules"]["delete_min_level"]
        if self.delete_min not in LEVELS:
            raise ValueError("bad delete_min_level")
        self.entries = []
        for e in d["paths"]:
            if e["write"] not in WRITE_CLASSES:
                raise ValueError("bad write class: " + e["name"])
            raw = e["path"]
            self.entries.append({"name": e["name"], "path": _norm(raw),
                                 "is_dir": raw.endswith("\\"), "write": e["write"]})
        self.entries.sort(key=lambda x: len(x["path"]), reverse=True)

    def match(self, real_path: str):
        r = _norm(real_path)
        for e in self.entries:
            if e["is_dir"]:
                if r == e["path"] or r.startswith(e["path"] + os.sep):
                    return e
            elif r == e["path"]:
                return e
        return None


class FailureBook:
    """tool+args_hash blocks (SPEC-LOG-004) and per-tool failure streaks (SPEC-SEC-030)."""

    def __init__(self, data: dict | None = None):
        d = data or {}
        self.blocked = set(d.get("blocked", []))
        self.streaks = dict(d.get("streaks", {}))

    def record(self, tool: str, h: str, ok: bool) -> None:
        if ok:
            self.streaks[tool] = 0
        else:
            self.blocked.add(tool + "|" + h)
            self.streaks[tool] = self.streaks.get(tool, 0) + 1

    def is_blocked(self, tool: str, h: str) -> bool:
        return (tool + "|" + h) in self.blocked

    def streak(self, tool: str) -> int:
        return self.streaks.get(tool, 0)

    def to_dict(self) -> dict:
        return {"blocked": sorted(self.blocked), "streaks": dict(self.streaks)}


@dataclass
class Decision:
    verdict: str          # allow | approve | deny
    level: str | None
    reason: str
    tool: str
    args_hash: str
    targets: list = field(default_factory=list)
    escalated: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


class Gate:
    def __init__(self, table: PathTable, tools: list, failures: FailureBook | None = None):
        self.table = table
        self.tools = {t["name"]: t for t in ALWAYS_TOOLS}
        for t in tools:
            if t.get("level") not in LEVELS:
                raise ValueError("bad level: " + str(t.get("name")))
            for op in (t.get("path_args") or {}).values():
                if op not in OPS:
                    raise ValueError("bad op: " + str(t.get("name")))
            self.tools[t["name"]] = t
        self.failures = failures if failures is not None else FailureBook()

    def visible_tools(self, task_tools: list | None = None) -> list:
        names = [n for n in (task_tools or []) if n in self.tools]
        for t in ALWAYS_TOOLS:
            if t["name"] not in names:
                names.append(t["name"])
        return names

    def check(self, tool: str, args: dict, origin: str = "user", flags: dict | None = None) -> Decision:
        flags = flags or {}
        h = args_hash(args)

        def deny(reason, targets=None):
            return Decision("deny", None, reason, tool, h, list(targets or []))

        decl = self.tools.get(tool)
        if decl is None:
            return deny("unknown_tool")
        level = LEVELS[decl["level"]]
        targets = []
        # 1. resolve each path argument to its real path (SPEC-SEC-002)
        for arg, op in (decl.get("path_args") or {}).items():
            if arg not in args:
                return deny("missing_path_arg", targets)
            p = args[arg]
            if not isinstance(p, str) or not os.path.isabs(p):
                return deny("path_not_absolute", targets)
            try:
                real = os.path.realpath(p)
            except OSError:
                return deny("resolve_failed", targets)
            e = self.table.match(real)
            targets.append({"arg": arg, "op": op, "path": p, "real": real,
                            "entry": e["name"] if e else None})
            if e is None:
                return deny("outside_path_table", targets)
            if op == "read":
                continue
            if e["write"] == "read_only":
                return deny("read_only", targets)
            if e["write"] == "head_only":
                return deny("head_only", targets)
            if e["name"] not in (decl.get("writes") or []):
                return deny("undeclared_write_target", targets)
            level = max(level, LEVELS[e["write"]])
            if op == "delete":
                level = max(level, LEVELS[self.table.delete_min])
        # 2. unconditional deny entrances (SPEC-SEC-020 2-4; detection is R2+)
        if origin not in ("user", "head"):
            return deny("external_instruction", targets)
        if flags.get("requests_token"):
            return deny("token_request", targets)
        if flags.get("quarantine_flagged"):
            return deny("quarantine_flagged", targets)
        # 3. repeated failure (SPEC-LOG-004)
        if self.failures.is_blocked(tool, h):
            return deny("repeated_failure", targets)
        # 4-5. level and escalation (SPEC-SEC-030)
        escalated = False
        if level == 1 and self.failures.streak(tool) >= ESCALATE_AFTER:
            level, escalated = 2, True
        verdict = "allow" if level == 0 else "approve"
        return Decision(verdict, LEVEL_NAMES[level], "ok", tool, h, targets, escalated)
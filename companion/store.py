"""store.py - state files, JSONL log, approvals (SPEC-AGENT-002 v2.0 sections 9-10).

Only the head uses this module. Tools never write state.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta


def now_local() -> datetime:
    return datetime.now().astimezone()


def read_json(path: str, default):
    """Missing file -> default. Broken JSON -> raise (never silently overwrite)."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def atomic_write_json(path: str, obj) -> None:
    """Serialize first, write a temp file, then os.replace (SPEC-STATE-001)."""
    data = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    tmp = "%s.tmp-%d" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


class JsonlLog:
    """LOGS/YYYY-MM-DD.jsonl, append only (SPEC-LOG-002 / SPEC-LOG-101)."""

    def __init__(self, log_dir: str, clock=now_local):
        self.dir = log_dir
        self.clock = clock

    def path_for(self, t: datetime) -> str:
        return os.path.join(self.dir, t.strftime("%Y-%m-%d") + ".jsonl")

    def append(self, event: dict) -> dict:
        t = self.clock()
        rec = {"ts": t.isoformat(timespec="seconds")}
        rec.update(event)
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
        with open(self.path_for(t), "a", encoding="utf-8", newline="\n") as f:
            f.write(line)
        return rec


class CurrentState:
    """current.json (SPEC-LOG-003)."""

    def __init__(self, state_dir: str):
        self.path = os.path.join(state_dir, "current.json")

    def read(self) -> dict:
        return read_json(self.path, {})

    def write(self, obj: dict) -> None:
        atomic_write_json(self.path, obj)


class Approvals:
    """approvals.json. Survives restart (SPEC-SEC-030). Timeout applies to L1 only."""

    def __init__(self, path: str, timeout_s: int, clock=now_local):
        self.path = path
        self.timeout_s = timeout_s
        self.clock = clock
        self.pending = read_json(path, {"pending": {}}).get("pending", {})

    def _save(self) -> None:
        atomic_write_json(self.path, {"version": 1, "pending": self.pending})

    def add(self, decision, args: dict, steps: list | None = None, card: dict | None = None) -> str:
        now = self.clock()
        aid = uuid.uuid4().hex[:8]
        expires = None
        if decision.level == "L1":
            expires = (now + timedelta(seconds=self.timeout_s)).isoformat(timespec="seconds")
        self.pending[aid] = {
            "id": aid, "tool": decision.tool, "args": args, "args_hash": decision.args_hash,
            "level": decision.level, "escalated": decision.escalated, "steps": steps or [],
            "created": now.isoformat(timespec="seconds"), "expires": expires,
        }
        if card is not None:  # R2c-3c-2: the name card (for the screen only)
            self.pending[aid]["card"] = card
        self._save()
        return aid

    def extend(self, aid: str):
        """R2c-3c-2: restart the L1 timeout once (free-name button). Card approvals only."""
        self.expire()
        rec = self.pending.get(aid)
        if rec is None or rec["level"] != "L1" or rec.get("extended") or not rec.get("card"):
            return None
        rec["expires"] = (self.clock() + timedelta(seconds=self.timeout_s)).isoformat(timespec="seconds")
        rec["extended"] = True
        self._save()
        return rec

    def expire(self) -> list:
        now = self.clock()
        out = []
        for aid, rec in list(self.pending.items()):
            if rec["expires"] and datetime.fromisoformat(rec["expires"]) <= now:
                rec = self.pending.pop(aid)
                rec["result"] = "timeout"
                out.append(rec)
        if out:
            self._save()
        return out

    def resolve(self, aid: str, approved: bool):
        self.expire()
        rec = self.pending.pop(aid, None)
        if rec is None:
            return None
        rec["result"] = "approved" if approved else "rejected"
        self._save()
        return rec
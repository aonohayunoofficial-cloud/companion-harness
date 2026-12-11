"""timectx.py - current time and elapsed time for the LLM (2026-12-11).

Fixed processing only (SPEC-ARC-001): no network, no files. The head puts the
block at the head of the last user message (variable part, SPEC-LOG-001).
Japanese words are written as \\u escapes so this file stays ASCII.
"""
from __future__ import annotations

from datetime import datetime

WEEKDAYS = "\u6708\u706b\u6c34\u6728\u91d1\u571f\u65e5"  # Mon..Sun
TODAY = "\u4eca\u65e5"
YESTERDAY = "\u6628\u65e5"
L, R, SEP = "\uff08", "\uff09", "\u3001"
NOW_L = "\u4eca: "
PREV_L = "\u524d\u306e\u4f1a\u8a71: "
LAST_REC = " \u306e\u6700\u5f8c\u306e\u8a18\u9332: "
WITHIN_1M = "1\u5206\u4ee5\u5185"
MINS = "%d\u5206\u524d"
ABOUT_H = "\u7d04%d\u6642\u9593\u524d"
DAYS = "%d\u65e5\u524d"


def _aware(now: datetime) -> datetime:
    return now if now.tzinfo is not None else now.astimezone()


def parse_past(value, now: datetime):
    """Aware datetime in now's zone, or None (not a string, unreadable, no zone, in the future)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.fromisoformat(value)
    except ValueError:
        return None
    if t.tzinfo is None:
        return None
    now = _aware(now)
    t = t.astimezone(now.tzinfo)
    if t > now:
        return None
    return t


def describe(value, now: datetime):
    """'YYYY-MM-DD HH:MM (label, elapsed)' or None. Label is today / yesterday by calendar date."""
    now = _aware(now)
    t = parse_past(value, now)
    if t is None:
        return None
    sec = int((now - t).total_seconds())
    if sec < 60:
        elapsed = WITHIN_1M
    elif sec < 3600:
        elapsed = MINS % (sec // 60)
    elif sec < 48 * 3600:
        elapsed = ABOUT_H % ((sec + 1800) // 3600)
    else:
        elapsed = DAYS % (sec // 86400)
    d = (now.date() - t.date()).days
    label = TODAY if d == 0 else YESTERDAY if d == 1 else ""
    return t.strftime("%Y-%m-%d %H:%M") + L + (label + SEP if label else "") + elapsed + R


def now_block(now: datetime, state: dict, prev_user_at=None) -> str:
    """<now> block: current time, previous user message, newest *_at of each top-level record."""
    now = _aware(now)
    lines = [NOW_L + now.strftime("%Y-%m-%d %H:%M") + L + WEEKDAYS[now.weekday()] + R]
    prev = describe(prev_user_at, now)
    if prev:
        lines.append(PREV_L + prev)
    for key in sorted(state or {}):
        rec = state[key]
        if not isinstance(rec, dict):
            continue
        best = None
        for k, v in rec.items():
            if not (isinstance(k, str) and k.endswith("_at")):
                continue
            t = parse_past(v, now)
            if t is not None and (best is None or t > best[0]):
                best = (t, v)
        if best is not None:
            lines.append(str(key) + LAST_REC + describe(best[1], now))
    return "<now>\n" + "\n".join(lines) + "\n</now>\n"

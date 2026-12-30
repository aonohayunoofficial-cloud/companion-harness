"""gpuwatch.py - finds programs the companion must yield the GPU to (TASK-31).

Read only: it never stops or changes another program. Programs of another Windows user show
their name, parent and GPU use, but not their path, so nothing here depends on the path of
a game.
"""
from __future__ import annotations

import collections
import ctypes
import re
import time
from ctypes import wintypes as wt

Row = collections.namedtuple("Row", "pid exe load mb mine")
PID = re.compile(r"pid_(\d+)_")
PDH_MORE_DATA = 0x800007D2


def _lower(names) -> set:
    return {str(n).lower() for n in names or ()}


def from_launcher(pid: int, procs: dict, launchers: set) -> bool:
    """True when a game launcher started this process, directly or through others."""
    seen = set()
    while pid in procs and pid not in seen:
        seen.add(pid)
        pid = procs[pid][1]
        if pid in procs and procs[pid][0].lower() in launchers:
            return True
    return False


def find(rows, procs: dict, cfg: dict, active=(), known=None) -> dict:
    """{exe: "named" | "game" | "heavy"}. procs is {pid: (exe, parent pid)}.
    active = programs already yielded to; they count until they fall below the calm lines,
    so a short quiet moment (a loading screen) is not taken as the end.
    known = {pid: exe} kept by the caller. A game stays a game after its starter ends."""
    known = {} if known is None else known
    for pid in [p for p, e in known.items() if p not in procs or procs[p][0].lower() != e]:
        del known[pid]  # closed, or Windows gave the number to another program
    ignore, own = _lower(cfg["ignore"]), _lower(cfg["own"])
    named, launchers = _lower(cfg["named"]), _lower(cfg["launchers"])
    out = {}
    for exe, _ in procs.values():  # OBS counts as soon as it is open, even while it is idle
        if exe.lower() in named:
            out[exe.lower()] = "named"
    for r in rows:
        exe = r.exe.lower()
        if exe in ignore or exe in launchers or exe in out or (r.mine and exe in own):
            continue
        if from_launcher(r.pid, procs, launchers):
            known[r.pid] = exe
        if r.pid in known and (r.load >= cfg["game_load"] or r.mb >= cfg["game_mb"]):
            out[exe] = "game"
            continue
        line = "calm" if exe in active else "heavy"
        if r.load >= cfg[line + "_load"] or r.mb >= cfg[line + "_mb"]:
            out[exe] = "heavy"
    return out


def mode_of(active: dict) -> str:
    """"stream" | "rest" | "agent" for Judge.active. During a game or OBS the user may be
    streaming, so the companion stays awake to help; it rests only for other heavy work."""
    if any(why in ("game", "named") for why in active.values()):
        return "stream"
    return "rest" if active else "agent"


class Judge:
    """Turns findings into "yield" (once) and "calm" (once, after calm_s quiet seconds)."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.streak = {}
        self.active = {}
        self.quiet_since = None

    def feed(self, now: float, found: dict):
        self.streak = {e: self.streak.get(e, 0) + 1 for e in found}
        sure = {e: w for e, w in found.items()
                if self.streak[e] >= self.cfg["heavy_count" if w == "heavy" else "game_count"]}
        if not self.active:
            if not sure:
                return None
            self.active = sure
            self.quiet_since = None
            return "yield"
        self.active.update(sure)
        if any(e in self.active for e in found):
            self.quiet_since = None
            return None
        if self.quiet_since is None:
            self.quiet_since = now
        if now - self.quiet_since < self.cfg["calm_s"]:
            return None
        self.active = {}
        self.quiet_since = None
        return "calm"


# ---- Windows part
class _Item(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar_p), ("status", wt.DWORD), ("value", ctypes.c_double)]


class _Entry(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD),
                ("heap", ctypes.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD),
                ("parent", wt.DWORD), ("pri", ctypes.c_long), ("flags", wt.DWORD),
                ("exe", ctypes.c_wchar * 260)]


class Reader:
    """read() -> (rows, procs). Takes about one second, so call it from its own thread."""

    def __init__(self):
        vp, dw = ctypes.c_void_p, wt.DWORD
        self.pdh = pdh = ctypes.WinDLL("pdh")
        self.k32 = k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        pdh.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(vp)]
        pdh.PdhAddEnglishCounterW.argtypes = [vp, ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(vp)]
        pdh.PdhCollectQueryData.argtypes = [vp]
        pdh.PdhCloseQuery.argtypes = [vp]
        pdh.PdhGetFormattedCounterArrayW.argtypes = [vp, dw, ctypes.POINTER(dw), ctypes.POINTER(dw), vp]
        k32.CreateToolhelp32Snapshot.argtypes = [dw, dw]
        k32.CreateToolhelp32Snapshot.restype = vp
        k32.Process32FirstW.argtypes = [vp, ctypes.POINTER(_Entry)]
        k32.Process32NextW.argtypes = [vp, ctypes.POINTER(_Entry)]
        k32.CloseHandle.argtypes = [vp]
        k32.OpenProcess.argtypes = [dw, wt.BOOL, dw]
        k32.OpenProcess.restype = vp

    @staticmethod
    def _check(code: int) -> None:
        if code & 0xFFFFFFFF:
            raise OSError("pdh 0x%08X" % (code & 0xFFFFFFFF))

    def _values(self, counter) -> list:
        size, count = wt.DWORD(0), wt.DWORD(0)
        get = self.pdh.PdhGetFormattedCounterArrayW
        fmt = 0x200 | 0x8000  # double, not capped at 100
        code = get(counter, fmt, ctypes.byref(size), ctypes.byref(count), None)
        if code & 0xFFFFFFFF != PDH_MORE_DATA:
            self._check(code)
            return []
        size.value += 65536  # a program may start between the two calls
        buf = ctypes.create_string_buffer(size.value)
        self._check(get(counter, fmt, ctypes.byref(size), ctypes.byref(count), buf))
        items = ctypes.cast(buf, ctypes.POINTER(_Item))
        return [(items[i].name, items[i].value) for i in range(count.value) if items[i].status in (0, 1)]

    def _use(self) -> tuple:
        vp = ctypes.c_void_p
        query, use, mem = vp(), vp(), vp()
        self._check(self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)))
        try:
            for path, c in ((r"\GPU Engine(*)\Utilization Percentage", use),
                            (r"\GPU Process Memory(*)\Dedicated Usage", mem)):
                self._check(self.pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(c)))
            self._check(self.pdh.PdhCollectQueryData(query))
            time.sleep(1)
            self._check(self.pdh.PdhCollectQueryData(query))
            load, mb = collections.defaultdict(float), collections.defaultdict(float)
            for name, v in self._values(use):
                m = PID.match(name)
                if m:  # the busiest engine, so 3D and video encoding are not added up
                    load[int(m[1])] = max(load[int(m[1])], v)
            for name, v in self._values(mem):
                m = PID.match(name)
                if m:
                    mb[int(m[1])] += v / 1048576
            return load, mb
        finally:
            self.pdh.PdhCloseQuery(query)

    def processes(self) -> dict:
        snap = self.k32.CreateToolhelp32Snapshot(2, 0)
        if snap in (None, ctypes.c_void_p(-1).value):
            raise OSError("process list")
        try:
            e = _Entry()
            e.size = ctypes.sizeof(_Entry)
            out = {}
            ok = self.k32.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                out[e.pid] = (e.exe, e.parent)
                ok = self.k32.Process32NextW(snap, ctypes.byref(e))
            return out
        finally:
            self.k32.CloseHandle(snap)

    def _mine(self, pid: int) -> bool:
        """Windows lets us open our own user's programs, not those of the other user."""
        h = self.k32.OpenProcess(0x1000, False, pid)
        if h:
            self.k32.CloseHandle(h)
        return bool(h)

    def read(self) -> tuple:
        load, mb = self._use()
        procs = self.processes()
        rows = [Row(p, procs[p][0], load.get(p, 0.0), mb.get(p, 0.0), self._mine(p))
                for p in set(load) | set(mb)
                if p in procs and (load.get(p, 0) >= 1 or mb.get(p, 0) >= 50)]
        return rows, procs
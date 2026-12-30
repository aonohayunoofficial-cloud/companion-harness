"""keybox.py - TASK-32: one secret key in a file that only this Windows user can decrypt.

Intent: the key is typed on the settings screen. It never goes to the LLM, the log, the state
file or back to the screen; callers get only a result word.
"""
from __future__ import annotations

import ctypes
import os
import re
from ctypes import wintypes as wt
from urllib.parse import urlsplit

import net_fetch

KEY = re.compile(r"[A-Za-z0-9._-]{20,200}")
HOST = "www.googleapis.com"
CHECK_URL = "https://" + HOST + "/youtube/v3/i18nLanguages?part=snippet&key="


class _Blob(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _crypt(name: str, data: bytes) -> bytes:
    """Windows data protection (DPAPI) of the current user. OSError when it fails."""
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    fn = getattr(crypt32, name)
    blob, vp = ctypes.POINTER(_Blob), ctypes.c_void_p
    fn.argtypes = [blob, vp, blob, vp, vp, wt.DWORD, blob]
    fn.restype = wt.BOOL
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):  # 1 = no dialogs
        raise OSError("dpapi %d" % ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(out.data)


def saved(path: str) -> bool:
    return os.path.isfile(path)


def save(path: str, key) -> bool:
    """False when the text cannot be a key."""
    key = key.strip() if isinstance(key, str) else ""
    if not KEY.fullmatch(key):
        return False
    data = _crypt("CryptProtectData", key.encode("ascii"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return True


def load(path: str) -> str:
    with open(path, "rb") as f:
        return _crypt("CryptUnprotectData", f.read()).decode("ascii")


def remove(path: str) -> None:
    if os.path.isfile(path):
        os.remove(path)


def why(e) -> str:
    """A FetchError from YouTube as a word for the screen."""
    if e.status in (400, 401):
        return "bad_key"
    return "refused" if e.status in (403, 429) else "no_connection"


def check(key: str) -> str:
    """Ask YouTube for a small fixed list. Only a result word comes back."""
    try:
        net_fetch.fetch(CHECK_URL + key, host_ok=lambda u: urlsplit(u).hostname == HOST,
                        accept=("application/json",), max_bytes=1 << 20, timeout=10,
                        total_timeout=20, max_redirects=0)
    except net_fetch.FetchError as e:
        return why(e)
    return "connected"

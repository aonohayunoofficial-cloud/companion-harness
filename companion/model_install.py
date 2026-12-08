"""model_install.py - puts a checked model from B:\\quarantine\\ into the models folder (SPEC-GATE-006).

Checked 2026-12-08 (learn.microsoft.com MoveFileExA):
- A move to another volume is done as copy + delete, not in one step,
  and the security settings are not carried over. B:\\ -> A:\\ is such a move.
So this module copies by itself:
1. read the quarantine file once, write "<dest>\\.<name>.part" while hashing
2. byte count and sha256 must equal the values known before download,
   and the .part file must pass model_verify.check_safetensors
3. os.rename inside the same folder (one step; on Windows it refuses
   to overwrite an existing file)
4. the FINAL file is checked again (size, sha256, header). If it differs,
   it is taken out again and the call fails.
- The file name never comes from outside: only SAFE_NAME is accepted.
- No link (reparse point) anywhere on the source or destination path.
- Disk: refuse above 90 % used after copy, warn above 80 % (SPEC-CAP-001).
- The quarantine file is left in place (deleting is a separate L1 step).
- Errors carry only a reason word.
"""
import hashlib
import os
import re
import shutil
import stat
import unicodedata

import model_verify as mv

SAFE_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,99}\.safetensors")
CHUNK = 1 << 20
MAX_USED = 0.90
WARN_USED = 0.80
RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])")
BASE_TAG = {"SDXL 1.0": "sdxl", "Pony": "pony", "Illustrious": "illustrious"}


class InstallError(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def _is_link(path):
    st = os.lstat(path)
    attrs = getattr(st, "st_file_attributes", 0)
    return stat.S_ISLNK(st.st_mode) or bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _chain_has_link(path):
    p = os.path.abspath(path)
    while True:
        if _is_link(p):
            return True
        parent = os.path.dirname(p)
        if parent == p:
            return False
        p = parent


def name_ok(name):
    """ASCII lowercase names only. Windows reserved device names
    (CON, PRN, AUX, NUL, COM0-9, LPT0-9, also with an extension) are refused
    (learn.microsoft.com naming-a-file, checked 2026-12-08)."""
    if not isinstance(name, str) or not SAFE_NAME.fullmatch(name) or ".." in name:
        return False
    return not RESERVED.fullmatch(name.split(".")[0])


def propose_name(display_name, base, version_id):
    """Fixed processing (not the LLM) proposes a readable file name.
    It is built from outside text, so it is shown on the card only;
    the LLM may see it only after the user approved it."""
    if type(version_id) is not int or version_id <= 0:
        raise InstallError("bad_version_id")
    tag = BASE_TAG.get(base, "other") if isinstance(base, str) else "other"
    s = unicodedata.normalize("NFKC", display_name) if isinstance(display_name, str) else ""
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40].strip("-")
    name = "%s_%s_v%d.safetensors" % (tag, s or "model", version_id)
    if not name_ok(name):
        raise InstallError("bad_name")
    return name


def _remove_quiet(p):
    try:
        if os.path.lexists(p):
            os.remove(p)
    except OSError:
        pass


def install(src, dest_dir, name, expected_sha256, expected_size, *,
            disk_usage=shutil.disk_usage, _after_check=None):
    if not name_ok(name):
        raise InstallError("bad_name")
    if type(expected_size) is not int or expected_size <= 0:
        raise InstallError("bad_expected_size")
    exp = expected_sha256.strip().lower() if isinstance(expected_sha256, str) else ""
    if not mv.HEX64.fullmatch(exp):
        raise InstallError("bad_expected_hash")
    try:
        if not os.path.isdir(dest_dir) or _chain_has_link(dest_dir):
            raise InstallError("bad_dest_dir")
        if not os.path.isfile(src) or _chain_has_link(src):
            raise InstallError("bad_source")
        final = os.path.join(dest_dir, name)
        tmp = os.path.join(dest_dir, "." + name + ".part")
        if os.path.lexists(final):
            raise InstallError("already_exists")
        if os.path.lexists(tmp):
            raise InstallError("temp_exists")
        if os.path.getsize(src) != expected_size:
            raise InstallError("size_mismatch")
        du = disk_usage(dest_dir)
    except OSError:
        raise InstallError("bad_path") from None
    after = (du.used + expected_size) / du.total
    if after > MAX_USED:
        raise InstallError("disk_full")
    h = hashlib.sha256()
    n = 0
    try:
        with open(src, "rb") as fi, open(tmp, "xb") as fo:
            while True:
                b = fi.read(CHUNK)
                if not b:
                    break
                n += len(b)
                if n > expected_size:
                    raise InstallError("size_mismatch")
                h.update(b)
                fo.write(b)
            fo.flush()
            os.fsync(fo.fileno())
        if n != expected_size:
            raise InstallError("size_mismatch")
        if h.hexdigest() != exp:
            raise InstallError("hash_mismatch")
        try:
            summary = mv.check_safetensors(tmp)
        except mv.VerifyError as e:
            raise InstallError("verify_" + e.reason) from None
        if _after_check is not None:
            _after_check(tmp)
        os.rename(tmp, final)
    except InstallError:
        _remove_quiet(tmp)
        raise
    except OSError:
        _remove_quiet(tmp)
        raise InstallError("io_error") from None
    try:
        ok = os.path.getsize(final) == expected_size and mv.sha256_file(final) == exp
        if ok:
            mv.check_safetensors(final)
    except (OSError, mv.VerifyError):
        ok = False
    if not ok:
        bad = os.path.join(dest_dir, "." + name + ".bad")
        try:
            os.rename(final, bad)
            _remove_quiet(bad)
        except OSError:
            pass
        raise InstallError("changed_after_check")
    return {"path": final, "bytes": n, "tensors": summary["tensors"],
            "dtypes": summary["dtypes"], "warn": after > WARN_USED}
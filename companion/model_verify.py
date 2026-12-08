"""model_verify.py - checks a downloaded file before it leaves B:\\quarantine\\ (SPEC-GATE-006).

Format (huggingface/safetensors README and docs metadata_parsing, checked 2026-12-08):
- first 8 bytes: header length N, little-endian unsigned 64-bit
- next N bytes: UTF-8 JSON object starting with "{" (trailing spaces allowed)
- data_offsets are relative to the start of the data part
- the data part must be fully covered: no holes, no overlap
- header limit 100 MB
Stricter than the official loader on purpose:
- duplicate keys, NaN/Infinity, unknown dtypes, extra entry keys -> reject
- the last data_offsets end must equal the file end
Nothing read from the file (names, __metadata__) is returned or put in errors.
Only counts and reason words leave this module. No network, no file moves.
"""
import hashlib
import json
import os
import re

MAX_HEADER = 100_000_000
MAX_TENSORS = 200_000
MAX_NAME = 1024
MAX_DIMS = 64
DTYPE_SIZE = {
    "BOOL": 1, "U8": 1, "I8": 1, "F8_E5M2": 1, "F8_E4M3": 1,
    "I16": 2, "U16": 2, "F16": 2, "BF16": 2,
    "I32": 4, "U32": 4, "F32": 4,
    "I64": 8, "U64": 8, "F64": 8,
}
HEX64 = re.compile(r"[0-9a-f]{64}")


class VerifyError(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def _no_dup(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise VerifyError("duplicate_key")
        d[k] = v
    return d


def _no_const(_):
    raise VerifyError("bad_number")


def _is_int(x):
    return type(x) is int


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_matches(path, expected):
    if not isinstance(expected, str):
        raise VerifyError("bad_expected_hash")
    exp = expected.strip().lower()
    if not HEX64.fullmatch(exp):
        raise VerifyError("bad_expected_hash")
    return sha256_file(path) == exp


def check_safetensors(path):
    size = os.path.getsize(path)
    if size < 8:
        raise VerifyError("too_small")
    with open(path, "rb") as f:
        n = int.from_bytes(f.read(8), "little", signed=False)
        if n < 2 or n > MAX_HEADER:
            raise VerifyError("header_size")
        if 8 + n > size:
            raise VerifyError("header_past_end")
        raw = f.read(n)
    if len(raw) != n:
        raise VerifyError("header_past_end")
    raw = raw.rstrip(b" ")
    if not raw.startswith(b"{"):
        raise VerifyError("header_not_object")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise VerifyError("header_not_utf8") from None
    try:
        head = json.loads(text, object_pairs_hook=_no_dup, parse_constant=_no_const)
    except VerifyError:
        raise
    except (ValueError, RecursionError):
        raise VerifyError("header_not_json") from None
    if not isinstance(head, dict):
        raise VerifyError("header_not_object")
    data_len = size - 8 - n
    spans = []
    dtypes = {}
    for name, info in head.items():
        if name == "__metadata__":
            if not isinstance(info, dict) or not all(isinstance(v, str) for v in info.values()):
                raise VerifyError("bad_metadata")
            continue
        if not name or len(name) > MAX_NAME:
            raise VerifyError("bad_name")
        if not isinstance(info, dict) or set(info) != {"dtype", "shape", "data_offsets"}:
            raise VerifyError("bad_entry")
        dt = info["dtype"]
        if not isinstance(dt, str) or dt not in DTYPE_SIZE:
            raise VerifyError("bad_dtype")
        shape = info["shape"]
        if not isinstance(shape, list) or len(shape) > MAX_DIMS or not all(_is_int(d) and d >= 0 for d in shape):
            raise VerifyError("bad_shape")
        off = info["data_offsets"]
        if not isinstance(off, list) or len(off) != 2 or not all(_is_int(x) for x in off):
            raise VerifyError("bad_offsets")
        b, e = off
        if b < 0 or e < b or e > data_len:
            raise VerifyError("offsets_out_of_range")
        count = 1
        if 0 not in shape:
            for d in shape:
                count *= d
                if count > data_len:
                    raise VerifyError("size_mismatch")
        else:
            count = 0
        if count * DTYPE_SIZE[dt] != e - b:
            raise VerifyError("size_mismatch")
        spans.append((b, e))
        dtypes[dt] = dtypes.get(dt, 0) + 1
        if len(spans) > MAX_TENSORS:
            raise VerifyError("too_many_tensors")
    if not spans:
        raise VerifyError("no_tensors")
    spans.sort()
    pos = 0
    for b, e in spans:
        if b != pos:
            raise VerifyError("gap_or_overlap")
        pos = e
    if pos != data_len:
        raise VerifyError("data_end_mismatch")
    return {"tensors": len(spans), "dtypes": dict(sorted(dtypes.items())),
            "header_bytes": n, "data_bytes": data_len}
"""inventory.py - A:\\inventory.json, written by the head only (R2c-3c-3, DESIGN D5).

The file was one object (the init record of 2026-12-02). The first append turns it into
a list [init record, new record, ...] (12-09, plan X). Before that, the original bytes are
copied to <backup_root>\\<yyyyMMdd-HHmm>\\inventory.json and the copy is checked by sha256.
Broken JSON is never overwritten. Records hold our words and numbers only
(no model names or other text from outside).
"""
import hashlib
import json
import os

from store import atomic_write_json

BASES = ("SDXL 1.0", "Pony", "Illustrious", "NoobAI")


class InventoryError(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def model_entry(dl, path, today):
    meta = dl.get("meta") if isinstance(dl.get("meta"), dict) else {}
    base = meta.get("base")
    vid = dl.get("version_id")
    return {"date": today, "type": "model", "item": dl.get("name"),
            "source": "civitai:%d" % vid if type(vid) is int else "civitai",
            "hash": dl.get("sha256"), "size_bytes": dl.get("bytes"),
            "note": "comfy checkpoint, approved twice",
            "base": base if base in BASES else "other",
            "commercial": meta.get("commercial") is True,
            "credit_required": meta.get("credit_required") is not False,
            "modify_ok": meta.get("modify_ok") is True,
            "path": path}


def append(path, entry, backup_root, stamp):
    """Append one record. Returns the number of records. Errors carry a reason word only."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raw = None
    except OSError:
        raise InventoryError("read_failed") from None
    if raw is None:
        items = []
    else:
        try:
            obj = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError):
            raise InventoryError("broken") from None
        if isinstance(obj, list):
            items = obj
        elif isinstance(obj, dict):
            if not backup_root:
                raise InventoryError("no_backup_dir")
            bdir = os.path.join(backup_root, stamp)
            bpath = os.path.join(bdir, "inventory.json")
            try:
                os.makedirs(bdir, exist_ok=True)
                with open(bpath, "xb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                with open(bpath, "rb") as f:
                    copy = f.read()
            except FileExistsError:
                raise InventoryError("backup_exists") from None
            except OSError:
                raise InventoryError("backup_failed") from None
            if hashlib.sha256(copy).digest() != hashlib.sha256(raw).digest():
                raise InventoryError("backup_mismatch")
            items = [obj]
        else:
            raise InventoryError("bad_shape")
    items.append(entry)
    try:
        atomic_write_json(path, items)
    except OSError:
        raise InventoryError("write_failed") from None
    return len(items)
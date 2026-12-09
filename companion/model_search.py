"""model_search.py - build what the LLM and the screen see from model-site JSON.

SPEC-GATE-006 (SPEC-AGENT-002 v2.1 section 10). No network and no file access here.
The head fetches JSON with fixed code and passes the parsed object in.
Only known fields are picked; anything unknown is dropped.

Output:
  llm       : list of dicts with fixed keys. Numbers, booleans and our own words only.
  cards     : name and preview image URLs for the screen. Never sent to the LLM.
  downloads : what comfy_download_model needs. Never sent to the LLM.
"""
import re
from urllib.parse import urlsplit, urlunsplit

IMAGE_LEVELS = (1, 2, 4, 8, 16)  # single levels seen on images (probe r2c2a, 2026-12-08)
BLOCKED_BIT = 32                 # seen only in model nsfwLevel (60, 61). Such models are dropped.
SDXL_FAMILY = ("SDXL 1.0", "Pony", "Illustrious", "NoobAI")
LLM_KEYS = ("id", "base", "commercial", "credit_required", "modify_ok",
            "size_gb", "downloads", "thumbs_up")
EXACT_HOSTS = ("civitai.com", "image.civitai.com", "huggingface.co")
PATTERN_HOSTS = (
    re.compile(r"civitai-delivery-worker-prod\.[0-9a-f]{32}\.r2\.cloudflarestorage\.com"),
    re.compile(r"(?:[a-z0-9-]+\.)+cdn\.hf\.co"),
)
MAX_IMAGES = 3
PREVIEW_WIDTH = 320
NO_NAME = "(no name)"

_SHA256 = re.compile(r"[0-9A-Fa-f]{64}")
_SAFE_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.safetensors")
_CTRL = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
_SIZE_SEG = re.compile(r"/(?:original=true|width=\d+)/")


def host_allowed(url):
    """True only for https on port 443 to a host in the fixed list."""
    if not isinstance(url, str) or not url:
        return False
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError:
        return False
    if p.scheme != "https" or p.username or p.password or port not in (None, 443):
        return False
    host = (p.hostname or "").lower()
    if host in EXACT_HOSTS:
        return True
    return any(rx.fullmatch(host) for rx in PATTERN_HOSTS)


def preview_url(url):
    """Rewrite an image.civitai.com URL to the width=320 version. None if not usable."""
    if not host_allowed(url):
        return None
    p = urlsplit(url)
    if (p.hostname or "").lower() != "image.civitai.com" or p.query or p.fragment:
        return None
    path, n = _SIZE_SEG.subn("/width=%d/" % PREVIEW_WIDTH, p.path, count=1)
    if n != 1:
        return None
    return urlunsplit(("https", "image.civitai.com", path, "", ""))


def _is_int(v):
    return type(v) is int


def _count(v):
    return v if _is_int(v) and v >= 0 else None


def _commercial(v):
    if isinstance(v, str):
        kinds = [x.strip() for x in v.strip().strip("{}").split(",")]
    elif isinstance(v, list):
        kinds = [x for x in v if isinstance(x, str)]
    else:
        return False
    return "Image" in kinds


def _card_name(v):
    if not isinstance(v, str):
        return NO_NAME
    s = _CTRL.sub("", v).strip()[:80]
    return s or NO_NAME


def _pick_images(images, max_level):
    out = []
    if not isinstance(images, list):
        return out
    for img in images:
        if len(out) >= MAX_IMAGES:
            break
        if not isinstance(img, dict) or img.get("type") != "image":
            continue
        lv = img.get("nsfwLevel")
        if not _is_int(lv) or lv not in IMAGE_LEVELS:
            continue
        if max_level is not None and lv > max_level:
            continue
        if img.get("minor") is not False or img.get("poi") is not False:
            continue
        u = preview_url(img.get("url"))
        if u:
            out.append(u)
    return out


def _pick_file(files):
    good = []
    for f in files if isinstance(files, list) else []:
        if not isinstance(f, dict) or f.get("type") != "Model":
            continue
        meta = f.get("metadata") if isinstance(f.get("metadata"), dict) else {}
        if meta.get("format") != "SafeTensor":
            continue
        if f.get("pickleScanResult") != "Success" or f.get("virusScanResult") != "Success":
            continue
        hashes = f.get("hashes") if isinstance(f.get("hashes"), dict) else {}
        sha = hashes.get("SHA256")
        if not (isinstance(sha, str) and _SHA256.fullmatch(sha)):
            continue
        kb = f.get("sizeKB")
        if isinstance(kb, bool) or not isinstance(kb, (int, float)) or kb <= 0:
            continue
        url = f.get("downloadUrl")
        if not host_allowed(url):
            continue
        p = urlsplit(url)
        if (p.hostname or "").lower() != "civitai.com" or not p.path.startswith("/api/download/models/"):
            continue
        good.append((0 if meta.get("fp") == "fp16" else 1, kb, f, sha, url))
    if not good:
        return None
    good.sort(key=lambda t: (t[0], t[1]))
    _, kb, f, sha, url = good[0]
    name = f.get("name")
    if not (isinstance(name, str) and _SAFE_FILE.fullmatch(name)):
        name = None
    return {"url": url, "sha256": sha.lower(), "size_bytes": int(round(kb * 1024)), "file_name": name}


def _pick_version(m):
    versions = m.get("modelVersions")
    for v in versions if isinstance(versions, list) else []:
        if not isinstance(v, dict) or v.get("availability") != "Public":
            continue
        if v.get("earlyAccessEndsAt") or v.get("paidAccess"):
            continue
        base = v.get("baseModel")
        if not isinstance(base, str) or base not in SDXL_FAMILY:
            continue
        f = _pick_file(v.get("files"))
        if f is None:
            continue
        return v, SDXL_FAMILY[SDXL_FAMILY.index(base)], f
    return None


def normalize_civitai(data, max_level=None, limit=3):
    """Civitai /api/v1/models JSON -> {"llm", "cards", "downloads", "dropped"}.

    dropped: {reason: count}. Reason names are our own words, safe for logs and the LLM.
    """
    result = {"llm": [], "cards": {}, "downloads": {}, "dropped": {}}
    dropped = result["dropped"]

    def drop(reason):
        dropped[reason] = dropped.get(reason, 0) + 1

    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        drop("bad_response")
        return result
    for m in items:
        if len(result["llm"]) >= limit:
            drop("over_limit")
            continue
        if not isinstance(m, dict):
            drop("bad_item")
            continue
        if m.get("type") != "Checkpoint":
            drop("not_checkpoint")
            continue
        if m.get("availability") != "Public":
            drop("not_public")
            continue
        if m.get("mode") is not None:
            drop("moderated")
            continue
        if m.get("minor") is not False or m.get("poi") is not False:
            drop("minor_or_poi")
            continue
        lv = m.get("nsfwLevel")
        if not _is_int(lv) or lv < 0:
            drop("bad_nsfw_level")
            continue
        if lv & BLOCKED_BIT:
            drop("blocked")
            continue
        picked = _pick_version(m)
        if picked is None:
            drop("no_usable_version")
            continue
        v, base, f = picked
        vid = v.get("id")
        if not _is_int(vid):
            drop("bad_version_id")
            continue
        if f["file_name"] is None:
            f["file_name"] = "civitai_%d.safetensors" % vid
        stats = m.get("stats") if isinstance(m.get("stats"), dict) else {}
        cid = "C%d" % (len(result["llm"]) + 1)
        result["llm"].append({
            "id": cid,
            "base": base,
            "commercial": _commercial(m.get("allowCommercialUse")),
            "credit_required": m.get("allowNoCredit") is not True,  # unknown -> required (safe side)
            "modify_ok": m.get("allowDerivatives") is True,
            "size_gb": round(f["size_bytes"] / 1024 ** 3, 1),
            "downloads": _count(stats.get("downloadCount")),
            "thumbs_up": _count(stats.get("thumbsUpCount")),
        })
        result["cards"][cid] = {
            "name": _card_name(m.get("name")),
            "images": _pick_images(v.get("images"), max_level),
            "source": "civitai",
        }
        result["downloads"][cid] = dict(f, version_id=vid, source="civitai")
    return result

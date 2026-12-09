"""tools_comfy.py - image model tools for the head (R2c-3a, SPEC-GATE-006).

comfy_list_models   L0  lists the checkpoints folder. The folder is fixed by the head.
comfy_search_models L0  searches Civitai through net_fetch. The LLM gets our words only.

- "screen" in a result (names for the cards) is removed by the head and sent to the body only.
- Errors are reason words only.
- A new search replaces the previous candidates (comfy_download_model, R2c-3c, uses them).
"""
import json
import os
from urllib.parse import quote, urlencode

import model_install as mi
import model_search as ms
import net_fetch as nf

SEARCH_URL = "https://civitai.com/api/v1/models"
BASES = {"sdxl": "SDXL 1.0", "pony": "Pony", "illustrious": "Illustrious"}
MAX_QUERY = 50
MAX_LIST = 50
SEARCH_MAX_BYTES = 20_000_000
REPARSE = 0x400


class ListTool:
    def run(self, args):
        d = args.get("dir")
        if not isinstance(d, str) or not d:
            return {"result": "error", "error": "no_dir"}
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            return {"result": "error", "error": "list_failed"}
        models, hidden = [], 0
        for e in entries:
            if not e.name.lower().endswith(".safetensors"):
                continue
            try:
                st = e.stat(follow_symlinks=False)
                plain = e.is_file(follow_symlinks=False) and not e.is_symlink()
            except OSError:
                hidden += 1
                continue
            if not plain or getattr(st, "st_file_attributes", 0) & REPARSE or not mi.name_ok(e.name):
                hidden += 1
                continue
            models.append({"name": e.name, "size_gb": round(st.st_size / 1024 ** 3, 1)})
        hidden += max(0, len(models) - MAX_LIST)
        return {"result": "ok", "models": models[:MAX_LIST], "hidden": hidden}


def _clean_query(q):
    if q is None:
        return ""
    if not isinstance(q, str):
        raise ValueError("bad_query")
    s = "".join(ch for ch in q if ch.isprintable()).strip()
    if len(s) > MAX_QUERY:
        raise ValueError("query_too_long")
    return s


class SearchTool:
    def __init__(self, cfg, fetch=None):
        c = cfg.get("comfy") or {}
        self.limit = int(c.get("search_limit") or 3)
        self.max_level = c.get("max_nsfw_level")
        self.fetch = fetch or nf.fetch
        self.last = {}

    def run(self, args):
        self.last = {}
        base = args.get("base") or "sdxl"
        if not isinstance(base, str) or base not in BASES:
            return {"result": "error", "error": "bad_base"}
        try:
            q = _clean_query(args.get("query"))
        except ValueError as e:
            return {"result": "error", "error": str(e)}
        params = [("types", "Checkpoint"), ("baseModels", BASES[base]), ("nsfw", "true"),
                  ("sort", "Most Downloaded"), ("limit", "20")]
        if q:
            params.append(("query", q))
        url = SEARCH_URL + "?" + urlencode(params, quote_via=quote)
        try:
            r = self.fetch(url, host_ok=ms.host_allowed, accept=("application/json",),
                           max_bytes=SEARCH_MAX_BYTES, timeout=30, total_timeout=60)
        except nf.FetchError as e:
            return {"result": "error", "error": "fetch_" + e.reason}
        try:
            data = json.loads(r["body"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return {"result": "error", "error": "bad_json"}
        out = ms.normalize_civitai(data, max_level=self.max_level, limit=self.limit)
        self.last = out["downloads"]
        res = {"result": "ok", "candidates": out["llm"], "dropped": out["dropped"]}
        if out["llm"]:
            res["screen"] = {"kind": "model_cards", "cards": [
                {"id": c["id"], "name": out["cards"][c["id"]]["name"], "base": c["base"],
                 "size_gb": c["size_gb"], "commercial": c["commercial"],
                 "images": len(out["cards"][c["id"]]["images"])} for c in out["llm"]]}
        return res


def make_tools(cfg, fetch=None):
    c = cfg.get("comfy") or {}
    search = SearchTool(cfg, fetch)
    tools = {
        "comfy_list_models": {
            "decl": {"name": "comfy_list_models", "level": "L0", "writes": [], "external": False,
                     "path_args": {"dir": "read"}},
            "description": "List the image generation models (checkpoints) installed on this PC.",
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fixed_args": {"dir": c.get("checkpoints_dir")},
            "run": ListTool().run,
        },
        "comfy_search_models": {
            "decl": {"name": "comfy_search_models", "level": "L0", "writes": [], "external": True,
                     "path_args": {}},
            "description": ("Search Civitai for image generation models (checkpoints) that can be downloaded. "
                            "Returns candidates C1, C2, ... with base model, license flags, size and popularity. "
                            "License flags: commercial = images made with it may be used commercially; "
                            "credit_required = the creator must be credited; "
                            "modify_ok = the model may be modified or merged. "
                            "Model names are not returned; the user sees them on cards on the screen."),
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string", "description": "short search words (optional)"},
                "base": {"type": "string", "enum": sorted(BASES), "description": "base model family, default sdxl"}},
                "required": []},
            "run": search.run,
            "search": search,
        },
    }
    enabled = cfg.get("tools")
    if enabled is not None:
        tools = {k: v for k, v in tools.items() if k in enabled}
    return tools
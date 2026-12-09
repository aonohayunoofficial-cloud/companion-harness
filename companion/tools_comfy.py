"""tools_comfy.py - image model tools for the head (R2c-3a, SPEC-GATE-006).

comfy_list_models   L0  lists the checkpoints folder. The folder is fixed by the head.
comfy_search_models L0  searches Civitai through net_fetch. The LLM gets our words only.

- "screen" in a result (names for the cards) is removed by the head and sent to the body only.
- Errors are reason words only.
- A new search replaces the previous candidates (comfy_download_model, R2c-3c, uses them).
"""
import json
import secrets
import threading
import time
from datetime import datetime
import os
from urllib.parse import quote, urlencode, urlsplit

import comfy_client as cc
import model_install as mi
import model_search as ms
import net_fetch as nf

SEARCH_URL = "https://civitai.com/api/v1/models"
BASES = {"sdxl": "SDXL 1.0", "pony": "Pony", "illustrious": "Illustrious"}
MAX_QUERY = 50
MAX_LIST = 50
SEARCH_MAX_BYTES = 20_000_000
PREVIEW_TYPES = ("image/jpeg", "image/png", "image/webp")
PREVIEW_MAX_BYTES = 2_000_000
PREVIEW_CACHE = 12


def image_type(b):
    """Content type from the first bytes. Only JPEG, PNG and WebP."""
    if b.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if b.startswith(cc.PNG_SIG):
        return "image/png"
    if len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return None


PREVIEW_HOSTS = ("image.civitai.com", "blobs-b2.civitai.com")  # image.civitai.com answers 301 to blobs-b2 (checked 2026-12-09)


def _preview_host_ok(url):
    """Preview images only: https on 443 to an exact host in PREVIEW_HOSTS. Not used for downloads."""
    if not isinstance(url, str) or not url:
        return False
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError:
        return False
    if p.scheme != "https" or p.username or p.password or port not in (None, 443):
        return False
    return (p.hostname or "").lower() in PREVIEW_HOSTS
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
        self.pv = (0, {})  # (search id, {cid: preview urls}), replaced as one value
        self.pv_cache = {}
        self.pv_lock = threading.Lock()
        self.pv_sem = threading.BoundedSemaphore(3)
        self.last = {}

    def preview_url(self, gen, cid, n):
        """URL of preview n (1-based) of candidate cid in search gen, else None."""
        cur, urls = self.pv
        lst = urls.get(cid) if gen == cur else None
        if not lst or not 1 <= n <= len(lst):
            return None
        return lst[n - 1]

    def fetch_preview(self, url):
        """(bytes, content type) or (None, None). Only when the screen asks. Never raises."""
        with self.pv_lock:
            hit = self.pv_cache.get(url)
        if hit:
            return hit
        try:
            with self.pv_sem:
                r = self.fetch(url, host_ok=_preview_host_ok, accept=PREVIEW_TYPES,
                               max_bytes=PREVIEW_MAX_BYTES, timeout=20, total_timeout=30)
            body = r["body"]
        except Exception:  # FetchError or anything else: no text is kept
            return None, None
        ctype = image_type(body) if isinstance(body, bytes) else None
        if ctype is None or len(body) > PREVIEW_MAX_BYTES:
            return None, None
        with self.pv_lock:
            if url in self.pv_cache or len(self.pv_cache) < PREVIEW_CACHE:
                self.pv_cache[url] = (body, ctype)
        return body, ctype

    def run(self, args):
        self.last = {}
        gen = self.pv[0] + 1
        self.pv = (gen, {})
        with self.pv_lock:
            self.pv_cache.clear()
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
        self.pv = (gen, {c["id"]: list(out["cards"][c["id"]]["images"]) for c in out["llm"]})
        res = {"result": "ok", "candidates": out["llm"], "dropped": out["dropped"]}
        if out["llm"]:
            res["screen"] = {"kind": "model_cards", "search_id": gen, "cards": [
                {"id": c["id"], "name": out["cards"][c["id"]]["name"], "base": c["base"],
                 "size_gb": c["size_gb"], "commercial": c["commercial"],
                 "images": len(out["cards"][c["id"]]["images"])} for c in out["llm"]]}
        return res


HERE = os.path.dirname(os.path.abspath(__file__))
SHAPES = {"portrait": (832, 1216), "landscape": (1216, 832), "square": (1024, 1024)}
MAX_PROMPT = 1000
MAX_NEGATIVE = 500
WF_NODES = {"3": "KSampler", "4": "CheckpointLoaderSimple", "5": "EmptyLatentImage",
            "6": "CLIPTextEncode", "7": "CLIPTextEncode", "8": "VAEDecode", "9": "SaveImage"}
SAVE_PREFIX = "companion"


def _clean_text(v, limit, need):
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise ValueError("bad_prompt")
    s = " ".join("".join(ch if ch.isprintable() else " " for ch in v).split())
    if need and not s:
        raise ValueError("empty_prompt")
    if len(s) > limit:
        raise ValueError("prompt_too_long")
    return s


def load_workflow(path):
    """API-format workflow with the fixed node layout, else ValueError('bad_workflow')."""
    try:
        with open(path, encoding="utf-8") as f:
            g = json.load(f)
    except (OSError, ValueError):
        raise ValueError("bad_workflow") from None
    if not isinstance(g, dict) or set(g) != set(WF_NODES):
        raise ValueError("bad_workflow")
    for k, cls in WF_NODES.items():
        n = g[k]
        if not isinstance(n, dict) or n.get("class_type") != cls or not isinstance(n.get("inputs"), dict):
            raise ValueError("bad_workflow")
    return g


class GenerateTool:
    """comfy_generate: one image, waits until done (R2c-3b-2). The head unloads the LLM first (gpu_job)."""

    def __init__(self, cfg, client=None, clock=None):
        c = cfg.get("comfy") or {}
        self.ck_dir = c.get("checkpoints_dir")
        wf = c.get("workflow") or os.path.join("workflows", "sdxl_txt2img.json")
        self.workflow = wf if os.path.isabs(wf) else os.path.join(HERE, wf)
        self.timeout = float(c.get("gen_timeout_s") or 300)
        self.port = int(c.get("comfy_port") or 8188)
        self.client = client
        self.clock = clock or datetime.now

    def _client(self):
        if self.client is None:
            self.client = cc.ComfyClient(self.port)
        return self.client

    def run(self, args):
        out_dir = args.get("out_dir")
        if not isinstance(out_dir, str) or not os.path.isabs(out_dir):
            return {"result": "error", "error": "no_out_dir"}
        try:
            prompt = _clean_text(args.get("prompt"), MAX_PROMPT, True)
            negative = _clean_text(args.get("negative"), MAX_NEGATIVE, False)
        except ValueError as e:
            return {"result": "error", "error": str(e)}
        shape = args.get("shape") or "portrait"
        if not isinstance(shape, str) or shape not in SHAPES:
            return {"result": "error", "error": "bad_shape"}
        listed = ListTool().run({"dir": self.ck_dir})
        if listed.get("result") != "ok":
            return {"result": "error", "error": "list_failed"}
        names = [m["name"] for m in listed["models"]]
        model = args.get("model")
        if model in (None, "") and len(names) == 1:
            model = names[0]
        if not isinstance(model, str) or model not in names:
            return {"result": "error", "error": "unknown_model"}
        try:
            graph = load_workflow(self.workflow)
        except ValueError as e:
            return {"result": "error", "error": str(e)}
        seed = secrets.randbelow(2 ** 31)
        w, h = SHAPES[shape]
        graph["3"]["inputs"]["seed"] = seed
        graph["4"]["inputs"]["ckpt_name"] = model
        graph["5"]["inputs"].update({"width": w, "height": h, "batch_size": 1})
        graph["6"]["inputs"]["text"] = prompt
        graph["7"]["inputs"]["text"] = negative
        graph["9"]["inputs"]["filename_prefix"] = SAVE_PREFIX
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError:
            return {"result": "error", "error": "out_dir_failed"}
        if os.path.normcase(os.path.realpath(out_dir)) != os.path.normcase(os.path.normpath(out_dir)):
            return {"result": "error", "error": "out_dir_link"}
        client = self._client()
        t0 = time.monotonic()
        try:
            png = client.generate(graph, self.timeout)
        except cc.ComfyError as e:
            return {"result": "error", "error": "comfy_" + e.reason}
        finally:
            client.free()
        name = "img_%s_%d.png" % (self.clock().strftime("%Y%m%d-%H%M%S"), seed)
        final = os.path.join(out_dir, name)
        tmp = os.path.join(out_dir, "." + name + ".part")
        try:
            with open(tmp, "xb") as f:
                f.write(png)
            os.rename(tmp, final)
        except OSError:
            if os.path.exists(tmp):
                os.remove(tmp)
            return {"result": "error", "error": "save_failed"}
        return {"result": "ok", "file": name, "shape": shape, "model": model,
                "seconds": round(time.monotonic() - t0, 1),
                "screen": {"kind": "image", "file": name}}


def make_tools(cfg, fetch=None, client=None):
    c = cfg.get("comfy") or {}
    search = SearchTool(cfg, fetch)
    gen = GenerateTool(cfg, client=client)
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
        "comfy_generate": {
            "decl": {"name": "comfy_generate", "level": "L0", "writes": ["OUTPUTS"], "external": False,
                     "path_args": {"out_dir": "write"}},
            "description": ("Draw one image with ComfyUI on this PC and save it. Takes about half a minute. "
                            "prompt: what to draw, in English words. negative: what to avoid (optional). "
                            "model: a file name from comfy_list_models (optional when only one is installed). "
                            "shape: portrait, landscape or square."),
            "parameters": {"type": "object", "properties": {
                "prompt": {"type": "string", "description": "what to draw, English words"},
                "negative": {"type": "string", "description": "what to avoid (optional)"},
                "model": {"type": "string", "description": "checkpoint file name (optional)"},
                "shape": {"type": "string", "enum": sorted(SHAPES), "description": "default portrait"}},
                "required": ["prompt"]},
            "fixed_args": {"out_dir": c.get("images_dir")},
            "gpu_job": True,
            "run": gen.run,
        },
    }
    enabled = cfg.get("tools")
    if enabled is not None:
        tools = {k: v for k, v in tools.items() if k in enabled}
    return tools
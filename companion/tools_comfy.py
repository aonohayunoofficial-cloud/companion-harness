"""tools_comfy.py - image model tools for the head (R2c-3a, SPEC-GATE-006).

comfy_list_models   L0  lists the checkpoints folder. The folder is fixed by the head.
comfy_search_models L0  searches Civitai through net_fetch. The LLM gets our words only.

- "screen" in a result (names for the cards) is removed by the head and sent to the body only.
- Errors are reason words only.
- A new search replaces the previous candidates (comfy_download_model, R2c-3c, uses them).
"""
import json
import re
import secrets
import shutil
import stat
import threading
import time
from datetime import datetime
import os
from urllib.parse import quote, urlencode, urlsplit

import comfy_client as cc
import model_download as md
import model_install as mi
import model_verify as mv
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


# TASK-29: the fixed reason words each origin may give. Anything else becomes the origin's default.
QUERY_REASONS = frozenset({"bad_query", "query_too_long"})  # TASK-29: from _clean_query
PROMPT_REASONS = frozenset({"bad_prompt", "empty_prompt", "prompt_too_long"})  # TASK-29: from _clean_text
WORKFLOW_REASONS = frozenset({"bad_workflow"})  # TASK-29: from load_workflow


def _origin_reason(e, allowed, default):
    """TASK-29: close the reason word at its origin. A ValueError caught around a validator may
    one day come from other code added inside the try, so its message is only compared with the
    fixed words of that place and is never returned as it is. A word not in the set becomes the
    place's default word, so no exception text reaches the result, the report, the log or the LLM
    (SPEC-GATE-006)."""
    word = str(e)  # TASK-29: used only for the comparison below; dropped when not a fixed word
    return word if word in allowed else default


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
        self.last_info = {}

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
        self.last_info = {}
        gen = self.pv[0] + 1
        self.pv = (gen, {})
        with self.pv_lock:
            self.pv_cache.clear()
        base = args.get("base") or "sdxl"
        if not isinstance(base, str) or base not in BASES:
            return {"result": "error", "error": "bad_base"}
        try:
            q = _clean_query(args.get("query"))
        except ValueError as e:  # TASK-29: only bad_query / query_too_long may leave here
            return {"result": "error", "error": _origin_reason(e, QUERY_REASONS, "bad_query")}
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
        self.last_info = {c["id"]: dict(c, name=out["cards"][c["id"]]["name"]) for c in out["llm"]}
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
        self.default_model = c.get("default_model")  # TASK-17: used when no model is named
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
        except ValueError as e:  # TASK-29: only the prompt words may leave here
            return {"result": "error", "error": _origin_reason(e, PROMPT_REASONS, "bad_prompt")}
        shape = args.get("shape") or "portrait"
        if not isinstance(shape, str) or shape not in SHAPES:
            return {"result": "error", "error": "bad_shape"}
        listed = ListTool().run({"dir": self.ck_dir})
        if listed.get("result") != "ok":
            return {"result": "error", "error": "list_failed"}
        names = [m["name"] for m in listed["models"]]
        model = args.get("model")
        if model in (None, ""):
            model = names[0] if len(names) == 1 else self.default_model
        if not isinstance(model, str) or model not in names:
            return {"result": "error", "error": "unknown_model"}
        try:
            graph = load_workflow(self.workflow)
        except ValueError as e:  # TASK-29: only bad_workflow may leave here
            return {"result": "error", "error": _origin_reason(e, WORKFLOW_REASONS, "bad_workflow")}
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


CID = re.compile(r"C[0-9]{1,2}")
START_LINE = "必要なものそろえてくるね！ダウンロード始めるよ。"  # 12-09, said when the download starts
NAME_LINES = {  # fixed lines (12-09). Built by the head, never by the LLM.
    "bad_name": "英小文字と数字と _ . - だけでお願い！（最後の .safetensors はなくてもいいよ）",
    "exists": "その名前のモデルはもうあるよ。別の名前にしよ？",
}


TOKEN_HOST = "civitai.com"
TOKEN_RX = re.compile(r"[A-Za-z0-9_-]{20,128}")
TOKEN_MAX_FILE = 1024
ENV_ERRORS = ("no_token", "token_bad", "fetch_auth_required")  # R2c-3c-5: the setup's fault, not the args'. Not blocked
FAIL_LINES = {  # R2c-3c-4: fixed lines for failures the user can fix
    "fetch_auth_required": "Civitai にログインが必要みたい…トークンを確かめてね。",
    "fetch_not_found": "そのモデルのファイルが見つからなかったよ…",
    "no_token": "Civitai のトークンが見つからないよ。置き場所を確かめてね。",
    "token_bad": "Civitai のトークンの形がおかしいみたい。置き直してね。",
}


def read_token(path):
    """R2c-3c-4: the Civitai token, for the Authorization header only. Never logged or shown."""
    try:
        st = os.lstat(path)
    except (OSError, ValueError, TypeError):
        raise md.DownloadError("no_token") from None
    if (not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & REPARSE
            or st.st_size > TOKEN_MAX_FILE):
        raise md.DownloadError("token_bad")
    try:
        with open(path, "rb") as f:
            raw = f.read(TOKEN_MAX_FILE + 1)
    except OSError:
        raise md.DownloadError("no_token") from None
    try:
        s = raw.decode("ascii").strip()
    except UnicodeDecodeError:
        raise md.DownloadError("token_bad") from None
    if not TOKEN_RX.fullmatch(s):
        raise md.DownloadError("token_bad")
    return s


class DownloadTool:
    """comfy_download_model (R2c-3c-2). L1. The LLM gives a candidate id only.
    prepare(): candidate id -> numbers and the fixed URL from the last search, plus the name card.
    run(): streams the file into B:\\quarantine\\ (the head runs it in a background thread)."""

    def __init__(self, cfg, search, download=None, verify=None):
        c = cfg.get("comfy") or {}
        self.ck_dir = c.get("checkpoints_dir")
        self.search = search
        self.download = download or md.download
        self.verify = verify or mv.check_safetensors
        self.token_file = c.get("civitai_token_file")  # R2c-3c-4

    def _exists(self, name):
        try:
            return bool(self.ck_dir) and os.path.lexists(os.path.join(self.ck_dir, name))
        except (OSError, ValueError):
            return True

    def prepare(self, args):
        cid = args.get("candidate_id")
        if not isinstance(cid, str) or not CID.fullmatch(cid.strip()):
            return {"error": "bad_candidate"}
        cid = cid.strip()
        d = self.search.last.get(cid)
        info = self.search.last_info.get(cid)
        if not d or not info:
            return {"error": "unknown_candidate"}
        try:
            proposed = mi.propose_name(info["name"], info["base"], d["version_id"])
        except mi.InstallError:
            return {"error": "bad_name"}
        if self._exists(proposed):
            return {"error": "already_installed"}
        new = {"version_id": d["version_id"], "url": d["url"], "sha256": d["sha256"],
               "size_bytes": d["size_bytes"], "dest_dir": args.get("dest_dir")}
        card = {"kind": "model_download", "original": info["name"], "proposed": proposed,
                "base": info["base"], "size_gb": info["size_gb"], "commercial": info["commercial"],
                "credit_required": info["credit_required"], "modify_ok": info["modify_ok"],
                "line": "もともと「%s」って名前なんだけど、「%s」のほうが私はいいと思うなぁ。どう思う？落とし終わったら、入れる前にもう一度聞くね。"
                        % (info["name"], proposed),
                "ask_line": "もっといい名前ありそう？おしえて！"}
        return {"args": new, "card": card}

    def name_check(self, name):
        """(None, None, fixed name) or (reason, fixed line, None)."""
        s = name.strip().lower() if isinstance(name, str) else ""
        if not s.endswith(".safetensors"):
            s += ".safetensors"
        if not mi.name_ok(s):
            return "bad_name", NAME_LINES["bad_name"], None
        if self._exists(s):
            return "exists", NAME_LINES["exists"], None
        return None, None, s

    def run(self, args, cancel=None, on_progress=None):
        try:
            qname = md.quarantine_name(args.get("version_id"))
            kw = {}
            if self.token_file:  # R2c-3c-4: read by the head right before the download
                kw["auth"] = (TOKEN_HOST, "Bearer " + read_token(self.token_file))
            r = self.download(args.get("url"), args.get("dest_dir"), qname, args.get("sha256"),
                              args.get("size_bytes"), cancel=cancel, on_progress=on_progress, **kw)
        except md.DownloadError as e:
            return {"result": "error", "error": e.reason}
        try:  # R2c-3c-3: header check right after the sha256 matched
            v = self.verify(r["path"])
        except mv.VerifyError as e:
            return {"result": "error", "error": "verify_" + e.reason}
        except OSError:
            return {"result": "error", "error": "verify_io"}
        return {"result": "ok", "file": qname, "bytes": r["bytes"], "size_diff": r["size_diff"],
                "verify": {"tensors": v["tensors"], "dtypes": v["dtypes"]}}

    @staticmethod
    def finish_line(status, dl):
        if status == "failed" and dl.get("error") in FAIL_LINES:
            return FAIL_LINES[dl.get("error")]
        if status == "downloaded":
            gb = (dl.get("bytes") or 0) / 1024 ** 3
            return "ダウンロードできたよ！（%.1f GB）ファイルの検査も通ったよ。" % gb
        if status == "cancelled":
            return "ダウンロードは止めたよ。途中のファイルは消しておいた。"
        return "ダウンロードに失敗しちゃった…（%s）" % (dl.get("error") or "unknown")


INSTALL_START_LINE = "checkpoints に入れてくるね！ちょっと時間がかかるよ。"  # 12-09
HEX64 = re.compile(r"[0-9a-f]{64}")


class InstallTool:
    """comfy_install_model (R2c-3c-3, 12-09 plan 2: a second approval before checkpoints). L1.
    No arguments from the LLM. The target is fixed: the last download in current.json whose
    status is downloaded (sha256 matched and header checked)."""

    def __init__(self, cfg, install=None, disk_usage=None):
        self.install = install or mi.install
        self.disk_usage = disk_usage or shutil.disk_usage

    def prepare(self, args, state):
        dl = state.get("download") if isinstance(state, dict) else None
        if not isinstance(dl, dict) or dl.get("status") not in ("downloaded", "install_failed"):
            return {"error": "nothing_to_install"}
        name, vid, sha, n = dl.get("name"), dl.get("version_id"), dl.get("sha256"), dl.get("bytes")
        ver = dl.get("verify") if isinstance(dl.get("verify"), dict) else {}
        meta = dl.get("meta") if isinstance(dl.get("meta"), dict) else {}
        try:
            qname = md.quarantine_name(vid)
        except md.DownloadError:
            return {"error": "bad_download_state"}
        if (not mi.name_ok(name) or dl.get("file") != qname or not isinstance(sha, str)
                or not HEX64.fullmatch(sha) or type(n) is not int or n <= 0):
            return {"error": "bad_download_state"}
        src_dir, ck = args.get("src_dir"), args.get("dest_dir")
        if not isinstance(src_dir, str) or not isinstance(ck, str) or not src_dir or not ck:
            return {"error": "no_dir"}
        try:
            if os.path.lexists(os.path.join(ck, name)):
                return {"error": "already_installed"}
            du = self.disk_usage(ck)
            pct = round((du.used + n) * 100.0 / du.total, 1)
        except (OSError, ValueError, ZeroDivisionError):
            return {"error": "no_dir"}
        dtypes = ver.get("dtypes") if isinstance(ver.get("dtypes"), dict) else {}
        base = meta.get("base")
        new = {"src": os.path.join(src_dir, qname), "dest_dir": ck, "name": name,
               "sha256": sha, "size_bytes": n, "version_id": vid}
        card = {"kind": "model_install", "proposed": name, "size_gb": round(n / 1024 ** 3, 1),
                "sha256_ok": True,
                "tensors": ver.get("tensors") if type(ver.get("tensors")) is int else None,
                "dtypes": {k: v for k, v in dtypes.items() if k in mv.DTYPE_SIZE and type(v) is int},
                "base": base if base in ms.SDXL_FAMILY else "other",
                "commercial": meta.get("commercial") is True,
                "credit_required": meta.get("credit_required") is not False,
                "modify_ok": meta.get("modify_ok") is True,
                "disk_after_pct": pct,
                "line": "検査も通ったよ！「%s」を checkpoints に入れていい？" % name}
        return {"args": new, "card": card}

    def run(self, args, cancel=None, on_progress=None):
        try:
            r = self.install(args.get("src"), args.get("dest_dir"), args.get("name"),
                             args.get("sha256"), args.get("size_bytes"))
        except mi.InstallError as e:
            return {"result": "error", "error": "install_" + e.reason}
        return {"result": "ok", "path": r["path"], "bytes": r["bytes"], "warn": bool(r.get("warn"))}

    @staticmethod
    def finish_line(status, dl):
        if status == "installed":
            s = "使えるようになったよ！「%s」で描けるよ。" % dl.get("name")
            if dl.get("inventory") != "ok":
                s += "（記録の書き込みは失敗: %s）" % dl.get("inventory")
            return s
        return "checkpoints に入れられなかった…（%s）" % (dl.get("install_error") or "unknown")


CLEAN_GB = 1024 ** 3


def _plain_file(path, size):
    """R2c-3c-6: None when path is a plain file (no link in the chain) of this size, else a reason word."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "io"
    if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & REPARSE:
        return "not_plain"
    try:
        if mi._chain_has_link(path):
            return "link"
    except OSError:
        return "io"
    if st.st_size != size:
        return "size_mismatch"
    return None


class CleanTool:
    """comfy_clean_quarantine (R2c-3c-6). L1. No arguments from the LLM.
    Deletes only civitai_<version>.safetensors in the quarantine folder, and only when current.json
    says that download is installed and the copy in checkpoints is still there with the same size.
    Checked twice: when the card is made and right before deleting. sha256 is not computed again."""

    def __init__(self, cfg, remove=None):
        self.remove = remove or os.remove

    @staticmethod
    def _check(target, keep, n):
        why = _plain_file(target, n)
        if why == "missing":
            return "nothing_to_clean"
        if why:
            return "clean_" + why
        why = _plain_file(keep, n)
        if why:
            return "keep_" + why
        return None

    def prepare(self, args, state):
        dl = state.get("download") if isinstance(state, dict) else None
        if not isinstance(dl, dict) or dl.get("status") != "installed":
            return {"error": "nothing_to_clean"}
        name, vid, n = dl.get("name"), dl.get("version_id"), dl.get("bytes")
        try:
            qname = md.quarantine_name(vid)
        except md.DownloadError:
            return {"error": "bad_download_state"}
        if dl.get("file") != qname or not mi.name_ok(name) or type(n) is not int or n <= 0:
            return {"error": "bad_download_state"}
        q, ck = args.get("q_dir"), args.get("ck_dir")
        if not isinstance(q, str) or not isinstance(ck, str) or not q or not ck:
            return {"error": "no_dir"}
        target, keep = os.path.join(q, qname), os.path.join(ck, name)
        p = dl.get("path")
        if not isinstance(p, str) or os.path.normcase(os.path.normpath(p)) != os.path.normcase(os.path.normpath(keep)):
            return {"error": "bad_download_state"}
        why = self._check(target, keep, n)
        if why:
            return {"error": why}
        gb = round(n / CLEAN_GB, 1)
        new = {"target": target, "keep": keep, "size_bytes": n, "version_id": vid}
        card = {"kind": "quarantine_clean", "file": qname, "keep": name, "size_gb": gb,
                "line": "隔離フォルダーの「%s」（%.1f GB）を消していい？checkpoints の「%s」はそのまま残るよ。"
                        % (qname, gb, name)}
        return {"args": new, "card": card}

    def run(self, args):
        target, keep, n = args.get("target"), args.get("keep"), args.get("size_bytes")
        if not isinstance(target, str) or not isinstance(keep, str) or type(n) is not int:
            return {"result": "error", "error": "bad_args"}
        why = self._check(target, keep, n)  # again, right before deleting
        if why:
            return {"result": "error", "error": why}
        try:
            self.remove(target)
        except OSError:
            return {"result": "error", "error": "clean_remove_failed"}
        return {"result": "ok", "freed_bytes": n}

    @staticmethod
    def done_line(res):
        if res.get("result") == "ok":
            return "隔離フォルダーを片付けたよ！（%.1f GB 空いた）" % ((res.get("freed_bytes") or 0) / CLEAN_GB)
        return "隔離フォルダーを片付けられなかった…（%s）" % (res.get("error") or "unknown")


DISCARD_SLACK = 1 << 20  # same slack as the download (expected size + 1 MiB)


def _plain_size(path):
    """R2c-3c-7: (None, size) for a plain file with no link in the chain, else (reason word, None)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "missing", None
    except (OSError, ValueError):
        return "io", None
    if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & REPARSE:
        return "not_plain", None
    try:
        if mi._chain_has_link(path):
            return "link", None
    except OSError:
        return "io", None
    return None, st.st_size


class DiscardTool:
    """comfy_discard_download (R2c-3c-7). L1. No arguments from the LLM.
    Deletes civitai_<version>.safetensors in the quarantine folder when the last download was not installed:
    status downloaded / install_failed (second approval refused or timed out, or the copy failed),
    or failed with verify_* (sha256 matched, the header check failed).
    Checked twice like CleanTool. The head marks the record discarded (download_update)."""

    def __init__(self, cfg, remove=None):
        self.remove = remove or os.remove

    @staticmethod
    def _check(target, lo, hi):
        why, size = _plain_size(target)
        if why == "missing":
            return "nothing_to_discard", None
        if why:
            return "discard_" + why, None
        if not lo <= size <= hi:
            return "discard_size_mismatch", None
        return None, size

    def prepare(self, args, state):
        dl = state.get("download") if isinstance(state, dict) else None
        if not isinstance(dl, dict):
            return {"error": "nothing_to_discard"}
        st, err = dl.get("status"), dl.get("error")
        if st in ("downloaded", "install_failed"):
            why, n, exact = "not_installed", dl.get("bytes"), True
        elif st == "failed" and isinstance(err, str) and err.startswith("verify_"):
            why, n, exact = "verify_failed", dl.get("size_bytes"), False
        else:
            return {"error": "nothing_to_discard"}
        vid = dl.get("version_id")
        try:
            qname = md.quarantine_name(vid)
        except md.DownloadError:
            return {"error": "bad_download_state"}
        if type(n) is not int or n <= 0 or (exact and dl.get("file") != qname):
            return {"error": "bad_download_state"}
        q = args.get("q_dir")
        if not isinstance(q, str) or not q:
            return {"error": "no_dir"}
        slack = 0 if exact else DISCARD_SLACK
        lo, hi = max(1, n - slack), n + slack
        target = os.path.join(q, qname)
        e, _ = self._check(target, lo, hi)
        if e:
            return {"error": e}
        name = dl.get("name") if mi.name_ok(dl.get("name")) else None
        gb = round(n / CLEAN_GB, 1)
        if why == "not_installed":
            line = ("まだ checkpoints に入れていない「%s」（%.1f GB）を隔離フォルダーから消していい？"
                    "使いたくなったら、もう一度ダウンロードからだよ。" % (name or qname, gb))
        else:
            line = "検査で落ちた「%s」（%.1f GB）を隔離フォルダーから消していい？" % (qname, gb)
        new = {"target": target, "lo": lo, "hi": hi, "version_id": vid}
        card = {"kind": "download_discard", "file": qname, "name": name, "size_gb": gb, "why": why, "line": line}
        return {"args": new, "card": card}

    def run(self, args):
        target, lo, hi, vid = args.get("target"), args.get("lo"), args.get("hi"), args.get("version_id")
        if not isinstance(target, str) or type(lo) is not int or type(hi) is not int or type(vid) is not int:
            return {"result": "error", "error": "bad_args"}
        e, size = self._check(target, lo, hi)  # again, right before deleting
        if e:
            return {"result": "error", "error": e}
        try:
            self.remove(target)
        except OSError:
            return {"result": "error", "error": "discard_remove_failed"}
        return {"result": "ok", "freed_bytes": size,
                "download_update": {"status": "discarded", "version_id": vid}}

    @staticmethod
    def done_line(res):
        if res.get("result") == "ok":
            return "ダウンロードしたファイルを消したよ！（%.1f GB 空いた）" % ((res.get("freed_bytes") or 0) / CLEAN_GB)
        return "ファイルを消せなかった…（%s）" % (res.get("error") or "unknown")


def make_tools(cfg, fetch=None, client=None, download=None, verify=None, install=None):
    c = cfg.get("comfy") or {}
    search = SearchTool(cfg, fetch)
    gen = GenerateTool(cfg, client=client)
    dl = DownloadTool(cfg, search, download, verify)
    inst = InstallTool(cfg, install)
    clean = CleanTool(cfg)
    discard = DiscardTool(cfg)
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
                            "model: leave it out unless the user asks for a certain model; "
                            "then a file name from comfy_list_models. "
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
        "comfy_download_model": {
            "decl": {"name": "comfy_download_model", "level": "L1", "writes": ["QUARANTINE"],
                     "external": True, "path_args": {"dest_dir": "write"}},
            "description": ("Download one model found by the last comfy_search_models, by its candidate id "
                            "(C1, C2, ...). The user approves it on a card on the screen and may rename it. "
                            "It runs in the background; the result appears later in the state (download). "
                            "A new search makes old candidate ids invalid."),
            "parameters": {"type": "object", "properties": {
                "candidate_id": {"type": "string", "description": "C1, C2, ... from the last search"}},
                "required": ["candidate_id"]},
            "fixed_args": {"dest_dir": c.get("quarantine_dir")},
            "prepare": dl.prepare,
            "name_check": dl.name_check,
            "finish_line": dl.finish_line,
            "start_line": START_LINE,
            "env_errors": ENV_ERRORS,
            "background": True,
            "run": dl.run,
        },
        "comfy_install_model": {
            "decl": {"name": "comfy_install_model", "level": "L1", "writes": ["MODELS_COMFYUI"],
                     "external": False, "path_args": {"src": "read", "dest_dir": "write"}},
            "description": ("Put the last downloaded and checked model into the checkpoints folder so it can be used. "
                            "No arguments. The user approves it on a card on the screen. "
                            "Use it when the user asks to install a model that was downloaded but not installed yet."),
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fixed_args": {"src_dir": c.get("quarantine_dir"), "dest_dir": c.get("checkpoints_dir")},
            "prepare": inst.prepare,
            "prepare_state": True,
            "single_pending": True,
            "stage": "install",
            "conflicts": ("comfy_discard_download",),
            "start_line": INSTALL_START_LINE,
            "finish_line": inst.finish_line,
            "background": True,
            "run": inst.run,
        },
        "comfy_clean_quarantine": {
            "decl": {"name": "comfy_clean_quarantine", "level": "L1", "writes": ["QUARANTINE"],
                     "external": False, "path_args": {"target": "delete", "keep": "read"}},
            "description": ("Delete the leftover file of the last installed model from the quarantine folder "
                            "to free disk space. No arguments. The installed model in checkpoints is kept. "
                            "The user approves it on a card on the screen."),
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fixed_args": {"q_dir": c.get("quarantine_dir"), "ck_dir": c.get("checkpoints_dir")},
            "prepare": clean.prepare,
            "prepare_state": True,
            "single_pending": True,
            "done_line": clean.done_line,
            "run": clean.run,
        },
        "comfy_discard_download": {
            "decl": {"name": "comfy_discard_download", "level": "L1", "writes": ["QUARANTINE"],
                     "external": False, "path_args": {"target": "delete"}},
            "description": ("Delete the file of the last downloaded model that was NOT installed "
                            "(the user refused the second approval, the copy failed, or the file failed the check) "
                            "from the quarantine folder. No arguments. The user approves it on a card on the screen. "
                            "For a model that is already installed, use comfy_clean_quarantine instead."),
            "parameters": {"type": "object", "properties": {}, "required": []},
            "fixed_args": {"q_dir": c.get("quarantine_dir")},
            "prepare": discard.prepare,
            "prepare_state": True,
            "single_pending": True,
            "conflicts": ("comfy_install_model",),
            "download_update": ("discarded",),
            "done_line": discard.done_line,
            "run": discard.run,
        },
    }
    enabled = cfg.get("tools")
    if enabled is not None:
        tools = {k: v for k, v in tools.items() if k in enabled}
    return tools

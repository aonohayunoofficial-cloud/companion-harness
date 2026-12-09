"""comfy_client.py - talks to ComfyUI on 127.0.0.1 only (R2c-3b-2, SPEC-GATE-006).

http.client: no redirects and no proxies. Errors are reason words only;
text from ComfyUI is never kept, logged or passed to the LLM.
Routes: /prompt, /history/{id}, /view, /interrupt, /free
(docs.comfy.org/development/comfyui-server/comms_routes, checked 2026-12-09).
"""
import http.client
import json
import re
import time
import uuid
from urllib.parse import urlencode

HOST = "127.0.0.1"
SAVE_NODE = "9"
MAX_JSON = 4_000_000
MAX_IMAGE = 60_000_000
PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}\.png")


class ComfyError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class ComfyClient:
    def __init__(self, port=8188, conn_timeout=30.0, poll_s=1.0, sleep=time.sleep,
                 monotonic=time.monotonic, conn_factory=None):
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("bad port")
        self.port = port
        self.conn_timeout = conn_timeout
        self.poll_s = poll_s
        self.sleep = sleep
        self.monotonic = monotonic
        self.client_id = str(uuid.uuid4())
        self._factory = conn_factory or (
            lambda: http.client.HTTPConnection(HOST, self.port, timeout=self.conn_timeout))

    def _request(self, method, path, body=None, limit=MAX_JSON, accept="application/json"):
        headers = {"Accept": accept}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn = self._factory()
        try:
            conn.request(method, path, body=data, headers=headers)
            r = conn.getresponse()
            status = r.status
            ctype = (r.getheader("Content-Type") or "").split(";")[0].strip().lower()
            raw = r.read(limit + 1)
        except ConnectionRefusedError:
            raise ComfyError("not_running") from None
        except TimeoutError:
            raise ComfyError("timeout") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise ComfyError("network") from None
        finally:
            conn.close()
        if len(raw) > limit:
            raise ComfyError("too_big")
        return status, ctype, raw

    def _json(self, method, path, body=None):
        status, ctype, raw = self._request(method, path, body)
        if status == 400:
            raise ComfyError("rejected")
        if status != 200:
            raise ComfyError("status_%d" % status)
        if ctype != "application/json":
            raise ComfyError("not_json")
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise ComfyError("bad_json") from None

    @staticmethod
    def _first_image(outputs):
        node = outputs.get(SAVE_NODE) if isinstance(outputs, dict) else None
        images = node.get("images") if isinstance(node, dict) else None
        for img in images if isinstance(images, list) else []:
            if (isinstance(img, dict) and isinstance(img.get("filename"), str)
                    and _FILE.fullmatch(img["filename"]) and img.get("subfolder") == ""
                    and img.get("type") == "output"):
                return img["filename"]
        return None

    def _view(self, filename):
        q = urlencode({"filename": filename, "subfolder": "", "type": "output"})
        status, ctype, raw = self._request("GET", "/view?" + q, limit=MAX_IMAGE, accept="image/png")
        if status != 200:
            raise ComfyError("status_%d" % status)
        if ctype != "image/png" or not raw.startswith(PNG_SIG):
            raise ComfyError("not_png")
        return raw

    def generate(self, graph, timeout):
        """Queue one graph, poll /history until our SaveImage node has a PNG, return its bytes."""
        res = self._json("POST", "/prompt", {"prompt": graph, "client_id": self.client_id})
        pid = res.get("prompt_id") if isinstance(res, dict) else None
        if not isinstance(pid, str) or not _PID.fullmatch(pid):
            raise ComfyError("no_prompt_id")
        if res.get("node_errors"):
            raise ComfyError("node_errors")
        deadline = self.monotonic() + timeout
        while True:
            hist = self._json("GET", "/history/" + pid)
            entry = hist.get(pid) if isinstance(hist, dict) else None
            if isinstance(entry, dict):
                st = entry.get("status") if isinstance(entry.get("status"), dict) else {}
                if st.get("status_str") == "error":
                    raise ComfyError("generation_failed")
                name = self._first_image(entry.get("outputs"))
                if name:
                    return self._view(name)
                if st.get("completed") is True:
                    raise ComfyError("no_image")
            if self.monotonic() >= deadline:
                self.interrupt()
                raise ComfyError("timeout")
            self.sleep(self.poll_s)

    def interrupt(self):
        try:
            return self._request("POST", "/interrupt", {})[0] == 200
        except ComfyError:
            return False

    def free(self):
        """Unload models from VRAM. Never raises."""
        try:
            return self._request("POST", "/free", {"unload_models": True, "free_memory": True})[0] == 200
        except ComfyError:
            return False

# -*- coding: utf-8 -*-
# tts_svc.py — AivisSpeech を叩く常駐の小さな HTTP サービス
#   起動: A:\workspace\voice_service.ps1 から呼ばれる
#   使い方: http://127.0.0.1:10102/say?text=<urlenc>&spk=888753760  -> audio/wav
#           http://127.0.0.1:10102/health                             -> JSON
#           &nocache=1 を付けるとキャッシュを読まずに必ず合成する（計測用）
#   キャッシュ: A:\workspace\voices\cache\<sha1>.wav （同じ文×話者は再合成しない）
#   計測     : A:\workspace\results\tts_latency.csv に1行/リクエスト
import os, sys, json, time, hashlib, io, logging, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote

CACHE = r"A:\workspace\voices\cache"
CSV   = r"A:\workspace\results\tts_latency.csv"
ENGINE = os.environ.get("AIVIS_URL", "http://127.0.0.1:10101")
PORT   = int(os.environ.get("TTS_PORT", "10102"))
SVC_VER = 3   # voice_service.ps1 が古いプロセスを検出するための版
os.makedirs(CACHE, exist_ok=True)
os.makedirs(os.path.dirname(CSV), exist_ok=True)

import urllib.request

def _post(url, data=None, ctype="application/json; charset=utf-8", timeout=180):
    req = urllib.request.Request(url, data=data, method="POST")
    if data is not None:
        req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def synth(text, spk, speed, inton):
    q = _post("%s/audio_query?text=%s&speaker=%d" % (ENGINE, quote(text), spk), b"", "application/x-www-form-urlencoded", 60)
    query = json.loads(q.decode("utf-8"))
    query["speedScale"] = speed
    query["intonationScale"] = inton
    body = json.dumps(query, ensure_ascii=False).encode("utf-8")
    return _post("%s/synthesis?speaker=%d" % (ENGINE, spk), body, timeout=180)

_lock = threading.Lock()
def log_row(cached, ms, nbytes, text, spk, speed, inton):
    new = not os.path.exists(CSV)
    with _lock, open(CSV, "a", encoding="utf-8-sig", newline="") as f:
        if new:
            f.write("ts,spk,speed,inton,cached,ms,bytes,chars,text\r\n")
        f.write("%s,%d,%.2f,%.2f,%d,%d,%d,%d,\"%s\"\r\n" % (
            time.strftime("%Y-%m-%d %H:%M:%S"), spk, speed, inton,
            1 if cached else 0, ms, nbytes, len(text), text.replace('"','""')))

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        if u.path == "/health":
            try:
                with urllib.request.urlopen(ENGINE + "/version", timeout=5) as r:
                    ver = r.read().decode("utf-8", "replace").strip()
                return self._json({"ok": True, "svc": SVC_VER, "engine": ENGINE, "version": ver,
                                   "cache_dir": CACHE, "csv": CSV,
                                   "files": len([x for x in os.listdir(CACHE) if x.endswith(".wav")])})
            except Exception as e:
                return self._json({"ok": False, "svc": SVC_VER, "engine": ENGINE, "error": repr(e)}, 503)
        if u.path != "/say":
            return self._json({"ok": False, "error": "use /say or /health"}, 404)

        text = (qs.get("text") or [""])[0].strip()
        if not text:
            return self._json({"ok": False, "error": "text is empty"}, 400)
        try:
            spk = int((qs.get("spk") or ["888753760"])[0])
            speed = float((qs.get("speed") or ["0.95"])[0])
            inton = float((qs.get("inton") or ["1.0"])[0])
        except ValueError:
            return self._json({"ok": False, "error": "spk/speed/inton must be numbers"}, 400)

        bypass = (qs.get("nocache") or ["0"])[0].lower() in ("1", "true", "yes")
        key = hashlib.sha1(("%d|%.2f|%.2f|%s" % (spk, speed, inton, text)).encode("utf-8")).hexdigest()
        path = os.path.join(CACHE, key + ".wav")
        t0 = time.time()
        cached = (not bypass) and os.path.exists(path) and os.path.getsize(path) > 2000
        if not cached:
            try:
                wav = synth(text, spk, speed, inton)
            except Exception as e:
                return self._json({"ok": False, "error": repr(e)}, 502)
            tmp = path + ".part"
            with open(tmp, "wb") as f:
                f.write(wav)
            os.replace(tmp, path)
        ms = int((time.time() - t0) * 1000)
        with open(path, "rb") as f:
            data = f.read()
        log_row(cached, ms, len(data), text, spk, speed, inton)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Cache", "hit" if cached else "miss")
        self.send_header("X-Ms", str(ms))
        self.end_headers()
        self.wfile.write(data)

if __name__ == "__main__":
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    print("tts_svc on 127.0.0.1:%d -> engine %s" % (PORT, ENGINE), flush=True)
    print("cache %s" % CACHE, flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()

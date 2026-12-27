import http.server, os, shutil, subprocess, sys, threading
html, vrm, out, lg, edge = sys.argv[1:6]
done = threading.Event()
state = {"log": ""}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def send(self, code, body=b"", ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == "/":
            with open(html, "rb") as f:
                self.send(200, f.read(), "text/html; charset=utf-8")
        elif self.path == "/m.vrm":
            with open(vrm, "rb") as f:
                self.send(200, f.read(), "application/octet-stream")
        else:
            self.send(404)
    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/png":
            with open(os.path.join(out, "sheet_view.png"), "wb") as f:
                f.write(data)
            self.send(200)
        elif self.path == "/log":
            state["log"] = data.decode("utf-8", "replace")
            self.send(200)
            done.set()
        else:
            self.send(404)

srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d/" % srv.server_address[1]
prof = os.path.join(lg, "profile")
with open(os.path.join(lg, "browser.txt"), "wb") as bl:
    p = subprocess.Popen([edge, "--headless=new", "--no-first-run",
        "--no-default-browser-check", "--disable-extensions",
        "--enable-unsafe-swiftshader", "--user-data-dir=" + prof, url],
        stdout=bl, stderr=bl)
    ok = done.wait(300)
    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
srv.shutdown()
shutil.rmtree(prof, ignore_errors=True)
text = state["log"] if ok else "TIMEOUT: no answer from browser in 300 s"
print(text.encode("ascii", "backslashreplace").decode("ascii"))
sys.exit(0 if ok and text.rstrip().endswith("DONE ok") else 1)
"""net_fetch.py - the only HTTPS fetcher of the head (SPEC-GATE-006).

Checked 2026-12-08 against docs.python.org (http.client, ssl):
- http.client only. The urllib opener is not used (it follows redirects
  by itself and picks up proxy settings).
- https only, port 443 only, no user:pass@ in the URL, ASCII only.
- Every host (first URL and every redirect) must pass host_ok(url)
  BEFORE connecting. Redirects: at most 3.
- Content-Type must be in `accept`, Content-Encoding must be identity,
  otherwise the body is not read at all.
- Body size is capped (Content-Length and while streaming).
- Total time is capped (slow-drip servers are cut).
- SSLKEYLOGFILE set -> refuse (ssl would write TLS keys to a file).
- Errors carry only a reason word, the status and an allowed host.
  Never any text from the server.
- Library errors (http.client, ssl, socket) become FetchError
  timeout / tls / network, and their text is dropped (from None).

R2c-3c-1 (2026-12-09): fetch_to streams a large file into a writable
object while hashing it. It shares the redirect and header checks with
fetch (_open), so the safety rules live in one place. Extra rules:
- Content-Length is required and must not exceed max_bytes.
- Body longer or shorter than Content-Length -> error.
- sha256 must equal expected_sha256 (64 hex, checked before connecting).
- Content-Type must be in accept (default: octet-stream only).
- Too slow: average below min_rate over each rate_window, or total time
  over total_timeout.
- cancel (threading.Event) is checked before each read.
- Write errors become write_failed. No file handling here.

R2c-3c-4 (2026-12-10): fetch_to(auth=(host, "Bearer <token>")). The
Authorization header goes on the first request only, and only when its host
is exactly auth[0]. Never on a redirect. The token is never in an error.
"""
import hashlib
import http.client
import os
import re
import ssl
import time
from urllib.parse import urljoin, urlsplit

REDIRECTS = (301, 302, 303, 307, 308)
CHUNK = 65536
OCTET_TYPES = ("application/octet-stream", "binary/octet-stream")
HEX64 = re.compile(r"[0-9a-f]{64}")
BEARER = re.compile(r"Bearer [A-Za-z0-9_-]{20,128}")
AUTH_HOST = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*\.[a-z]{2,}")


class FetchError(Exception):
    def __init__(self, reason, status=None, host=None):
        self.reason = reason
        self.status = status
        self.host = host
        super().__init__(f"{reason} status={status} host={host}")


def make_context():
    if os.environ.get("SSLKEYLOGFILE"):
        raise FetchError("keylog_env_set")
    ctx = ssl.create_default_context()
    if ctx.minimum_version < ssl.TLSVersion.TLSv1_2:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if ctx.verify_mode != ssl.CERT_REQUIRED or not ctx.check_hostname:
        raise FetchError("tls_not_strict")
    if getattr(ctx, "keylog_filename", None):
        raise FetchError("keylog_env_set")
    return ctx


def check_url(url, host_ok):
    if not isinstance(url, str) or not url or len(url) > 4096:
        raise FetchError("bad_url")
    if any(ord(c) < 0x21 or ord(c) > 0x7E or c == "\\" for c in url):
        raise FetchError("bad_url")
    p = urlsplit(url)
    if p.scheme != "https":
        raise FetchError("not_https")
    if p.username is not None or p.password is not None or "@" in p.netloc:
        raise FetchError("userinfo")
    try:
        port = p.port
    except ValueError:
        raise FetchError("bad_url")
    if port not in (None, 443):
        raise FetchError("bad_port")
    host = (p.hostname or "").lower()
    if not host:
        raise FetchError("bad_url")
    if not re.fullmatch(r"[a-z0-9.-]+", host) or host[0] in ".-" or ".." in host:
        raise FetchError("bad_host")
    if not host_ok(url):
        raise FetchError("host_not_allowed")
    path = p.path or "/"
    if p.query:
        path += "?" + p.query
    return host, path


def _default_factory(timeout):
    ctx = make_context()

    def factory(host):
        return http.client.HTTPSConnection(host, 443, timeout=timeout, context=ctx)

    return factory


def _open(url, *, host_ok, accept, max_bytes, total_timeout, max_redirects,
          conn_factory, clock, start, auth=None):
    """Follow redirects and check the response head. The body is not read.
    Returns (conn, resp, status, host, url, content type, length or None).
    The caller must close conn. On any error conn is closed here."""
    hops = 0
    current = url
    while True:
        if clock() - start > total_timeout:
            raise FetchError("too_slow")
        host, path = check_url(current, host_ok)
        conn = conn_factory(host)
        keep = False
        try:
            hdrs = {
                "Host": host,
                "User-Agent": "companion-head",
                "Accept": ", ".join(accept),
                "Accept-Encoding": "identity",
            }
            if auth is not None and hops == 0 and host == auth[0]:
                hdrs["Authorization"] = auth[1]  # R2c-3c-4: first request to the token's own host only
            conn.request("GET", path, headers=hdrs)
            resp = conn.getresponse()
            status = resp.status
            if status in REDIRECTS:
                loc = resp.getheader("Location")
                if not loc:
                    raise FetchError("redirect_no_location", status, host)
                hops += 1
                if hops > max_redirects:
                    raise FetchError("too_many_redirects", status, host)
                current = urljoin(current, loc)
                continue
            if status != 200:
                raise FetchError("http_status", status, host)
            ctype = (resp.getheader("Content-Type") or "").split(";")[0].strip().lower()
            if ctype not in accept:
                raise FetchError("content_type", status, host)
            enc = (resp.getheader("Content-Encoding") or "identity").strip().lower()
            if enc != "identity":
                raise FetchError("content_encoding", status, host)
            clen = resp.getheader("Content-Length")
            if clen is not None:
                clen = clen.strip()
                if not clen.isdigit():
                    raise FetchError("bad_length", status, host)
                clen = int(clen)
                if clen > max_bytes:
                    raise FetchError("too_large", status, host)
            keep = True
            return conn, resp, status, host, current, ctype, clen
        finally:
            if not keep:
                conn.close()


def _fetch(url, *, host_ok, accept, max_bytes, timeout=30, total_timeout=120,
          max_redirects=3, conn_factory=None, clock=time.monotonic):
    accept = tuple(a.lower() for a in accept)
    if conn_factory is None:
        conn_factory = _default_factory(timeout)
    start = clock()
    conn, resp, status, host, current, ctype, clen = _open(
        url, host_ok=host_ok, accept=accept, max_bytes=max_bytes,
        total_timeout=total_timeout, max_redirects=max_redirects,
        conn_factory=conn_factory, clock=clock, start=start)
    try:
        buf = bytearray()
        while True:
            chunk = resp.read(min(CHUNK, max_bytes + 1 - len(buf)))
            if not chunk:
                break
            buf += chunk
            if len(buf) > max_bytes:
                raise FetchError("too_large", status, host)
            if clock() - start > total_timeout:
                raise FetchError("too_slow", status, host)
        if clen is not None and len(buf) != clen:
            raise FetchError("short_body", status, host)
        return {"status": status, "url": current, "host": host,
                "content_type": ctype, "body": bytes(buf)}
    finally:
        conn.close()


def _progress(fn, done, total):
    try:
        fn(done, total)
    except Exception:  # a screen bug must not break the download
        pass


def _fetch_to(url, sink, *, host_ok, max_bytes, expected_sha256, accept=OCTET_TYPES,
              timeout=30, total_timeout=7200, min_rate=262144, rate_window=60,
              max_redirects=3, conn_factory=None, clock=time.monotonic,
              cancel=None, on_progress=None, progress_every=1.0, auth=None):
    exp = expected_sha256.strip().lower() if isinstance(expected_sha256, str) else ""
    if not HEX64.fullmatch(exp):
        raise FetchError("bad_expected_hash")
    if type(max_bytes) is not int or max_bytes <= 0:
        raise FetchError("bad_max_bytes")
    if auth is not None and not (type(auth) is tuple and len(auth) == 2
                                 and isinstance(auth[0], str) and AUTH_HOST.fullmatch(auth[0])
                                 and isinstance(auth[1], str) and BEARER.fullmatch(auth[1])):
        raise FetchError("bad_auth")
    accept = tuple(a.lower() for a in accept)
    if conn_factory is None:
        conn_factory = _default_factory(timeout)
    start = clock()
    conn, resp, status, host, _, ctype, clen = _open(
        url, host_ok=host_ok, accept=accept, max_bytes=max_bytes,
        total_timeout=total_timeout, max_redirects=max_redirects,
        conn_factory=conn_factory, clock=clock, start=start, auth=auth)
    try:
        if clen is None:
            raise FetchError("no_length", status, host)
        h = hashlib.sha256()
        n = 0
        win_t = last_p = clock()
        win_n = 0
        while True:
            if cancel is not None and cancel.is_set():
                raise FetchError("cancelled", status, host)
            chunk = resp.read(min(CHUNK, clen + 1 - n))
            if not chunk:
                break
            n += len(chunk)
            if n > clen:
                raise FetchError("long_body", status, host)
            h.update(chunk)
            try:
                sink.write(chunk)
            except OSError:
                raise FetchError("write_failed", status, host) from None
            now = clock()
            if now - start > total_timeout:
                raise FetchError("too_slow", status, host)
            if now - win_t >= rate_window:
                if n - win_n < min_rate * (now - win_t):
                    raise FetchError("too_slow", status, host)
                win_t, win_n = now, n
            if on_progress is not None and now - last_p >= progress_every:
                last_p = now
                _progress(on_progress, n, clen)
        if n != clen:
            raise FetchError("short_body", status, host)
        if h.hexdigest() != exp:
            raise FetchError("hash_mismatch", status, host)
        if on_progress is not None:
            _progress(on_progress, n, clen)
        return {"status": status, "host": host, "content_type": ctype,
                "bytes": n, "sha256": exp}
    finally:
        conn.close()


def _wrap(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except FetchError:
        raise
    except TimeoutError:
        raise FetchError("timeout") from None
    except ssl.SSLError:
        raise FetchError("tls") from None
    except (http.client.HTTPException, OSError, ValueError, UnicodeError):
        raise FetchError("network") from None


def fetch(url, **kw):
    """Public entry (body in memory). Library errors become FetchError without their text."""
    return _wrap(_fetch, url, **kw)


def fetch_to(url, sink, **kw):
    """Public entry (body streamed into sink). Library errors become FetchError without their text."""
    return _wrap(_fetch_to, url, sink, **kw)


def fetch_chunks(url, *, host_ok, accept, max_bytes, timeout=30, total_timeout=60,
                 conn_factory=None, clock=time.monotonic):
    """TASK-32: the body piece by piece as it arrives, for answers that stay open. Same checks as
    fetch, no redirects. Library errors become FetchError without their text."""
    def run():
        start = clock()
        conn, resp, status, host, *_ = _open(
            url, host_ok=host_ok, accept=tuple(a.lower() for a in accept), max_bytes=max_bytes,
            total_timeout=total_timeout, max_redirects=0,
            conn_factory=conn_factory or _default_factory(timeout), clock=clock, start=start)
        try:
            n = 0
            while chunk := resp.read1(CHUNK):
                n += len(chunk)
                if n > max_bytes:
                    raise FetchError("too_large", status, host)
                if clock() - start > total_timeout:
                    raise FetchError("too_slow", status, host)
                yield chunk
        finally:
            conn.close()
    it = run()
    try:
        while (chunk := _wrap(next, it, None)) is not None:
            yield chunk
    finally:
        it.close()

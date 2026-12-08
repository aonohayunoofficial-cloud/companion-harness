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
"""
import http.client
import os
import re
import ssl
import time
from urllib.parse import urljoin, urlsplit

REDIRECTS = (301, 302, 303, 307, 308)
CHUNK = 65536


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


def _fetch(url, *, host_ok, accept, max_bytes, timeout=30, total_timeout=120,
          max_redirects=3, conn_factory=None, clock=time.monotonic):
    accept = tuple(a.lower() for a in accept)
    if conn_factory is None:
        ctx = make_context()

        def conn_factory(host):
            return http.client.HTTPSConnection(host, 443, timeout=timeout, context=ctx)

    start = clock()
    hops = 0
    current = url
    while True:
        if clock() - start > total_timeout:
            raise FetchError("too_slow")
        host, path = check_url(current, host_ok)
        conn = conn_factory(host)
        try:
            conn.request("GET", path, headers={
                "Host": host,
                "User-Agent": "companion-head",
                "Accept": ", ".join(accept),
                "Accept-Encoding": "identity",
            })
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
                if int(clen) > max_bytes:
                    raise FetchError("too_large", status, host)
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
            if clen is not None and len(buf) != int(clen):
                raise FetchError("short_body", status, host)
            return {"status": status, "url": current, "host": host,
                    "content_type": ctype, "body": bytes(buf)}
        finally:
            conn.close()

def fetch(url, **kw):
    """Public entry. Library errors become FetchError without their text."""
    try:
        return _fetch(url, **kw)
    except FetchError:
        raise
    except TimeoutError:
        raise FetchError("timeout") from None
    except ssl.SSLError:
        raise FetchError("tls") from None
    except (http.client.HTTPException, OSError, ValueError, UnicodeError):
        raise FetchError("network") from None

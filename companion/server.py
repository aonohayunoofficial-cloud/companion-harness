"""server.py - HTTP + WebSocket between head and body (SPEC-EVT-001). Stdlib only.

Binds 127.0.0.1 only. WebSocket accepts only the Origin of this server's own
page, so other web pages cannot drive the head.
"""
from __future__ import annotations

import base64
import re
import stat
import hashlib
import json
import os
import struct
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import keybox
from gpuwatch import make_watch, mode_of
from hearing import MAX_PCM, Ears
import youtube_live
from voice import Voice, speakable

HERE = os.path.dirname(os.path.abspath(__file__))
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_MESSAGE = 1 << 20
MAX_IMAGE_FILE = 60_000_000
PNG_SIG = b"\x89PNG\r\n\x1a\n"
REPARSE = 0x400
IMAGE_PATH = re.compile(r"/image/(img_[0-9]{8}-[0-9]{6}_[0-9]{1,10}\.png)")
PREVIEW_PATH = re.compile(r"/preview/([0-9]{1,6})/(C[0-9]{1,2})/([1-9])")
SCRIPT_RX = re.compile(r"<script>(.*?)</script>", re.S)
ABOUT_COMMENTS = re.compile("コメント|コメ(?:来|き|欄)|チャット|リスナー|視聴者|誰か(?:来|き)")
SCREEN_ASK_LINE = "画面を見てもいい？"  # TASK-33
SCREEN_YES_WORDS = ("いいよ", "いいですよ", "オッケー", "おっけー", "OK", "ok", "はい", "うん")  # TASK-33
TOPIC_AFTER_S, TOPIC_EVERY_S = 15, 60  # provisional: silence before a topic, time between two topics
IMAGE_HEADERS = {"Cross-Origin-Resource-Policy": "same-origin"}
# TASK-17: the only library files the avatar page may load. Exact names, so no path can escape vendor.
VENDOR_FILES = frozenset((
    "three/build/three.module.js",
    "three/build/three.core.js",
    "three/examples/jsm/loaders/GLTFLoader.js",
    "three/examples/jsm/utils/BufferGeometryUtils.js",
    "three/examples/jsm/utils/SkeletonUtils.js",
    "three-vrm/lib/three-vrm.module.js",
))
AVATAR_SCRIPT_RX = re.compile(r"<script[^>]*>(.*?)</script>", re.S)
MAX_AVATAR_FILE = 100_000_000


def avatar_csp(html: bytes) -> str:
    """CSP for avatar.html (TASK-17). Intent: the 3D library needs 'self' scripts and blob: images,
    so it lives in its own page and the console keeps its stricter script rule."""
    text = html.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
                      for s in AVATAR_SCRIPT_RX.findall(text))
    return ("default-src 'none'; script-src 'self' %s; style-src 'unsafe-inline'; img-src 'self' blob:; "
            "connect-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'" % hashes)


def read_plain_file(path: str, limit: int) -> bytes:
    """Bytes of a regular file, or b"" (TASK-17). Intent: links and oversized files are refused,
    the same rule as /image, so a swapped link cannot expose another file."""
    try:
        st = os.lstat(path)
        same = os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.normpath(path))
        if (not same or not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & REPARSE
                or st.st_size > limit):
            return b""
        with open(path, "rb") as f:
            data = f.read(limit + 1)
    except OSError:
        return b""
    return data if len(data) <= limit else b""


def page_id(*paths) -> str:
    """TASK-31: changes when a page file changes, so an open page knows it is old."""
    h = hashlib.sha256()
    for p in paths:
        with open(p, "rb") as f:
            h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:16]


def console_csp(html: bytes, port: int) -> str:
    """CSP for console.html (R2c-3b-3). The inline script runs only if its sha256 matches."""
    text = html.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
                      for s in SCRIPT_RX.findall(text)) or "'none'"
    return ("default-src 'none'; script-src %s; style-src 'unsafe-inline'; img-src 'self'; "
            "connect-src 'self' ws://127.0.0.1:%d ws://localhost:%d; frame-src 'self'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'" % (hashes, port, port))


class _Closed(Exception):
    pass


class WSConn:
    """One WebSocket connection (RFC 6455, text frames only)."""

    def __init__(self, rfile, wfile):
        self.rfile = rfile
        self.wfile = wfile
        self.wlock = threading.Lock()

    def _read(self, n: int) -> bytes:
        d = self.rfile.read(n) if n else b""
        if len(d) < n:
            raise _Closed()
        return d

    def recv(self):
        """Next text message, or None when the connection ends."""
        buf = bytearray()
        try:
            while True:
                b0, b1 = self._read(2)
                fin, op, n = b0 & 0x80, b0 & 0x0F, b1 & 0x7F
                if n == 126:
                    n = struct.unpack("!H", self._read(2))[0]
                elif n == 127:
                    n = struct.unpack("!Q", self._read(8))[0]
                if not (b1 & 0x80) or n > MAX_MESSAGE:
                    self.close(1002)
                    return None
                mask = self._read(4)
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(self._read(n)))
                if op == 0x8:
                    self.close(1000)
                    return None
                if op == 0x9:
                    self.send_frame(0xA, data)
                    continue
                if op == 0xA:
                    continue
                if op not in (0x0, 0x1):
                    self.close(1003)
                    return None
                buf += data
                if len(buf) > MAX_MESSAGE:
                    self.close(1009)
                    return None
                if fin:
                    return buf.decode("utf-8", "replace")
        except (_Closed, OSError, ValueError):
            return None

    def send_frame(self, op: int, payload: bytes) -> None:
        n = len(payload)
        if n < 126:
            hdr = bytes([0x80 | op, n])
        elif n < 65536:
            hdr = bytes([0x80 | op, 126]) + struct.pack("!H", n)
        else:
            hdr = bytes([0x80 | op, 127]) + struct.pack("!Q", n)
        with self.wlock:
            self.wfile.write(hdr + payload)

    def send_json(self, obj) -> bool:
        try:
            self.send_frame(0x1, json.dumps(obj, ensure_ascii=False).encode("utf-8"))
            return True
        except (OSError, ValueError):
            return False

    def close(self, code: int) -> None:
        try:
            self.send_frame(0x8, struct.pack("!H", code))
        except (OSError, ValueError):  # TASK-21: peer already gone; closing is best effort, no pass
            return


class Hub:
    """Serializes all head calls (the head is not thread safe) and fans out events.
    TASK-26: events are put in one queue in the order the head state was decided (under
    self.lock) and sent from that queue outside self.lock, so a slow body never blocks the
    head and an older stay can never reach the body after a newer one.
    TASK-27: a broadcast goes only to the bodies registered when it was queued, and a body's
    initial events drop it from broadcasts still waiting in the queue, so a new body gets its
    initial state first and never an event decided before it connected."""

    def __init__(self, head, console_path: str):
        self.head = head
        self.console_path = console_path
        self.images_dir = ((getattr(head, "cfg", None) or {}).get("comfy") or {}).get("images_dir")
        self.avatar_path = ((getattr(head, "cfg", None) or {}).get("avatar") or {}).get("vrm")  # TASK-17
        voice_cfg = (getattr(head, "cfg", None) or {}).get("voice")
        # TASK-17: settings are read for every sentence, so a change works at once. No lock:
        # the head replaces the whole dict, and waiting for a running turn would delay the voice.
        self.voice = (Voice(voice_cfg, settings=lambda: (getattr(head, "state", None) or {}).get("voice"))
                      if voice_cfg else None)  # TASK-17: starts on first use
        ears_cfg = (getattr(head, "cfg", None) or {}).get("hearing")
        self.ears = Ears(ears_cfg) if ears_cfg else None  # TASK-32: starts on first use
        self.key_file = ((getattr(head, "cfg", None) or {}).get("youtube") or {}).get("key_file")  # TASK-32
        self.live = None  # TASK-32: set by start_live
        self.told = set()  # TASK-32: ids of comments she already talked about
        self.topic_at = 0.0
        self.lock = threading.Lock()
        self.clients = set()
        self.clients_lock = threading.Lock()
        self._stop = threading.Event()
        self._ticker = None
        self.log_failure = None  # TASK-21: type name of the last swallowed server error (no message text)
        self.watch = None  # TASK-32: set by start_watch; without it no mode is sent
        self._mode_sent = {}
        self._screen_asked = False  # TASK-33: asked in this stream/game mode
        self._screen_ok = False  # TASK-33: the page says the screen is shared
        self.page_id = None  # TASK-31: set by main()
        self._out_lock = threading.Lock()  # TASK-26: guards only the queue and the sender flag (held briefly)
        # TASK-27: (conn, targets, events); conn for one body, else targets = set fixed at queue time
        self._outq = deque()
        self._sending = False  # TASK-26: True while one thread is sending the queue, so only one sends
        head.emit = self.broadcast  # R2c-3c-2: background job events
        head.run_locked = lambda fn, *a: self._call_send(fn, *a)  # TASK-26: order fixed in the same lock

    def settings(self) -> dict:
        """TASK-32: for the settings screen. Without a lock, so it opens during a long turn;
        the head replaces these settings as a whole. Of the key only "saved or not" is told."""
        fn = getattr(self.head, "settings", None)
        out = fn() if fn is not None else {}
        if self.key_file:
            out["youtube"] = keybox.saved(self.key_file)
        if self.live is not None:
            out["live"] = self.live.status()
        return out

    def change_settings(self, msg: dict) -> str:
        """TASK-32: a result word for the screen. The key stays out of the head and its log."""
        if msg.get("youtube") == "channel" and self.live is not None:
            return self.live.set_channel(msg.get("channel"))
        if "youtube" in msg:
            return self._youtube(msg["youtube"], msg.get("key")) if self.key_file else "bad_setting"
        fn = getattr(self.head, "change_settings", None)
        with self.lock:
            return "ok" if fn is not None and fn(msg) else "bad_setting"

    def _youtube(self, action, key) -> str:
        if action == "save":
            return "saved" if keybox.save(self.key_file, key) else "bad_format"
        if action == "remove":
            keybox.remove(self.key_file)
            return "removed"
        if action != "check":
            return "bad_setting"
        if not keybox.saved(self.key_file):
            return "no_key"
        try:
            found = keybox.load(self.key_file)
        except (OSError, ValueError):  # damaged, or saved by another Windows user
            return "unreadable"
        return keybox.check(found)

    def add(self, c) -> None:
        with self.clients_lock:
            self.clients.add(c)

    def remove(self, c) -> None:
        with self.clients_lock:
            self.clients.discard(c)

    def search_tool(self):
        entry = (getattr(self.head, "tools", None) or {}).get("comfy_search_models") or {}
        return entry.get("search")

    def _stay(self) -> dict:
        """TASK-21: stay and stay_reason for a state event. A head without stay_fields (old fake
        heads in tests) gives nothing, so those state events stay exactly as before.
        Call it under self.lock, because the head is not thread safe."""
        fn = getattr(self.head, "stay_fields", None)
        return fn() if fn is not None else {}

    def start_watch(self, watch) -> None:
        """TASK-32: only main() calls this, so tests never look at the real GPU."""
        self.watch = watch
        watch.start(self.refresh_mode)

    def _mode(self) -> dict:
        """TASK-32: mode and game_mode for a state event. Call it under self.lock."""
        if self.watch is None:
            return {}
        # TASK-31: the rest goes on after the game until the user lets her come back
        mode = "rest" if getattr(self.head, "resting", False) else self._seen_mode()
        ask = getattr(self.head, "asking", False)
        # no notification over a game that is still open; the button is enough then
        return {"mode": mode, "game_mode": self._game_mode(), "ask": ask,
                "notify": ask and not getattr(self.watch, "open_games", None)}

    def start_live(self) -> None:
        """TASK-32: only main() calls this, so tests never go to YouTube."""
        if not self.key_file or self.watch is None:
            return
        d = self.head.cfg["paths"]["state_dir"]
        self.live = youtube_live.Live(self.key_file, os.path.join(d, "youtube_channel.json"),
                                      os.path.join(d, "viewers.db"),
                                      lambda: self._seen_mode() == "stream",
                                      lambda: self.broadcast([self.head.event("state", **self._live())]))
        self.live.start()

    def _live(self) -> dict:
        """TASK-32: a state word and a number for the screen, never a comment."""
        if self.live is None:
            return {}
        now = self.live.status()
        return {"comments": now["state"], "comment_count": now["count"]}

    def _game_mode(self) -> bool:
        return (getattr(self.head, "state", None) or {}).get("game_mode") is True

    def _seen_mode(self) -> str:
        """TASK-31: the mode from the programs alone."""
        return "unknown" if self.watch.broken else mode_of(self.watch.active, self._game_mode())

    def _screen_ask_events(self, mode) -> list:
        """TASK-33: in stream and game modes ask once whether the screen may be looked at."""
        if mode in ("stream", "game"):
            if self._screen_asked or self._screen_ok:
                return []
            self._screen_asked = True
            out = [self.head.event("screen_ask")]
            say = getattr(self.head, "say", None)
            if say is not None:
                out.insert(0, say(text=SCREEN_ASK_LINE, kind="reply"))
            return out
        self._screen_asked = False
        return []

    def _screen_yes(self, text: str) -> bool:
        """TASK-33: a yes to the screen question, while one is waiting."""
        if not self._screen_asked or self._screen_ok:
            return False
        return any(w in text for w in SCREEN_YES_WORDS)

    def refresh_mode(self) -> None:
        """TASK-32: send the mode when it changed. The program names go to the log only."""
        with self.lock:
            use = getattr(self.head, "use_mode", None)  # TASK-32: before the rest frees the GPU
            if use and self.watch is not None:
                self._enqueue(self._run(use, self._seen_mode()))
            step = getattr(self.head, "rest_step", None)  # TASK-31
            evs = self._run(step, self._seen_mode()) if step and self.watch is not None else []
            self._enqueue(evs)  # before the state, so the notification can show her line
            now = self._mode()
            if now != self._mode_sent:
                self._mode_sent = now
                extra = self._screen_ask_events(now.get("mode"))
                self._enqueue(extra + [self.head.event("state", **now)])
                self.head.log_event("mode", programs=sorted(self.watch.active),
                                    error=self.watch.error, **now)
        self._drain()

    def _enqueue(self, events: list, conn=None) -> None:
        """TASK-26: fix the delivery order without sending. Call it inside the same self.lock
        section that decided the state, so the queue order is the commit order. conn=None means
        every connected body; a conn means only that body (the first events on connect).
        TASK-27: for conn=None the target bodies are fixed here (queue time), not at send time,
        so a body that connects later never gets this batch."""
        if not events:
            return
        with self._out_lock:
            if conn is not None:
                self._outq.append((conn, None, list(events)))
                return
            with self.clients_lock:  # TASK-27: lock order is always _out_lock -> clients_lock
                targets = set(self.clients)  # TASK-27: only bodies registered when the event was decided
            self._outq.append((None, targets, list(events)))

    def _enqueue_initial(self, events: list, conn) -> None:
        """TASK-27: queue a body's initial events and, in the same _out_lock section, drop that
        body from every broadcast still waiting in the queue. Those broadcasts were decided before
        its initial state, which already reflects them, so the body's first event is the initial
        state and later broadcasts follow in commit order."""
        with self._out_lock:
            for _, targets, _ in self._outq:
                if targets is not None:
                    targets.discard(conn)  # TASK-27: no pre-initial broadcast for this body
            self._outq.append((conn, None, list(events)))  # TASK-27: initial keeps its commit position

    def _drain(self) -> None:
        """TASK-26: send the queue in order. Only one thread sends at a time; a thread that finds
        another sender just returns, and the sender also sends what was added meanwhile. Never
        call it while holding self.lock, so a slow body cannot block the head (no deadlock:
        this path never takes self.lock)."""
        with self._out_lock:
            if self._sending:
                return
            self._sending = True
        while True:
            with self._out_lock:
                if not self._outq:
                    self._sending = False
                    return
                conn, targets, events = self._outq.popleft()  # TASK-27: targets fixed at queue time
                if targets is not None:
                    targets = list(targets)  # TASK-27: copy under the lock; initial may edit queued sets
            try:
                self._deliver(conn, targets, events)
            except BaseException:  # TASK-26: free the sender role so later calls send the rest, then re-raise
                with self._out_lock:
                    self._sending = False
                raise

    def _deliver(self, conn, targets, events: list) -> None:
        """TASK-26: the old sending rules. One body: send all (as initial did).
        All bodies: a body that fails a send is removed and gets nothing more of this batch.
        TASK-27: all bodies means the targets fixed at queue time that are still connected."""
        if conn is not None:
            for e in events:
                conn.send_json(e)
            return
        for c in targets:
            with self.clients_lock:
                connected = c in self.clients  # TASK-27: a body removed since queueing gets nothing
            if not connected:
                continue
            for e in events:
                if not c.send_json(e):
                    self.remove(c)
                    break

    def broadcast(self, events: list) -> None:
        """TASK-26: for events not tied to a state decided under self.lock (background progress,
        bad input). They join the same queue, so they never overtake earlier events."""
        self._enqueue(events)
        self._drain()

    def initial(self, conn) -> None:
        with self.lock:
            evs = [self.head.event("state", model=self.head.model_name,
                                   busy=self.head.busy, thinking=False,
                                   **self._stay(), **self._mode(), **self._live(),
                                   **({"ears": True} if self.ears else {}),
                                   **({"page": self.page_id} if self.page_id else {}))]  # TASK-21/32: the body learns the level and mode on connect
            evs += self.head.pending_events()
            self._enqueue_initial(evs, conn)  # TASK-27: initial first; earlier broadcasts skip this body
        self._drain()  # TASK-26: send outside self.lock

    def _run(self, fn, *args) -> list:
        """TASK-23: body of _call without taking the lock, so a caller that already holds
        self.lock (approval with stay before/after) can run the head call in the same lock.
        The caller must hold self.lock, because the head is not thread safe."""
        try:
            return fn(*args)
        except Exception as e:  # a head bug must not kill the server
            try:
                # TASK-22: log only the exception type name; repr(e) put the message text
                # (secrets, private paths) into the JSONL log
                self.head.log_event("head_error", error=type(e).__name__)
            except Exception as log_e:  # TASK-21: keep only the type name instead of pass
                self.log_failure = type(log_e).__name__
            return [self.head.event("say", text="(head error) " + type(e).__name__, kind="error")]

    def _call(self, fn, *args) -> list:
        with self.lock:
            return self._run(fn, *args)  # TASK-23: same handling as before, now shared with the approval path

    def _call_send(self, fn, *args) -> None:
        """TASK-26: run a head call and fix the order of its events in the same self.lock
        section, then send outside the lock (approval close events keep the commit order)."""
        with self.lock:
            self._enqueue(self._run(fn, *args))
        self._drain()

    def _new_comments(self) -> list:
        """TASK-32: comments she did not talk about yet. Call it under self.lock."""
        recent = self.live.recent
        self.told &= {c.id for c in recent}
        return [c for c in recent if c.id not in self.told]

    def _comments_for(self, text: str) -> tuple:
        """TASK-32: extra argument for a turn about comments, else nothing. Under self.lock."""
        if self.watch is None or self._seen_mode() != "stream" or not ABOUT_COMMENTS.search(text):
            return ()
        if self.live is None or self.live.status()["state"] != "receiving":
            return ({"receiving": False, "new": [], "old": []},)
        new = self._new_comments()
        self.told |= {c.id for c in new}
        return ({"receiving": True, "new": new[-8:], "old": self.live.recent[-5:]},)

    def _quiet(self, seconds) -> None:
        """TASK-32: the page says how long nobody has spoken. Gifts come first."""
        if self.live is None or self.watch is None or not isinstance(seconds, (int, float)):
            return
        with self.lock:
            if self._seen_mode() != "stream":
                return
            new = self._new_comments()
            gifts = [c for c in new if c.kind == "gift"]
            if gifts:
                self.told |= {c.id for c in gifts}
                evs = self._run(self.head.gift_line, gifts)
            elif new and seconds >= TOPIC_AFTER_S and time.monotonic() >= self.topic_at:
                self.told |= {c.id for c in new}
                evs = self._run(self.head.comment_topic, new[-8:])
                self.topic_at = time.monotonic() + TOPIC_EVERY_S
            else:
                return
            self._enqueue(evs)
        self._drain()

    def _only_heard(self, text: str) -> bool:
        """TASK-32: True when words spoken during a stream need no answer. They are shown only."""
        fn = getattr(self.head, "listen", None)
        if fn is None or self.watch is None:
            return False
        with self.lock:
            if self._seen_mode() != "stream":
                return False
            try:
                heard = fn(text)
            except Exception as e:  # then it is handled like any other message
                self.log_failure = type(e).__name__
                return False
            if heard:
                self._enqueue([self.head.event("heard", text=text)])
        self._drain()
        return heard

    def on_text(self, text: str) -> None:
        try:
            msg = json.loads(text)
        except ValueError:
            msg = None
        if not isinstance(msg, dict):
            self.broadcast([self.head.event("say", text="(bad message)", kind="error")])
            return
        t = msg.get("type")
        if t == "user_message":
            s = str(msg.get("text", "")).strip()
            if not s:
                return
            if msg.get("spoken") is True and self._only_heard(s):  # TASK-32
                return
            self.broadcast([self.head.event("user_message", text=s),
                            self.head.event("state", thinking=True)])
            with self.lock:  # TASK-26: the turn, its level and its order are decided in one lock
                evs = self._run(self.head.handle_user_message, s, *self._comments_for(s))
                stay = self._stay()  # TASK-21: read the level under the same lock as the turn
                self._enqueue(list(evs) + [self.head.event("state", thinking=False, **stay)])  # TASK-21/26
                if self._screen_yes(s):  # TASK-33
                    self._screen_asked = False
                    self._enqueue([self.head.event("screen_go")])
            self._drain()  # TASK-26: send outside self.lock
        elif t == "approval_response":
            name = msg.get("name")
            with self.lock:  # TASK-23: read stay before and after in the same lock as the approval itself
                before = self._stay()  # TASK-23: level before the approved job (to send only real changes)
                evs = self._run(self.head.handle_approval, str(msg.get("id", "")),
                                msg.get("approved") is True, name if isinstance(name, str) else None)
                after = self._stay()  # TASK-23: level at the end of the approval (e.g. after a GPU job)
                if after != before:  # TASK-23: a deny (no change) sends no extra stay event
                    evs = list(evs) + [self.head.event("state", **after)]  # TASK-23: after approval_closed
                self._enqueue(evs)  # TASK-26: delivery order = commit order, fixed inside the lock
            self._drain()  # TASK-26: send outside self.lock, so a slow body never blocks the next approval
        elif t == "approval_extend":
            self._call_send(self.head.handle_approval_extend, str(msg.get("id", "")))  # TASK-26
        elif t == "game_mode" and isinstance(msg.get("on"), bool):  # TASK-32
            self._call_send(self.head.set_game_mode, msg["on"])
            self.refresh_mode()
        elif t == "quiet":  # TASK-32
            self._quiet(msg.get("seconds"))
        elif t == "screen" and isinstance(msg.get("image"), str):  # TASK-33
            self._call_send(self.head.see_screen, msg["image"])
        elif t == "screen_ok":  # TASK-33
            self._screen_ok = True
        elif t == "screen_off":  # TASK-33
            self._screen_ok = False
            self._screen_asked = False
        elif t == "wake":  # TASK-31: the button; ignored when the game got busy again
            if getattr(self.head, "asking", False):
                self._call_send(self.head.wake, True)
                self.refresh_mode()
        elif t == "download_cancel":
            self._call_send(self.head.cancel_background)  # TASK-26
        else:
            self.broadcast([self.head.event("say", text="(unknown event type)", kind="error")])

    def tick(self) -> None:
        """Push L1 timeouts even when nobody types (uses the head's own close helper).
        TASK-21: also runs the head's idle check and sends one state event only when the level changed."""
        with self.lock:
            evs = []
            for rec in self.head.approvals.expire():
                evs += self.head._approval_closed(rec)
            tick = getattr(self.head, "stay_tick", None)  # TASK-21: old fake heads have no stay
            if tick is not None and tick() is True:
                evs.append(self.head.event("state", **self._stay()))  # TASK-21: only the two words
            self._enqueue(evs)  # TASK-26: an idle return keeps its place after earlier stays
        self._drain()  # TASK-26: send outside self.lock (nothing to send when the queue is empty)

    def start_ticker(self, interval_s: float) -> None:
        def loop():
            while not self._stop.wait(interval_s):
                try:
                    self.tick()
                except Exception as e:  # TASK-21: keep ticking; keep only the type name instead of pass
                    self.log_failure = type(e).__name__
        self._ticker = threading.Thread(target=loop, daemon=True)
        self._ticker.start()

    def stop(self) -> None:
        self._stop.set()
        if self._ticker:
            self._ticker.join(2)
        if self.watch is not None:
            self.watch.stop()
        if self.live is not None:
            self.live.stop()
        if self.voice is not None:
            self.voice.stop()
        if self.ears is not None:
            self.ears.stop()
        fn = getattr(self.head, "shutdown_background", None)
        if fn is not None:
            fn(5.0)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        """Quiet on purpose: request lines are not printed (TASK-21: docstring replaces pass)."""

    def _send(self, code: int, ctype: str, body: bytes, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        hub = self.server.hub
        path = self.path.split("?", 1)[0]
        if path == "/ws":
            return self._ws()
        if path == "/health":
            body = json.dumps({"ok": True, "model": hub.head.model_name, "busy": hub.head.busy})
            return self._send(200, "application/json", body.encode("utf-8"))
        if path in ("/", "/console.html"):
            try:
                with open(hub.console_path, "rb") as f:
                    body = f.read()
            except FileNotFoundError:
                return self._send(404, "text/plain; charset=utf-8", b"console.html not found")
            return self._send(200, "text/html; charset=utf-8", body,
                              {"Content-Security-Policy": console_csp(body, self.server.server_address[1])})
        m = IMAGE_PATH.fullmatch(path)
        if m:
            return self._image(m.group(1))
        m = PREVIEW_PATH.fullmatch(path)
        if m:
            return self._preview(int(m.group(1)), m.group(2), int(m.group(3)))
        if path == "/avatar":  # TASK-17: the body page, shown inside the console
            return self._avatar_page()
        if path == "/avatar/model.vrm":
            return self._avatar_model()
        if path.startswith("/vendor/") and path[8:] in VENDOR_FILES:
            return self._vendor(path[8:])
        if path == "/settings":  # TASK-32
            return self._settings()
        return self._send(404, "text/plain; charset=utf-8", b"not found")

    def do_POST(self):
        """TASK-17: POST /voice {"text"} -> WAV. Only this server's own page may ask."""
        self.close_connection = True
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= (MAX_PCM if self.path == "/hear" else 8192):
            return self._send(413, "text/plain; charset=utf-8", b"too large")
        raw = self.rfile.read(n)
        port = self.server.server_address[1]
        if self.headers.get("Origin") not in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port):
            return self._send(403, "text/plain; charset=utf-8", b"forbidden origin")
        if self.path == "/settings":  # TASK-32
            return self._settings(raw)
        if self.path == "/hear":  # TASK-32
            return self._hear(raw)
        voice = self.server.hub.voice
        if self.path != "/voice" or voice is None:
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if not isinstance(msg, dict) or not isinstance(msg.get("text"), str):
            return self._send(400, "text/plain; charset=utf-8", b"bad request")
        text = speakable(msg["text"])
        data = voice.make(text) if text else b""
        if text and not data:
            return self._send(503, "text/plain; charset=utf-8", b"no voice")
        return self._send(200, "audio/wav", data, IMAGE_HEADERS)

    def _hear(self, pcm: bytes):
        """TASK-32: 16 kHz 16 bit mono sound -> {"text"}. The sound is not kept."""
        ears = self.server.hub.ears
        if ears is None:
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        if not pcm or len(pcm) % 2:
            return self._send(400, "text/plain; charset=utf-8", b"bad request")
        text = ears.hear(pcm)
        if text is None:
            return self._send(503, "text/plain; charset=utf-8", b"no hearing")
        body = json.dumps({"text": text}, ensure_ascii=False).encode("utf-8")
        return self._send(200, "application/json; charset=utf-8", body, IMAGE_HEADERS)

    def _settings(self, raw=None):
        """TASK-32: GET shows the settings, POST changes one. Never sends the key back."""
        hub, extra = self.server.hub, {}
        if raw is None:
            if not self._same_site():
                return self._send(403, "text/plain; charset=utf-8", b"forbidden")
        else:
            try:
                msg = json.loads(raw)
            except ValueError:
                msg = None
            if not isinstance(msg, dict):
                return self._send(400, "text/plain; charset=utf-8", b"bad request")
            try:
                extra = {"result": hub.change_settings(msg)}
            except OSError as e:
                hub.log_failure = type(e).__name__
                return self._send(500, "text/plain; charset=utf-8", b"not saved")
        body = json.dumps(dict(hub.settings(), **extra), ensure_ascii=False).encode("utf-8")
        return self._send(200, "application/json; charset=utf-8", body, IMAGE_HEADERS)

    def _avatar_page(self):
        """The page that draws the VRM (TASK-17). Separate from the console to keep its CSP strict."""
        body = read_plain_file(os.path.join(HERE, "avatar.html"), MAX_MESSAGE)
        if not body:
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        return self._send(200, "text/html; charset=utf-8", body, {"Content-Security-Policy": avatar_csp(body)})

    def _avatar_model(self):
        """The VRM named in head.yaml (TASK-17). The request cannot choose a file."""
        if not self._same_site():
            return self._send(403, "text/plain; charset=utf-8", b"forbidden")
        p = self.server.hub.avatar_path
        data = read_plain_file(p, MAX_AVATAR_FILE) if isinstance(p, str) and p.lower().endswith(".vrm") else b""
        if not data.startswith(b"glTF"):
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        return self._send(200, "model/gltf-binary", data, IMAGE_HEADERS)

    def _vendor(self, name: str):
        """A library file from companion/vendor (TASK-17), so the browser never goes outside."""
        if not self._same_site():
            return self._send(403, "text/plain; charset=utf-8", b"forbidden")
        data = read_plain_file(os.path.join(HERE, "vendor", *name.split("/")), MAX_AVATAR_FILE)
        if not data:
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        return self._send(200, "text/javascript; charset=utf-8", data, IMAGE_HEADERS)

    def _same_site(self) -> bool:
        s = self.headers.get("Sec-Fetch-Site")
        return s is None or s in ("same-origin", "none")

    def _image(self, name: str):
        """A PNG made by comfy_generate, from images_dir only (R2c-3b-3)."""
        if not self._same_site():
            return self._send(403, "text/plain; charset=utf-8", b"forbidden")
        d = self.server.hub.images_dir
        data = b""
        if d:
            p = os.path.join(d, name)
            try:
                st = os.lstat(p)
                same = os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.normpath(p))
                if (same and stat.S_ISREG(st.st_mode) and not getattr(st, "st_file_attributes", 0) & REPARSE
                        and st.st_size <= MAX_IMAGE_FILE):
                    with open(p, "rb") as f:
                        data = f.read(MAX_IMAGE_FILE + 1)
            except OSError:
                data = b""
        if not data.startswith(PNG_SIG) or len(data) > MAX_IMAGE_FILE:
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        return self._send(200, "image/png", data, IMAGE_HEADERS)

    def _preview(self, gen: int, cid: str, n: int):
        """A Civitai preview, fetched by the head on demand (R2c-3b-3). The browser never goes outside."""
        if not self._same_site():
            return self._send(403, "text/plain; charset=utf-8", b"forbidden")
        search = self.server.hub.search_tool()
        url = search.preview_url(gen, cid, n) if search is not None else None
        data, ctype = search.fetch_preview(url) if url else (None, None)
        if not data:
            return self._send(404, "text/plain; charset=utf-8", b"not found")
        return self._send(200, ctype, data, IMAGE_HEADERS)

    def _ws(self):
        hub = self.server.hub
        port = self.server.server_address[1]
        allowed = ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port)
        if self.headers.get("Origin") not in allowed:
            self.close_connection = True
            return self._send(403, "text/plain; charset=utf-8", b"forbidden origin")
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or "websocket" not in self.headers.get("Upgrade", "").lower():
            self.close_connection = True
            return self._send(400, "text/plain; charset=utf-8", b"bad websocket request")
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode("utf-8")).digest()).decode("ascii")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.close_connection = True
        conn = WSConn(self.rfile, self.wfile)
        hub.add(conn)
        try:
            hub.initial(conn)
            while True:
                text = conn.recv()
                if text is None:
                    break
                hub.on_text(text)
        finally:
            hub.remove(conn)


def make_server(head, port: int, console_path=None, tick_s: float = 1.0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    srv.hub = Hub(head, console_path or os.path.join(HERE, "console.html"))
    srv.hub.start_ticker(tick_s)
    return srv


def main():
    from head import build_head
    head = build_head()
    port = int(head.cfg["port"])
    srv = make_server(head, port)
    if srv.hub.voice is not None:
        srv.hub.voice.warm()  # TASK-17
    srv.hub.start_watch(make_watch())  # TASK-32
    srv.hub.start_live()  # TASK-32
    srv.hub.page_id = page_id(srv.hub.console_path, os.path.join(HERE, "avatar.html"))  # TASK-31
    print("head ready: model=%s url=http://127.0.0.1:%d/" % (head.model_name, port), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:  # TASK-21: Ctrl+C is the normal stop; cleanup runs in finally (no pass)
        return
    finally:
        srv.hub.stop()
        srv.server_close()


if __name__ == "__main__":
    main()

"""youtube_live.py - TASK-32: finds the user's live stream and receives its comments.

Intent: the user only starts the stream. While OBS is open the newest uploads of the registered
channel are looked at (cheap, no search), and the comments of a live one go to viewers.Memory.
Comments are outside text: they are stored only, never printed, logged or acted on.
"""
from __future__ import annotations

import codecs
import json
import re
import threading
import time
from urllib.parse import unquote, urlencode, urlsplit

import keybox
import net_fetch
from net_fetch import FetchError
from store import atomic_write_json, read_json
from viewers import Comment, Memory

API, STREAM = "www.googleapis.com", "youtube.googleapis.com"
LOOK_S = 60  # between two looks for a stream; one look costs two small requests
GIFTS = {"superChatEvent", "superStickerEvent", "membershipGiftingEvent", "newSponsorEvent",
         "memberMilestoneChatEvent", "giftEvent"}
CHANNEL = re.compile(r"(?:(?:https?://)?(?:www\.|m\.)?youtube\.com/)?"
                     r"(?:(@[^\s/?#@]{1,100})|(?:channel/)?(UC[A-Za-z0-9_-]{22}))(?:[/?#]\S*)?")


def _url(host: str, path: str, key: str, params: dict) -> str:
    return "https://" + host + "/youtube/v3/" + path + "?" + urlencode(dict(params, key=key))


def _host_ok(url: str) -> bool:
    return urlsplit(url).hostname in (API, STREAM)


def get(key: str, path: str, params: dict) -> dict:
    body = net_fetch.fetch(_url(API, path, key, params), host_ok=_host_ok, accept=("application/json",),
                           max_bytes=4 << 20, timeout=15, total_timeout=30, max_redirects=0)["body"]
    try:
        return json.loads(body)
    except ValueError:
        raise FetchError("bad_json") from None


def answers(chunks):
    """Each answer as soon as it is complete. The site sends one long list piece by piece."""
    utf, dec, text = codecs.getincrementaldecoder("utf-8")(), json.JSONDecoder(), ""
    for c in chunks:
        text += utf.decode(c)
        while True:
            text = text.lstrip("[], \r\n\t")
            try:
                found, end = dec.raw_decode(text)
            except ValueError:  # not complete yet
                break
            text = text[end:]
            if isinstance(found, dict):
                yield found


def stream(key: str, params: dict):
    return answers(net_fetch.fetch_chunks(
        _url(STREAM, "liveChat/messages/stream", key, params), host_ok=_host_ok,
        accept=("application/json",), max_bytes=20 << 20, timeout=30, total_timeout=60))


def parse_channel(text):
    """(name to show, request parameters) or None."""
    m = CHANNEL.fullmatch(unquote(text.strip())) if isinstance(text, str) and len(text) <= 500 else None
    if m is None:
        return None
    return (m[1], {"forHandle": m[1]}) if m[1] else (m[2], {"id": m[2]})


class Live:
    """active() = the user may be streaming. changed() is called when status() changed."""

    def __init__(self, key_file: str, channel_file: str, db: str, active, changed=lambda: None,
                 get=get, stream=stream, clock=time.monotonic):
        self.key_file, self.channel_file = key_file, channel_file
        self.active, self.changed = active, changed
        self.get, self.stream, self.clock = get, stream, clock
        self.memory = Memory(db)  # used by the thread of this class only
        try:
            self.channel = read_json(channel_file, None)
        except ValueError:  # damaged: the user registers it again
            self.channel = None
        self.state, self.count = "off", 0
        self.recent = []  # newest comments of this stream; replaced as a whole, other threads read it
        self.place = (None, None)  # chat and the token to go on from after a broken connection
        self.failure = None  # type name only
        self._stop, self._kick = threading.Event(), threading.Event()
        self._thread = None

    def status(self) -> dict:
        return {"channel": (self.channel or {}).get("name"), "state": self.state, "count": self.count}

    def _set(self, state: str, count=None) -> None:
        now = (state, self.count if count is None else count)
        if now != (self.state, self.count):
            self.state, self.count = now
            self.changed()

    def _key(self) -> tuple:
        """(key, None) or (None, reason word)."""
        if not keybox.saved(self.key_file):
            return None, "no_key"
        try:
            return keybox.load(self.key_file), None
        except (OSError, ValueError):
            return None, "unreadable"

    def set_channel(self, text) -> str:
        """Register the channel once. An empty text removes it. Returns a result word."""
        new, word = None, "channel_removed"
        if text != "":
            parsed = parse_channel(text)
            if parsed is None:
                return "bad_channel"
            key, why = self._key()
            if key is None:
                return why
            try:
                items = self.get(key, "channels", dict(parsed[1], part="contentDetails")).get("items")
            except FetchError as e:
                return keybox.why(e)
            if not items:
                return "channel_not_found"
            new = {"name": parsed[0], "uploads": items[0]["contentDetails"]["relatedPlaylists"]["uploads"]}
            word = "channel_saved"
        atomic_write_json(self.channel_file, new)
        self.channel = new
        self._kick.set()
        return word

    def find(self, key: str, uploads: str):
        """Chat id of the stream that is live now, or None."""
        try:
            items = self.get(key, "playlistItems", {"part": "contentDetails", "playlistId": uploads,
                                                    "maxResults": 10}).get("items") or []
        except FetchError as e:
            if e.status == 404:  # a new channel without any video
                return None
            raise
        if not items:
            return None
        ids = ",".join(i["contentDetails"]["videoId"] for i in items)
        for v in self.get(key, "videos", {"part": "snippet,liveStreamingDetails", "id": ids}).get("items") or []:
            chat = (v.get("liveStreamingDetails") or {}).get("activeLiveChatId")
            if chat and v["snippet"].get("liveBroadcastContent") == "live":  # a planned one has a chat too
                return chat
        return None

    def take(self, items: list) -> None:
        new = 0
        for i in items:
            s, a = i.get("snippet") or {}, i.get("authorDetails") or {}
            kind = s.get("type")
            if kind == "messageDeletedEvent":  # removed on the site, so it is removed here too
                gone = (s.get("messageDeletedDetails") or {}).get("deletedMessageId")
                self.memory.remove("youtube", gone)
                self.recent = [c for c in self.recent if c.id != gone]
            elif (kind == "textMessageEvent" or kind in GIFTS) and a.get("channelId") and not a.get("isChatOwner"):
                c = Comment("youtube", i["id"], a["channelId"], a.get("displayName") or "",
                            s.get("displayMessage") or "", "gift" if kind in GIFTS else "comment")
                if self.memory.add(c):
                    new += 1
                    self.recent = (self.recent + [c])[-50:]
        if new:
            self._set("receiving", self.count + new)

    def follow(self, key: str, channel: dict, chat: str) -> float:
        """Receive until the stream ends. Returns the seconds to wait before the next look."""
        if self.place[0] != chat:
            self.place = (chat, None)
            self.count = 0
            self.recent = []
        self._set("receiving")
        while self.active() and self.channel is channel and not self._stop.is_set():
            began = self.clock()
            p = {"liveChatId": chat, "part": "id,snippet,authorDetails", "hl": "ja"}
            if self.place[1]:
                p["pageToken"] = self.place[1]
            try:
                for d in self.stream(key, p):
                    self.take(d.get("items") or [])
                    self.place = (chat, d.get("nextPageToken") or self.place[1])
                    if d.get("offlineAt"):
                        return LOOK_S
            except FetchError as e:
                if e.status in (400, 403, 404):  # the chat ended or was closed
                    self.place = (None, None)
                    return LOOK_S
                raise
            self._stop.wait(max(0, 5 - (self.clock() - began)))  # never ask in a tight loop
        return 1

    def step(self) -> float:
        """One look. Returns the seconds to wait."""
        self.memory.purge()
        channel = self.channel
        if channel is None or not keybox.saved(self.key_file):
            self._set("off")
            return 10
        if not self.active():
            self._set("waiting")
            return 5
        key, why = self._key()
        if key is None:
            self._set(why)
            return LOOK_S
        try:
            chat = self.find(key, channel["uploads"])
            if chat is None:
                self._set("looking")
                return LOOK_S
            return self.follow(key, channel, chat)
        except FetchError as e:
            word = keybox.why(e)
            self._set(word)
            return {"refused": 300, "no_connection": 15}.get(word, LOOK_S)

    def start(self) -> None:
        def loop():
            while not self._stop.is_set():
                try:
                    wait = self.step()
                except Exception as e:  # keep going; keep only the type name
                    self.failure, wait = type(e).__name__, LOOK_S
                    self._set("failed")
                self._kick.wait(wait)
                self._kick.clear()
        self._thread = threading.Thread(target=loop, name="youtube-live", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._kick.set()
        if self._thread is not None:
            self._thread.join(2)

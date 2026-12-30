"""TASK-32: live comments from YouTube. Made-up answers only; nothing goes to the network."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.dirname(HERE), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import keybox  # noqa: E402
from net_fetch import FetchError  # noqa: E402
from server import make_server  # noqa: E402
from test_settings import KEY, FakeHead  # noqa: E402
from youtube_live import Live, answers, parse_channel  # noqa: E402

UC = "UC" + "a" * 22


def item(n, text="hi", kind="textMessageEvent", user="u1", owner=False, **snippet):
    return {"id": n, "snippet": dict(snippet, type=kind, displayMessage=text),
            "authorDetails": {"channelId": user, "displayName": "name", "isChatOwner": owner}}


class Site:
    """Stands in for YouTube."""

    def __init__(self):
        self.asked, self.batches, self.videos = [], [], []

    def get(self, key, path, params):
        self.asked.append(path)
        if path == "channels":
            if params.get("forHandle") == "@nobody":
                return {}
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": v["id"]}} for v in self.videos]}
        return {"items": self.videos}

    def stream(self, key, params):
        self.asked.append(params.get("pageToken"))
        batch = self.batches.pop(0)
        if isinstance(batch, Exception):
            raise batch
        yield from batch


def make_live(folder, site, active=lambda: True):
    key = os.path.join(folder, "key.bin")
    keybox.save(key, KEY)
    return Live(key, os.path.join(folder, "channel.json"), os.path.join(folder, "v.db"), active,
                get=site.get, stream=site.stream)


class YoutubeTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.site, self.on = Site(), True
        self.live = make_live(self.dir, self.site, lambda: self.on)
        self.addCleanup(self.live.memory.close)
        self.site.videos = [
            {"id": "a", "snippet": {"liveBroadcastContent": "upcoming"},
             "liveStreamingDetails": {"activeLiveChatId": "planned"}},
            {"id": "b", "snippet": {"liveBroadcastContent": "live"},
             "liveStreamingDetails": {"activeLiveChatId": "chat"}}]

    def test_ways_to_write_a_channel(self):
        for text, want in (("@abc", "@abc"), (" https://www.youtube.com/@abc/live ", "@abc"),
                           ("https://youtube.com/@%E3%81%82?si=1", "@\u3042"), (UC, UC),
                           ("https://www.youtube.com/channel/" + UC, UC)):
            with self.subTest(text=text):
                self.assertEqual(want, parse_channel(text)[0])
        for bad in ("", "abc", "https://example.com/@abc", "@a b", None):
            with self.subTest(bad=bad):
                self.assertIsNone(parse_channel(bad))

    def test_answers_come_out_when_complete(self):
        """A letter and an answer may be cut anywhere by the network."""
        raw = json.dumps([{"a": "\u3042"}, {"b": 2}], ensure_ascii=False).encode("utf-8")
        self.assertEqual([{"a": "\u3042"}, {"b": 2}], list(answers(raw[i:i + 1] for i in range(len(raw)))))
        self.assertEqual({"a": 1}, next(answers(iter([b'[{"a": 1}', b"never read"]))))

    def test_nothing_is_asked_without_a_channel_or_obs(self):
        self.live.step()
        self.assertEqual(("off", []), (self.live.state, self.site.asked))
        self.live.set_channel("@abc")
        self.on, self.site.asked = False, []
        self.live.step()
        self.assertEqual(("waiting", []), (self.live.state, self.site.asked))

    def test_only_a_stream_that_is_live_is_followed(self):
        self.live.set_channel("@abc")
        self.assertEqual("chat", self.live.find("k", "UU1"))
        self.site.videos.pop()
        self.live.step()
        self.assertEqual("looking", self.live.state)

    def test_comments_are_kept_once_and_reading_goes_on_after_a_break(self):
        self.live.set_channel("@abc")
        self.site.batches = [
            [{"items": [item("1"), item("2", "mine", owner=True), item("3", "thanks", "superChatEvent")],
              "nextPageToken": "t1"}, {"items": [], "nextPageToken": "t2"}],
            FetchError("network")]
        self.live.clock = iter(range(0, 1000, 10)).__next__
        self.live.step()
        self.assertEqual(("no_connection", 2), (self.live.state, self.live.count))
        self.site.batches = [[{"items": [
            item("3", "thanks", "superChatEvent"), item("4", "new", user="u2"),
            item("5", "", "messageDeletedEvent", messageDeletedDetails={"deletedMessageId": "1"})],
            "nextPageToken": "t3", "offlineAt": "x"}]]
        self.live.step()
        self.assertEqual("t2", self.site.asked[-1])
        self.assertEqual(3, self.live.count)
        self.assertEqual(["thanks"], self.live.memory.about("youtube", "u1")["comments"])
        self.assertEqual(["new"], self.live.memory.about("youtube", "u2")["comments"])

    def test_channel_is_registered_from_the_settings_screen(self):
        srv = make_server(FakeHead(self.live.key_file), 0, tick_s=3600)
        srv.hub.live = self.live
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.hub.stop)
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]
        for text, word, name in (("@abc", "channel_saved", "@abc"), ("abc", "bad_channel", "@abc"),
                                 ("@nobody", "channel_not_found", "@abc"), ("", "channel_removed", None)):
            with self.subTest(text=text):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                self.addCleanup(c.close)
                c.request("POST", "/settings", json.dumps({"youtube": "channel", "channel": text}),
                          {"Origin": "http://127.0.0.1:%d" % port})
                got = json.loads(c.getresponse().read())
                self.assertEqual((word, name), (got["result"], got["live"]["channel"]))
                with open(self.live.channel_file, encoding="utf-8") as f:
                    self.assertEqual(name, (json.load(f) or {}).get("name"))


if __name__ == "__main__":
    unittest.main()

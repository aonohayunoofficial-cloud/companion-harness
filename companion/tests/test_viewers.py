"""TASK-32: comments, notes and nicknames, with made-up comments only."""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from viewers import DAY, Comment, Memory, pump


class FakeSource:
    def __init__(self, *batches):
        self.batches = list(batches)

    def read(self):
        return self.batches.pop(0) if self.batches else []


class ViewersTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "v.db")
        self.now = 1000.0
        self.count = 0
        self.m = Memory(self.path, lambda: self.now)
        self.addCleanup(lambda: self.m.close())

    def comment(self, user, text, site="youtube", name="name"):
        self.count += 1
        c = Comment(site, "c%d" % self.count, user, name, text)
        self.assertTrue(self.m.add(c))
        return c

    def test_source_can_be_swapped_and_repeats_are_dropped(self):
        """A reconnect sends old comments again; they must not be handled twice."""
        a = Comment("youtube", "1", "u", "n", "hello")
        b = Comment("twitch", "1", "u", "n", "gift", "gift")
        src = FakeSource([a, b], [a])
        self.assertEqual(pump(src, self.m), [a, b])
        self.assertEqual(pump(src, self.m), [])

    def test_nickname_in_the_middle_joins_both_sides(self):
        """Notes from before the call and from an earlier stream end up in one person."""
        self.comment("u1", "old talk")
        self.m.call("youtube", "u1", "Mike")
        self.m.react("youtube", "u1", "birthday is May 3")
        self.now += 31 * DAY
        self.comment("u1", "I got a cat", name="new name")
        self.comment("u1", "never answered", name="new name")
        self.assertIsNone(self.m.about("youtube", "u1")["nickname"])
        self.m.react("youtube", "u1", "has a cat")
        self.assertEqual(self.m.call("youtube", "u1", "Mike")["result"], "joined")
        self.m.react("youtube", "u1", "likes tea")
        got = self.m.about("youtube", "u1")
        self.assertEqual(got["nickname"], "Mike")
        self.assertEqual(got["name"], "new name")
        self.assertEqual(got["notes"], ["birthday is May 3", "has a cat", "likes tea"])
        self.assertEqual(got["comments"], ["I got a cat", "never answered"])

    def test_expired_comments_and_ids_go_but_notes_stay(self):
        """Each site has its own limit, also when the program was closed at that time."""
        self.comment("t", "twitch secret", "twitch")
        self.comment("y", "youtube text")
        pid = self.m.call("twitch", "t", "Tom")["pid"]
        self.m.react("twitch", "t", "likes games")
        self.m.close()
        self.now += DAY
        self.m = Memory(self.path, lambda: self.now)
        self.assertEqual(self.m.about("twitch", "t")["comments"], [])
        self.assertIsNone(self.m.about("twitch", "t")["pid"])
        self.assertEqual(self.m.notes(pid), ["likes games"])
        self.assertEqual(self.m.about("youtube", "y")["comments"], ["youtube text"])
        with open(self.path, "rb") as f:
            self.assertNotIn(b"twitch secret", f.read())
        self.now += 29 * DAY
        self.assertEqual(self.m.about("youtube", "y")["comments"], [])

    def test_same_nickname_on_another_live_id_is_asked(self):
        """A wrong join would tell one viewer about another."""
        self.comment("u1", "a")
        self.comment("u2", "b")
        self.m.call("youtube", "u1", "Mike")
        self.m.react("youtube", "u1", "private")
        self.assertEqual(self.m.call("youtube", "u2", "Mike")["result"], "ask")
        self.assertEqual(self.m.call("youtube", "u1", "Ken")["result"], "ask")
        self.assertEqual(self.m.about("youtube", "u2")["notes"], [])
        self.assertEqual(self.m.about("youtube", "u1")["nickname"], "Mike")

    def test_a_wrong_join_can_be_undone(self):
        """Old notes stay with the nickname; notes from the wrong viewer leave."""
        self.comment("u1", "a")
        pid = self.m.call("youtube", "u1", "Mike")["pid"]
        self.m.react("youtube", "u1", "old")
        self.now += 31 * DAY
        self.comment("u2", "b")
        self.m.react("youtube", "u2", "before")
        jid = self.m.call("youtube", "u2", "Mike")["jid"]
        self.m.react("youtube", "u2", "after")
        self.assertTrue(self.m.undo(jid))
        self.assertEqual(self.m.notes(pid), ["old"])
        got = self.m.about("youtube", "u2")
        self.assertIsNone(got["nickname"])
        self.assertEqual(got["notes"], ["before", "after"])

    def test_forget_removes_one_person_only(self):
        """When a viewer asks to be forgotten, nothing about them stays."""
        self.comment("u1", "a")
        self.comment("u2", "b")
        pid = self.m.call("youtube", "u1", "Mike")["pid"]
        self.m.react("youtube", "u1", "note")
        self.m.react("youtube", "u2", "other")
        self.m.forget(pid)
        self.assertEqual(self.m.about("youtube", "u1"),
                         {"pid": None, "nickname": None, "name": None, "notes": [], "comments": []})
        self.assertEqual(self.m.notes(pid), [])
        self.assertEqual(self.m.about("youtube", "u2")["notes"], ["other"])


if __name__ == "__main__":
    unittest.main()

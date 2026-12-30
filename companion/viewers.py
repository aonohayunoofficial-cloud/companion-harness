"""viewers.py - live comments and what is remembered about viewers (TASK-32, DESIGN v0.30).

Comments are outside text: this module only stores them and never acts on them.
Notes come only from what the streamer said. Site IDs are kept apart from the notes, so an ID
can expire while the note and the nickname stay.
"""
from __future__ import annotations

import collections
import sqlite3
import time

# kind: "comment" | "gift". A source is any object whose read() returns a list of new Comments.
Comment = collections.namedtuple("Comment", "site id user_id name text kind", defaults=("comment",))

DAY = 86400
# How long comments and IDs may stay after the site last sent them
KEEP_S = {"youtube": 30 * DAY, "twitch": DAY, "twitcasting": DAY}

TABLES = """
CREATE TABLE IF NOT EXISTS comments (site TEXT, id TEXT, user_id TEXT, name TEXT, text TEXT,
    kind TEXT, at REAL, expires REAL, PRIMARY KEY (site, id));
CREATE TABLE IF NOT EXISTS people (pid INTEGER PRIMARY KEY AUTOINCREMENT, nickname TEXT);
CREATE TABLE IF NOT EXISTS links (site TEXT, user_id TEXT, name TEXT, pid INTEGER, jid INTEGER,
    expires REAL, PRIMARY KEY (site, user_id));
CREATE TABLE IF NOT EXISTS notes (nid INTEGER PRIMARY KEY AUTOINCREMENT, pid INTEGER, text TEXT,
    at REAL, jid INTEGER);
CREATE TABLE IF NOT EXISTS joins (jid INTEGER PRIMARY KEY AUTOINCREMENT, pid INTEGER, at REAL);
"""


def pump(source, memory) -> list:
    """Move new comments from any source into the memory. Repeated ones are dropped."""
    return [c for c in source.read() if memory.add(c)]


class Memory:
    """One SQLite file. Calls must not overlap; the caller holds the lock."""

    def __init__(self, path: str, clock=time.time):
        self.clock = clock
        # the server calls the head from several threads, one at a time
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA secure_delete = ON").fetchall()  # deleted text leaves the file too
        self.db.executescript(TABLES)
        self.purge()

    def close(self) -> None:
        self.db.close()

    def purge(self) -> None:
        """Delete comments and IDs past their time. Notes and nicknames stay."""
        now = self.clock()
        with self.db:
            self.db.execute("DELETE FROM comments WHERE expires <= ?", (now,))
            self.db.execute("DELETE FROM links WHERE expires <= ?", (now,))

    def _one(self, sql: str, *args):
        return self.db.execute(sql, args).fetchone()

    def _link(self, site: str, user_id: str):
        return self._one("SELECT * FROM links WHERE site = ? AND user_id = ?", site, user_id)

    def _last(self, site: str, user_id: str):
        return self._one("SELECT * FROM comments WHERE site = ? AND user_id = ? "
                         "ORDER BY rowid DESC LIMIT 1", site, user_id)

    def _person(self, nickname=None) -> int:
        return self.db.execute("INSERT INTO people (nickname) VALUES (?)", (nickname,)).lastrowid

    def _add_link(self, last, pid: int, jid=None) -> None:
        self.db.execute("INSERT INTO links VALUES (?, ?, ?, ?, ?, ?)",
                        (last["site"], last["user_id"], last["name"], pid, jid, last["expires"]))

    def add(self, c: Comment) -> bool:
        """Store one comment. False when it is already there."""
        self.purge()
        now = self.clock()
        expires = now + KEEP_S[c.site]
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO comments VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                  (c.site, c.id, c.user_id, c.name, c.text, c.kind, now, expires))
            if cur.rowcount != 1:
                return False
            self.db.execute("UPDATE links SET name = ?, expires = ? WHERE site = ? AND user_id = ?",
                            (c.name, expires, c.site, c.user_id))
        return True

    def remove(self, site: str, comment_id) -> None:
        """The site deleted this comment."""
        with self.db:
            self.db.execute("DELETE FROM comments WHERE site = ? AND id = ?", (site, comment_id))

    def react(self, site: str, user_id: str, fact: str):
        """The streamer spoke about this viewer: keep the fact. None for an unknown viewer."""
        self.purge()
        link = self._link(site, user_id)
        last = self._last(site, user_id)
        if link is None and last is None:
            return None
        with self.db:
            if link is None:  # no nickname yet: a nameless person holds the note
                pid, jid = self._person(), None
                self._add_link(last, pid)
            else:
                pid, jid = link["pid"], link["jid"]
            return self.db.execute("INSERT INTO notes (pid, text, at, jid) VALUES (?, ?, ?, ?)",
                                   (pid, fact, self.clock(), jid)).lastrowid

    def call(self, site: str, user_id: str, nickname: str) -> dict:
        """The streamer called this viewer by a nickname: join today's notes with the old ones.
        "ask" = another person may be meant, so nothing is changed."""
        self.purge()
        nickname = nickname.strip()
        link = self._link(site, user_id)
        last = self._last(site, user_id)
        if not nickname or (link is None and last is None):
            return {"result": "unknown"}
        if link is not None:
            now_called = self._one("SELECT nickname FROM people WHERE pid = ?", link["pid"])["nickname"]
            if now_called is not None:
                return {"result": "same" if now_called == nickname else "ask"}
        found = self.db.execute("SELECT pid FROM people WHERE nickname = ?", (nickname,)).fetchall()
        if len(found) > 1 or (found and self._one("SELECT 1 FROM links WHERE pid = ?", found[0]["pid"])):
            return {"result": "ask"}  # the nickname already belongs to another live ID
        with self.db:
            pid = found[0]["pid"] if found else self._person(nickname)
            jid = self.db.execute("INSERT INTO joins (pid, at) VALUES (?, ?)", (pid, self.clock())).lastrowid
            if link is None:
                self._add_link(last, pid, jid)
            else:
                self.db.execute("UPDATE notes SET pid = ?, jid = ? WHERE pid = ?", (pid, jid, link["pid"]))
                self.db.execute("UPDATE links SET pid = ?, jid = ? WHERE pid = ?", (pid, jid, link["pid"]))
                self.db.execute("DELETE FROM people WHERE pid = ?", (link["pid"],))
        return {"result": "joined", "pid": pid, "jid": jid}

    def undo(self, jid: int) -> bool:
        """Take back one join. Notes made through it, before or after, go to a nameless person."""
        self.purge()
        join = self._one("SELECT pid FROM joins WHERE jid = ?", jid)
        if join is None:
            return False
        with self.db:
            pid = self._person()
            self.db.execute("UPDATE notes SET pid = ?, jid = NULL WHERE jid = ?", (pid, jid))
            self.db.execute("UPDATE links SET pid = ?, jid = NULL WHERE jid = ?", (pid, jid))
            self.db.execute("DELETE FROM joins WHERE jid = ?", (jid,))
            self.db.execute("DELETE FROM people WHERE pid IN (?, ?) AND pid NOT IN (SELECT pid FROM notes) "
                            "AND pid NOT IN (SELECT pid FROM links)", (pid, join["pid"]))
        return True

    def about(self, site: str, user_id: str) -> dict:
        """All that is known now about the sender of a comment."""
        self.purge()
        link, last = self._link(site, user_id), self._last(site, user_id)
        person = self._one("SELECT * FROM people WHERE pid = ?", link["pid"]) if link else None
        known = link or last
        return {"pid": person["pid"] if person else None,
                "nickname": person["nickname"] if person else None,
                "name": known["name"] if known else None,
                "notes": self.notes(person["pid"]) if person else [],
                "comments": [r["text"] for r in self.db.execute(
                    "SELECT text FROM comments WHERE site = ? AND user_id = ? ORDER BY rowid",
                    (site, user_id))]}

    def notes(self, pid: int) -> list:
        return [r["text"] for r in self.db.execute(
            "SELECT text FROM notes WHERE pid = ? ORDER BY nid", (pid,))]

    def forget(self, pid: int) -> None:
        """Delete a person: notes, nickname, IDs and the comments of those IDs."""
        with self.db:
            self.db.execute("DELETE FROM comments WHERE EXISTS (SELECT 1 FROM links WHERE links.pid = ? "
                            "AND links.site = comments.site AND links.user_id = comments.user_id)", (pid,))
            for table in ("links", "notes", "joins", "people"):
                self.db.execute("DELETE FROM " + table + " WHERE pid = ?", (pid,))

"""TASK-31: an open page learns that the companion was updated."""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CO = os.path.dirname(HERE)
if CO not in sys.path:
    sys.path.insert(0, CO)
from server import Hub, page_id  # noqa: E402


class FakeHead:
    model_name = "m"
    busy = False
    cfg = {}

    def event(self, type_, **payload):
        return dict(payload, type=type_)

    def pending_events(self):
        return []


class FakeConn:
    def __init__(self):
        self.got = []

    def send_json(self, e):
        self.got.append(e)
        return True


class PageTest(unittest.TestCase):
    def test_id_changes_with_either_file(self):
        d = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, d, True)
        a, b = os.path.join(d, "a"), os.path.join(d, "b")
        seen = []
        for one, two in (("1", "2"), ("1", "2"), ("1", "3"), ("4", "3")):
            for path, text in ((a, one), (b, two)):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            seen.append(page_id(a, b))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(3, len(set(seen)))

    def test_id_is_sent_on_connect(self):
        hub, conn = Hub(FakeHead(), "unused"), FakeConn()
        hub.initial(conn)
        self.assertNotIn("page", conn.got[0])
        hub.page_id = "x"
        hub.initial(conn)
        self.assertEqual("x", conn.got[1]["page"])


if __name__ == "__main__":
    unittest.main()

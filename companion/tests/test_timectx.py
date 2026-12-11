"""test_timectx.py - elapsed-time wording (2026-12-11).

Expected strings are fixed by hand. Japanese is written as \\u escapes so this
file stays ASCII. 2026-12-07 is a Monday.
"""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from timectx import describe  # noqa: E402

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 7, 22, 0, 0, tzinfo=JST)
TODAY, YESTERDAY = "\u4eca\u65e5", "\u6628\u65e5"
L, R, SEP = "\uff08", "\uff09", "\u3001"
WITHIN_1M = "1\u5206\u4ee5\u5185"  # "1 pun inai"


def mins(n):
    return "%d\u5206\u524d" % n


def about_h(n):
    return "\u7d04%d\u6642\u9593\u524d" % n


def days(n):
    return "%d\u65e5\u524d" % n


def want(stamp, label, elapsed):
    return stamp + L + (label + SEP if label else "") + elapsed + R


def ago(**kw):
    return (NOW - timedelta(**kw)).isoformat()


class DescribeTests(unittest.TestCase):
    def test_under_a_minute(self):
        self.assertEqual(describe(ago(seconds=30), NOW), want("2026-12-07 21:59", TODAY, WITHIN_1M))

    def test_minutes_edge(self):
        self.assertEqual(describe(ago(minutes=59, seconds=59), NOW), want("2026-12-07 21:00", TODAY, mins(59)))
        self.assertEqual(describe(ago(minutes=60), NOW), want("2026-12-07 21:00", TODAY, about_h(1)))

    def test_hours_round_half_up(self):
        self.assertEqual(describe(ago(minutes=89), NOW), want("2026-12-07 20:31", TODAY, about_h(1)))
        self.assertEqual(describe(ago(minutes=90), NOW), want("2026-12-07 20:30", TODAY, about_h(2)))

    def test_across_midnight(self):
        now = datetime(2026, 12, 8, 0, 10, 0, tzinfo=JST)
        self.assertEqual(describe("2026-12-07T23:50:00+09:00", now), want("2026-12-07 23:50", YESTERDAY, mins(20)))

    def test_48_hours_edge(self):
        self.assertEqual(describe(ago(hours=47, minutes=59), NOW), want("2026-12-05 22:01", "", about_h(48)))
        self.assertEqual(describe(ago(hours=48), NOW), want("2026-12-05 22:00", "", days(2)))
        self.assertEqual(describe(ago(days=10), NOW), want("2026-11-27 22:00", "", days(10)))

    def test_other_time_zone(self):
        self.assertEqual(describe("2026-12-07T12:00:00+00:00", NOW), want("2026-12-07 21:00", TODAY, about_h(1)))

    def test_left_out(self):
        for bad in ("2026-12-07T22:00:01+09:00", "2026-12-07T21:00:00", "not a time", "", None, 5):
            with self.subTest(bad=bad):
                self.assertIsNone(describe(bad, NOW))


if __name__ == "__main__":
    unittest.main()

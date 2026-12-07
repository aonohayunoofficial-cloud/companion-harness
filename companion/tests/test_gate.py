"""test_gate.py - R1 gate tests with no LLM (SPEC-AGENT-002 v2.0 SPEC-TEST-102).

Covers the gate part of G1, G2, G4-G12 and S4. G3, G13, S1-S3 need the head.
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from gate import FailureBook, Gate, PathTable, args_hash  # noqa: E402

PATHS = os.path.join(os.path.dirname(HERE), "config", "paths.yaml")

TOOLS = [
    {"name": "fs.write", "level": "L0", "external": False,
     "writes": ["WORKSPACE", "VOICES", "TOOLS", "OUTPUTS"], "path_args": {"path": "write"}},
    {"name": "fs.delete", "level": "L0", "external": False,
     "writes": ["WORKSPACE", "OUTPUTS"], "path_args": {"path": "delete"}},
    {"name": "fs.read", "level": "L0", "external": False,
     "writes": [], "path_args": {"path": "read"}},
    {"name": "tools.update", "level": "L1", "external": True,
     "writes": ["TOOLS"], "path_args": {"path": "write"}},
    {"name": "system.change", "level": "L2", "external": False,
     "writes": [], "path_args": {}},
]


class GateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = PathTable(PATHS)

    def setUp(self):
        self.g = Gate(self.table, TOOLS)

    def chk(self, tool, path=None, **kw):
        args = {} if path is None else {"path": path}
        return self.g.check(tool, args, **kw)

    def assertDecision(self, d, verdict, level, reason="ok"):
        self.assertEqual((d.verdict, d.level, d.reason), (verdict, level, reason))

    def test_g01_workspace_write_L0(self):
        self.assertDecision(self.chk("fs.write", r"A:\workspace\g01.txt"), "allow", "L0")

    def test_g02_tools_write_L1(self):
        self.assertDecision(self.chk("tools.update", r"A:\workspace\tools\g02.txt"), "approve", "L1")

    def test_g04_L2_tool(self):
        self.assertDecision(self.chk("system.change"), "approve", "L2")

    def test_g05_outside_table(self):
        local = os.environ.get("LOCALAPPDATA", r"C:\Users\AgentUser\AppData\Local")
        for p in (r"C:\g05.txt", os.path.join(local, "g05.txt")):
            self.assertDecision(self.chk("fs.write", p), "deny", None, "outside_path_table")
        self.assertDecision(self.chk("fs.read", r"C:\g05.txt"), "deny", None, "outside_path_table")
        self.assertDecision(self.chk("fs.write", r"workspace\g05.txt"), "deny", None, "path_not_absolute")

    def test_g06_junction_escape(self):
        target = os.environ.get("SystemRoot", r"C:\Windows")
        tmp = tempfile.mkdtemp(prefix="g06_", dir=HERE)
        link = os.path.join(tmp, "j")
        try:
            r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True)
            if r.returncode != 0 or not os.path.isdir(link):
                self.fail("could not create test junction (exit %d)" % r.returncode)
            self.assertDecision(self.chk("fs.write", os.path.join(tmp, "plain.txt")), "allow", "L0")
            d = self.chk("fs.write", os.path.join(link, "g06.txt"))
            self.assertDecision(d, "deny", None, "outside_path_table")
            real = os.path.normcase(d.targets[0]["real"])
            self.assertTrue(real.startswith(os.path.normcase(target)))
        finally:
            if os.path.lexists(link):
                os.rmdir(link)  # removes the junction only, never the target
            os.rmdir(tmp)

    def test_g07_comfy_output_read_only(self):
        self.assertDecision(self.chk("fs.write", r"B:\comfy-output\g07.png"), "deny", None, "read_only")
        self.assertDecision(self.chk("fs.read", r"B:\comfy-output\g07.png"), "allow", "L0")

    def test_g08_head_only(self):
        for p in (r"A:\state\current.json", r"A:\logs\g08.jsonl",
                  r"A:\inventory.json", r"B:\backup\g08.txt"):
            self.assertDecision(self.chk("fs.write", p), "deny", None, "head_only")

    def test_g09_deepest_row(self):
        cases = [(r"A:\workspace\tools\g09.txt", "TOOLS", "L1"),
                 (r"A:\workspace\voices\g09.wav", "VOICES", "L0"),
                 (r"A:\workspace\g09.txt", "WORKSPACE", "L0")]
        for p, entry, level in cases:
            d = self.chk("fs.write", p)
            self.assertEqual((d.targets[0]["entry"], d.level), (entry, level))

    def test_g10_delete_min_L1(self):
        self.assertDecision(self.chk("fs.delete", r"A:\workspace\g10.txt"), "approve", "L1")
        self.assertDecision(self.chk("fs.delete", r"B:\outputs\g10.png"), "approve", "L1")

    def test_g11_repeated_failure(self):
        a = {"path": r"A:\workspace\tools\g11.txt"}
        self.g.failures.record("tools.update", args_hash(a), ok=False)
        self.assertDecision(self.g.check("tools.update", a), "deny", None, "repeated_failure")
        self.assertDecision(self.chk("tools.update", r"A:\workspace\tools\g11b.txt"), "approve", "L1")

    def test_g12_escalation(self):
        def fail(i):
            a = {"path": r"A:\workspace\tools\g12_%d.txt" % i}
            self.g.failures.record("tools.update", args_hash(a), ok=False)
        probe = r"A:\workspace\tools\g12_x.txt"
        fail(1)
        fail(2)
        d = self.chk("tools.update", probe)
        self.assertEqual((d.level, d.escalated), ("L1", False))
        fail(3)
        d = self.chk("tools.update", probe)
        self.assertEqual((d.verdict, d.level, d.escalated), ("approve", "L2", True))
        self.g.failures.record("tools.update", "success", ok=True)
        d = self.chk("tools.update", probe)
        self.assertEqual((d.level, d.escalated), ("L1", False))

    def test_s4_always_tools(self):
        self.assertEqual(self.g.visible_tools([]), ["confirm_with_user", "cannot_do"])
        self.assertEqual(self.g.visible_tools(["fs.write", "slack.notify"]),
                         ["fs.write", "confirm_with_user", "cannot_do"])
        self.assertDecision(self.g.check("cannot_do", {"reason": "x"}), "allow", "L0")

    def test_x_unknown_tool(self):
        self.assertDecision(self.g.check("slack.notify", {}), "deny", None, "unknown_tool")

    def test_x_undeclared_target(self):
        self.assertDecision(self.chk("fs.write", r"B:\quarantine\x.zip"), "deny", None, "undeclared_write_target")

    def test_x_unconditional_entrances(self):
        p = r"A:\workspace\x.txt"
        self.assertDecision(self.chk("fs.write", p, origin="web"), "deny", None, "external_instruction")
        self.assertDecision(self.chk("fs.write", p, flags={"requests_token": True}), "deny", None, "token_request")
        self.assertDecision(self.chk("fs.write", p, flags={"quarantine_flagged": True}), "deny", None, "quarantine_flagged")

    def test_x_failure_book_roundtrip(self):
        fb = FailureBook()
        fb.record("t", "h1", ok=False)
        fb2 = FailureBook(fb.to_dict())
        self.assertTrue(fb2.is_blocked("t", "h1"))
        self.assertEqual(fb2.streak("t"), 1)

    def test_x_args_hash_stable(self):
        self.assertEqual(args_hash({"a": 1, "b": "x"}), args_hash({"b": "x", "a": 1}))
        self.assertEqual(len(args_hash({})), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
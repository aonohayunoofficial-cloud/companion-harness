"""test_face.py - TASK-17: 返事の気持ちに合わせて表情を出す。本物の LLM は使わない。"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import faces  # noqa: E402
import head as head_mod  # noqa: E402


def page(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class FakeLLM:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.system = []
        self.users = []

    def chat(self, messages, specs):
        self.system.append(messages[0]["content"])
        self.users.append([m["content"] for m in messages if m["role"] == "user"][-1])
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def said(text):
    return {"role": "assistant", "content": text}


class FaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="face_", dir=HERE)
        self.addCleanup(shutil.rmtree, self.tmp)

    def build(self, llm, avatar=True):
        dirs = {k: os.path.join(self.tmp, k) for k in ("state_dir", "logs_dir", "memory_dir")}
        for d in dirs.values():
            os.makedirs(d, exist_ok=True)
        cfg = {"paths": dirs, "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
               "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
               "approval": {"l1_timeout_s": 120}, "tools": [],
               "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5}}
        if avatar:
            cfg["avatar"] = {"vrm": "x.vrm"}
        path = os.path.join(self.tmp, "head.yaml")
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f)
        with mock.patch.object(head_mod, "load_llm", return_value=("mock", llm)):
            return head_mod.build_head(path)

    def test_read(self):
        """目印は形が少し崩れても必ず消す。知らない名前は「ふつう」にする。"""
        for raw, want in (("[face:shy] えへへ", ("えへへ", "shy", "weak")),
                          ("[Face: cry strong]\nそんな", ("そんな", "cry", "strong")),
                          ("[face:angry]はい", ("はい", "normal", "weak")),
                          ("はい[face:smile]", ("はい", "smile", "weak")),
                          ("[cry] はい", ("はい", "cry", "weak")),
                          ("[down strong]はい", ("はい", "down", "strong")),
                          ("本当に申し訳ないです", ("本当に申し訳ないです", "down", "weak")),
                          ("[face:normal] ごめんね", ("ごめんね", "normal", "weak")),
                          ("はい", ("はい", "normal", "weak"))):
            text, f = faces.read(raw, "reply")
            self.assertEqual((text, f["face"], f["face_level"]), want)
        self.assertEqual(faces.read("[face:shy]x", "tool_result"), ("[face:shy]x", {}))

    def test_strong_tag(self):
        """「強い」の書き方が少し崩れても読み取り、画面には出さない。"""
        for raw in ("[face:cry strong] うん", "[cry strong] うん", "[cry: strong] うん", "[cry, strong]うん"):
            text, f = faces.read(raw, "reply")
            self.assertEqual((text, f["face"], f["face_level"]), ("うん", "cry", "strong"))

    def test_strong_faces(self):
        """弱い気持ちに強い形を混ぜるのは笑顔と照れだけ。軽い話で号泣させないため。"""
        self.assertIn('const MIX = ["smile", "shy"];', page("avatar.html"))
        self.assertIn("[face:cry strong]", faces.RULE)
        self.assertIn("[face:cry strong]", faces.REMIND)

    def test_patterns(self):
        """どの気持ちにも 2 つ以上の形があり、LLM に教える名前と画面の名前がそろう。"""
        ids = re.findall(r'F\("([a-z]+)(\d+)"', page("avatar.html"))
        self.assertEqual(len(ids), 18)
        self.assertEqual({n for n, _ in ids}, set(faces.NAMES))
        for n in faces.NAMES:
            self.assertGreaterEqual(sum(1 for x, _ in ids if x == n), 2)
            self.assertIn("- %s:" % n, faces.RULE)
        self.assertIn('type: "face"', page("console.html"))

    def test_chat(self):
        """返事には LLM の選んだ表情、断る時は困り、失敗した時は落ち込みが付く。"""
        no = {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "cannot_do", "arguments": {"reason": "できません"}}}]}
        llm = FakeLLM(said("[face:shy strong] うれしい"), no, RuntimeError("x"))
        h = self.build(llm)
        got = [h.handle_user_message("a")[-1] for _ in range(3)]
        self.assertEqual([(e["face"], e["face_level"]) for e in got],
                         [("shy", "strong"), ("trouble", "weak"), ("down", "weak")])
        self.assertEqual([e["text"] for e in got[:2]], ["うれしい", "できません"])
        self.assertIn(faces.RULE.strip(), llm.system[0])
        self.assertTrue(all(faces.REMIND in u for u in llm.users))
        self.assertFalse(any(faces.REMIND in str(m.get("content")) for m in h.history))

    def test_without_avatar(self):
        """体を出さない設定では、LLM への指示も返事も今までどおり。"""
        llm = FakeLLM(said("[face:shy] はい"))
        e = self.build(llm, avatar=False).handle_user_message("a")[-1]
        self.assertNotIn("face", e)
        self.assertEqual(e["text"], "[face:shy] はい")
        self.assertNotIn(faces.RULE.strip(), llm.system[0])
        self.assertNotIn(faces.REMIND, llm.users[0])


if __name__ == "__main__":
    unittest.main()

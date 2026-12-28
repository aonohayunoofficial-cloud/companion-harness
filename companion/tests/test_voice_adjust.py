"""test_voice_adjust.py - TASK-17: チャットで頼んで声を変える。本物の声と LLM は使わない。"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import head as head_mod  # noqa: E402
from server import make_server  # noqa: E402
from tools_voice import adjust, make_voice_tools  # noqa: E402
from voice import PITCHES, SPEEDS, STYLES, Voice, tune  # noqa: E402

ECHO = '''
import json, sys
i, o = sys.stdin.buffer, sys.stdout.buffer
i.readline()
o.write(b'{"ready": true}\\n')
o.flush()
for line in i:
    d = b"RIFF" + line
    o.write(json.dumps({"size": len(d)}).encode() + b"\\n" + d)
    o.flush()
'''


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, specs):
        self.seen.append((json.dumps(messages, ensure_ascii=False), [s["function"]["name"] for s in specs]))
        return self.replies.pop(0)


def call(**args):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": "voice_adjust", "arguments": args}}]}


def said(text):
    return {"role": "assistant", "content": text}


class VoiceAdjustTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="voice_adjust_", dir=HERE)
        self.addCleanup(self.clean)

    def clean(self):
        """声の役を止めた直後は、ログがまだ使用中のことがある。10 秒待っても消せなければ失敗にして、
        止め忘れを見逃さない。"""
        for _ in range(100):
            try:
                shutil.rmtree(self.tmp)
                return
            except PermissionError:
                time.sleep(0.1)
        shutil.rmtree(self.tmp)

    def test_range(self):
        """数値は、ユーザーが聞いて A の声だと認めた範囲から出さない。"""
        self.assertEqual((min(SPEEDS.values()), max(SPEEDS.values())), (0.85, 1.2))
        self.assertEqual((min(PITCHES.values()), max(PITCHES.values())), (-1.5, 1.5))
        self.assertEqual(tune(None), {"duration": 1.0, "semitones": 0.0})
        self.assertEqual(tune({"speed": "x", "pitch": [], "style": "normal"}), tune(None))
        self.assertTrue(tune({"style": "whisper"})["whisper"])
        for s in STYLES.values():
            self.assertNotRegex(s.get("tag", ""), r"[\[\]<>]")

    def test_words(self):
        """決めた言葉だけを受け付け、頼まれていない項目には触らない。"""
        self.assertEqual(adjust({"speed": "slow", "pitch": None, "style": ""}),
                         {"result": "ok", "voice_update": {"speed": "slow"}})
        self.assertEqual(adjust({})["error"], "no_voice_setting")
        self.assertEqual(adjust({"speed": "3"})["error"], "bad_voice_setting")
        self.assertEqual(adjust({"style": ["calm"]})["error"], "bad_voice_setting")
        self.assertEqual(make_voice_tools({}), {})

    def build(self, llm):
        dirs = {k: os.path.join(self.tmp, k) for k in ("state_dir", "logs_dir", "memory_dir")}
        for d in dirs.values():
            os.makedirs(d, exist_ok=True)
        path = os.path.join(self.tmp, "head.yaml")
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump({
                "paths": dirs, "paths_table": os.path.join(ROOT, "config", "paths.yaml"),
                "system_prompt_file": os.path.join(ROOT, "prompts", "system.md"),
                "approval": {"l1_timeout_s": 120}, "tools": [], "voice": {"ref": "x"},
                "llm": {"max_tool_rounds": 5, "history_max_messages": 40, "timeout_s": 5}}, f)
        with mock.patch.object(head_mod, "load_llm", return_value=("mock", llm)):
            return head_mod.build_head(path)

    def test_chat(self):
        """頼むと変わり、前の設定と合わさり、再起動しても残り、LLM が今の設定を知っている。"""
        llm = FakeLLM([call(speed="slow"), said("うん"), call(pitch="low"), said("はい")])
        h = self.build(llm)
        events = h.handle_user_message("ゆっくり話して")
        self.assertEqual([e["text"] for e in events], ["うん"])
        self.assertIn("voice_adjust", llm.seen[0][1])
        h.handle_user_message("低くして")
        self.assertEqual(h.state["voice"], {"speed": "slow", "pitch": "low"})
        llm2 = FakeLLM([said("おはよう")])
        h2 = self.build(llm2)
        self.assertEqual(h2.state["voice"], {"speed": "slow", "pitch": "low"})
        h2.handle_user_message("おはよう")
        self.assertRegex(llm2.seen[0][0], r"pitch[^a-z]+low")

    def test_worker_gets_settings(self):
        """声を作るたびに今の設定を読む。変えた直後の文から効かせるため。"""
        fake = os.path.join(self.tmp, "echo.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write(ECHO)
        now = {}
        v = Voice({"python": sys.executable, "repo": self.tmp, "log": os.path.join(self.tmp, "log.txt")},
                  fake, settings=lambda: now)
        try:
            self.assertEqual(json.loads(v.make("うん")[4:]), {"duration": 1.0, "semitones": 0.0, "text": "うん"})
            now = {"speed": "slowest", "pitch": "high", "style": "calm"}
            got = json.loads(v.make("うん")[4:])
            self.assertEqual((got["duration"], got["semitones"], got["tag"]), (1.2, 0.75, STYLES["calm"]["tag"]))
        finally:
            v.stop()

    def test_server_reads_head(self):
        """画面の側は、頭が保存した設定をそのまま使う。"""
        h = SimpleNamespace(cfg={"voice": {"ref": "x"}}, model_name="mock", busy=False, tools={}, state={},
                            approvals=SimpleNamespace(expire=lambda: []))
        srv = make_server(h, 0, tick_s=60)
        try:
            self.assertIsNone(srv.hub.voice.settings())
            h.state["voice"] = {"speed": "fast"}
            self.assertEqual(srv.hub.voice.settings(), {"speed": "fast"})
        finally:
            srv.hub.stop()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

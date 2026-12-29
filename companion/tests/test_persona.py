"""TASK-17: the eight personalities (DESIGN v0.27)."""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import persona
from head import Head


class FakeLLM:
    """Gives the prepared replies in order and keeps what it was sent."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def chat(self, messages, tools):
        self.sent.append(json.loads(json.dumps(messages, ensure_ascii=False)))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return {"role": "assistant", "content": r}


class PersonaTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def head(self, *replies, name="優しい"):
        for d in ("state", "logs", "memory"):
            os.makedirs(os.path.join(self.dir, d), exist_ok=True)
        cfg = {"paths": {"state_dir": os.path.join(self.dir, "state"),
                         "logs_dir": os.path.join(self.dir, "logs"),
                         "memory_dir": os.path.join(self.dir, "memory")},
               "paths_table": os.path.join("config", "paths.yaml"),
               "system_prompt_file": os.path.join("prompts", "system.md"),
               "approval": {"l1_timeout_s": 120},
               "llm": {"max_tool_rounds": 5, "history_max_messages": 40},
               "persona": {"name": name, "first_person": "私", "drift": "normal"}}
        return Head(cfg, FakeLLM(*replies), "fake")

    def said(self, events):
        return [e["text"] for e in events if e["type"] == "say"]

    def test_file_has_eight_with_enough_patterns(self):
        """The user asked for 8 to 10 patterns for each personality and side."""
        people = persona.load()
        self.assertEqual(len(people), 8)
        for p in people.values():
            for side in ("usual", "other"):
                self.assertTrue(8 <= len(set(p[side])) <= 10)

    def test_no_pattern_returns_before_all_are_used(self):
        """Replies must not lean on one shape, also where one round meets the next."""
        p = persona.Persona({"name": "元気"}, random.Random(1))
        p.rate = 0.0
        got = [p.pick(p.now(None))[1] for _ in range(80)]
        for i in range(0, 80, 8):
            self.assertEqual(len(set(got[i:i + 8])), 8)
        self.assertTrue(all(a != b for a, b in zip(got, got[1:])))

    def test_note_is_sent_but_not_kept(self):
        """The rule and the pattern reach the LLM; the history keeps only the user's words."""
        h = self.head("うん、よかったね。")
        h.handle_user_message("うまくいったよ")
        sent = h.llm.sent[0]
        self.assertIn("大枠は「優しい」", sent[0]["content"])
        self.assertIn("今回の返し方", sent[-1]["content"])
        self.assertEqual(h.history[0]["content"], "うまくいったよ")

    def test_change_is_done_by_the_head_and_saved(self):
        """A setting request must not depend on the LLM."""
        h = self.head()
        for text in ("性格を毒舌にして", "一人称を俺にして", "ブレを多めにして"):
            h.handle_user_message(text)
        self.assertEqual(h.llm.sent, [])
        want = {"name": "毒舌", "first_person": "俺", "drift": "many"}
        self.assertEqual(h.current.read()["persona"], want)
        self.assertIsNone(h.persona.command("性格は優しい？"))
        self.assertIsNone(h.persona.command("元気にしてた？"))

    def test_bad_reply_is_said_again_once(self):
        """Mixed first person, another language and a casual refined voice are corrected."""
        for name, bad, good in (("元気", "俺もうれしい！", "私もうれしい！"),
                                ("元気", "나도好きだよ。", "私も好きだよ。"),
                                ("上品", "えっ、いきなり何。照れるじゃん。", "まあ、照れてしまいます。")):
            h = self.head(bad, good, name=name)
            self.assertEqual(self.said(h.handle_user_message("大好きだよ")), [good])
            self.assertEqual(len(h.llm.sent), 2)
            self.assertEqual(h.history[-1]["content"], good)

    def test_failed_retry_keeps_the_first_reply(self):
        """A correction must never cost the user the answer."""
        for second in (RuntimeError("x"), "", "僕も俺もうれしい！"):
            h = self.head("俺もうれしい！", second)
            self.assertEqual(self.said(h.handle_user_message("やった")), ["俺もうれしい！"])

    def test_allowed_words_are_not_corrected(self):
        """Language questions, quotes and ordinary words are fine as they are."""
        p = persona.Persona({"name": "元気"})
        self.assertEqual(p.problems("「나도」だよ。", "韓国語で私もって何？", None), [])
        self.assertEqual(p.problems("「俺」って言ったんだね。", "俺だよ", None), [])
        self.assertEqual(p.problems("オレンジとボクシングだね。", "何が好き？", None), [])


if __name__ == "__main__":
    unittest.main()

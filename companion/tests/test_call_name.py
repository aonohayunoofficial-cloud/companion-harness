"""TASK-32: how the companion calls the user. No real LLM is used."""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CO = os.path.dirname(HERE)
for p in (CO, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import persona  # noqa: E402
from head import Head, load_config  # noqa: E402
from test_persona import FakeLLM  # noqa: E402


class CallNameTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HERE)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def head(self, *replies):
        paths = {k: os.path.join(self.dir, k) for k in ("state_dir", "logs_dir", "memory_dir")}
        for d in paths.values():
            os.makedirs(d, exist_ok=True)
        cfg = {"paths": paths, "paths_table": os.path.join("config", "paths.yaml"),
               "system_prompt_file": os.path.join("prompts", "system.md"),
               "approval": {"l1_timeout_s": 120},
               "llm": {"max_tool_rounds": 5, "history_max_messages": 40},
               "persona": {"name": "優しい", "first_person": "私", "drift": "normal", "user_name": "きみ"}}
        return Head(cfg, FakeLLM(*replies), "fake")

    def test_first_name_is_kimi_and_reaches_the_llm(self):
        """The user picked this word as the first setting."""
        cfg = load_config(os.path.join(CO, "config", "head.yaml"))
        self.assertEqual("きみ", cfg["persona"].get("user_name"))
        h = self.head("うん。")
        h.handle_user_message("やあ")
        self.assertIn("「きみ」と呼ぶ", h.llm.sent[0][0]["content"])

    def test_change_by_talking_is_done_by_the_head(self):
        """The LLM must not claim a change that was not saved."""
        h = self.head()
        for text, want in (("ゆのさんって呼んで", "ゆのさん"),
                           ("これからは私のことを「ゆの」と呼んでね", "ゆの"),
                           ("呼び方をせんぱいにして", "せんぱい"),
                           ("呼び方を元に戻して", "きみ")):
            h.handle_user_message(text)
            self.assertEqual(want, h.current.read()["persona"]["user_name"])
        self.assertEqual([], h.llm.sent)
        for text in ("何て呼んでほしい？", "なんと呼んでほしい？", "この子はポチって呼んで",
                     "もう一回ゆのって呼んで", "ちゃんと呼んで", "誰か呼んで"):
            self.assertIsNone(h.persona.command(text), text)

    def test_another_word_for_the_user_is_corrected_once(self):
        """Quotes, other people and requested writing must pass."""
        good = "きみは本当にすごいね。"
        h = self.head("あなたは本当にすごいね。", good)
        self.assertEqual([good], [e["text"] for e in h.handle_user_message("できたよ") if e["type"] == "say"])
        self.assertEqual(2, len(h.llm.sent))
        p = persona.Persona({"name": "元気", "user_name": "yuno"})
        for reply, heard in (("yunoさん、おはよう！", "おはよう"), ("「あなた」って言われたの？", "うん"),
                             ("たろう君が来たよ。", "うん"), ("あなたに会いたいです。", "手紙を書いて")):
            self.assertEqual([], p.problems(reply, heard, None), reply)

    def test_settings_screen_accepts_a_free_name_only_when_clean(self):
        h = self.head()
        self.assertTrue(h.change_settings({"persona": {"user_name": " ゆの "}}))
        for bad in ("", "a\nb", "「x」", "あ" * 21, 3, ["a"]):
            self.assertFalse(h.change_settings({"persona": {"user_name": bad}}))
        self.assertEqual("ゆの", h.settings()["persona"]["user_name"])

    def test_fixed_rest_lines_use_the_name(self):
        h = self.head()
        h.lines.people["優しい"]["rest"] = ["きみの声、聞こえたよ。"]
        h.state["persona"] = {"user_name": "ゆの"}
        self.assertEqual("ゆのの声、聞こえたよ。", h._rest_line("rest"))


if __name__ == "__main__":
    unittest.main()

"""TASK-17: the tone of each personality."""
import unittest

import persona


class ToneTest(unittest.TestCase):
    def test_chinese_letters_are_found(self):
        """A simplified Chinese letter slipped into a reply in the trial; Japanese kanji must pass."""
        p = persona.Persona({"name": "元気"})
        self.assertEqual(p.problems("热い汁であったまろう！", "寒かった", None), ["language"])
        self.assertEqual(p.problems("熱い汁に没頭しよう！", "寒かった", None), [])

    def test_blunt_endings_do_not_mix_in(self):
        """These endings break the chosen voice, but they suit a user who picked another first person."""
        p = persona.Persona({"name": "素直じゃない"})
        for bad in ("うどんだろ。", "行くぜ、だぜ。", "お前、大丈夫？"):
            self.assertEqual(p.problems(bad, "寒かった", None), ["tone"])
        self.assertEqual(p.problems("明日は晴れるだろう。", "寒かった", None), [])
        self.assertEqual(p.problems("「お前だろ」って言われたの？", "寒かった", None), [])
        self.assertEqual(p.problems("うどんだろ。", "寒かった", {"first_person": "俺"}), [])
        self.assertIn("だろ", p.again(["tone"], None))

    def test_rule_has_samples_and_limits(self):
        """Samples fix the endings; the limits stop promises that no tool can keep."""
        p = persona.Persona({"name": "優しい"})
        for name in p.people:
            text = p.rule({"name": name, "first_person": "私", "drift": "normal"})
            self.assertIn("できない約束をしない", text)
            self.assertEqual("言い方の見本" in text, name != "上品")


if __name__ == "__main__":
    unittest.main()

"""フル版と配布版で候補エンジンが変わることの検査。

意図:
    「配布するか」の判断を後回しにできるのは、配布版で外れるエンジンが
    表から機械的に導かれている場合だけ。手書きの除外リストは必ず腐る。

See:
    SPEC-UI-081「ビルド単位のライセンス門」
"""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from ui.voice_registry import (
    BUILD_PROFILES,
    DEFAULT_ENGINES,
    AudioStore,
    VoiceError,
    VoiceProfile,
    engines_for_build,
    excluded_for_build,
)


class BuildSelectionTest(unittest.TestCase):
    def test_full_keeps_every_engine(self):
        """フル版は全エンジンを候補に残す。"""
        full = engines_for_build("full")
        self.assertEqual(set(full), set(DEFAULT_ENGINES))
        self.assertEqual(len(full), 7)

    def test_dist_drops_exactly_copyleft_and_noncommercial(self):
        """配布版はコピーレフトと非商用だけを外す。"""
        dist = engines_for_build("dist")
        expected_drop = {k for k, v in DEFAULT_ENGINES.items()
                         if v.copyleft or v.commercial == "no"
                         or v.model_license == "non-commercial"}
        self.assertEqual(set(DEFAULT_ENGINES) - set(dist), expected_drop)
        self.assertEqual(len(dist), 7 - len(expected_drop))
        self.assertEqual(len(expected_drop), 2)  # sbv2(AGPL) と index-tts(非商用の重み)
        for eid, _name, why in excluded_for_build("dist"):
            self.assertNotIn(eid, dist)
            self.assertTrue(why)

    def test_exclusions_are_explained_and_empty_for_full(self):
        """外した理由を返す。フル版では何も外さない。"""
        reasons = excluded_for_build("dist")
        self.assertTrue(all(len(r) == 3 and r[2] for r in reasons))
        self.assertEqual(excluded_for_build("full"), [])

    def test_unknown_build_is_rejected(self):
        """知らないビルド名は理由つきで止まる。"""
        with self.assertRaises(VoiceError) as ctx:
            engines_for_build("demo")
        self.assertIn("full", ctx.exception.report()[0] + ctx.exception.report()[2])

    def test_filters_do_not_mutate_default_table(self):
        """候補を絞っても既定テーブルは変わらない。"""
        engines_for_build("dist")
        self.assertEqual(len(DEFAULT_ENGINES), 7)


class StoreBuildModeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _profile(self, engine: str) -> VoiceProfile:
        return VoiceProfile(voice_id="v", engine=engine, commercial_ok=True,
                            ref_audio="ref.wav", consent="self")

    def test_store_takes_mode_from_build(self):
        """保存先はビルド名から判定モードを決める。"""
        self.assertEqual(AudioStore(self.root / "a", build="full").mode, "personal")
        self.assertEqual(AudioStore(self.root / "b", build="dist").mode, "distribute")

    def test_copyleft_passes_in_full_and_blocks_in_dist(self):
        """同じ声が、フル版では通り、配布版では配布理由で止まる。"""
        copyleft = next(k for k, v in DEFAULT_ENGINES.items() if v.copyleft)
        full = AudioStore(self.root / "f", build="full")
        el = {k: replace(v, needs_ref_audio=False) for k, v in full.engines.items()}
        self._profile(copyleft).validate(el, mode=full.mode)

        dist = AudioStore(self.root / "d", build="dist")
        self.assertNotIn(copyleft, dist.engines)
        with self.assertRaises(VoiceError) as ctx:
            self._profile(copyleft).validate(dist.engines, mode=dist.mode)
        self.assertIn("未登録", ctx.exception.report()[0])

    def test_dist_engines_are_the_filtered_set(self):
        """配布版のストアは、絞った表だけを持つ。"""
        dist = AudioStore(self.root / "d2", build="dist")
        self.assertEqual(set(dist.engines), set(engines_for_build("dist")))
        self.assertIn("dist", BUILD_PROFILES)
        self.assertEqual(dist.build_id, "dist")


if __name__ == "__main__":
    unittest.main()

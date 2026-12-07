"""音声の差し替えUI（SPEC-UI-081）の検収テスト。

エンジン未登録・権利未確認・部分失敗・アトミック切替・巻き戻しを確認する。
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from voice_registry import (  # noqa: E402
    AudioStore, DEFAULT_ENGINES, VoiceError, VoiceProfile, profile_from_dict,
)

LINES = {"prep-01": "ちょっと準備するね", "draft-01": "まず構図から",
         "color-01": "色を載せてる", "finish-01": "仕上げに入るね",
         "done-01": "1枚できた"}


class FakeAdapter:
    """呼ばれた行を記録し、決めた行だけ失敗する偽アダプタ。"""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = set(fail)

    def synthesize(self, text, profile):
        if text in self.fail:
            raise RuntimeError("synthesis failed")
        self.calls.append(text)
        return f"WAV:{profile.voice_id}:{text}".encode("utf-8")


def profile(**kw):
    base = dict(voice_id="v1", engine="voicevox", speaker="3",
                consent="self", commercial_ok=True)
    base.update(kw)
    return VoiceProfile(**base)


class BuildTest(unittest.TestCase):

    def test_build_does_not_activate(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            m = store.build(profile(), LINES)
            self.assertEqual(len(m.files), 5)
            self.assertFalse((Path(d) / "active.txt").exists(), "作っただけで有効になった")

    def test_partial_failure_keeps_done_files(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter(fail={"まず構図から"}))
            with self.assertRaises(VoiceError) as cm:
                store.build(profile(), LINES)
            self.assertIn("1本だけ作れませんでした", cm.exception.what)
            gen = sorted(p.name for p in Path(d).iterdir()
                         if p.is_dir() and p.name.startswith("v"))[0]
            files = list((Path(d) / gen).glob("*.wav"))
            self.assertEqual(len(files), 4, "できた分が残っていない")

    def test_missing_adapter_reports_three_points(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            with self.assertRaises(VoiceError) as cm:
                store.build(profile(), LINES)
            self.assertEqual(len(cm.exception.report()), 3)
            self.assertIn("実装がまだ入っていません", cm.exception.what)


class LicenseGateTest(unittest.TestCase):

    def test_unknown_voice_cannot_activate_in_public_mode(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            with self.assertRaises(VoiceError) as cm:
                store.build(profile(commercial_ok=False), LINES, public_mode=True)
            self.assertIn("公開モード", cm.exception.what)

    def test_personal_mode_allows_unconfirmed_commercial(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            m = store.build(profile(commercial_ok=False), LINES, public_mode=False)
            self.assertEqual(len(m.files), 5)

    def test_zeroshot_requires_ref_and_consent(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("gpt-sovits", FakeAdapter())
            with self.assertRaises(VoiceError) as cm:
                store.build(profile(engine="gpt-sovits"), LINES)
            self.assertIn("参照音声", cm.exception.what)

            with self.assertRaises(VoiceError) as cm:
                store.build(profile(engine="gpt-sovits", ref_audio="a.wav",
                                    consent="未確認"), LINES)
            self.assertIn("権利が未確認", cm.exception.what)

    def test_zeroshot_with_consent_builds(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("gpt-sovits", FakeAdapter())
            m = store.build(profile(engine="gpt-sovits", ref_audio="ref.wav",
                                    consent="self"), LINES)
            self.assertEqual(len(m.files), 5)


class SwapTest(unittest.TestCase):

    def _two_generations(self, d):
        store = AudioStore(d)
        store.register("voicevox", FakeAdapter())
        first = store.activate(store.build(profile(voice_id="v1"), LINES))
        second = store.build(profile(voice_id="v2"), LINES)
        return store, first, second

    def test_activate_flips_pointer(self):
        with tempfile.TemporaryDirectory() as d:
            store, first, second = self._two_generations(d)
            self.assertEqual((Path(d) / "active.txt").read_text().strip(), first.generation)
            store.activate(second)
            self.assertEqual((Path(d) / "active.txt").read_text().strip(), second.generation)

    def test_rollback_restores_previous(self):
        with tempfile.TemporaryDirectory() as d:
            store, first, second = self._two_generations(d)
            store.activate(second)
            prev = store.rollback()
            self.assertEqual(prev.generation, first.generation)
            self.assertEqual((Path(d) / "active.txt").read_text().strip(), first.generation)

    def test_rollback_without_history_reports(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            store.activate(store.build(profile(), LINES))
            with self.assertRaises(VoiceError) as cm:
                store.rollback()
            self.assertIn("戻せる声がありません", cm.exception.what)

    def test_missing_lines_merge_from_previous(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            store.activate(store.build(profile(), LINES))
            # 2世代目は1行欠けた状態で作られたことにする
            manifest = store.build(profile(voice_id="v2"), LINES)
            broken = manifest.files.pop("done-01")
            (Path(d) / manifest.generation / broken).unlink()
            merged = store.activate(manifest)
            self.assertEqual(merged.missing, [])
            self.assertEqual(merged.notes.get("done-01"), "前世代から補完")

    def test_unrecoverable_missing_blocks_switch(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            manifest = store.build(profile(), LINES)
            (Path(d) / manifest.generation / manifest.files["done-01"]).unlink()
            with self.assertRaises(VoiceError) as cm:
                store.activate(manifest)
            self.assertIn("無音になります", cm.exception.what)
            self.assertFalse((Path(d) / "active.txt").exists(), "失敗したのに切替えた")

    def test_rerecord_touches_one_file(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("voicevox", FakeAdapter())
            first = store.activate(store.build(profile(), LINES))
            m = store.rerecord("draft-01", profile(voice_id="v2"), "まず構図から")
            self.assertEqual(len(m.files), 5)
            self.assertEqual(m.notes["draft-01"], "再生成（v2）")
            self.assertNotEqual(m.generation, first.generation, "同じ世代を上書きしている")
            self.assertEqual((Path(d) / m.generation / "draft-01.wav").read_bytes()[:3], b"WAV")

    def test_keeps_three_generations(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d, keep=3)
            store.register("voicevox", FakeAdapter())
            for i in range(5):
                store.activate(store.build(profile(voice_id=f"v{i}"), LINES))
            gens = store._generations()
            self.assertEqual(len(gens), 3, f"保持数が3でない: {gens}")


class VerifiedLicenseTest(unittest.TestCase):
    """2026-12-04 に一次情報で確認したライセンスが門に効いているか。"""

    def test_gpt_sovits_is_commercial_ok(self):
        self.assertEqual(DEFAULT_ENGINES["gpt-sovits"].commercial, "ok")
        self.assertEqual(DEFAULT_ENGINES["gpt-sovits"].code_license, "MIT")
        self.assertFalse(DEFAULT_ENGINES["gpt-sovits"].copyleft)

    def test_cosyvoice_is_commercial_ok(self):
        e = DEFAULT_ENGINES["cosyvoice"]
        self.assertEqual((e.code_license, e.model_license), ("Apache-2.0", "apache-2.0"))
        self.assertEqual(e.commercial, "ok")

    def test_aivis_engine_lgpl_but_model_decides(self):
        e = DEFAULT_ENGINES["aivis"]
        self.assertEqual(e.code_license, "LGPL-3.0")
        self.assertFalse(e.copyleft, "LGPLは配布可能なのに塞いでいる")
        # 同じ声でもモデルのライセンスで結論が変わる
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("aivis", FakeAdapter())
            ok = store.build(profile(engine="aivis", model_license="acml"), LINES)
            self.assertEqual(len(ok.files), 5)
            with self.assertRaises(VoiceError) as cm:
                store.build(profile(engine="aivis", model_license="acml-nc"), LINES)
            self.assertIn("商用利用できません", cm.exception.what)

    def test_sbv2_agpl_blocks_distribution_only(self):
        e = DEFAULT_ENGINES["sbv2"]
        self.assertEqual(e.code_license, "AGPL-3.0")
        self.assertTrue(e.copyleft)
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("sbv2", FakeAdapter())
            p = profile(engine="sbv2")
            store.build(p, LINES, mode="personal")          # 個人利用は可
            with self.assertRaises(VoiceError) as cm:
                p.validate(DEFAULT_ENGINES, mode="distribute")
            self.assertIn("配布できません", cm.exception.what)

    def test_model_license_overrides_self_declared_commercial(self):
        with tempfile.TemporaryDirectory() as d:
            store = AudioStore(d)
            store.register("sbv2", FakeAdapter())
            with self.assertRaises(VoiceError) as cm:
                store.build(profile(engine="sbv2", model_license="acml-nc",
                                    commercial_ok=True), LINES, mode="publish")
            self.assertIn("商用利用できません", cm.exception.what)

    def test_cc_by_sa_needs_credit_and_allows_publish(self):
        p = profile(engine="sbv2", model_license="cc-by-sa-4.0")
        p.validate(DEFAULT_ENGINES, mode="publish")
        self.assertIn("クレジット", p.note)

    def test_unknown_model_blocks_publish_but_not_personal(self):
        p = profile(engine="aivis", model_license="custom")
        p.validate(DEFAULT_ENGINES, mode="personal")
        with self.assertRaises(VoiceError):
            p.validate(DEFAULT_ENGINES, mode="publish")

    def test_every_commercial_engine_has_source(self):
        for e in DEFAULT_ENGINES.values():
            if e.commercial in ("ok", "conditional"):
                self.assertTrue(e.source_url, f"{e.id} に一次情報URLが無い")
                self.assertTrue(e.checked_on, f"{e.id} に確認日が無い")

    def test_no_engine_still_unknown_after_survey(self):
        unknown = [k for k, e in DEFAULT_ENGINES.items() if e.commercial == "unknown"]
        self.assertEqual(unknown, [], f"未確認が残っている: {unknown}")


class ProfileTest(unittest.TestCase):

    def test_unknown_keys_ignored(self):
        p = profile_from_dict({"voice_id": "x", "engine": "voicevox", "future": 1})
        self.assertEqual(p.voice_id, "x")

    def test_default_engines_have_no_guessed_license(self):
        for e in DEFAULT_ENGINES.values():
            if e.commercial in ("ok", "conditional"):
                self.assertTrue(e.license_note, f"{e.id} に根拠メモが無い")


if __name__ == "__main__":
    unittest.main()

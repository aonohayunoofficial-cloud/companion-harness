"""Tests for R2e-6: facilities.py reads facilities/<id>.yaml (BHV-066).

Intent:
- The head reads the facility list as data. Facility names are not written in
  code (workshop.yaml line 2), so a new facility needs only a new yaml file.
- null values stay null. The yaml files say numbers must not be made up.
- Only a few fields are checked now. The rest is used in R2d, so it is kept as is.
These tests were placed before facilities.py existed (first run: import error).
"""
import os
import shutil
import sys
import tempfile
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import facilities as fac  # noqa: E402

MISSING = object()


def good(fid, **over):
    d = {"id": fid, "name": fid + " room", "installed": True,
         "backend": fid + "_back", "zone": fid + "_zone"}
    d.update(over)
    return d


class TestLoadFacilities(unittest.TestCase):
    def setUp(self):
        # under tests/ so that writes stay on A: (same as the other tests)
        self.tmp = tempfile.mkdtemp(prefix="fac_", dir=HERE)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def put(self, name, data=None, text=None):
        if text is None:
            text = yaml.safe_dump(data, sort_keys=False)
        with open(os.path.join(self.tmp, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def load(self):
        return fac.load_facilities(self.tmp)

    def test_ok_keeps_values_and_nulls(self):
        self.put("alpha.yaml", good("alpha", estimate={"duration_sec_min": None},
                                    stay={"idle_return_sec": 300}))
        self.put("beta.yaml", good("beta", installed=False))
        got = self.load()
        self.assertEqual(sorted(got), ["alpha", "beta"])
        self.assertIs(got["alpha"]["installed"], True)
        self.assertIs(got["beta"]["installed"], False)
        self.assertIn("duration_sec_min", got["alpha"]["estimate"])
        self.assertIsNone(got["alpha"]["estimate"]["duration_sec_min"])
        self.assertEqual(got["alpha"]["stay"], {"idle_return_sec": 300})

    def test_id_must_match_file_name(self):
        self.put("alpha.yaml", good("beta"))
        with self.assertRaises(fac.FacilityError):
            self.load()

    def test_installed_must_be_bool(self):
        for v in ("yes", 1, None):
            with self.subTest(v=v):
                self.put("alpha.yaml", good("alpha", installed=v))
                with self.assertRaises(fac.FacilityError):
                    self.load()

    def test_text_fields_required(self):
        for key in ("id", "name", "backend", "zone"):
            for v in (MISSING, None, 3, ""):
                with self.subTest(key=key, v=v):
                    d = good("alpha")
                    if v is MISSING:
                        del d[key]
                    else:
                        d[key] = v
                    self.put("alpha.yaml", d)
                    with self.assertRaises(fac.FacilityError):
                        self.load()

    def test_top_must_be_mapping(self):
        for text in ("- a\n- b\n", "", "just text\n"):
            with self.subTest(text=text):
                self.put("alpha.yaml", text=text)
                with self.assertRaises(fac.FacilityError):
                    self.load()

    def test_bad_yaml_is_facility_error(self):
        self.assertTrue(issubclass(fac.FacilityError, ValueError))
        self.put("alpha.yaml", text="id: [alpha\n")
        with self.assertRaises(fac.FacilityError):
            self.load()

    def test_missing_dir(self):
        with self.assertRaises(fac.FacilityError):
            fac.load_facilities(os.path.join(self.tmp, "none"))

    def test_empty_dir(self):
        self.assertEqual(self.load(), {})

    def test_only_yaml_files(self):
        self.put("alpha.yaml", good("alpha"))
        for name in ("notes.txt", "alpha.yaml.bak", "beta.yml"):
            self.put(name, text="id: [broken\n")
        os.mkdir(os.path.join(self.tmp, "sub.yaml"))
        self.assertEqual(sorted(self.load()), ["alpha"])

    def test_no_facility_names_in_code(self):
        with open(os.path.join(ROOT, "facilities.py"), encoding="utf-8") as f:
            src = f.read().lower()
        for word in ("workshop", "library", "strata", "comfyui"):
            self.assertNotIn(word, src)

    def test_real_folder(self):
        got = fac.load_facilities(os.path.join(ROOT, "facilities"))
        self.assertEqual(sorted(got), ["library", "workshop"])
        self.assertIs(got["workshop"]["installed"], True)
        self.assertIs(got["library"]["installed"], False)
        self.assertIsNone(got["workshop"]["estimated_load_sec"])
        self.assertIsNone(got["workshop"]["stay"]["free_model_api"])
        self.assertEqual(got["workshop"]["stay"]["idle_return_sec"], 300)


if __name__ == "__main__":
    unittest.main()

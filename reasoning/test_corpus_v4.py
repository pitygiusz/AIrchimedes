"""Checks of corpus v4 (reasoning/corpus-v4): python3 -m unittest reasoning/test_corpus_v4.py"""
import json
import re
import sys
import unittest
from fractions import Fraction as Fr
from math import isqrt
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "corpus-v4"))
import build_v4 as v4  # noqa: E402
import finetune_lora as fl  # noqa: E402

CORPUS = HERE / "corpus-v4"


def load():
    return {s: fl.read_jsonl(CORPUS / f"{s}.jsonl") for s in ("train", "validation", "test")}


class CorpusV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.splits = load()
        cls.rows = [r for rows in cls.splits.values() for r in rows]

    def test_files_match_manifest_and_generator(self):
        manifest = json.loads((CORPUS / "manifest.json").read_text())
        self.assertEqual(manifest["generator_sha256"], fl.sha256(CORPUS / "build_v4.py"))
        self.assertEqual(manifest["model_input_fields"], ["prompt", "completion"])
        for name, meta in manifest["files"].items():
            self.assertEqual(fl.sha256(CORPUS / name), meta["sha256"], name)

    def test_deterministic(self):
        built = v4.build(42)
        for split, rows in self.splits.items():
            self.assertEqual(built[split], rows, split)

    def test_counts_unique_and_split_by_family(self):
        self.assertEqual({s: len(r) for s, r in self.splits.items()}, {"train": 540, "validation": 100, "test": 100})
        self.assertEqual(len({r["id"] for r in self.rows}), len(self.rows))
        self.assertEqual(len({fl.norm(r["prompt"]) for r in self.rows}), len(self.rows))
        families = {s: {r["family_id"] for r in rows} for s, rows in self.splits.items()}
        self.assertFalse(families["train"] & families["validation"])
        self.assertFalse(families["train"] & families["test"])
        self.assertFalse(families["validation"] & families["test"])
        for split, rows in self.splits.items():
            self.assertTrue(all(r["split"] == split and r["id"].startswith(f"v4-{split}-") for r in rows))

    def test_no_leak(self):
        held_out = fl.held_out_texts(fl.ROOT)
        for split, rows in self.splits.items():
            self.assertEqual(fl.leaks(rows, held_out), [], split)
        for r in self.rows:
            text = (r["prompt"] + " " + r["completion"]).lower()
            self.assertEqual(v4.leak_terms(text), [], r["id"])
            for word in ("parabol", "pyramid", "prism", "quarter", "eighth", "archimedes"):
                self.assertNotIn(word, text, r["id"])

    def test_leak_list_is_v3_without_only_xii2(self):
        self.assertEqual(set(v4.leak_terms("euclid xii.2")), set())
        self.assertNotEqual(v4.leak_terms("euclid xii.3"), [])
        self.assertNotEqual(v4.leak_terms("a parabola"), [])
        self.assertEqual(set(v4.EXTRA_FORBIDDEN) - {"parabola", "parabolic"}, set(v4.v3.EXTRA_FORBIDDEN) - {"xii.2"})

    def test_numeric_claims(self):
        count = 0
        for r in self.rows:
            for c in r["numeric_claims"]:
                params = {k: Fr(v) for k, v in c["params"].items()}
                value = eval(c["expression"], {"__builtins__": {}, **params})  # noqa: S307
                self.assertEqual(Fr(value), Fr(c["value"]), r["id"])
                if c["kind"] == "ratio":
                    self.assertNotIn(Fr(c["value"]), v4.BANNED_VALUES, r["id"])
                    self.assertNotIn(1 / Fr(c["value"]), v4.BANNED_VALUES, r["id"])
                v = Fr(c["value"])
                forms = [c["value"], f"{v.numerator} : {v.denominator}"]
                self.assertTrue(any(re.search(rf"(?<![\d/]){re.escape(f)}(?![\d/])", r["completion"]) for f in forms),
                                r["id"])
                count += 1
        self.assertGreater(count, 500)

    def test_half_chords_are_mean_proportionals(self):
        """Every number family on chords: the half-chord squared is the product of the diameter's parts."""
        for r in self.rows:
            p = r["parameters"]
            if "d" in p and "a" in p:
                d = p["d"]
                for a in [p["a"]] + ([p["b"]] if "b" in p else []):
                    if r["family_id"] in ("b_apex",):
                        continue
                    self.assertEqual(isqrt(a * (d - a)) ** 2, a * (d - a), r["id"])

    def test_restricted_proofs_cite_exactly_the_listed_facts(self):
        n = 0
        for r in self.rows:
            if not r["family_id"].startswith("restricted_"):
                continue
            listed = re.findall(r"^(\d+)\. ", r["prompt"], re.M)
            cited = sorted(set(re.findall(r"\(fact (\d+)\)", r["completion"])), key=int)
            self.assertEqual(cited, listed, r["id"])
            n += 1
        self.assertEqual(n, 162)

    def test_exhaustion_proofs_have_both_cases(self):
        for r in self.rows:
            if r["family_id"].endswith("d_circles"):
                self.assertIn("neither less nor greater", r["completion"])
                self.assertEqual(r["completion"].count("Case "), 2)


if __name__ == "__main__":
    unittest.main()

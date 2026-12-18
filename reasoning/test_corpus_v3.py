"""Checks of corpus v3 (reasoning/corpus-v3): python3 -m unittest reasoning/test_corpus_v3.py"""
import json
import re
import sys
import unittest
from fractions import Fraction as Fr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "corpus-v3"))
import build_v3 as v3  # noqa: E402
import finetune_lora as fl  # noqa: E402

CORPUS = HERE / "corpus-v3"


def load():
    return {s: fl.read_jsonl(CORPUS / f"{s}.jsonl") for s in ("train", "validation", "test")}


class CorpusV3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.splits = load()
        cls.rows = [r for rows in cls.splits.values() for r in rows]

    def test_files_match_manifest_and_generator(self):
        manifest = json.loads((CORPUS / "manifest.json").read_text())
        self.assertEqual(manifest["generator_sha256"], fl.sha256(CORPUS / "build_v3.py"))
        for name, meta in manifest["files"].items():
            self.assertEqual(fl.sha256(CORPUS / name), meta["sha256"], name)

    def test_deterministic(self):
        built = v3.build(42)
        for split, rows in self.splits.items():
            self.assertEqual(built[split], rows, split)

    def test_counts_unique_and_split_by_family(self):
        self.assertEqual({s: len(r) for s, r in self.splits.items()}, {"train": 810, "validation": 100, "test": 100})
        self.assertEqual(len({r["id"] for r in self.rows}), len(self.rows))
        self.assertEqual(len({fl.norm(r["prompt"]) for r in self.rows}), len(self.rows))
        families = {s: {r["family_id"] for r in rows} for s, rows in self.splits.items()}
        self.assertFalse(families["train"] & families["validation"])
        self.assertFalse(families["train"] & families["test"])
        self.assertFalse(families["validation"] & families["test"])
        for split, rows in self.splits.items():
            self.assertTrue(all(r["split"] == split and r["id"].startswith(f"v3-{split}-") for r in rows))

    def test_no_leak(self):
        held_out = fl.held_out_texts(fl.ROOT)
        for split, rows in self.splits.items():
            self.assertEqual(fl.leaks(rows, held_out), [], split)
        for r in self.rows:
            text = r["prompt"] + " " + r["completion"]
            self.assertEqual(v3.leak_terms(text), [], r["id"])
            base = r["family_id"].replace("restricted_", "")
            if base.startswith("c_"):
                self.assertNotIn("area", text.lower(), r["id"])
                self.assertNotIn("triangle", text.lower(), r["id"])
            else:
                self.assertNotIn("parabola", text.lower(), r["id"])

    def test_numeric_claims(self):
        count = 0
        for r in self.rows:
            for c in r["numeric_claims"]:
                params = {k: Fr(v) for k, v in c["params"].items()}
                scope = {"__builtins__": {}, "sum": sum, "range": lambda x: range(int(x)), **params}
                value = eval(c["expression"], scope)  # noqa: S307
                self.assertEqual(Fr(value), Fr(c["value"]), r["id"])
                self.assertIn(c["kind"], ("ratio", "magnitude"))
                if c["kind"] == "ratio":
                    self.assertNotIn(Fr(c["value"]), v3.BANNED_VALUES, r["id"])
                v = Fr(c["value"])
                forms = [c["value"], f"{v.numerator} : {v.denominator}"]
                self.assertTrue(any(re.search(rf"(?<![\d/]){re.escape(f)}(?![\d/])", r["completion"]) for f in forms),
                                r["id"])
                count += 1
        self.assertGreater(count, 500)

    def test_restricted_proofs_cite_exactly_the_listed_facts(self):
        for r in self.rows:
            if not r["family_id"].startswith("restricted_"):
                continue
            listed = re.findall(r"^(\d+)\. ", r["prompt"], re.M)
            cited = sorted(set(re.findall(r"\(fact (\d+)\)", r["completion"])), key=int)
            self.assertEqual(cited, listed, r["id"])

    def test_much_longer_than_v2(self):
        words = sorted(len(r["completion"].split()) for r in self.splits["train"])
        self.assertGreaterEqual(words[len(words) // 2], 100)


if __name__ == "__main__":
    unittest.main()

"""Offline checks for controlled variants, grading and inference-only execution."""

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path

from evaluate_transfer import ROOT, read_rows, summarize_reviews
from test_pilot_validation import tiny_model_and_tokenizer
from transfer_suite import GROUP_COUNTS, GRADING_POLICY, build_suite, validate_suite


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.training = read_rows(ROOT / "tinystories-geometry-pilot.en.jsonl")
        cls.cases = build_suite(cls.training)

    def test_single_factor_groups_and_no_training_overlap(self):
        validate_suite(self.cases, self.training)
        self.assertEqual(Counter(row["group"] for row in self.cases), GROUP_COUNTS)
        by_id = {row["id"]: row for row in self.training}
        for case in self.cases:
            source = by_id[case["source_id"]]
            if case["group"] == "renaming":
                self.assertEqual(re.findall(r"\d+", case["prompt"]), re.findall(r"\d+", source["prompt"]))
            elif case["group"] == "numbers":
                self.assertEqual(re.findall(r"\b[A-Z]+\b", case["prompt"]), re.findall(r"\b[A-Z]+\b", source["prompt"]))
            elif case["group"] == "paraphrase":
                self.assertEqual(case["completion"], source["completion"])
        station = next(row for row in self.cases if row["id"] == "renaming/foundation-segments-01")
        self.assertTrue(station["prompt"].startswith("A straight railway"))
        self.assertIn("marked K and L", station["prompt"])
        self.assertIn("Segment KL includes K, L", station["completion"])

    def test_new_numeric_references_are_mathematically_consistent(self):
        numeric = {row["source_id"]: row for row in self.cases if row["group"] == "numbers"}
        self.assertEqual(Fraction(8, 4) * 9, 18)
        self.assertIn("AD = 4, DB = 8, and AE = 9", numeric["parallel-cut-01"]["prompt"])
        self.assertIn("EC = 18", numeric["parallel-cut-01"]["completion"])
        self.assertEqual(Fraction(74, 2), 37)
        self.assertIn("area 74", numeric["half-parallelogram-02"]["prompt"])
        self.assertIn("area is 37", numeric["half-parallelogram-02"]["completion"])
        self.assertEqual(24 * Fraction(7, 4), 42)
        self.assertIn("24 times 7/4, which is 42", numeric["area-ratio-01"]["completion"])
        self.assertEqual(Fraction(4**2, 5**2), Fraction(16, 25))
        self.assertIn("are 4 and 5", numeric["squared-ordinates-01"]["prompt"])
        self.assertIn("PV : PW = 16 : 25", numeric["squared-ordinates-01"]["completion"])
        remainder = Fraction(243)
        remainders = []
        while remainder >= 2:
            remainder /= 3
            remainders.append(int(remainder))
        self.assertEqual(remainders, [81, 27, 9, 3, 1])
        self.assertIn("fifth cut", numeric["exhaustion-02"]["completion"])
        self.assertIn("81, 27, 9, 3, and 1", numeric["exhaustion-02"]["completion"])

    def test_altered_reference_is_rejected(self):
        altered = copy.deepcopy(self.cases)
        altered[10]["completion"] = "An unapproved answer"
        with self.assertRaises(ValueError):
            validate_suite(altered, self.training)

    def test_correct_number_without_correct_reasoning_is_not_full_pass(self):
        report = {"cases": [{"id": "x", "group": "numbers"}], "grading_policy": GRADING_POLICY}
        grades = {"reviewer": "test", "cases": [{"id": "x", "answer_correct": True,
                   "reasoning_correct": False, "note": "Correct final number but invalid justification."}]}
        summary = summarize_reviews(report, grades)
        self.assertEqual(summary["summary"]["numbers"]["answer_correct"], 1)
        self.assertEqual(summary["summary"]["numbers"]["full_pass"], 0)
        grades["cases"][0]["reasoning_correct"] = None
        with self.assertRaises(ValueError):
            summarize_reviews(report, grades)
        grades["cases"] = []
        with self.assertRaises(ValueError):
            summarize_reviews(report, grades)

    def test_offline_cli_freezes_suite_and_leaves_weights_unchanged(self):
        model, tokenizer = tiny_model_and_tokenizer()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root / "model"
            model.save_pretrained(model_path)
            tokenizer.save_pretrained(model_path)
            suite = root / "suite.jsonl"
            suite.write_text("".join(json.dumps(row) + "\n" for row in self.cases))
            run = root / "run"
            completed = subprocess.run([
                sys.executable, str(ROOT / "evaluate_transfer.py"), "run",
                "--model", str(model_path), "--suite", str(suite),
                "--run-dir", str(run), "--device", "cpu",
            ], capture_output=True, text=True, timeout=60)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            settings = json.loads((run / "settings.json").read_text())
            self.assertTrue(settings["weights_unchanged"])
            self.assertFalse(settings["training_performed"])
            self.assertFalse(settings["target_question_used"])
            self.assertEqual((run / "suite.snapshot.jsonl").read_bytes(), suite.read_bytes())
            results = json.loads((run / "results.json").read_text())
            self.assertEqual(len(results["cases"]), 26)
            self.assertTrue(all(case["semantic_grade"] is None for case in results["cases"]))
            self.assertFalse((run / "semantic-summary.json").exists())


if __name__ == "__main__":
    unittest.main()

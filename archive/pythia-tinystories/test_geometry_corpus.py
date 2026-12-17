"""Exact arithmetic, geometric witnesses and split integrity for corpus v2."""

import copy
import hashlib
import json
import unittest
from fractions import Fraction as F

import build_geometry_corpus as corpus


def triangle_area(a, b, c):
    return abs((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])) / F(2)


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.generation = corpus.build(42)
        cls.sources = {row["id"]: row for row in corpus.read_rows(corpus.ORIGINAL)}

    def test_exact_counts_and_family_disjointness(self):
        audit = corpus.audit_dataset(self.rows)
        self.assertEqual(len(corpus.FAMILIES), 68)
        self.assertEqual({key: len(rows) for key, rows in self.rows.items()},
                         {"train": 5000, "validation": 500, "test": 500})
        self.assertEqual(len(audit["splits"]["train"]["families"]), 40)
        self.assertEqual(len(audit["splits"]["validation"]["families"]), 14)
        self.assertEqual(len(audit["splits"]["test"]["families"]), 14)
        self.assertGreater(audit["numeric_claims_checked"], 8000)
        self.assertEqual(audit["protected_question_matches"], 0)
        self.assertEqual(corpus.digest(corpus.ORIGINAL), corpus.ORIGINAL_SHA)

    def test_exact_coordinate_witness_for_parallel_cut_compositions(self):
        a, b, c, d, e = (F(0), F(0)), (F(12), F(9)), (F(30), F(0)), (F(4), F(3)), (F(10), F(0))
        # AB=15, AD=5, DB=10, AE=10 and EC=20. DE is parallel to BC.
        self.assertEqual((e[0]-d[0])*(c[1]-b[1]) - (e[1]-d[1])*(c[0]-b[0]), 0)
        first = triangle_area(b, a, e)
        second = triangle_area(b, e, c)
        self.assertEqual(first, 45)
        self.assertEqual(second, 90)
        self.assertEqual(corpus.independent_oracle("cut_then_area",
                         {"ad": 5, "db": 10, "ae": 10, "area1": 45}), [F(20), second])
        self.assertEqual(triangle_area(b, c, d), second)
        self.assertEqual(corpus.independent_oracle("converse_then_area",
                         {"ad": 5, "db": 10, "ae": 10, "ec": 20, "area1": 90}), [second])

    def test_other_independent_geometric_and_numeric_witnesses(self):
        d, e, b = (F(0), F(6)), (F(5), F(0)), (F(12), F(0))
        self.assertEqual(corpus.independent_oracle("partition_parallelogram",
                         {"near": 5, "far": 7, "total": 72}), [F(36), triangle_area(d, e, b)])
        self.assertEqual(corpus.independent_oracle("similar_right_area",
                         {"small": 3, "height": 4, "large": 15}), [F(20), F(150)])
        self.assertEqual(corpus.independent_oracle("similar_then_midline",
                         {"small": 6, "other": 8, "large": 18}), [F(24), F(12), F(12), F(9), F(9)])
        self.assertEqual(corpus.independent_oracle("inverse_half_chord",
                         {"half": 3, "pv": 45, "pw": 125}), [F(5)])
        with self.assertRaises(ValueError):
            corpus.independent_oracle("cut_then_area", {"ad": 2, "db": 3, "ae": 1, "area1": 100})

    def test_arithmetic_parser_is_exact_and_rejects_code(self):
        self.assertEqual(corpus.evaluate_expression("a/3 + 1/7", {"a": 2}), F(17, 21))
        self.assertEqual(corpus.evaluate_expression("sqrt(a)", {"a": "25/9"}), F(5, 3))
        for expression in ("__import__('os')", "a.real", "[1,2][0]", "sqrt(2)", "2**99"):
            with self.assertRaises((ValueError, KeyError)):
                corpus.evaluate_expression(expression, {"a": 1})
        display = corpus.numeric_expression("a*(b+c)/2", {"a": 7, "b": 3, "c": 5})
        self.assertEqual(corpus.evaluate_expression(display.replace("^", "**"), {}), 28)
        self.assertNotIn("a", display)
        fraction_display = corpus.numeric_expression("a/b", {"a": 3, "b": "2/3"})
        self.assertEqual(corpus.evaluate_expression(fraction_display, {}), F(9, 2))

    def test_scope_scanner_and_tamper_detection(self):
        self.assertTrue(corpus.leak_issues("The area of a parabolic segment is four thirds of a triangle.", "conics"))
        self.assertTrue(corpus.leak_issues("The ratio is 4 : 3.", "foundations"))
        self.assertTrue(corpus.leak_issues("Retain 1/4 recursively.", "composition"))
        self.assertFalse(corpus.leak_issues("The squared half-chord ratio in a parabola is 4 : 9.", "conics"))
        row = copy.deepcopy(next(row for row in self.rows["train"] if row["numeric_claims"]))
        row["numeric_claims"][0]["value"] = "999999"
        with self.assertRaises(ValueError):
            corpus.audit_row(row, self.sources)
        row = copy.deepcopy(self.rows["test"][0])
        row["split"] = "train"
        with self.assertRaises(ValueError):
            corpus.audit_row(row, self.sources)

    def test_reproducible_data_and_nontrivial_alpha_binding(self):
        second, _ = corpus.build(42)
        for split in self.rows:
            encoded = json.dumps(self.rows[split], sort_keys=True).encode()
            regenerated = json.dumps(second[split], sort_keys=True).encode()
            self.assertEqual(hashlib.sha256(encoded).hexdigest(), hashlib.sha256(regenerated).hexdigest())
        self.assertEqual(corpus.alpha_key("Triangle ABC has AB = 12."),
                         corpus.alpha_key("Triangle KLM has KL = 12."))
        self.assertNotEqual(corpus.structure_key("Find AB when AC = 12."),
                            corpus.structure_key("Find AB when AB = 12."))


if __name__ == "__main__":
    unittest.main()

"""Checks of corpus v5 (reasoning/corpus-v5): python3 -m unittest reasoning/test_corpus_v5.py"""
import json
import math
import re
import sys
import unittest
from fractions import Fraction as Fr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "corpus-v5"))
import build_v5 as v5  # noqa: E402
import finetune_lora as fl  # noqa: E402

CORPUS = HERE / "corpus-v5"
TRAIN_FAMILIES = 14
CIRCLE = ("e_sagitta", "e_next_triangle", "e_generations", "f_compose", "f_check_claim", "v_from_chord",
          "v_larger_segment", "restricted_e_next_triangle", "restricted_e_generations", "f_open_split")


def load():
    return {s: fl.read_jsonl(CORPUS / f"{s}.jsonl") for s in ("train", "validation", "test")}


def area(p, q, r):
    return abs((q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])) / 2


def oracle(a, b, c, k):
    """Triangles APB and AQP from coordinates on the circle (exact): angle AOQ = x, cos x = a/c."""
    R = Fr(c * c * k)
    cx, sx = Fr(a, c), Fr(b, c)
    c2, s2 = cx * cx - sx * sx, 2 * sx * cx
    P, A, B, Q = (Fr(0), R), (-R * s2, R * c2), (R * s2, R * c2), (-R * sx, R * cx)
    return area(A, P, B), area(A, Q, P)


class CorpusV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.splits = load()
        cls.rows = [r for rows in cls.splits.values() for r in rows]

    def test_files_match_manifest_and_generator(self):
        manifest = json.loads((CORPUS / "manifest.json").read_text())
        self.assertEqual(manifest["generator_sha256"], fl.sha256(CORPUS / "build_v5.py"))
        self.assertEqual(manifest["model_input_fields"], ["prompt", "completion"])
        for name, meta in manifest["files"].items():
            self.assertEqual(fl.sha256(CORPUS / name), meta["sha256"], name)

    def test_deterministic(self):
        built = v5.build(42)
        for split, rows in self.splits.items():
            self.assertEqual(built[split], rows, split)

    def test_counts_unique_and_split_by_family(self):
        self.assertEqual({s: len(r) for s, r in self.splits.items()}, {"train": 594, "validation": 100, "test": 100})
        per_family = {}
        for r in self.splits["train"]:
            per_family[r["family_id"]] = per_family.get(r["family_id"], 0) + 1
        self.assertEqual(per_family, {f: 27 if f in v5.HALF else 54 for f in per_family})
        self.assertEqual(sum(f in v5.HALF for f in per_family), 6)
        self.assertEqual(len({r["id"] for r in self.rows}), len(self.rows))
        self.assertEqual(len({fl.norm(r["prompt"]) for r in self.rows}), len(self.rows))
        families = {s: {r["family_id"] for r in rows} for s, rows in self.splits.items()}
        self.assertEqual(len(families["train"]), TRAIN_FAMILIES)
        self.assertFalse(families["train"] & families["validation"])
        self.assertFalse(families["train"] & families["test"])
        self.assertFalse(families["validation"] & families["test"])
        for split, rows in self.splits.items():
            self.assertTrue(all(r["split"] == split and r["id"].startswith(f"v5-{split}-") for r in rows))

    def test_no_leak(self):
        held_out = fl.held_out_texts(fl.ROOT)
        for split, rows in self.splits.items():
            self.assertEqual(fl.leaks(rows, held_out), [], split)
        for r in self.rows:
            text = (r["prompt"] + " " + r["completion"]).lower()
            self.assertEqual(v5.leak_terms(text), [], r["id"])
            for intro in v5.v4.D_INTRO:   # the standard intro says "no ... equations of curves"
                text = text.replace(intro.lower(), "")
            for word in ("parabol", "pyramid", "prism", "quarter", "eighth", "archimedes", "curve", "axis"):
                self.assertNotIn(word, text, r["id"])

    def test_numeric_claims(self):
        count = 0
        for r in self.rows:
            for c in r["numeric_claims"]:
                params = {k: Fr(v) for k, v in c["params"].items()}
                value = eval(c["expression"], {"__builtins__": {}, **params})  # noqa: S307
                self.assertEqual(Fr(value), Fr(c["value"]), r["id"])
                v = Fr(c["value"])
                if c["kind"] == "ratio":
                    self.assertNotIn(v, v5.BANNED_VALUES, r["id"])
                    self.assertNotIn(1 / v, v5.BANNED_VALUES, r["id"])
                forms = [c["value"], f"{v.numerator} : {v.denominator}"]
                self.assertTrue(any(re.search(rf"(?<![\d/]){re.escape(f)}(?![\d/])", r["completion"]) for f in forms),
                                (r["id"], c))
                count += 1
        self.assertGreater(count, 900)

    def test_circle_lengths_and_ratio_against_coordinates(self):
        n = 0
        for r in self.rows:
            if r["family_id"] not in CIRCLE:
                continue
            p = r["parameters"]
            a, b, c, k = p["a"], p["b"], p["c"], p["k"]
            self.assertEqual(a * a + b * b, c * c, r["id"])
            L = v5.lengths(a, b, c, k)
            self.assertEqual(L["VA"] ** 2, L["PV"] * L["VD"])
            self.assertEqual(L["AP"] ** 2, L["PV"] * L["PD"])
            self.assertEqual(L["OY"] ** 2 + L["AY"] ** 2, L["R"] ** 2)
            self.assertEqual(L["QY"], L["R"] - L["OY"])
            big, small = oracle(a, b, c, k)
            self.assertEqual(big, L["VA"] * L["PV"], r["id"])
            self.assertEqual(small, L["AY"] * L["QY"], r["id"])
            self.assertEqual(small / big, v5.next_ratio(a, b, c), r["id"])
            for x in ("PD", "PV", "AP", "QY"):
                self.assertIn(str(L[x]), r["completion"], (r["id"], x))
            n += 1
        self.assertEqual(n, 424)   # 8 circle families in train (4 x 54 + 4 x 27) and both of validation

    def test_train_segments_are_small_and_ratios_far_from_the_limit(self):
        """Safeguard 1: less than a semicircle, next triangle at least 0.17 of the previous one."""
        for r in self.splits["train"]:
            p = r["parameters"]
            if r["family_id"] in CIRCLE:
                self.assertGreater(p["a"], p["b"], r["id"])
                self.assertGreaterEqual(v5.next_ratio(p["a"], p["b"], p["c"]), v5.MIN_RATIO, r["id"])
        for r in self.splits["validation"]:
            if r["family_id"] == "v_larger_segment":
                self.assertLess(r["parameters"]["a"], r["parameters"]["b"], r["id"])

    def test_bounds_contain_the_true_segment(self):
        """f_compose: the real circular segment (by its angle) lies strictly between the two bounds."""
        n = 0
        for r in self.rows:
            if r["family_id"] not in ("f_compose", "f_open_split"):
                continue
            p = r["parameters"]
            R, theta = p["c"] ** 2 * p["k"], 4 * math.acos(p["a"] / p["c"])
            segment = R * R * (theta - math.sin(theta)) / 2
            big, _ = oracle(p["a"], p["b"], p["c"], p["k"])
            bounds = {c["quantity"]: Fr(c["value"]) for c in r["numeric_claims"]}
            lo, hi = bounds["lower bound"], bounds["upper bound"]
            self.assertLess(float(lo), segment / float(big), r["id"])
            self.assertLess(segment / float(big), float(hi), r["id"])
            self.assertIn("not taken away" if r["family_id"] == "f_compose" else "The plan.", r["completion"])
            n += 1
        self.assertEqual(n, 108)

    def test_open_split_leaves_the_construction_to_the_proof(self):
        n = 0
        for r in self.splits["train"]:
            if r["family_id"] != "f_open_split":
                continue
            self.assertIn("tangent is parallel", r["prompt"], r["id"])
            for word in ("midpoint", "inscribed in the segment on", "next triangle", "split"):
                self.assertNotIn(word, r["prompt"], r["id"])
            self.assertTrue(r["completion"].startswith("The plan."), r["id"])
            n += 1
        self.assertEqual(n, 54)

    def test_tangent_wording_is_explained(self):
        """Records that name points by their tangents prove first that they are midpoints of arcs."""
        n = 0
        for r in self.splits["train"]:
            if r["family_id"] in CIRCLE and "tangent is parallel" in r["prompt"]:
                self.assertIn("To begin with, the points", r["completion"], r["id"])
                n += 1
        self.assertGreater(n, 100)

    def test_check_claim_keeps_the_computed_value(self):
        kinds = set()
        for r in self.splits["train"]:
            if r["family_id"] != "f_check_claim":
                continue
            kinds.add(r["parameters"]["wrong"])
            self.assertIn("Someone claims", r["prompt"])
            self.assertIn("claim is false", r["completion"])
            true = Fr(r["numeric_claims"][0]["value"])
            for m in re.finditer(r"is (\d+)/(\d+) of triangle", r["prompt"]):
                wrong = Fr(int(m.group(1)), int(m.group(2)))
                self.assertNotEqual(wrong, true, r["id"])
                self.assertNotIn(wrong, v5.BANNED_VALUES | {Fr(2, 3)}, r["id"])
            if r["parameters"]["wrong"] == "subtract":
                self.assertNotIn("minus", r["completion"].split("claim is false")[1])
        self.assertEqual(kinds, set(v5.WRONG))

    def test_route_against_coordinates(self):
        """f_route: Q on the circle above Y, lengths and the area ratio from exact coordinates (P at the top)."""
        n = 0
        for r in self.rows:
            if r["family_id"] not in ("f_route", "restricted_f_route"):
                continue
            p = r["parameters"]
            sA, cA, sQ, cQ, R, t = (Fr(p[x]) for x in ("sA", "cA", "sQ", "cQ", "R", "t"))
            self.assertEqual(sA * sA + cA * cA, 1)
            self.assertEqual(sQ * sQ + cQ * cQ, 1)
            self.assertNotEqual(t, Fr(1, 2), r["id"])
            O, P = (Fr(0), Fr(0)), (Fr(0), R)
            A, B, Q = (-R * sA, R * cA), (R * sA, R * cA), (-R * sQ, R * cQ)
            Y = (P[0] + t * (A[0] - P[0]), P[1] + t * (A[1] - P[1]))
            self.assertEqual(Q[0], Y[0], r["id"])                     # QY parallel to the diameter
            self.assertGreater(Q[1], Y[1], r["id"])                   # Q on the arc, beyond the chord AP
            self.assertEqual(Q[0] ** 2 + Q[1] ** 2, R * R)
            values = {c["quantity"]: Fr(c["value"]) for c in r["numeric_claims"]}
            lengths = sorted(v for k, v in values.items() if "/" not in k)
            self.assertEqual(lengths, sorted([R * sQ, R - R * cQ, Q[1] - Y[1]]), r["id"])
            ratio_ = [v for k, v in values.items() if "/" in k][0]
            self.assertEqual(ratio_, area(A, Q, P) / area(A, P, B), r["id"])
            gap = abs(ratio_ - t * (1 - t) / 2) / (t * (1 - t) / 2)
            self.assertGreaterEqual(gap, v5.ROUTE_MIN_GAP, r["id"])
            n += 1
        self.assertEqual(n, 108)

    def test_finish_sums_the_doubled_progression_and_closes_both_ways(self):
        rs = set()
        for r in self.splits["train"]:
            if r["family_id"] != "f_finish":
                continue
            ratio_ = Fr(r["parameters"]["r"])
            rs.add(ratio_)
            self.assertLessEqual(2 * ratio_, Fr(1, 2), r["id"])
            self.assertFalse(v5.FINISH_GAP[0] < ratio_ < v5.FINISH_GAP[1], r["id"])
            values = {c["quantity"]: Fr(c["value"]) for c in r["numeric_claims"]}
            self.assertEqual(values["ratio of the progression"], 2 * ratio_)
            self.assertEqual(values["S / T"], 1 / (1 - 2 * ratio_))
            # the sum with its remainder, checked for a few n
            for n in range(6):
                s_n = sum((2 * ratio_) ** i for i in range(n + 1))
                self.assertEqual(s_n + values["S / T"] * (2 * ratio_) ** (n + 1), values["S / T"])
            for part in ("not greater than M", "not less than M", "2^n triangles", "more than half"):
                self.assertIn(part, r["completion"], r["id"])
            self.assertNotIn("circle", r["prompt"] + r["completion"], r["id"])
        self.assertGreaterEqual(len(rs), 6)

    def test_route_in_letters_against_a_model_figure(self):
        """f_route_letters: on the figure y = h (x/a)^e (P at the origin, AB at distance h) the claimed
        lengths and the area ratio hold for several a and h; the power is never 2 and Y never the midpoint."""
        n = 0
        for r in self.rows:
            if r["family_id"] != "f_route_letters":
                continue
            p = r["parameters"]
            m, n_, e = p["m"], p["n"], p["e"]
            self.assertNotEqual(e, 2, r["id"])
            self.assertNotEqual(m, n_, r["id"])
            t = Fr(m, m + n_)
            pw, qy, tri = (Fr(c["value"]) for c in r["numeric_claims"])
            for a, h in ((Fr(1), Fr(1)), (Fr(3), Fr(7)), (Fr(5, 2), Fr(2, 9))):
                P, A, B = (Fr(0), Fr(0)), (a, h), (-a, h)
                Y = (t * a, t * h)
                Q = (t * a, h * t ** e)
                self.assertEqual(Q[1], pw * h)
                self.assertEqual(Y[1] - Q[1], qy * h)
                self.assertEqual(area(A, Q, P) / area(A, P, B), tri)
            self.assertNotRegex(r["prompt"], r"\d{2,}")   # lengths in letters only
            self.assertIn("for every such figure", r["prompt"])
            n += 1
        self.assertEqual(n, 54)

    def test_square_law_avoids_two(self):
        for r in self.rows:
            if r["family_id"] == "f_square_law":
                self.assertNotIn(Fr(r["parameters"]["p"], r["parameters"]["q"]), (Fr(2), Fr(1, 2)), r["id"])

    def test_restricted_proofs_cite_exactly_the_listed_facts(self):
        n = 0
        for r in self.rows:
            if not r["family_id"].startswith("restricted_"):
                continue
            listed = re.findall(r"^(\d+)\. ", r["prompt"], re.M)
            cited = sorted(set(re.findall(r"\(fact (\d+)\)", r["completion"])), key=int)
            self.assertEqual(cited, listed, r["id"])
            n += 1
        self.assertEqual(n, 108)   # restricted_f_route 54, the two older ones 27 each


if __name__ == "__main__":
    unittest.main()

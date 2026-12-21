"""Checks of corpus v6 (reasoning/corpus-v6): python3 -m unittest reasoning/test_corpus_v6.py"""
import json
import re
import sys
import unittest
from fractions import Fraction as Fr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "corpus-v6"))
import build_v6 as v6  # noqa: E402
import finetune_lora as fl  # noqa: E402

CORPUS = HERE / "corpus-v6"


def load():
    return {s: fl.read_jsonl(CORPUS / f"{s}.jsonl") for s in ("train", "validation", "test")}


def area(p, q, r):
    return abs((q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])) / 2


class CorpusV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.splits = load()
        cls.rows = [r for rows in cls.splits.values() for r in rows]

    def test_files_match_manifest_and_generator(self):
        manifest = json.loads((CORPUS / "manifest.json").read_text())
        self.assertEqual(manifest["generator_sha256"], fl.sha256(CORPUS / "build_v6.py"))
        self.assertEqual(manifest["model_input_fields"], ["prompt", "completion"])
        self.assertEqual(manifest["held_out_power"], 5)
        for name, meta in manifest["files"].items():
            self.assertEqual(fl.sha256(CORPUS / name), meta["sha256"], name)

    def test_deterministic(self):
        built = v6.build(42)
        for split, rows in self.splits.items():
            self.assertEqual(built[split], rows, split)

    def test_counts_unique_and_split_by_family(self):
        self.assertEqual({s: len(r) for s, r in self.splits.items()},
                         {"train": 516, "validation": 100, "test": 120})
        for split, rows in self.splits.items():
            per_family = {}
            for r in rows:
                per_family[r["family_id"]] = per_family.get(r["family_id"], 0) + 1
            self.assertEqual(per_family, v6.QUOTAS[split], split)
            self.assertTrue(all(r["split"] == split and r["id"].startswith(f"v6-{split}-") for r in rows))
        self.assertEqual(len({r["id"] for r in self.rows}), len(self.rows))
        self.assertEqual(len({fl.norm(r["prompt"]) for r in self.rows}), len(self.rows))
        families = {s: {r["family_id"] for r in rows} for s, rows in self.splits.items()}
        self.assertEqual(len(families["train"]), 12)
        self.assertEqual(len(families["validation"]), 2)
        self.assertEqual(len(families["test"]), 3)
        self.assertFalse(families["train"] & families["validation"])
        self.assertFalse(families["train"] & families["test"])
        self.assertFalse(families["validation"] & families["test"])

    def test_no_leak_and_no_banned_substrings(self):
        held_out = fl.held_out_texts(fl.ROOT)
        for split, rows in self.splits.items():
            self.assertEqual(fl.leaks(rows, held_out), [], split)
        for r in self.rows:
            text = (r["prompt"] + " " + r["completion"]).lower()
            self.assertEqual(v6.leak_terms(text), [], r["id"])
            for intro in v6.v4.D_INTRO:
                text = text.replace(intro.lower(), "")
            for word in v6.BANNED_WORDS:
                self.assertNotIn(word, text, (r["id"], word))

    def test_k5_strictly_held_out_and_no_k2_anywhere(self):
        for split in ("train", "validation"):
            for r in self.splits[split]:
                e = r["parameters"].get("e")
                self.assertNotEqual(e, 5, r["id"])
                self.assertNotEqual(e, 2, r["id"])
                self.assertNotEqual(r["parameters"].get("k"), "2", r["id"])
                self.assertNotEqual(r["parameters"].get("k"), "1/2", r["id"])
        for r in self.splits["test"]:
            if r["family_id"].startswith("t_transfer_k5_"):
                self.assertEqual(r["parameters"]["e"], 5, r["id"])

    def test_numeric_claims_and_no_banned_ratios(self):
        count = 0
        for r in self.rows:
            for c in r["numeric_claims"]:
                params = {k: Fr(v) for k, v in c["params"].items()}
                value = eval(c["expression"], {"__builtins__": {}, **params})  # noqa: S307
                self.assertEqual(Fr(value), Fr(c["value"]), r["id"])
                v = Fr(c["value"])
                if c["kind"] == "ratio":
                    self.assertNotIn(v, v6.BANNED_VALUES, r["id"])
                    self.assertNotIn(1 / v, v6.BANNED_VALUES, r["id"])
                forms = [c["value"], f"{v.numerator} : {v.denominator}"]
                self.assertTrue(any(re.search(rf"(?<![\d/]){re.escape(f)}(?![\d/])", r["completion"]) for f in forms),
                                (r["id"], c))
                count += 1
        self.assertGreater(count, 1800)

    def test_power_step_letters_against_coordinate_oracle(self):
        n = 0
        for r in self.rows:
            if r["family_id"] not in ("g_power_step_letters", "restricted_g_power_step",
                                      "g_power_pitfall_check", "t_transfer_k5_letters"):
                continue
            p = r["parameters"]
            m, n_, e = p["m"], p["n"], p["e"]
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
            n += 1
        self.assertEqual(n, 54 + 42 + 36 + 40)

    def test_power_midpoint_against_coordinate_oracle(self):
        n = 0
        for r in self.rows:
            if r["family_id"] not in ("g_power_midpoint", "t_transfer_k5_midpoint"):
                continue
            p = r["parameters"]
            e = p["e"]
            t = Fr(1, 2)
            a, h = (Fr(p["va"]), Fr(p["pv"])) if not p["symbolic"] else (Fr(3), Fr(7))
            P, A, B = (Fr(0), Fr(0)), (a, h), (-a, h)
            Y = (t * a, t * h)
            Q = (t * a, h * t ** e)
            R = (-t * a, h * t ** e)
            vals = [Fr(c["value"]) for c in r["numeric_claims"]]
            if p["symbolic"]:
                self.assertEqual(vals[0], Q[1] / h)
                self.assertEqual(vals[1], (Y[1] - Q[1]) / h)
            else:
                self.assertEqual(vals[0], Q[1])
                self.assertEqual(vals[1], Y[1] - Q[1])
            self.assertEqual(vals[2], area(A, Q, P) / area(A, P, B))
            self.assertEqual(vals[3], (area(A, Q, P) + area(B, R, P)) / area(A, P, B))
            n += 1
        self.assertEqual(n, 54 + 40)

    def test_power_fractional_against_coordinate_oracle(self):
        n = 0
        for r in self.rows:
            if r["family_id"] != "g_power_fractional":
                continue
            p, q, k = r["parameters"]["p"], r["parameters"]["q"], r["parameters"]["k"]
            self.assertEqual(k, "3/2", r["id"])
            t = Fr(p * p, q * q)
            pw, qy, tri = (Fr(c["value"]) for c in r["numeric_claims"])
            a, h = Fr(3), Fr(11)
            P, A, B = (Fr(0), Fr(0)), (a, h), (-a, h)
            Y = (t * a, t * h)
            Q = (t * a, h * Fr(p ** 3, q ** 3))
            self.assertGreater(Y[1], Q[1], r["id"])
            self.assertEqual(Q[1], pw * h)
            self.assertEqual(Y[1] - Q[1], qy * h)
            self.assertEqual(area(A, Q, P) / area(A, P, B), tri)
            n += 1
        self.assertEqual(n, 42)

    def test_power_numeric_validation_oracle(self):
        n = 0
        for r in self.splits["validation"]:
            if r["family_id"] != "v_power_numeric":
                continue
            p = r["parameters"]
            m, n_, e, pv, va = p["m"], p["n"], p["e"], Fr(p["pv"]), Fr(p["va"])
            t = Fr(m, m + n_)
            pw, qy, tri = (Fr(c["value"]) for c in r["numeric_claims"])
            P, A, B = (Fr(0), Fr(0)), (va, pv), (-va, pv)
            Y = (t * va, t * pv)
            Q = (t * va, pv * t ** e)
            self.assertEqual(Q[1], pw)
            self.assertEqual(Y[1] - Q[1], qy)
            self.assertEqual(area(A, Q, P) / area(A, P, B), tri)
            n += 1
        self.assertEqual(n, 50)

    def test_open_koch_and_reductio_identities(self):
        for r in self.splits["train"]:
            if r["family_id"] == "g_open_koch":
                p = r["parameters"]
                s, m, b = p["s"], p["m"], p["b"]
                q = Fr(m, s * s)
                self.assertLess(q, Fr(1, 2), r["id"])
                total = Fr(1) + Fr(b, s * s - m)
                first = Fr(b, s * s)
                add_tot = Fr(b, s * s - m)
                for n in range(1, 6):
                    s_n = Fr(1) + sum(first * q ** (i - 1) for i in range(1, n + 1))
                    self.assertEqual(s_n + add_tot * q ** n, total)
                self.assertTrue(r["completion"].startswith("The plan."), r["id"])
                for bad in ("split", "midpoint", "next triangle", "geometric progression"):
                    self.assertNotIn(bad, r["prompt"].lower(), r["id"])
            elif r["family_id"] == "g_double_reductio":
                p = r["parameters"]
                b, rv = p["b"], Fr(p["r"])
                q = b * rv
                self.assertLess(q, Fr(1, 2), r["id"])
                M = Fr(1) / (1 - q)
                tail = q / (1 - q)
                for n in range(6):
                    s_n = sum(q ** i for i in range(n + 1))
                    a_n = q ** n
                    self.assertEqual(s_n + tail * a_n, M)

    def test_open_prompts_and_curriculum_levels(self):
        levels = {}
        for r in self.splits["train"]:
            fam = r["family_id"]
            if fam in ("g_open_selfsimilar", "g_open_circle_exhaust", "g_curr_open"):
                self.assertTrue(r["completion"].startswith("The plan."), r["id"])
                for bad in ("midpoint", "split", "hint:", "hints:"):
                    self.assertNotIn(bad, r["prompt"].lower(), r["id"])
            if fam in ("g_curr_guided", "g_curr_partial", "g_curr_open"):
                lv = r["parameters"]["curriculum_level"]
                levels[lv] = levels.get(lv, 0) + 1
        self.assertEqual(set(levels), {"L4", "L3", "L2", "L1", "L0"})
        self.assertEqual(levels["L0"], 54)
        self.assertEqual(levels["L4"] + levels["L3"], 36)
        self.assertEqual(levels["L2"] + levels["L1"], 36)

    def test_restricted_proofs_cite_exactly_the_listed_facts(self):
        n = 0
        for r in self.rows:
            if r["family_id"] in v6.RESTRICTED_FAMILIES or (
                r["family_id"] == "t_transfer_k5_midpoint" and "Only the listed facts were used." in r["completion"]
            ):
                listed = re.findall(r"^(\d+)\. ", r["prompt"], re.M)
                cited = sorted(set(re.findall(r"\(fact (\d+)\)", r["completion"])), key=int)
                self.assertEqual(cited, listed, r["id"])
                n += 1
        self.assertGreater(n, 42 + 54 + 50 + 40)

    def test_held_out_transfer_scales_disjoint_from_train(self):
        train_uv = {(r["parameters"]["u"], r["parameters"]["v"]) for r in self.splits["train"]
                    if r["family_id"] in ("g_open_selfsimilar", "g_curr_guided", "g_curr_partial", "g_curr_open")}
        test_uv = {(r["parameters"]["u"], r["parameters"]["v"]) for r in self.splits["test"]
                   if r["family_id"] == "t_transfer_open_exhaust"}
        self.assertFalse(train_uv & test_uv)


if __name__ == "__main__":
    unittest.main()

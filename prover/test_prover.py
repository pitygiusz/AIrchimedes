"""Run with: python3 -m unittest discover -s prover"""
import collections
import pathlib
import random
import re
import sys
import unittest
from fractions import Fraction

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from geometry import Diagram  # noqa: E402
from kernel import Checker, ProofError, State  # noqa: E402
from rules import CONSTRUCTIONS, DEDUCTIONS  # noqa: E402

PROOF = re.sub(r"#.*", "", (HERE / "proofs/quadrature.prf").read_text())
KEYWORDS = {"theorem", "given", "goal", "qed", "conclude", "exists", "answer"}


def accepted(text):
    try:
        Checker().run(text)
        return True
    except ProofError:
        return False


class ProverTest(unittest.TestCase):
    def test_reference_proof(self):
        self.assertEqual(Checker().run(PROOF)["quadrature"].answer, Fraction(4, 3))

    def test_wrong_answers_rejected(self):
        for k in ("1", "5/4", "3/2", "2", "1/3", "1333/1000", "-4/3"):
            self.assertFalse(accepted(PROOF.replace("answer 4/3", f"answer {k}")), k)
            self.assertFalse(accepted(PROOF.replace("4/3", k)), k)

    def test_every_command_is_needed(self):
        lines = PROOF.splitlines()
        redundant = []
        for i, line in enumerate(lines):
            word = line.split("#")[0].split()
            if word and word[0] not in KEYWORDS and accepted("\n".join(lines[:i] + lines[i + 1:])):
                redundant.append(line)
        # `have` only records a consequence that the checker can recompute.
        self.assertEqual([r for r in redundant if not r.startswith("have")], [])

    def test_changed_constants_rejected(self):
        for m in re.finditer(r"\d+/\d+", PROOF):
            bad = PROOF[:m.start()] + "1/7" + PROOF[m.end():]
            self.assertFalse(accepted(bad), PROOF[m.start() - 30:m.end()])

    def test_circular_or_false_claims_rejected(self):
        head = "theorem t A B C\ngiven vertex A B C\n"
        for body in ("conclude seg A B = 4/3 tri A B C", "have tri A B C = 0", "M = midpoint A B\nconclude axis C M",
                     "apply t A B C", "cut_segment A C B", "conclude tri A B C = 1 tri A B C\nqed\nqed"):
            self.assertFalse(accepted(head + body + "\nqed"), body)

    def test_stage_schema_rejects_bad_use(self):
        for old, new in (("| A C D ; B C E", "| A C D"), ("| A C D ; B C E", "| A C D ; A C D"),
                         ("vanish S R 1/2", "vanish S R 1"), ("dominate S G R 1", "dominate S G R 1/3"),
                         ("by 1 R", "by 0 R"), ("by 4/3 G", "by 0 G"),
                         ("squeeze S 4/3 tri", "squeeze S 3/2 tri")):
            self.assertIn(old, PROOF)
            self.assertFalse(accepted(PROOF.replace(old, new)), new)

    def test_stage_sequences_numerically(self):
        area = lambda a, b: abs(b - a) ** 3 / 6
        tri = lambda a, b: abs(b - a) ** 3 / 8
        chords, inscribed = [(-1.3, 2.9)], 0
        whole, first = area(*chords[0]), tri(*chords[0])
        for _ in range(8):
            R, G = sum(area(*c) for c in chords), sum(tri(*c) for c in chords)
            self.assertAlmostEqual(whole, inscribed + R)
            self.assertAlmostEqual(inscribed + 4 / 3 * G, 4 / 3 * first)
            self.assertLessEqual(R, 2 * G)
            inscribed += G
            chords = [p for a, b in chords for p in ((a, (a + b) / 2), ((a + b) / 2, b))]

    def test_rules_sound_in_random_diagrams(self):
        """Apply random legal commands; State.learn raises if a fact is false in the diagram."""
        fired = collections.Counter()
        seeds = {
            "centroid": "M = midpoint B C\nN = midpoint A C\nG = centroid A B C M N",
            "prop2": "M = midpoint A B\nprop1 A B C M\nT = tangent_meet A C\nprop2 A B C M T",
            "prop1_converse": "K = diameter_meet C A B\nprop1_converse A B C K",
            "same_base": "L = diameter_meet C A B\nM = midpoint A B\nE = tangent_meet C A\n"
                         "G = tangent_meet C B\ntangent_parallel A B C E G\nsame_base A B E G",
        }
        for seed in range(60):
            rng = random.Random(seed)
            for script in seeds.values():
                ck, st = Checker(), State(Diagram(seed))
                st.points |= set("ABC")
                st.diagram.give_vertex("A", "B", "C")
                st.learn(("vertex", "A", "B", "C"))
                for line in script.splitlines():
                    ck.command(st, line.split())
                    fired[line.split()[2] if "=" in line else line.split()[0]] += 1
                for n in range(400):
                    name = rng.choice(list(DEDUCTIONS) + (list(CONSTRUCTIONS) if len(st.points) < 11 else []))
                    fn = DEDUCTIONS.get(name) or CONSTRUCTIONS[name]
                    pts = sorted(st.points)
                    if name in DEDUCTIONS:
                        tok = [name] + [rng.choice(pts) for _ in fn.args]
                    else:
                        tok = [f"P{n}", "=", name] + [rng.choice(pts) for _ in fn.args[1:]]
                    try:
                        ck.command(st, tok)
                        fired[name] += 1
                    except ProofError:
                        pass
        for seed in range(50):
            Checker(seed).run(PROOF)
            for line in PROOF.splitlines():
                w = line.split()
                if w and w[0] in DEDUCTIONS:
                    fired[w[0]] += 1
        self.assertEqual((set(DEDUCTIONS) | set(CONSTRUCTIONS)) - set(fired), set())


if __name__ == "__main__":
    unittest.main()

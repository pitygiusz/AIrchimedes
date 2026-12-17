import argparse
import contextlib
import io
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "diagnostic"))
import build  # noqa: E402
import diagnose as dg  # noqa: E402


class Fake:
    revision = "fake"

    def __init__(self, *_):
        self.key = {t["question"]: t["answer"] for t in dg.rr.read_rows(dg.TASKS)}

    def ask(self, question, n, *_):
        return [{"reasoning_finished": True, "text": f"<think>ANSWER: 1</think>So.\n**ANSWER: {x}**"}
                for x in [self.key[question], "-", "999"][:n]]


class Tests(unittest.TestCase):
    def test_file_matches_checked_tasks(self):
        self.assertEqual(dg.rr.read_rows(dg.TASKS), build.build())

    def test_answer(self):
        for s, want in (("ANSWER: 20", "20"), ("**ANSWER:** $\\frac{36}{5}$", "36/5"), ("ANSWER: 7.2", "36/5"),
                        ("ANSWER: \\boxed{13/27}", "13/27"), ("ANSWER: 1\nANSWER: 5 square units", "5")):
            self.assertEqual(dg.answer("<think>x</think>" + s), Fraction(want), s)
        self.assertIsNone(dg.answer("<think>ANSWER: 3"))

    def test_run_and_report(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            a = argparse.Namespace(model="Qwen/X", seed=1, results=Path(tmp))
            dg.run(a, Fake), dg.run(a, Fake)
            self.assertEqual([(r["answers"], r["correct"], r["no_number"]) for r in dg.report(a)], [(60, 20, 20)] * 4)


if __name__ == "__main__":
    unittest.main()

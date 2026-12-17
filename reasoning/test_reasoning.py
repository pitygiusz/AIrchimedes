"""Offline tests with a fake model: python3 -m unittest discover -s reasoning"""
import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import run_reasoning as rr  # noqa: E402


class Fake:
    revision = "fake"
    calls = 0

    def __init__(self, *_):
        pass

    def ask(self, question, n, max_reasoning, max_answer, seed):
        Fake.calls += 1
        if Fake.calls == 9:
            raise KeyboardInterrupt
        row = {"reasoning_tokens": 6, "answer_tokens": 4, "reasoning_seconds": 3.0, "answer_seconds": 2.0,
               "reasoning_finished": True, "answer_truncated": False, "text": f"<think>{seed}</think>Proof\nRATIO: 4/3"}
        return [dict(row) for _ in range(n - 1)] + [dict(row, reasoning_finished=False, text="<think>x</think>")]


class Tests(unittest.TestCase):
    def test_ratio(self):
        for s, want in (("RATIO: 4/3", "4/3"), ("**RATIO: 4/3**", "4/3"), ("**RATIO:** $\\frac{4}{3}$", "4/3"),
                        ("RATIO: 4:3", "4/3"), ("RATIO: 2/3\nRATIO: 4/3", "4/3"), ("RATIO: 1.3333", "13333/10000"),
                        ("RATIO: \\boxed{\\dfrac{2}{3}}", "2/3"), ("RATIO: 2", "2")):
            self.assertEqual(rr.ratio(s), Fraction(want), s)
        self.assertIsNone(rr.ratio("the ratio is 4/3"))
        self.assertTrue(rr.correct(rr.ratio("RATIO: 1.333")))
        self.assertFalse(rr.correct(rr.ratio("RATIO: 3/4")) or rr.correct(rr.ratio("RATIO: 1.3")))

    def test_two_phase(self):
        E = 99
        F = [98, E]                 # end of thinking, forced ending
        first = [([1, 2, E, 5], 1.0, "stop", 2.0), ([1] * 8, None, "length", 4.0),
                 ([1, 1, 1, 1, 1, 1, E, 7], 3.0, "length", 4.0), ([E, 1, 2, 3, 4, 5], 0.5, "stop", 3.0),
                 ([1, 2], None, "stop", 1.0)]
        calls = []

        def generate(prompts, limits):
            calls.append((prompts, limits))
            return first if len(calls) == 1 else [([5], None, "stop", 1.0), ([6, 6], None, "length", 1.0), ([], None, "stop", 1.0)]
        out = rr.two_phase(generate, [0], 5, 8, 3, E, F, list)
        self.assertEqual([x["text"] for x in out], [[1, 2, E, 5], [1] * 8 + F + [5], [1] * 6 + [E, 7, 6, 6], [E, 1, 2, 3], [1, 2] + F])
        self.assertEqual([x["answer_truncated"] for x in out], [False, False, True, True, False])
        self.assertEqual([x["reasoning_finished"] for x in out], [True, False, True, True, False])
        self.assertEqual(calls[1], ([[0] + [1] * 8 + F, [0] + [1] * 6 + [E, 7], [0, 1, 2] + F], [3, 2, 3]))
        self.assertEqual((out[2]["reasoning_tokens"], out[2]["answer_tokens"]), (7, 3))

    def test_split(self):
        self.assertEqual(rr.split_answer("<think>a</think>b"), ("a", "b"))
        self.assertEqual(rr.split_answer("a</think>b"), ("a", "b"))
        self.assertEqual(rr.split_answer("<think>a RATIO: 4/3")[1], "")

    def test_questions_do_not_leak(self):
        variants = rr.protocol()[0]["variants"]
        for v in variants.values():
            for s in ("4/3", "four third", "1/4", "1/8", "exhaustion", "inscribe triangles"):
                self.assertNotIn(s, v["question"])
        self.assertTrue(variants["premises"]["question"].startswith(variants["free"]["question"].split("\n\n")[0]))
        self.assertNotIn("Archimedes", variants["free"]["question"] + variants["premises"]["question"])

    def test_run_resume_grade(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            tmp = Path(tmp)
            args = argparse.Namespace(model="Qwen/X", seed=1, batch=8, results=tmp, runs=None, grading="grading")
            with self.assertRaises(KeyboardInterrupt):
                rr.run(args, Fake)
            before = rr.read_rows(tmp / "X-seed1/free.jsonl")
            self.assertTrue(0 < len(before) < 50)
            rr.run(args, Fake)
            rows = rr.read_rows(tmp / "X-seed1/free.jsonl")
            self.assertEqual((len(rows), len({r["id"] for r in rows}), rows[:len(before)]), (50, 50, before))
            args.batch = 4
            with self.assertRaises(SystemExit):
                rr.run(args, Fake)
            rr.sheet(args)
            self.assertNotIn("X-seed1", (tmp / "grading/answers.md").read_text())
            g = tmp / "grading/grades.jsonl"
            rows = rr.read_rows(g)
            for r in rows:
                if r["points"] is None:
                    r.update(points=list(rr.POINTS), violation=r["code"] < "g0050")
            g.write_text("".join(json.dumps(r) + "\n" for r in rows))
            by = {r["variant"]: r for r in rr.summary(args)}
            self.assertEqual(by["free"]["full_proofs"], by["free"]["correct_ratio"])
            self.assertLess(by["premises"]["full_proofs"], by["premises"]["correct_ratio"])
            self.assertNotIn("full_proofs", by["knowledge"])
            self.assertEqual((by["free"]["median_reasoning_tokens"], by["free"]["median_answer_tokens"]), (6, 4))
            self.assertEqual((by["free"]["median_reasoning_seconds"], by["free"]["median_answer_seconds"]), (3.0, 2.0))
            self.assertEqual(by["free"]["forced_answer"], 7)
            with self.assertRaises(SystemExit):
                rr.sheet(args)
            args.model, args.batch = "Qwen/Y", 8
            rr.run(args, Fake)
            args.runs, args.grading = ["Y-seed1"], "grading-y"
            rr.sheet(args)
            keys = json.loads((tmp / "grading-y/key.json").read_text()).values()
            self.assertEqual({k[0] for k in keys}, {"Y-seed1"})
            self.assertEqual({r["run"] for r in rr.summary(args)}, {"Y-seed1"})
            args.runs = ["Z-seed1"]
            with self.assertRaises(SystemExit):
                rr.summary(args)


if __name__ == "__main__":
    unittest.main()

"""Offline tests of the hint ladder: python3 -m unittest discover -s reasoning"""
import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ladder  # noqa: E402
import run_gpu as gpu  # noqa: E402
import run_reasoning as rr  # noqa: E402


class Fake:
    revision = "r"
    asked = []

    def __init__(self, *_):
        pass

    def ask(self, question, n, reasoning, answer, seed):
        Fake.asked.append((question, n, reasoning, answer, seed))
        return [{"reasoning_tokens": 1, "answer_tokens": 1, "reasoning_seconds": 1.0, "answer_seconds": 1.0,
                 "reasoning_finished": False, "answer_truncated": False,
                 "text": f"x</think>proof {seed} {k}\nRATIO: 4/3"} for k in range(n)]


class Tests(unittest.TestCase):
    def test_levels_add_hints_in_order_and_keep_the_question(self):
        base = rr.protocol()[0]["variants"]["premises"]["question"]
        qs = ladder.levels()
        self.assertEqual([n for n, _ in qs], ["L1-split", "L2-quarter", "L3-route", "L4-limit"])
        for k, (_, q) in enumerate(qs, 1):
            self.assertEqual([f"Hint {i}." in q for i in range(1, 5)], [i <= k for i in range(1, 5)])
            self.assertTrue(q.startswith(base.split("\n\nWrite the complete proof")[0] + "\n\nHint 1."))
            self.assertTrue(q.endswith(base[base.index("\n\nWrite the complete proof"):]))
            self.assertLess(len(q) / 2 + 100 + 8192 + 2048, gpu.CONTEXT)
        for _, q in qs:
            self.assertNotIn("4/3", q)
            self.assertNotIn("4 : 3", q)

    def test_run_resume_sheet_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            res = Path(tmp)
            args = argparse.Namespace(model="Qwen/X", seed=1, batch=20, results=res)
            with self.assertRaises(SystemExit):                 # not pinned in ladder.json
                ladder.run(args, Fake, lambda: {"gpu": "A40"})
            plan, digest = ladder.ladder()
            plan["models"]["Qwen/X"] = "r"
            patcher = mock.patch.object(ladder, "ladder", lambda: (plan, digest))
            patcher.start()
            self.addCleanup(patcher.stop)
            ladder.run(args, Fake, lambda: {"gpu": "A40"})
            folder = res / "ladder-X-seed1"
            self.assertEqual([len(rr.read_rows(folder / f"{n}.jsonl")) for n, _ in ladder.levels()], [20] * 4)
            before = len(Fake.asked)
            ladder.run(args, Fake, lambda: {"gpu": "A40"})
            self.assertEqual(len(Fake.asked), before)          # complete run: nothing asked again
            self.assertEqual(len({a[4] for a in Fake.asked}), 4)
            with self.assertRaises(SystemExit):
                ladder.run(args, Fake, lambda: {"gpu": "L40S"})
            plan["models"]["Qwen/X"] = "other"
            with self.assertRaises(SystemExit):
                ladder.run(argparse.Namespace(model="Qwen/X", seed=2, batch=20, results=res), Fake, lambda: {"gpu": "A40"})
            plan["models"]["Qwen/X"] = "r"
            g = argparse.Namespace(results=res, runs=["ladder-X-seed1"], grading="grading-ladder")
            ladder.sheet(g)
            sheet = (res / "grading-ladder" / "answers.md").read_text()
            self.assertNotIn("L1-split", sheet)
            self.assertNotIn("Qwen", sheet)
            key = json.loads((res / "grading-ladder" / "key.json").read_text())
            rows = []
            for code, (_, rid) in sorted(key.items()):
                full = rid.startswith("L4") and rid.endswith("000")
                rows.append({"code": code, "points": list(rr.POINTS) if full else ["split"], "violation": False, "note": ""})
            (res / "grading-ladder" / "grades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            report = ladder.summary(g)
            self.assertEqual([r["full_proofs"] for r in report], [0, 0, 0, 1])
            self.assertEqual(report[3]["mean_points"], round((6 + 19) / 20, 2))
            with self.assertRaises(SystemExit):
                ladder.sheet(g)


if __name__ == "__main__":
    unittest.main()

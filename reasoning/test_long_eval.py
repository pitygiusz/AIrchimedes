"""Offline tests of the long-limit measurement: python3 -m unittest reasoning/test_long_eval.py"""
import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import long_eval as le  # noqa: E402
import run_gpu as gpu  # noqa: E402
import run_reasoning as rr  # noqa: E402

PIN = "40c069824f4251a91eefaf281ebe4c544efd3e18"


def fake(revision):
    class Fake:
        asked = []

        def __init__(self, *_):
            self.revision = revision

        def ask(self, question, n, reasoning, answer, seed):
            Fake.asked.append((question, n, reasoning, answer, seed, gpu.CONTEXT))
            return [{"reasoning_tokens": 1, "answer_tokens": 1, "reasoning_seconds": 1.0, "answer_seconds": 1.0,
                     "reasoning_finished": True, "answer_truncated": False,
                     "text": f"x</think>proof {seed} {k}\nRATIO: 4/3"} for k in range(n)]
    return Fake


class Tests(unittest.TestCase):
    def setUp(self):
        self.context = gpu.CONTEXT
        self.addCleanup(setattr, gpu, "CONTEXT", self.context)

    def test_questions_are_the_frozen_ones_and_fit(self):
        p, _ = le.plan()
        qs = le.questions()
        self.assertEqual(qs["premises"], rr.protocol()[0]["variants"]["premises"]["question"])
        self.assertEqual(set(qs), set(p["items"]))
        self.assertEqual(p["limits"], {"max_reasoning_tokens": 16384, "max_answer_tokens": 2048})
        for q in qs.values():
            self.assertNotIn("4/3", q)
            self.assertLess(len(q) / 2 + 100 + 16384 + 2048, p["context"])   # generous bound on tokens

    def test_kind_of_revision(self):
        self.assertEqual(le.kind(PIN), "base")
        self.assertEqual(le.kind(f"{PIN}+adapter-sha256:abc"), "tuned")
        self.assertIsNone(le.kind("other+adapter-sha256:abc"))

    def test_plans_runs_resume_sheet_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            res = Path(tmp)
            base, tuned = fake(PIN), fake(f"{PIN}+adapter-sha256:abc")
            env = lambda: {"gpu": "A40"}  # noqa: E731
            le.run(argparse.Namespace(model="Qwen/Qwen3-14B", seed=1, batch=50, results=res), base, env)
            le.run(argparse.Namespace(model="Qwen3-14B-lora-circle-seed42", seed=1, batch=50, results=res), tuned, env)
            self.assertEqual(sorted(p.name for p in (res / "long-Qwen3-14B-seed1").glob("*.jsonl")), ["premises.jsonl"])
            folder = res / "long-Qwen3-14B-lora-circle-seed42-seed1"
            self.assertEqual(len(list(folder.glob("*.jsonl"))), 4)
            self.assertTrue(all(a[2:4] == (16384, 2048) and a[5] == 21504 for a in base.asked + tuned.asked))
            self.assertEqual(json.loads((folder / "settings.json").read_text())["plan"], "tuned")
            n = len(tuned.asked)
            le.run(argparse.Namespace(model="Qwen3-14B-lora-circle-seed42", seed=1, batch=50, results=res), tuned, env)
            self.assertEqual(len(tuned.asked), n)          # complete: nothing asked again
            with self.assertRaises(SystemExit):
                le.run(argparse.Namespace(model="x", seed=1, batch=50, results=res), fake("zzz"), env)
            runs = ["long-Qwen3-14B-seed1", "long-Qwen3-14B-lora-circle-seed42-seed1"]
            g = argparse.Namespace(results=res, runs=runs, grading="grading-long")
            le.sheet(g)
            text = (res / "grading-long" / "answers.md").read_text()
            self.assertNotIn("lora", text)
            self.assertNotIn("L2-quarter", text)
            key = json.loads((res / "grading-long" / "key.json").read_text())
            self.assertEqual(len(key), 50 + 50 + 60)
            rows = [{"code": c, "points": list(rr.POINTS) if rid == "premises-000" else [], "violation": False,
                     "note": ""} for c, (_, rid) in sorted(key.items())]
            (res / "grading-long" / "grades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            report = le.summary(g)
            prem = [r for r in report if r["item"] == "premises"]
            self.assertEqual([r["full_proofs"] for r in prem], [1, 1])
            self.assertEqual(len(report), 5)


    def test_round4_plan_adds_level_one_and_a_base_control(self):
        self.addCleanup(le.set_plan, le.HERE / "long.json")
        old, _ = le.plan()
        le.set_plan("long4.json")
        new, _ = le.plan()
        self.assertEqual(new["limits"], old["limits"])
        self.assertEqual(new["context"], old["context"])
        self.assertEqual(new["base"], old["base"])          # same frozen protocol and ladder
        self.assertEqual(new["plans"]["base"], ["L1-split", "L2-quarter", "L3-route", "L4-limit"])
        self.assertEqual(new["plans"]["tuned"], ["premises", "L1-split", "L2-quarter", "L3-route", "L4-limit"])
        qs = le.questions()
        self.assertIn("Hint 1.", qs["L1-split"])
        self.assertNotIn("Hint 2.", qs["L1-split"])
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            res = Path(tmp)
            base, tuned = fake(PIN), fake(f"{PIN}+adapter-sha256:abc")
            env = lambda: {"gpu": "A40"}  # noqa: E731
            le.run(argparse.Namespace(model="Qwen/Qwen3-14B", seed=1, batch=50, results=res), base, env)
            le.run(argparse.Namespace(model="Qwen3-14B-lora-round4-seed42", seed=1, batch=50, results=res), tuned, env)
            self.assertEqual(len(list((res / "long4-Qwen3-14B-seed1").glob("*.jsonl"))), 4)
            self.assertEqual(len(list((res / "long4-Qwen3-14B-lora-round4-seed42-seed1").glob("*.jsonl"))), 5)
            self.assertEqual(sum(a[1] for a in base.asked), 80)
            self.assertEqual(sum(a[1] for a in tuned.asked), 130)
            g = argparse.Namespace(results=res, runs=["long4-Qwen3-14B-seed1", "long4-Qwen3-14B-lora-round4-seed42-seed1"],
                                   grading="grading-long4")
            le.sheet(g)
            self.assertEqual(len(json.loads((res / "grading-long4" / "key.json").read_text())), 210)


if __name__ == "__main__":
    unittest.main()

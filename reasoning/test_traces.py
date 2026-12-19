"""Offline tests of traces.py and of training on traces: python3 -m unittest reasoning/test_traces.py"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import finetune_lora as fl  # noqa: E402
import traces as tr  # noqa: E402

TOKENIZER = os.environ.get("AIRCHIMEDES_TOKENIZER")
GOOD = ("<think>\nLet me work it out. The bases are in ratio 6 to 1, so the parts are 6/7 and 1/7.\n</think>\n\n"
        + "Triangles with equal heights are as their bases. " * 8 + "So the parts are 6/7 and 1/7 of the whole.<|im_end|>")


def task(claims=("6/7", "1/7"), words=50, **kw):
    return {"id": "v3-train-a_bases-1", "split": "train", "source": "v3", "mode": "hint", "prompt": "Q",
            "gen_prompt": "Q + hint", "claims": list(claims), "reference_words": words, **kw}


def sample(text=GOOD, finish="stop"):
    return {"text": text, "tokens": 100, "finish": finish}


class Numbers(unittest.TestCase):
    def test_reads_integers_fractions_ratios_and_decimals(self):
        got = tr.numbers("Area = 2,970 units; ratio 625 : 16, part 6/7 and 0.5.")
        for v in (2970, Fraction(625, 16), Fraction(6, 7), Fraction(1, 2), 625, 16):
            self.assertIn(Fraction(v), got)


class Verdict(unittest.TestCase):
    def test_accepts_a_checked_trace(self):
        self.assertEqual(tr.verdict(task(), sample()), "ok")

    def test_unverified_without_claims(self):
        self.assertEqual(tr.verdict(task(claims=()), sample()), "unverified")

    def test_rejections(self):
        cases = {
            "unfinished": sample(finish="length"),
            "no closed reasoning": sample(GOOD.replace("</think>", "")),
            "leak": sample(GOOD.replace("Let me", "Archimedes would say 4/3. Let me")),
            "mentions the reference": sample(GOOD.replace("Let me", "The reference solution says")),
            "not English": sample(GOOD.replace("Let me", "让我")),
            "answer too short": sample("<think>\nx\n</think>\n\n6/7 and 1/7.<|im_end|>"),
        }
        for reason, s in cases.items():
            self.assertEqual(tr.verdict(task(), s), reason, reason)
        self.assertEqual(tr.verdict(task(claims=("5/7",)), sample()), "wrong or missing value")

    def test_latex_fractions_count_as_values(self):
        latex = sample(GOOD.replace("6/7", r"\dfrac{6}{7}"))
        self.assertNotIn("6/7", latex["text"])
        self.assertEqual(tr.verdict(task(), latex), "ok")

    def test_scrub_cuts_reference_sentences_from_the_reasoning_only(self):
        said = sample(GOOD.replace("Let me", "That matches the reference solution. Let me"))
        self.assertEqual(tr.verdict(task(), said), "mentions the reference")
        self.assertEqual(tr.verdict(task(), said, scrub=True), "ok")
        reasoning, _ = tr.trace_parts(said, scrub=True)
        self.assertNotIn("reference", reasoning.lower())
        self.assertIn("Let me", reasoning)
        in_answer = sample(GOOD.replace("</think>\n\n", "</think>\n\nAs the reference solution shows, "))
        self.assertEqual(tr.verdict(task(), in_answer, scrub=True), "mentions the reference")

    def test_euclid_drops_pi_and_coordinates_where_asked(self):
        thinks = sample(GOOD.replace("Let me", "Put the centre at (0, 0). Let me"))
        says = sample(GOOD.replace("So the parts", "With area pi r^2 = \\pi r^2, so the parts"))
        self.assertEqual(tr.verdict(task(), thinks), "ok")
        self.assertEqual(tr.verdict(task(), thinks, euclid="answer"), "ok")
        self.assertEqual(tr.verdict(task(), thinks, euclid="all"), "pi or coordinates")
        self.assertEqual(tr.verdict(task(), says, euclid="answer"), "pi or coordinates")


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_tasks_from_the_real_corpora(self):
        out = self.tmp / "tasks.jsonl"
        tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, seed=42, out=out))
        rows = fl.read_jsonl(out)
        count = lambda split, src: sum(t["split"] == split and t["source"] == src for t in rows)  # noqa: E731
        self.assertEqual([count("train", "v3"), count("train", "v2"), count("validation", "v3"),
                          count("validation", "v2")], [810, 500, 100, 100])
        self.assertTrue(all(t["claims"] for t in rows if t["source"] == "v2"))
        for t in rows:
            self.assertNotIn("Reference solution", t["prompt"])
            self.assertEqual(t["mode"] == "hint", "Reference solution" in t["gen_prompt"])
            self.assertTrue(t["id"].startswith(f"{t['source']}-{t['split']}-"))
        test_prompts = {fl.norm(r["prompt"]) for r in fl.read_jsonl(fl.CORPUS_V3 / "test.jsonl")}
        self.assertFalse(any(fl.norm(t["prompt"]).startswith(p) for t in rows for p in test_prompts))

    def test_round3_tasks_are_all_of_v4_with_their_own_leak_list(self):
        out = self.tmp / "tasks3.jsonl"
        tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v4=fl.CORPUS_V4, recipe="round3", seed=42, out=out))
        rows = fl.read_jsonl(out)
        self.assertEqual([sum(t["split"] == s for t in rows) for s in ("train", "validation")], [540, 100])
        self.assertTrue(all(t["source"] == "v4" and t["mode"] == "hint" for t in rows))
        xii2 = GOOD.replace("Let me", "By Euclid XII.2, let me")
        self.assertEqual(tr.verdict(task(source="v4"), sample(xii2)), "ok")
        self.assertEqual(tr.verdict(task(source="v3"), sample(xii2)), "leak")
        self.assertEqual(tr.verdict(task(source="v4"), sample(GOOD.replace("Let me", "On a parabola let me"))), "leak")

    def test_too_long_samples_are_dropped_only_when_asked(self):
        long = dict(sample(), tokens=9000)
        self.assertEqual(tr.verdict(task(), long), "ok")
        self.assertEqual(tr.verdict(task(), long, max_tokens=8000), "too long to train")

    def test_generate_and_filter_keep_one_checked_trace_per_task(self):
        tasks = [task(), task(id="v3-train-x-2", claims=()), task(id="v2-validation-y-3", split="validation",
                                                                 source="v2", mode="plain")]
        path = self.tmp / "tasks.jsonl"
        path.write_text("".join(json.dumps(t) + "\n" for t in tasks))

        class Fake:
            revision = "abc"

            def __init__(self, model, lim):
                self.lim = lim

            def __call__(self, prompts, k, seed):
                return [[sample(finish="length"), sample(), sample()][:k] for _ in prompts]

        out = self.tmp / "gen"
        tr.generate(argparse.Namespace(model="m", tasks=path, k=3, seed=1, out=out), make=Fake)
        tr.filter_(argparse.Namespace(tasks=path, raw=out / "raw.jsonl", out=out / "data"))
        train, _ = fl.load_data(out / "data", "train")
        val, _ = fl.load_data(out / "data", "validation")
        self.assertEqual(len(train), 2)
        self.assertEqual(len(val), 1)
        self.assertEqual(set(train[0]), {"id", "prompt", "reasoning", "completion"})
        self.assertNotIn("<think>", train[0]["reasoning"] + train[0]["completion"])
        self.assertNotIn("<|im_end|>", train[0]["completion"])
        record = json.loads((out / "data" / "data.json").read_text())
        self.assertEqual(record["verdicts"], {"unfinished": 3, "ok": 4, "unverified": 2})
        self.assertEqual(record["files"]["train.jsonl"]["checked"], 1)

        both = self.tmp / "both"
        tr.combine(argparse.Namespace(data=[out / "data"], out=both))
        self.assertEqual(fl.load_data(both, "train")[0], train)
        with self.assertRaises(SystemExit):
            tr.combine(argparse.Namespace(data=[out / "data", out / "data"], out=self.tmp / "twice"))

    def test_devcheck_scores_diagnostic_and_v3_test(self):
        class Fake:
            revision = "abc"

            def __init__(self, model, lim):
                self.lim = lim

            def __call__(self, prompts, k, seed):
                return [[sample("<think>\nok\n</think>\n\nANSWER: 20<|im_end|>")] * k for _ in prompts]

        out = self.tmp / "dev"
        tr.devcheck(argparse.Namespace(model="m", k=1, seed=1, out=out), make=Fake)
        report = json.loads((out / "report.json").read_text())["report"]
        self.assertEqual(report["diagnostic"]["samples"], 80)
        self.assertGreater(report["diagnostic"]["correct"], 0)        # tasks whose answer is 20
        self.assertLess(report["diagnostic"]["correct"], 80)
        self.assertEqual(report["v3-test c_chain"]["samples"], 50)

    def test_boxed_answer_counts_and_rescore_keeps_first_report(self):
        task = {"kind": "diagnostic", "answer": "20"}
        self.assertTrue(tr.score(task, "<think>\nx\n</think>\n\nSo $\\boxed{20}$.<|im_end|>"))
        self.assertTrue(tr.score({"kind": "diagnostic", "answer": "5/3"}, "<think>\nx\n</think>\n\n$\\boxed{\\frac{5}{3}}$"))
        self.assertTrue(tr.score(task, "<think>\nx\n</think>\n\n\\boxed{7}\nANSWER: 20"))     # ANSWER line wins
        self.assertFalse(tr.score(task, "<think>\nx\n</think>\n\nThe area is 20."))           # neither form

        class Fake:
            revision = "abc"

            def __init__(self, model, lim):
                self.lim = lim

            def __call__(self, prompts, k, seed):
                return [[sample("<think>\nok\n</think>\n\n$\\boxed{20}$<|im_end|>")] * k for _ in prompts]

        out = self.tmp / "dev"
        tr.devcheck(argparse.Namespace(model="m", k=1, seed=1, out=out), make=Fake)
        report = json.loads((out / "report.json").read_text())
        report["report"]["diagnostic"]["correct"] = 0          # as if scored by the old rule
        (out / "report.json").write_text(json.dumps(report))
        tr.rescore(argparse.Namespace(out=out))
        self.assertEqual(json.loads((out / "report-first.json").read_text())["report"]["diagnostic"]["correct"], 0)
        new = json.loads((out / "report.json").read_text())
        self.assertGreater(new["report"]["diagnostic"]["correct"], 0)
        self.assertEqual(new["revision"], "abc")
        self.assertIn("rescored", new)


@unittest.skipUnless(TOKENIZER, "set AIRCHIMEDES_TOKENIZER to a Qwen3 tokenizer directory")
class TraceEncoding(unittest.TestCase):
    def test_trace_matches_chat_template_and_is_all_target(self):
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(TOKENIZER)
        fl.check_encoding(tok, "Find AB.", "AB = 7 units.", "First, the bases.\n\nThen the ratio.")
        ids, labels = fl.encode(tok, "Find AB.", "AB = 7 units.", "First, the bases.")
        targets = tok.decode([t for t in labels if t != -100])
        self.assertEqual(targets, "<think>\nFirst, the bases.\n</think>\n\nAB = 7 units.<|im_end|>")
        self.assertTrue(tok.decode(ids[:len(ids) - len([t for t in labels if t != -100])])
                        .endswith("<|im_start|>assistant\n"))


if __name__ == "__main__":
    unittest.main()

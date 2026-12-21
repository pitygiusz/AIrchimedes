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

    def test_structure_rule_for_v5_families(self):
        finish = task(id="v5-train-f_finish-1", source="v5", claims=("2/5", "5/3"))
        bare = ("<think>\nSum it.\n</think>\n\n" + "Each step adds the triangles of the step before. " * 8
                + "The progression has ratio 2/5, so the area is 5/3 T.<|im_end|>")
        self.assertEqual(tr.verdict(finish, sample(bare)), "ok")
        self.assertEqual(tr.verdict(finish, sample(bare), structure=True), "misses a required step")
        full = bare.replace("The progression", "The triangle is half of the parallelogram, so more than half of "
                            "the region; step n adds 2^n triangles. Suppose S > M: contradiction. Suppose S < M: "
                            "contradiction again. The progression")
        self.assertEqual(tr.verdict(finish, sample(full), structure=True), "ok")
        # other sources and other families are not affected
        self.assertEqual(tr.verdict(task(), sample(GOOD), structure=True), "ok")
        self.assertEqual(tr.verdict(task(id="v5-train-e_sagitta-1", source="v5"), sample(GOOD), structure=True), "ok")

    def test_every_v5_reference_proof_has_its_required_steps(self):
        rows = fl.read_jsonl(fl.CORPUS_V5 / "train.jsonl")
        checked = 0
        for r in rows:
            fam = r["family_id"]
            self.assertIsNone(tr.missing_step({"id": r["id"], "source": "v5"}, r["completion"]), r["id"])
            checked += fam in tr.STRUCTURE
        self.assertEqual(checked, 54 * 5)

    def test_unasked_intermediate_ratio_is_not_required_but_still_known(self):
        rows = {r["family_id"]: r for r in fl.read_jsonl(fl.CORPUS_V5 / "train.jsonl")}
        gen = rows["e_generations"]
        self.assertEqual(tr.claim_values(gen), tr.all_values(gen)[1:])
        self.assertEqual(tr.claim_values(rows["f_open_split"]), tr.all_values(rows["f_open_split"])[1:])
        self.assertEqual(tr.claim_values(rows["e_next_triangle"]), tr.all_values(rows["e_next_triangle"]))
        self.assertEqual(tr.claim_values(rows["f_compose"]), tr.all_values(rows["f_compose"]))
        # the intermediate value in a box is still a value of the task, not a switch
        t = task(id=gen["id"], source="v5", claims=tr.claim_values(gen), values=tr.all_values(gen))
        n, d = tr.all_values(gen)[0].split("/")
        boxed = GOOD.replace("of the whole.", r"of the whole. \boxed{\frac{%s}{%s}}" % (n, d))
        self.assertTrue(tr.overwrites(t, boxed.split("</think>")[1]) is False)

    def test_check_claim_may_name_the_claimed_and_the_correct_value(self):
        t = task(id="v5-train-f_check_claim-1", source="v5")
        text = "The claim states that the ratio is 1/2, but the correct ratio is 6/7, and the parts are 6/7 and 1/7."
        self.assertFalse(tr.overwrites(t, text))
        self.assertTrue(tr.overwrites(task(), text))
        self.assertTrue(tr.overwrites(t, text + r" \boxed{1/2}"))

    def test_overwrite_rule_only_when_asked(self):
        switch = GOOD.replace("So the parts", "This contradicts the expected answer, so the parts")
        self.assertEqual(tr.verdict(task(), sample(switch)), "ok")
        self.assertEqual(tr.verdict(task(), sample(switch), overwrite=True), "overwrites its result")
        boxed = GOOD.replace("of the whole.", r"of the whole. \boxed{\dfrac{2}{3}}")
        self.assertEqual(tr.verdict(task(), sample(boxed), overwrite=True), "overwrites its result")
        right = GOOD.replace("of the whole.", r"of the whole. \boxed{\frac{6}{7}}")
        self.assertEqual(tr.verdict(task(), sample(right), overwrite=True), "ok")
        self.assertEqual(tr.verdict(task(), sample(GOOD), overwrite=True), "ok")
        # a proof by contradiction is not a switch
        reductio = GOOD.replace("So the parts", "But this contradicts the earlier result P > S, so the parts")
        self.assertEqual(tr.verdict(task(), sample(reductio), overwrite=True), "ok")
        self.assertEqual(tr.boxed_value(r"\boxed{RATIO: 4/3}"), Fraction(4, 3))
        self.assertIsNone(tr.boxed_value(r"\boxed{2T}"))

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

    def test_combine_takes_a_stratified_part_of_the_training_traces(self):
        folders = []
        for name, fams in (("a", {"v4-train-x": 30, "v3-train-y": 10}), ("b", {"v5-train-z": 7})):
            folder = self.tmp / name
            folder.mkdir()
            record = {"files": {}}
            for split in ("train", "validation"):
                rows = [] if split == "validation" else [
                    {"id": f"{f}-{i:04d}", "prompt": "p", "reasoning": "r", "completion": "c"}
                    for f, n in fams.items() for i in range(n)]
                path = folder / f"{split}.jsonl"
                path.write_text("".join(json.dumps(r) + "\n" for r in rows))
                record["files"][path.name] = {"records": len(rows), "sha256": fl.sha256(path)}
            (folder / "data.json").write_text(json.dumps(record))
            folders.append(folder)
        out = self.tmp / "both"
        tr.combine(argparse.Namespace(data=folders, out=out, take=[20, 0], seed=42))
        rows = fl.read_jsonl(out / "train.jsonl")
        self.assertEqual(len(rows), 27)
        self.assertEqual(sum(r["id"].startswith("v4-") for r in rows), 15)   # 30 : 10 kept as 15 : 5
        self.assertEqual(sum(r["id"].startswith("v5-") for r in rows), 7)
        self.assertEqual(set(rows[0]), {"id", "prompt", "reasoning", "completion"})
        again = self.tmp / "again"
        tr.combine(argparse.Namespace(data=folders, out=again, take=[20, 0], seed=42))
        self.assertEqual(fl.read_jsonl(again / "train.jsonl"), rows)

    def test_round4_and_pilot_tasks_are_v5(self):
        out = self.tmp / "tasks4.jsonl"
        tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v4=fl.CORPUS_V4, v5=fl.CORPUS_V5, recipe="round4",
                                    seed=42, out=out))
        rows = fl.read_jsonl(out)
        self.assertEqual([sum(t["split"] == s for t in rows) for s in ("train", "validation")], [594, 100])
        self.assertTrue(all(t["source"] == "v5" and t["mode"] == "hint" and t["claims"] for t in rows))
        tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v4=fl.CORPUS_V4, v5=fl.CORPUS_V5, recipe="pilot4",
                                    seed=42, out=out))
        pilot = fl.read_jsonl(out)
        self.assertEqual(len(pilot), 70)
        self.assertEqual(len({t["id"].split("-")[2] for t in pilot}), 14)   # every training family
        self.assertEqual(tr.verdict(task(source="v5"), sample(GOOD.replace("Let me", "On a parabola let me"))), "leak")

    def test_round5_tasks_are_v6_with_teacher_style_and_structure(self):
        out = self.tmp / "tasks5.jsonl"
        tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v4=fl.CORPUS_V4, v5=fl.CORPUS_V5,
                                    v6=fl.CORPUS_V6, recipe="round5", seed=42, out=out, teacher_style=True))
        rows = fl.read_jsonl(out)
        self.assertEqual([sum(t["split"] == s for t in rows) for s in ("train", "validation")], [516, 100])
        self.assertTrue(all(t["source"] == "v6" and t["mode"] == "hint" and t["claims"] for t in rows))
        self.assertTrue(all("explicitly rejecting plausible mistakes" in t["gen_prompt"] for t in rows))
        self.assertEqual(tr.verdict(task(source="v6"), sample(GOOD.replace("Let me", "A Koch curve"))), "leak")
        self.assertEqual(tr.verdict(task(source="v6"), sample(GOOD.replace("Let me", "On a parabola"))), "leak")
        # Every v6 reference proof passes its own STRUCTURE check
        v6_train = fl.read_jsonl(fl.CORPUS_V6 / "train.jsonl")
        for r in v6_train:
            self.assertIsNone(tr.missing_step({"id": r["id"], "source": "v6"}, r["completion"]), r["id"])
        # Pitfall check is exempt from phrase-based overwrite rejection
        t_pit = task(id="v6-train-g_power_pitfall_check-1", source="v6")
        self.assertFalse(tr.overwrites(t_pit, "The claim says 1/2, wait, the correct ratio is 6/7."))

    def test_too_long_samples_are_dropped_only_when_asked(self):
        long = dict(sample(), tokens=9000)
        self.assertEqual(tr.verdict(task(), long), "ok")
        self.assertEqual(tr.verdict(task(), long, max_tokens=8000), "too long to train")

    def test_weak_families_get_an_extra_run_merged_in_one_filter(self):
        tasks = [task(id=f"v5-train-good-{i}", source="v5") for i in range(2)] + \
                [task(id=f"v5-train-hard-{i}", source="v5") for i in range(2)]
        path = self.tmp / "tasks5.jsonl"
        path.write_text("".join(json.dumps(t) + "\n" for t in tasks))
        main = self.tmp / "main.jsonl"
        main.write_text("".join(json.dumps({"id": t["id"], "sample": j, **sample(finish="stop" if "good" in t["id"]
                                                                                    else "length")}) + "\n"
                                for t in tasks for j in range(3)))
        tr.filter_(argparse.Namespace(tasks=path, raw=[main], out=self.tmp / "d1"))
        record = json.loads((self.tmp / "d1" / "data.json").read_text())
        self.assertEqual(record["weak_families"], ["hard"])
        self.assertEqual(record["by_family"]["good"], {"samples": 6, "accepted": 6, "yield": 1.0})
        extra = self.tmp / "extra.jsonl"
        extra.write_text("".join(json.dumps({"id": t["id"], "sample": j, **sample()}) + "\n"
                                 for t in tasks if "hard" in t["id"] for j in range(3)))
        tr.filter_(argparse.Namespace(tasks=path, raw=[main, extra], out=self.tmp / "d2"))
        train, _ = fl.load_data(self.tmp / "d2", "train")
        self.assertEqual(len(train), 4)
        record = json.loads((self.tmp / "d2" / "data.json").read_text())
        self.assertEqual(record["by_family"]["hard"], {"samples": 12, "accepted": 6, "yield": 0.5})
        self.assertEqual(len(record["raw_sha256"]), 2)

    def test_tasks_can_keep_only_some_families(self):
        out = self.tmp / "weak.jsonl"
        tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v4=fl.CORPUS_V4, v5=fl.CORPUS_V5, recipe="round4",
                                    seed=42, out=out, families=["f_finish", "f_route"]))
        rows = fl.read_jsonl(out)
        self.assertEqual(len(rows), 108)
        self.assertEqual({tr.family_of(t) for t in rows}, {"f_finish", "f_route"})
        with self.assertRaises(SystemExit):
            tr.tasks(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v4=fl.CORPUS_V4, v5=fl.CORPUS_V5,
                                        recipe="round4", seed=42, out=out, families=["no_such"]))

    def test_retry_generates_again_only_for_failed_tasks(self):
        rows = [task(id="v5-train-f_finish-1", source="v5"), task(id="v5-train-e_sagitta-2", source="v5"),
                task(id="v5-train-f_route-3", source="v5")]
        path = self.tmp / "tasks_r.jsonl"
        path.write_text("".join(json.dumps(t) + "\n" for t in rows))
        calls = []

        class Fake:
            revision = "abc"

            def __init__(self, model, lim):
                pass

            def __call__(self, prompts, k, seed):
                calls.append((len(prompts), k, seed))
                # f_route succeeds at once; f_finish only in round 3; e_sagitta never
                good = {1: ["route"], 2: [], 3: ["finish"]}[len(calls)]
                return [[sample() if any(g in p for g in good) else sample(finish="length")] for p in prompts]

        for t in rows:
            t["gen_prompt"] = t["id"].split("-")[2].split("_")[1]
        path.write_text("".join(json.dumps(t) + "\n" for t in rows))
        out = self.tmp / "gen_r"
        tr.generate(argparse.Namespace(model="m", tasks=path, k=9, seed=1, out=out, retry=True, tries=2, tries_gap=3,
                                       scrub=False, euclid=None, overwrite=False, structure=False), make=Fake)
        self.assertEqual([c[:2] for c in calls], [(3, 1), (2, 1), (1, 1)])   # e_sagitta stops after 2 tries
        self.assertEqual(len({c[2] for c in calls}), 3)
        raw = fl.read_jsonl(out / "raw.jsonl")
        self.assertEqual(sorted((r["id"].split("-")[2], r["sample"]) for r in raw),
                         [("e_sagitta", 0), ("e_sagitta", 1), ("f_finish", 0), ("f_finish", 1), ("f_finish", 2),
                          ("f_route", 0)])
        record = json.loads((out / "generation.json").read_text())
        self.assertEqual([r["accepted"] for r in record["retry"]["rounds"]], [1, 0, 1])
        self.assertIsNone(record["k"])
        tr.filter_(argparse.Namespace(tasks=path, raw=[out / "raw.jsonl"], out=out / "data"))
        train, _ = fl.load_data(out / "data", "train")
        self.assertEqual(sorted(r["id"] for r in train), ["v5-train-f_finish-1", "v5-train-f_route-3"])

    def test_gap_families_are_the_full_size_families_of_v5(self):
        import build_v5 as v5
        names = {v5.family_name(fn) for fns in v5.FAMILIES["train"].values() for fn in fns}
        self.assertEqual(tr.GAP_FAMILIES, names - v5.HALF)
        self.assertEqual(len(tr.GAP_FAMILIES), 8)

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


class Upsample(unittest.TestCase):
    def test_weak_families_tripled_and_loadable(self):
        import upsample_round4 as up
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ids = ["v5-train-f_route-a1", "v5-train-restricted_f_route-b2", "v5-train-f_route_letters-c3",
                   "v5-train-f_apex_line-d4", "v4-train-b_apex-e5"]
            rows = [{"id": i, "prompt": "Q", "reasoning": "r", "completion": "c"} for i in ids]
            files = {}
            for split, part in (("train", rows), ("validation", rows[:1])):
                p = d / f"{split}.jsonl"
                p.write_text("".join(json.dumps(r) + "\n" for r in part))
                files[p.name] = {"records": len(part), "sha256": fl.sha256(p)}
            fl.write_json(d / "data.json", {"files": files})
            self.assertEqual(up.upsample(d), {"picked": 3, "added": 6, "train": 11})
            got, _ = fl.load_data(d, "train")
            self.assertEqual(sum(r["id"].startswith("v5-train-f_route-a1") for r in got), 3)
            self.assertEqual(sum("restricted" in r["id"] for r in got), 1)
            self.assertEqual(len(fl.load_data(d, "validation")[0]), 1)
            with self.assertRaises(SystemExit):
                up.upsample(d)

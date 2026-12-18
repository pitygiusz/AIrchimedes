"""Offline tests of finetune_lora.py: python3 -m unittest reasoning/test_finetune_lora.py

The tokenizer tests and the end-to-end run need a Qwen3 tokenizer directory in
AIRCHIMEDES_TOKENIZER (tokenizer.json, tokenizer_config.json, vocab.json, merges.txt);
the end-to-end run also needs peft. It trains a tiny random Qwen3 on CPU: a technical
check of the pipeline, not a result.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import finetune_lora as fl  # noqa: E402

TOKENIZER = os.environ.get("AIRCHIMEDES_TOKENIZER")


def row(version, split, k, prompt=None, completion="It is 12 square units.", family="fam"):
    return {"id": f"{version}-{split}-{family}-{k:04d}", "split": split, "family_id": family, "parameters": {"a": 1},
            "prompt": prompt or f"Find the area of triangle ABC number {k}.", "completion": completion}


def write_corpus(folder, train, validation):
    folder.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, rows in (("train.jsonl", train), ("validation.jsonl", validation)):
        (folder / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
        files[name] = {"records": len(rows), "sha256": fl.sha256(folder / name)}
    fl.write_json(folder / "manifest.json", {"model_input_fields": ["prompt", "completion"], "files": files})


def make_data(test, tmp, v2_train, v2_val, v3_train, v3_val, sample):
    """Write both corpora, run prepare with matching counts, return the data folder."""
    write_corpus(tmp / "v2", v2_train, v2_val)
    write_corpus(tmp / "v3", v3_train, v3_val)
    counts = {"v2": {"train": len(v2_train), "validation": len(v2_val)},
              "v3": {"train": len(v3_train), "validation": len(v3_val)}}
    with mock.patch.object(fl, "COUNTS", counts):
        fl.prepare(argparse.Namespace(v2=tmp / "v2", v3=tmp / "v3", v2_sample=sample, seed=42, out=tmp / "data"))
    return tmp / "data"


class Prepare(unittest.TestCase):
    def run_prepare(self, v2_train=None, v3_train=None, sample=2):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        v2_train = v2_train or [row("v2", "train", k) for k in range(4)]
        v3_train = v3_train or [row("v3", "train", k) for k in range(3)]
        return make_data(self, tmp, v2_train, [row("v2", "validation", 0)], v3_train,
                         [row("v3", "validation", 0)], sample)

    def test_mixes_v3_and_a_v2_sample_with_only_model_fields(self):
        data = self.run_prepare()
        rows, _ = fl.load_data(data, "train")
        self.assertEqual([r["id"][:2] for r in rows], ["v3"] * 3 + ["v2"] * 2)
        self.assertEqual([set(r) for r in rows], [{"id", "prompt", "completion"}] * 5)
        self.assertEqual(len(fl.load_data(data, "validation")[0]), 2)
        self.assertNotIn("parameters", (data / "train.jsonl").read_text())

    def test_rejects_forbidden_term_in_either_corpus(self):
        with self.assertRaises(SystemExit):
            self.run_prepare(v3_train=[row("v3", "train", 0, completion="The ratio is 4/3.")])
        with self.assertRaises(SystemExit):     # also outside the drawn sample
            self.run_prepare(v2_train=[row("v2", "train", k) for k in range(4)] +
                             [row("v2", "train", 9, completion="One quarter of it.")], sample=1)

    def test_rejects_protocol_sentence(self):
        proto = json.loads((fl.HERE / "protocol.json").read_text())
        sentence = proto["variants"]["free"]["question"].split(". ")[1] + "."
        with self.assertRaises(SystemExit):
            self.run_prepare(v3_train=[row("v3", "train", 0, prompt=sentence)])

    def test_rejects_wrong_split_or_corpus(self):
        with self.assertRaises(SystemExit):
            self.run_prepare(v3_train=[row("v3", "train", 0), row("v3", "validation", 5)])
        with self.assertRaises(SystemExit):
            self.run_prepare(v3_train=[row("v2", "train", 7)])

    def test_rejects_changed_file(self):
        data = self.run_prepare()
        with (data / "train.jsonl").open("a") as f:
            f.write(json.dumps({"id": "x", "prompt": "p", "completion": "c"}) + "\n")
        with self.assertRaises(SystemExit):
            fl.load_data(data, "train")

    def test_stratified_sample_is_proportional_and_fixed(self):
        rows = [row("v2", "train", k, family="a") for k in range(10)] + \
               [row("v2", "train", k, family="b") for k in range(30)]
        chosen, quota = fl.stratified(rows, 8, 42)
        self.assertEqual(quota, {"a": 2, "b": 6})
        self.assertEqual(chosen, fl.stratified(list(reversed(rows)), 8, 42)[0])

    def test_real_corpora_reproduce_the_saved_data(self):
        data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, data)
        fl.prepare(argparse.Namespace(v2=fl.CORPUS, v3=fl.CORPUS_V3, v2_sample=fl.V2_SAMPLE, seed=42, out=data))
        record = json.loads((data / "data.json").read_text())
        self.assertEqual(record["files"]["train.jsonl"]["records"], 2310)
        self.assertEqual(record["files"]["validation.jsonl"]["records"], 600)
        self.assertEqual(sum(record["sources"]["v2"]["train_per_family"].values()), 1500)
        self.assertEqual(record, json.loads((fl.DATA / "data.json").read_text()))


@unittest.skipUnless(TOKENIZER, "set AIRCHIMEDES_TOKENIZER to a Qwen3 tokenizer directory")
class Encoding(unittest.TestCase):
    def setUp(self):
        from transformers import AutoTokenizer
        self.tok = AutoTokenizer.from_pretrained(TOKENIZER)

    def test_matches_chat_template_and_masks_prompt_and_think(self):
        prompt, completion = "Find AB.", "AB = 7 units."
        fl.check_encoding(self.tok, prompt, completion)
        ids, labels = fl.encode(self.tok, prompt, completion)
        targets = [t for t in labels if t != -100]
        self.assertEqual(self.tok.decode(targets), completion + "<|im_end|>")
        masked = self.tok.decode(ids[:len(ids) - len(targets)])
        self.assertTrue(masked.endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n"))

    def test_prompt_is_the_protocol_prompt(self):
        """Training prefix up to the assistant turn equals what run_gpu.py feeds at test time."""
        ids, _ = fl.encode(self.tok, "Q?", "A.")
        head = self.tok.apply_chat_template([{"role": "user", "content": "Q?"}], add_generation_prompt=True,
                                            tokenize=True, return_dict=False, enable_thinking=True)
        self.assertEqual(ids[:len(head)], list(head))


@unittest.skipUnless(TOKENIZER, "set AIRCHIMEDES_TOKENIZER to a Qwen3 tokenizer directory")
class EndToEnd(unittest.TestCase):
    def test_train_and_merge_tiny_model(self):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, Qwen3Config
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        models, base = tmp / "models", tmp / "models" / "Qwen3-Tiny"
        tok = AutoTokenizer.from_pretrained(TOKENIZER)
        torch.manual_seed(0)
        config = Qwen3Config(vocab_size=len(tok), hidden_size=32, intermediate_size=64, num_hidden_layers=2,
                             num_attention_heads=4, num_key_value_heads=2, head_dim=8, max_position_embeddings=512)
        AutoModelForCausalLM.from_config(config).save_pretrained(base)
        for f in fl.TOKENIZER_FILES:
            if (Path(TOKENIZER) / f).exists():
                shutil.copy(Path(TOKENIZER) / f, base / f)
        (base / "generation_config.json").write_text(json.dumps({"eos_token_id": [151645, 151643]}))
        fl.write_json(base / "complete.json", {"repo": "test/Qwen3-Tiny", "revision": "abc"})
        real = [json.loads(x) for x in (fl.DATA / "train.jsonl").read_text().splitlines()[:24]]

        def rows(version, split, chunk, family="fam"):
            return [row(version, split, k, prompt=r["prompt"], completion=r["completion"], family=family)
                    for k, r in enumerate(chunk)]
        data = make_data(self, tmp, rows("v2", "train", real[:6], "f1") + rows("v2", "train", real[6:12], "f2"),
                         rows("v2", "validation", real[12:14]), rows("v3", "train", real[14:22]),
                         rows("v3", "validation", real[22:24]), sample=8)
        args = argparse.Namespace(model="test/Qwen3-Tiny", data=data, runs=tmp / "runs", results=tmp / "results",
                                  skip_remeasure_check=False, log_every=1, **dict(fl.DEFAULTS, micro_batch=4,
                                                                                    epochs=2, lr=1e-2))
        with mock.patch.object(fl, "MODELS", models):
            with self.assertRaises(SystemExit):     # no --seed 3 re-measurement yet
                fl.train(args)
            args.skip_remeasure_check = True
            fl.train(args)
            with self.assertRaises(SystemExit):     # never overwrite a finished run
                fl.train(args)
            fl.merge(argparse.Namespace(model="test/Qwen3-Tiny", seed=42, epoch=None, runs=tmp / "runs"))
        run = tmp / "runs" / "Qwen3-Tiny-lora-seed42"
        history = [json.loads(x) for x in (run / "history.jsonl").read_text().splitlines()]
        val = [h["validation_loss"] for h in history if "validation_loss" in h]
        self.assertEqual(len(val), 3)
        self.assertLess(val[-1], val[0])
        settings = json.loads((run / "settings.json").read_text())
        self.assertEqual(settings["optimizer_steps"], 4)
        self.assertTrue(settings["skip_remeasure_check"])
        merged = models / "Qwen3-Tiny-lora-seed42"
        record = json.loads((merged / "complete.json").read_text())
        self.assertTrue(record["revision"].startswith("abc+adapter-sha256:"))
        for f in ["generation_config.json", "tokenizer.json", "tokenizer_config.json"]:
            self.assertEqual((merged / f).read_bytes(), (base / f).read_bytes())
        # The merged weights differ from the base: the adapter did something.
        a = AutoModelForCausalLM.from_pretrained(base).state_dict()
        b = AutoModelForCausalLM.from_pretrained(merged).state_dict()
        self.assertTrue(any(not torch.equal(a[k], b[k]) for k in a if "proj" in k))


if __name__ == "__main__":
    unittest.main()

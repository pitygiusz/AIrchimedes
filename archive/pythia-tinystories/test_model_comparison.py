"""Offline end-to-end comparison on a tiny GPT-NeoX, without a trained checkpoint."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from transformers import GPTNeoXConfig, GPTNeoXForCausalLM

from evaluate_transfer import ROOT, sha256, write_json
from test_pilot_validation import tiny_model_and_tokenizer


class ModelComparisonTests(unittest.TestCase):
    def test_neox_fixed_budget_and_inference_isolation_without_weight_save(self):
        _, tokenizer = tiny_model_and_tokenizer()
        model = GPTNeoXForCausalLM(GPTNeoXConfig(
            vocab_size=len(tokenizer), hidden_size=16, num_hidden_layers=1,
            num_attention_heads=2, intermediate_size=32, max_position_embeddings=256,
            rotary_pct=0.5, hidden_dropout=0, attention_dropout=0,
            bos_token_id=0, eos_token_id=0,
        ))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            model.save_pretrained(source, safe_serialization=True)
            tokenizer.save_pretrained(source)
            run = root / "run"
            run.mkdir()
            write_json(run / "source-manifest.json", {p.name: sha256(p) for p in source.iterdir() if p.is_file()})
            write_json(run / "protocol.json", {
                "repo_id": "local-test-neox", "revision": "local-fixture",
                "dataset_sha256": sha256(ROOT / "tinystories-geometry-pilot.en.jsonl"),
                "suite_sha256": sha256(ROOT / "geometry-transfer.eval.jsonl"),
                "reference_subset_sha256": sha256(ROOT / "tinystories-memorization-20261211/subset.jsonl"),
                "training": {"epochs": 25, "batch_size": 4, "learning_rate": 5e-5,
                             "seed": 42, "optimizer_updates": 50, "dtype": "float32"},
            })
            completed = subprocess.run([
                sys.executable, str(ROOT / "run_model_comparison.py"),
                "--model", str(source), "--experiment-dir", str(run), "--device", "cpu",
            ], capture_output=True, text=True, timeout=90)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            completion = json.loads((run / "completed.json").read_text())
            self.assertEqual(completion["optimizer_updates"], 50)
            self.assertFalse(completion["weights_saved"])
            self.assertEqual(len(json.loads((run / "training.json").read_text())), 25)
            for stage in ("before", "after"):
                settings = json.loads((run / stage / "settings.json").read_text())
                self.assertEqual(settings["model_class"], "GPTNeoXForCausalLM")
                self.assertTrue(settings["weights_unchanged_during_evaluation"])
                self.assertFalse(settings["target_question_used"])
                cases = json.loads((run / stage / "results.json").read_text())["cases"]
                self.assertEqual(len(cases), 26)
                self.assertTrue(all(case["semantic_grade"] is None for case in cases))
            self.assertFalse(list(run.rglob("*.safetensors")))
            self.assertFalse(list(run.rglob("*.bin")))


if __name__ == "__main__":
    unittest.main()

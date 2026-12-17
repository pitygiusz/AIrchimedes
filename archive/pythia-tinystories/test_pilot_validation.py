"""Offline checks for evaluation isolation and the checkpoint selection pipeline."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace
from transformers import GPTNeoConfig, GPTNeoForCausalLM, PreTrainedTokenizerFast

from finetune_tinystories import TEST_QUESTION, format_prompt
from pilot_validation import evaluate_prerequisites, load_suite


ROOT = Path(__file__).resolve().parent


def tiny_model_and_tokenizer():
    backend = Tokenizer(WordLevel({"<eos>": 0, "<unk>": 1, "Question": 2,
                                   "Answer": 3, ":": 4, "small": 5, "large": 6,
                                   "first": 7, "second": 8}, unk_token="<unk>"))
    backend.pre_tokenizer = Whitespace()
    tokenizer = PreTrainedTokenizerFast(tokenizer_object=backend, eos_token="<eos>", unk_token="<unk>")
    model = GPTNeoForCausalLM(GPTNeoConfig(
        vocab_size=len(tokenizer), hidden_size=16, num_layers=1, num_heads=2,
        intermediate_size=32, max_position_embeddings=256,
        attention_types=[[["global"], 1]], eos_token_id=0, bos_token_id=0,
    ))
    return model, tokenizer


class ValidationTests(unittest.TestCase):
    def test_project_suite_has_no_exact_training_overlap(self):
        training = [json.loads(line) for line in (ROOT / "tinystories-geometry-pilot.en.jsonl").read_text().splitlines()]
        rows = load_suite(ROOT / "geometry-prerequisites.eval.jsonl", training, TEST_QUESTION)
        self.assertEqual(sum(row["split"] == "validation" for row in rows), 24)
        self.assertEqual(sum(row["split"] == "training-control" for row in rows), 12)

    def test_case_and_whitespace_overlap_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "suite.jsonl"
            path.write_text(json.dumps({"id": "new", "prompt": "  SAME   QUESTION ",
                                        "completion": "x", "source_ids": ["old"]}))
            with self.assertRaises(ValueError):
                load_suite(path, [{"id": "old", "prompt": "same question"}], TEST_QUESTION)

    def test_evaluation_cannot_train_and_reports_reference_loss_separately(self):
        model, tokenizer = tiny_model_and_tokenizer()
        before = {name: tensor.clone() for name, tensor in model.state_dict().items()}
        rng = torch.get_rng_state().clone()
        rows = [{"id": "v", "prompt": "first", "completion": "small",
                 "split": "validation", "group": "foundation"}]
        report = evaluate_prerequisites(model, tokenizer, rows, format_prompt, 2)
        self.assertEqual(report["summary"]["validation"]["cases"], 1)
        self.assertIsNone(report["cases"][0]["semantic_grade"])
        self.assertTrue(torch.equal(rng, torch.get_rng_state()))
        for name, tensor in model.state_dict().items():
            self.assertTrue(torch.equal(before[name], tensor))
        self.assertTrue(all(parameter.grad is None for parameter in model.parameters()))

    def test_offline_cli_saves_checkpoints_and_selects_without_target_grades(self):
        model, tokenizer = tiny_model_and_tokenizer()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root / "model"
            model.save_pretrained(model_path)
            tokenizer.save_pretrained(model_path)
            training = [{"id": "a", "prompt": "first", "completion": "small"},
                        {"id": "b", "prompt": "second", "completion": "large"}]
            dataset = root / "train.jsonl"
            dataset.write_text("\n".join(json.dumps(row) for row in training))
            suite = root / "suite.jsonl"
            suite.write_text(json.dumps({"id": "v", "prompt": "new first", "completion": "small",
                                         "group": "test", "source_ids": ["a"]}))
            run = root / "run"
            command = [sys.executable, str(ROOT / "finetune_tinystories.py"),
                       "--model", str(model_path), "--dataset", str(dataset),
                       "--validation-suite", str(suite), "--run-dir", str(run),
                       "--epochs", "2", "--checkpoint-epochs", "1", "2",
                       "--select-best-checkpoint", "--samples", "0", "--device", "cpu",
                       "--max-new-tokens", "2", "--validation-max-new-tokens", "2"]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            comparison = json.loads((run / "comparison.json").read_text())
            self.assertEqual([row["epoch"] for row in comparison], [0, 1, 2])
            selected = json.loads((run / "selection.json").read_text())
            expected = min(comparison[1:], key=lambda row: (row["validation"]["completion_loss"], row["epoch"]))
            self.assertEqual(selected["epoch"], expected["epoch"])
            self.assertFalse(selected["target_answers_used_for_selection"])
            for epoch in (1, 2):
                self.assertTrue((run / f"checkpoint-epoch-{epoch:02d}" / "model.safetensors").exists())
            self.assertTrue((run / "after.json").exists())


if __name__ == "__main__":
    unittest.main()

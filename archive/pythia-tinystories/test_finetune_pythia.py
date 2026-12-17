"""Offline checks for the full-corpus entry point, using a tiny local NeoX."""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from transformers import GPTNeoXConfig, GPTNeoXForCausalLM

import finetune_pythia as runner
from test_pilot_validation import tiny_model_and_tokenizer


class FullCorpusTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "base"
        _, self.tokenizer = tiny_model_and_tokenizer()
        self.model = GPTNeoXForCausalLM(GPTNeoXConfig(
            vocab_size=len(self.tokenizer), hidden_size=16, num_hidden_layers=1,
            num_attention_heads=2, intermediate_size=32, max_position_embeddings=256,
            rotary_pct=0.5, hidden_dropout=0, attention_dropout=0,
            bos_token_id=0, eos_token_id=0,
        ))
        self.model.save_pretrained(self.source, safe_serialization=True)
        self.tokenizer.save_pretrained(self.source)
        self.provenance = {"repo_id": "local-test-neox", "revision": "fixture", "directory": str(self.source)}

    def tearDown(self):
        self.temporary.cleanup()

    def arguments(self, run_dir):
        return ["--epochs", "1", "--samples", "0", "--max-new-tokens", "2",
                "--device", "cpu", "--run-dir", str(run_dir)]

    def test_base_cache_rejects_modified_weights_without_download(self):
        cache = self.root / "integrity"
        cache.mkdir()
        expected = {}
        for name, value in (("model.safetensors", b"pinned base bytes"), ("config.json", b"{}")):
            (cache / name).write_bytes(value)
            expected[name] = hashlib.sha256(value).hexdigest()
        args = runner.parse_args(["--model-cache", str(cache), "--offline"])
        with patch.object(runner, "BASE_FILES", expected), patch.object(runner, "snapshot_download") as download:
            runner.resolve_base(args)
            (cache / "model.safetensors").write_bytes(b"modified weights")
            with self.assertRaises(ValueError):
                runner.resolve_base(args)
            download.assert_not_called()

    def test_check_only_never_executes_model(self):
        with patch.object(runner, "resolve_base", return_value=(self.source, self.provenance)), \
             patch.object(runner.AutoModelForCausalLM, "from_pretrained") as load_model, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            runner.main(["--check-only", "--max-new-tokens", "2"])
            load_model.assert_not_called()
            report = json.loads(output.getvalue())
        self.assertEqual(report["training_examples"], 100)
        self.assertEqual(report["optimizer_updates"], 200)
        self.assertFalse(report["model_executed"])

    def test_full_100_rows_generate_before_and_after_without_saving_weights(self):
        run = self.root / "run"
        with patch.object(runner, "resolve_base", return_value=(self.source, self.provenance)), \
             contextlib.redirect_stdout(io.StringIO()):
            runner.main(self.arguments(run))
        settings = json.loads((run / "settings.json").read_text())
        self.assertEqual(settings["training_examples"], 100)
        self.assertEqual(len(settings["training_ids"]), 100)
        self.assertEqual(settings["planned_optimizer_updates"], 25)
        self.assertEqual(settings["epochs_completed"], 1)
        self.assertEqual(settings["status"], "complete")
        self.assertFalse(settings["weights_saved"])
        self.assertFalse(settings["target_question_in_training"])
        self.assertEqual(settings["test_prompt"], runner.format_prompt(runner.TEST_QUESTION))
        self.assertEqual((run / "dataset.snapshot.jsonl").read_bytes(), runner.DEFAULT_DATA.read_bytes())
        self.assertEqual(len(json.loads((run / "before.json").read_text())), 1)
        self.assertEqual(len(json.loads((run / "after.json").read_text())), 1)
        self.assertIn("BEFORE FINE-TUNING", (run / "answers.txt").read_text())
        self.assertIn("AFTER FINE-TUNING ON ALL 100 RECORDS", (run / "answers.txt").read_text())
        self.assertEqual(len(json.loads((run / "review-template.json").read_text())["cases"]), 2)
        self.assertFalse(list(run.rglob("*.safetensors")))
        self.assertEqual(runner.sha256(runner.DEFAULT_DATA), runner.CORPUS_SHA256)

    def test_failed_optional_weight_save_cannot_lose_generated_answers(self):
        run = self.root / "save-failure"
        with patch.object(runner, "resolve_base", return_value=(self.source, self.provenance)), \
             patch.object(runner.AutoModelForCausalLM, "from_pretrained", return_value=self.model), \
             patch.object(self.model, "save_pretrained", side_effect=OSError("No space left on device")), \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaises(OSError):
            runner.main(self.arguments(run) + ["--save-weights"])
        settings = json.loads((run / "settings.json").read_text())
        self.assertEqual(settings["status"], "complete_weights_save_failed")
        self.assertFalse(settings["weights_saved"])
        self.assertTrue((run / "before.json").is_file())
        self.assertTrue((run / "after.json").is_file())
        self.assertTrue((run / "answers.txt").is_file())
        self.assertTrue((run / "training.json").is_file())


if __name__ == "__main__":
    unittest.main()

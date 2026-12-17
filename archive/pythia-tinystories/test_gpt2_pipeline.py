"""Verify the existing padded training and generation pipeline on GPT-2."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import torch
from transformers import AutoModelForCausalLM, GenerationConfig, GPT2Config, GPT2LMHeadModel

from finetune_tinystories import encode_training_rows, train
from probe_memorization import inspect_case
from test_pilot_validation import tiny_model_and_tokenizer


class GPT2PipelineTests(unittest.TestCase):
    def test_padded_training_causal_alignment_and_checkpoint_roundtrip(self):
        _, tokenizer = tiny_model_and_tokenizer()
        model = GPT2LMHeadModel(GPT2Config(
            vocab_size=len(tokenizer), n_embd=16, n_head=2, n_layer=2,
            n_positions=256, resid_pdrop=0, embd_pdrop=0, attn_pdrop=0,
            eos_token_id=0, bos_token_id=0,
        ))
        model.generation_config.repetition_penalty = 1.05
        model.generation_config = GenerationConfig.from_model_config(model.config)
        self.assertEqual(model.generation_config.repetition_penalty, 1.0)
        rows = [{"id": "a", "prompt": "first", "completion": "small"},
                {"id": "b", "prompt": "first second", "completion": "large small"}]
        source = "\n".join(json.dumps(row) for row in rows)
        examples = encode_training_rows(source, tokenizer, model.config.max_position_embeddings)
        before = model.transformer.wte.weight.detach().clone()
        history = train(model, examples, tokenizer.eos_token_id, torch.device("cpu"),
                        SimpleNamespace(epochs=2, batch_size=2, learning_rate=1e-3, seed=42))
        self.assertEqual(len(history), 2)
        self.assertTrue(all(math.isfinite(row["train_loss"]) for row in history))
        self.assertFalse(torch.equal(before, model.transformer.wte.weight))
        report = inspect_case(model, tokenizer, rows[0], 4)
        self.assertTrue(report["cache_and_no_cache_identical"])
        self.assertTrue(report["prefix_argmax_matches_teacher_forced"])
        self.assertLess(report["causal_prefix_max_abs_logit_difference"], 1e-4)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            model.save_pretrained(path, safe_serialization=True)
            restored = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, trust_remote_code=False)
            restored_report = inspect_case(restored, tokenizer, rows[0], 4)
            self.assertIsInstance(restored, GPT2LMHeadModel)
            self.assertEqual(report["generations"], restored_report["generations"])


if __name__ == "__main__":
    unittest.main()

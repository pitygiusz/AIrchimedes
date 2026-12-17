"""Local causal-alignment and isolation checks for the memorization diagnostic."""

import unittest

import torch

from probe_memorization import inspect_case, inspect_rows
from test_pilot_validation import tiny_model_and_tokenizer


class ProbeTests(unittest.TestCase):
    def test_reference_cannot_change_first_prediction_and_probe_cannot_train(self):
        model, tokenizer = tiny_model_and_tokenizer()
        before = {name: value.clone() for name, value in model.state_dict().items()}
        first = inspect_case(model, tokenizer, {"id": "a", "prompt": "first", "completion": "small"}, 3)
        second = inspect_case(model, tokenizer, {"id": "b", "prompt": "first", "completion": "large"}, 3)
        self.assertLess(first["causal_prefix_max_abs_logit_difference"], 1e-4)
        self.assertLess(second["causal_prefix_max_abs_logit_difference"], 1e-4)
        self.assertTrue(first["prefix_argmax_matches_teacher_forced"])
        for a, b in zip(first["generations"], second["generations"]):
            self.assertEqual(a["token_ids"], b["token_ids"])
            self.assertTrue(a["first_token_matches_direct_forward"])
        for name, value in model.state_dict().items():
            self.assertTrue(torch.equal(before[name], value))
        self.assertTrue(all(parameter.grad is None for parameter in model.parameters()))

    def test_cache_modes_and_aggregate_counts_are_kept_separate(self):
        model, tokenizer = tiny_model_and_tokenizer()
        rows = [{"id": "a", "prompt": "first", "completion": "small"},
                {"id": "b", "prompt": "second", "completion": "large"}]
        report = inspect_rows(model, tokenizer, rows, 3)
        self.assertEqual(report["summary"]["cases"], 2)
        self.assertEqual(report["summary"]["prefix_argmax_agreement_cases"], 2)
        self.assertEqual(report["summary"]["cache_identical_cases"], 2)
        self.assertGreaterEqual(report["summary"]["teacher_forced_top1_accuracy"], 0)
        self.assertLessEqual(report["summary"]["teacher_forced_top1_accuracy"], 1)


if __name__ == "__main__":
    unittest.main()

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from transformers import AutoModelForCausalLM, GPTNeoXConfig, GPTNeoXForCausalLM, set_seed
from finetune_tinystories import encode_training_rows
from finetune_pythia_v2 import corpus_data, optimizer_update, validation_loss
from test_pilot_validation import tiny_model_and_tokenizer
from v2_checkpoint import latest_checkpoint, restore_checkpoint, save_checkpoint


class V2Tests(unittest.TestCase):
    def fixtures(self, dropout=0):
        _, tok = tiny_model_and_tokenizer()
        model = GPTNeoXForCausalLM(GPTNeoXConfig(vocab_size=len(tok), hidden_size=16,
            num_hidden_layers=1, num_attention_heads=2, intermediate_size=32,
            max_position_embeddings=256, rotary_pct=.5, hidden_dropout=dropout,
            attention_dropout=dropout, bos_token_id=0, eos_token_id=0))
        examples = encode_training_rows('\n'.join(json.dumps(row) for row in [
            {"prompt":"first", "completion":"small"},
            {"prompt":"first second", "completion":"large small"}]), tok, 256)
        return model, tok, examples

    def test_microbatch_weighting_matches_full_batch(self):
        model, tok, examples = self.fixtures()
        other = copy.deepcopy(model)
        a = torch.optim.AdamW(model.parameters(), lr=1e-3, foreach=False)
        b = torch.optim.AdamW(other.parameters(), lr=1e-3, foreach=False)
        model.train(); other.train()
        optimizer_update(model, a, examples, tok.eos_token_id, torch.device("cpu"), 1)
        optimizer_update(other, b, examples, tok.eos_token_id, torch.device("cpu"), 2)
        for x,y in zip(model.parameters(), other.parameters()):
            torch.testing.assert_close(x, y, atol=2e-6, rtol=2e-5)
        previous = {k:v.clone() for k,v in model.state_dict().items()}
        validation_loss(model, examples, tok.eos_token_id, torch.device("cpu"), 1)
        for k,v in model.state_dict().items():
            self.assertTrue(torch.equal(v,previous[k]))

    def test_resume_reproduces_next_update_and_failed_save_preserves_previous(self):
        model, tok, examples = self.fixtures(.1)
        opt = torch.optim.AdamW(model.parameters(), lr=1e-3, foreach=False)
        model.train()
        set_seed(42)
        optimizer_update(model,opt,examples,0,torch.device("cpu"),1)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            progress = {"step":1,"epoch":0,"cursor":2,"history":[]}
            checkpoint = save_checkpoint(root,model,tok,opt,progress)
            optimizer_update(model,opt,examples,0,torch.device("cpu"),1)
            wanted = {k:v.clone() for k,v in model.state_dict().items()}
            restored, _, _ = self.fixtures(.1)
            restored_opt = torch.optim.AdamW(restored.parameters(), lr=.9, foreach=False)
            self.assertEqual(restore_checkpoint(checkpoint,restored,restored_opt),progress)
            restored.train()
            optimizer_update(restored,restored_opt,examples,0,torch.device("cpu"),1)
            for k,v in restored.state_dict().items():
                torch.testing.assert_close(v,wanted[k],atol=0,rtol=0)
            with patch("v2_checkpoint.shards",side_effect=OSError("disk full")), self.assertRaises(OSError):
                save_checkpoint(root,restored,tok,restored_opt,{**progress,"step":2})
            self.assertEqual(latest_checkpoint(root),checkpoint)
            self.assertFalse(list(root.glob(".pending-*")))
            save_checkpoint(root,restored,tok,restored_opt,{**progress,"step":2})
            self.assertFalse(checkpoint.exists())
            self.assertTrue((latest_checkpoint(root)/"complete.json").exists())
            loaded = AutoModelForCausalLM.from_pretrained(latest_checkpoint(root), local_files_only=True)
            for key, value in loaded.state_dict().items():
                torch.testing.assert_close(value, restored.state_dict()[key], atol=0, rtol=0)

    def test_manifest_and_split_protection(self):
        rows, _ = corpus_data(Path(__file__).parent/"corpus-v2")
        self.assertEqual(set(rows),{"train","validation"})
        self.assertEqual(len(rows["train"]),5000)
        self.assertEqual(len(rows["validation"]),500)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = Path(__file__).parent/"corpus-v2"
            for name in ("manifest.json","train.jsonl","validation.jsonl","test.jsonl"):
                (root/name).write_bytes((original/name).read_bytes())
            with (root/"train.jsonl").open("a") as out:
                out.write('{}\n')
            with self.assertRaises(ValueError):
                corpus_data(root)


if __name__ == "__main__":
    unittest.main()

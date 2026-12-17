#!/usr/bin/env python3
"""Check tokenizer agreement and CPU/MPS generation without training."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig

from finetune_tinystories import BASE_MODEL, BASE_REVISION, save_json


def tokenizer_fingerprint(tokenizer):
    payload = json.dumps(tokenizer.get_vocab(), sort_keys=True).encode()
    return {
        "class": type(tokenizer).__name__,
        "vocab_size": len(tokenizer),
        "vocab_sha256": hashlib.sha256(payload).hexdigest(),
        "eos_token_id": tokenizer.eos_token_id,
        "bos_token_id": tokenizer.bos_token_id,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=BASE_MODEL)
    parser.add_argument("--revision")
    parser.add_argument("--reference-tokenizer", default="EleutherAI/gpt-neo-125M")
    parser.add_argument("--standard-generation", action="store_true",
                        help="Reset repository-specific decoding penalties and sampling defaults")
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--local-files-only", action="store_true")
    args = parser.parse_args()
    run_dir = args.run_dir or Path("tinystories-sanity-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_dir.mkdir(parents=True, exist_ok=False)
    options = dict(trust_remote_code=False, local_files_only=args.local_files_only)
    revision = args.revision or (BASE_REVISION if args.model == BASE_MODEL else None)
    tokenizer = AutoTokenizer.from_pretrained(args.model, revision=revision, **options)
    model = AutoModelForCausalLM.from_pretrained(args.model, revision=revision, dtype=torch.float32, **options)
    if args.standard_generation:
        model.generation_config = GenerationConfig.from_model_config(model.config)
    model.eval()
    prompts = [
        "Once upon a time there was a little rabbit",
        "Lily had a red ball. One day, she",
        "Question: What is a triangle?\nAnswer:",
    ]
    report = {
        "model": args.model,
        "revision": getattr(model.config, "_commit_hash", None) or revision,
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "model_class": type(model).__name__,
        "dtype": str(next(model.parameters()).dtype),
        "torch_version": torch.__version__,
        "transformers_version": transformers.__version__,
        "model_tokenizer": tokenizer_fingerprint(tokenizer),
        "reference_tokenizer": args.reference_tokenizer,
        "reference_revision": "unknown until resolved",
        "generation": {"do_sample": False, "max_new_tokens": 64},
        "standard_generation": args.standard_generation,
        "effective_generation_config": model.generation_config.to_dict(),
        "generations": [],
    }
    try:
        reference = AutoTokenizer.from_pretrained(args.reference_tokenizer, **options)
        report["reference_fingerprint"] = tokenizer_fingerprint(reference)
        report["reference_revision"] = reference.init_kwargs.get("_commit_hash")
        report["identical_vocab"] = tokenizer.get_vocab() == reference.get_vocab()
        report["identical_probe_encodings"] = all(
            tokenizer.encode(p) == reference.encode(p)
            for p in prompts + ["AB : CD = 2 : 3. A tangent touches a parabola."]
        )
    except OSError as exc:
        report["reference_error"] = str(exc)
    devices = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])
    cpu_logits = []
    cpu_tokens = []
    for device in devices:
        print(f"Checking {device}", flush=True)
        model.to(device)
        for index, prompt in enumerate(prompts):
            inputs = tokenizer(prompt, return_tensors="pt", return_token_type_ids=False).to(device)
            with torch.inference_mode():
                logits = model(**inputs, use_cache=False).logits[0, -1].float().cpu()
                output = model.generate(
                    **inputs, do_sample=False, max_new_tokens=64,
                    pad_token_id=tokenizer.eos_token_id,
                    eos_token_id=tokenizer.eos_token_id,
                )
            new_ids = output[0, inputs["input_ids"].shape[1]:].tolist()
            row = {
                "device": device, "prompt": prompt, "token_ids": new_ids,
                "answer": tokenizer.decode(new_ids, skip_special_tokens=True),
                "logits_finite": bool(torch.isfinite(logits).all()),
            }
            if device == "cpu":
                cpu_logits.append(logits)
                cpu_tokens.append(new_ids)
            else:
                row["first_step_max_abs_logit_difference_vs_cpu"] = (logits - cpu_logits[index]).abs().max().item()
                row["identical_greedy_tokens_vs_cpu"] = new_ids == cpu_tokens[index]
            report["generations"].append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            save_json(run_dir / "sanity.json", report)
    print(f"Report: {run_dir.resolve() / 'sanity.json'}", flush=True)


if __name__ == "__main__":
    main()

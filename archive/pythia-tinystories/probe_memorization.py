#!/usr/bin/env python3
"""Probe train/generation parity and memorization of eight approved examples.

This diagnostic never asks the target quadrature question and never trains on
the prerequisite validation suite. Exact reproduction is not generalization.
"""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig

from finetune_tinystories import (
    BASE_MODEL, BASE_REVISION, DEFAULT_DATA, choose_device,
    encode_training_rows, format_prompt, save_json, train,
)


PROBE_IDS = (
    "foundation-segments-01", "foundation-triangles-02", "parallel-cut-01",
    "half-parallelogram-02", "area-ratio-01", "exhaustion-02",
    "chord-midpoint-01", "squared-ordinates-01",
)


@torch.inference_mode()
def inspect_case(model, tokenizer, row, max_new_tokens):
    model.eval()
    device = next(model.parameters()).device
    prefix = tokenizer.encode(format_prompt(row["prompt"].strip()), add_special_tokens=False)
    expected = tokenizer.encode(" " + row["completion"].strip(), add_special_tokens=False) + [tokenizer.eos_token_id]
    if len(prefix) + max(len(expected), max_new_tokens) > model.config.max_position_embeddings:
        raise ValueError(f"Probe exceeds context: {row['id']}")
    inputs = torch.tensor([prefix], device=device)
    ids = torch.tensor([prefix + expected], device=device)
    labels = ids.clone()
    labels[:, :len(prefix)] = -100
    full = model(input_ids=ids, attention_mask=torch.ones_like(ids), labels=labels, use_cache=False)
    prefix_logits = model(input_ids=inputs, attention_mask=torch.ones_like(inputs), use_cache=False).logits[0, -1].float()
    supervised_logits = full.logits[0, len(prefix) - 1:-1].float()
    predicted = supervised_logits.argmax(dim=-1).tolist()
    token_hits = sum(actual == wanted for actual, wanted in zip(predicted, expected))
    result = {
        "id": row["id"], "prompt": row["prompt"], "reference": row["completion"],
        "reference_tokens": len(expected), "completion_loss": full.loss.item(),
        "teacher_forced_top1_hits": token_hits,
        "teacher_forced_top1_accuracy": token_hits / len(expected),
        "causal_prefix_max_abs_logit_difference": (prefix_logits - supervised_logits[0]).abs().max().item(),
        "prefix_argmax_matches_teacher_forced": prefix_logits.argmax().item() == predicted[0],
    }
    del full
    normalize = lambda text: " ".join(text.split())
    generations = []
    for cached in (False, True):
        output = model.generate(
            input_ids=inputs, attention_mask=torch.ones_like(inputs),
            do_sample=False, use_cache=cached, max_new_tokens=max_new_tokens,
            pad_token_id=tokenizer.eos_token_id, eos_token_id=tokenizer.eos_token_id,
        )
        new_ids = output[0, len(prefix):].tolist()
        answer = tokenizer.decode(new_ids, skip_special_tokens=True).strip()
        mismatch = next((i for i, (actual, wanted) in enumerate(zip(new_ids, expected)) if actual != wanted), None)
        if mismatch is None and len(new_ids) != len(expected):
            mismatch = min(len(new_ids), len(expected))
        generations.append({
            "use_cache": cached, "answer": answer, "token_ids": new_ids,
            "ended_with_eos": bool(new_ids and new_ids[-1] == tokenizer.eos_token_id),
            "exact_text_match": normalize(answer) == normalize(row["completion"]),
            "exact_token_match_including_eos": new_ids == expected,
            "first_token_matches_direct_forward": bool(new_ids and new_ids[0] == prefix_logits.argmax().item()),
            "first_reference_mismatch_index": mismatch,
        })
    result["generations"] = generations
    result["cache_and_no_cache_identical"] = generations[0]["token_ids"] == generations[1]["token_ids"]
    return result


def inspect_rows(model, tokenizer, rows, max_new_tokens):
    cases = [inspect_case(model, tokenizer, row, max_new_tokens) for row in rows]
    total_tokens = sum(row["reference_tokens"] for row in cases)
    summary = {
        "cases": len(cases),
        "completion_loss": sum(row["completion_loss"] * row["reference_tokens"] for row in cases) / total_tokens,
        "teacher_forced_top1_accuracy": sum(row["teacher_forced_top1_hits"] for row in cases) / total_tokens,
        "exact_text_matches_without_cache": sum(row["generations"][0]["exact_text_match"] for row in cases),
        "exact_text_matches_with_cache": sum(row["generations"][1]["exact_text_match"] for row in cases),
        "cache_identical_cases": sum(row["cache_and_no_cache_identical"] for row in cases),
        "max_causal_prefix_logit_difference": max(row["causal_prefix_max_abs_logit_difference"] for row in cases),
        "prefix_argmax_agreement_cases": sum(row["prefix_argmax_matches_teacher_forced"] for row in cases),
    }
    return {"summary": summary, "cases": cases}


class Memorized(Exception):
    """Stop the bounded probe after all eight answers reproduce exactly."""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=BASE_MODEL)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "mps", "cuda"))
    parser.add_argument("--probe-only", action="store_true", help="Inspect an existing checkpoint, without training")
    parser.add_argument("--standard-generation", action="store_true",
                        help="Reset repository-specific decoding penalties and sampling defaults")
    parser.add_argument("--compare-cpu", action="store_true", help="Repeat final inspection on CPU")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-new-tokens", type=int, default=128)
    parser.add_argument("--eval-epochs", type=int, nargs="+", default=[10, 25, 50, 100])
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.max_new_tokens) < 1 or args.learning_rate <= 0 or args.seed < 0:
        parser.error("Invalid training or generation settings")
    source = args.dataset.read_bytes()
    by_id = {row["id"]: row for row in map(json.loads, source.splitlines())}
    rows = [by_id[key] for key in PROBE_IDS]
    subset = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n"
    run_dir = args.run_dir or Path("tinystories-memorization-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "subset.jsonl").write_text(subset, encoding="utf-8")
    revision = BASE_REVISION if args.model == BASE_MODEL else None
    options = dict(revision=revision, trust_remote_code=False, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, **options)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32, **options).to(choose_device(args.device))
    if args.standard_generation:
        model.generation_config = GenerationConfig.from_model_config(model.config)
    if tokenizer.eos_token_id is None:
        raise ValueError("Missing EOS token")
    if max(len(tokenizer.encode(" " + row["completion"].strip())) + 1 for row in rows) > args.max_new_tokens:
        raise ValueError("Generation limit must accommodate every reference answer including EOS")
    settings = {
        **{key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
        "revision": getattr(model.config, "_commit_hash", None) or revision,
        "dataset_sha256": hashlib.sha256(source).hexdigest(),
        "subset_sha256": hashlib.sha256(subset.encode()).hexdigest(),
        "source_ids": list(PROBE_IDS), "training_examples": len(rows),
        "torch_version": torch.__version__, "transformers_version": transformers.__version__,
        "actual_device": str(next(model.parameters()).device),
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "dtype": str(next(model.parameters()).dtype),
        "effective_generation_config": model.generation_config.to_dict(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "target_question_used": False,
        "stop_rule": "All eight reference texts match in both cache modes at a scheduled evaluation, or epoch cap",
    }
    save_json(run_dir / "settings.json", settings)
    print("Inspecting initial model", flush=True)
    initial = inspect_rows(model, tokenizer, rows, args.max_new_tokens)
    save_json(run_dir / "initial.json", initial)
    print(json.dumps({"epoch": 0, **initial["summary"]}), flush=True)
    comparisons = [{"epoch": 0, **initial["summary"]}]
    final_report = initial
    completed_epoch = 0

    def on_epoch(epoch, current_model, history):
        nonlocal final_report, completed_epoch
        completed_epoch = epoch
        save_json(run_dir / "training.json", history)
        if epoch not in args.eval_epochs and epoch != args.epochs:
            return
        final_report = inspect_rows(current_model, tokenizer, rows, args.max_new_tokens)
        save_json(run_dir / f"probe-epoch-{epoch:03d}.json", final_report)
        comparisons.append({"epoch": epoch, **final_report["summary"]})
        save_json(run_dir / "comparison.json", comparisons)
        print(json.dumps(comparisons[-1]), flush=True)
        if all(final_report["summary"][key] == len(rows) for key in (
                "exact_text_matches_without_cache", "exact_text_matches_with_cache")):
            raise Memorized

    if not args.probe_only:
        examples = encode_training_rows(subset, tokenizer, model.config.max_position_embeddings)
        try:
            train(model, examples, tokenizer.eos_token_id, next(model.parameters()).device, args, on_epoch)
        except Memorized:
            print(f"All eight answers memorized at epoch {completed_epoch}", flush=True)
        model.save_pretrained(run_dir / "model", safe_serialization=True)
        tokenizer.save_pretrained(run_dir / "model")
    save_json(run_dir / "final.json", final_report)
    save_json(run_dir / "comparison.json", comparisons)
    if args.compare_cpu and next(model.parameters()).device.type != "cpu":
        print("Repeating final inspection on CPU", flush=True)
        cpu_report = inspect_rows(model.to("cpu"), tokenizer, rows, args.max_new_tokens)
        cpu_report["identical_token_ids_vs_training_device"] = all(
            a["token_ids"] == b["token_ids"]
            for case_a, case_b in zip(final_report["cases"], cpu_report["cases"])
            for a, b in zip(case_a["generations"], case_b["generations"])
        )
        save_json(run_dir / "cpu.json", cpu_report)
        print(json.dumps({"cpu": cpu_report["summary"],
                          "identical_token_ids": cpu_report["identical_token_ids_vs_training_device"]}), flush=True)
    settings["completed_epoch"] = completed_epoch
    save_json(run_dir / "settings.json", settings)
    print(f"Results: {run_dir.resolve()}", flush=True)


if __name__ == "__main__":
    main()

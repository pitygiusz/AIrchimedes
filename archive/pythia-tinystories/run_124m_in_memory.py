#!/usr/bin/env python3
"""Repeat the fixed 50-update run after checkpoint I/O failure; evaluate in RAM.

No additional updates are applied to the failed run's trained model: a fresh
copy of the pinned base checkpoint is used. Questions and criteria are fixed.
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig

from evaluate_transfer import ROOT, read_rows, sha256, write_json
from finetune_tinystories import choose_device, encode_training_rows, format_prompt, train
from pilot_validation import evaluate_prerequisites
from probe_memorization import PROBE_IDS, inspect_rows
from transfer_suite import GROUP_COUNTS, GRADING_POLICY, validate_suite


def state_sha256(model):
    digest = hashlib.sha256()
    for name, value in sorted(model.state_dict().items()):
        value = value.detach().cpu().contiguous()
        digest.update(name.encode())
        digest.update(str((tuple(value.shape), value.dtype)).encode())
        digest.update(value.numpy().tobytes())
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / ".model-cache/tinystories-124m")
    parser.add_argument("--experiment-dir", type=Path, default=ROOT / "tinystories-124m-20261211")
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "mps", "cuda"))
    args = parser.parse_args()
    experiment = args.experiment_dir
    protocol = json.loads((experiment / "protocol.json").read_text())
    training = read_rows(ROOT / "tinystories-geometry-pilot.en.jsonl")
    cases = read_rows(ROOT / "geometry-transfer.eval.jsonl")
    validate_suite(cases, training)
    if sha256(ROOT / "geometry-transfer.eval.jsonl") != protocol["suite_sha256"]:
        raise ValueError("The frozen transfer suite changed")
    if sha256(ROOT / "tinystories-geometry-pilot.en.jsonl") != protocol["dataset_sha256"]:
        raise ValueError("The approved training data changed")
    manifest = json.loads((experiment / "source-manifest.json").read_text())
    for name, wanted in manifest.items():
        if sha256(args.model / name) != wanted:
            raise ValueError(f"Pinned source changed: {name}")
    by_id = {row["id"]: row for row in training}
    rows = [by_id[key] for key in PROBE_IDS]
    subset = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n"
    if hashlib.sha256(subset.encode()).hexdigest() != protocol["reference_subset_sha256"]:
        raise ValueError("The training subset changed")
    recovery = experiment / "in-memory-repeat"
    recovery.mkdir(exist_ok=False)
    after = experiment / "after"
    after.mkdir(exist_ok=False)
    (after / "suite.snapshot.jsonl").write_bytes((ROOT / "geometry-transfer.eval.jsonl").read_bytes())
    options = dict(trust_remote_code=False, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32, **options).to(choose_device(args.device))
    tokenizer = AutoTokenizer.from_pretrained(args.model, **options)
    model.generation_config = GenerationConfig.from_model_config(model.config)
    training_args = SimpleNamespace(epochs=25, batch_size=4, learning_rate=5e-5, seed=42)
    settings = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_protocol": "../protocol.json", "source_revision": protocol["revision"],
        "training": vars(training_args), "optimizer_updates": 50,
        "source_ids": list(PROBE_IDS), "training_subset_sha256": protocol["reference_subset_sha256"],
        "suite_sha256": protocol["suite_sha256"],
        "training_dataset_sha256": protocol["dataset_sha256"],
        "generation": {"do_sample": False, "use_cache": True, "max_new_tokens": 128, "seed": 42},
        "effective_generation_config": model.generation_config.to_dict(),
        "dtype": str(next(model.parameters()).dtype),
        "parameters": sum(p.numel() for p in model.parameters()),
        "actual_device": str(next(model.parameters()).device),
        "torch_version": torch.__version__, "transformers_version": transformers.__version__,
        "runner_sha256": sha256(Path(__file__)),
        "training_helper_sha256": sha256(ROOT / "finetune_tinystories.py"),
        "evaluation_helper_sha256": sha256(ROOT / "pilot_validation.py"),
        "grading_policy": GRADING_POLICY, "target_question_used": False,
        "weights_saved": False,
        "repeat_reason": "The first run completed 50 updates and reached 8/8, but save_pretrained failed with ENOSPC. This repeats the same seed and budget from the original base, not from the trained model.",
    }
    write_json(recovery / "settings.json", settings)
    write_json(after / "settings.json", settings)
    examples = encode_training_rows(subset, tokenizer, model.config.max_position_embeddings)

    def progress(epoch, current_model, history):
        write_json(recovery / "training.json", history)

    print("Repeating exactly 25 epochs / 50 updates from the pinned base", flush=True)
    history = train(model, examples, tokenizer.eos_token_id, next(model.parameters()).device, training_args, progress)
    original_history = json.loads((experiment / "memorization/training.json").read_text())
    max_difference = max(abs(a["train_loss"] - b["train_loss"]) for a, b in zip(history, original_history))
    if len(history) != 25 or len(original_history) != 25 or max_difference > 1e-4:
        raise RuntimeError(f"Repeated training does not reproduce the first run: maximum loss difference {max_difference}")
    print(f"Repeated training matches; max loss difference {max_difference}", flush=True)
    model.zero_grad(set_to_none=True)
    probe = inspect_rows(model, tokenizer, rows, 128)
    write_json(recovery / "final.json", probe)
    original = json.loads((experiment / "memorization/probe-epoch-025.json").read_text())
    same_tokens = all(
        a["token_ids"] == b["token_ids"]
        for ca, cb in zip(probe["cases"], original["cases"])
        for a, b in zip(ca["generations"], cb["generations"])
    )
    write_json(recovery / "reproduction.json", {
        "max_epoch_loss_difference": max_difference,
        "identical_control_generations_vs_first_attempt": same_tokens,
        "summary": probe["summary"],
    })
    if not same_tokens:
        raise RuntimeError("Control generations differ from the first run")
    settings["model_state_sha256_before_evaluation"] = state_sha256(model)
    write_json(after / "settings.json", settings)
    report = {"summary": {}, "cases": [], "grading_policy": GRADING_POLICY}
    for group in GROUP_COUNTS:
        print(f"Evaluating after training: {group}", flush=True)
        result = evaluate_prerequisites(model, tokenizer, [row for row in cases if row["group"] == group], format_prompt, 128)
        report["summary"].update(result["summary"])
        report["cases"].extend(result["cases"])
        write_json(after / "results.json", report)
        print(json.dumps({"group": group, "exact_matches": sum(row["exact_reference_match"] for row in result["cases"])}), flush=True)
    if next(model.parameters()).device.type != "cpu":
        print("Checking trained control generations on CPU", flush=True)
        cpu = inspect_rows(model.to("cpu"), tokenizer, rows, 128)
        cpu["identical_token_ids_vs_mps"] = all(
            a["token_ids"] == b["token_ids"]
            for ca, cb in zip(cpu["cases"], probe["cases"])
            for a, b in zip(ca["generations"], cb["generations"])
        )
        write_json(recovery / "cpu.json", cpu)
    settings["model_state_sha256_after_evaluation"] = state_sha256(model)
    settings["weights_unchanged_during_evaluation"] = settings["model_state_sha256_before_evaluation"] == settings["model_state_sha256_after_evaluation"]
    if not settings["weights_unchanged_during_evaluation"]:
        raise RuntimeError("Evaluation changed in-memory weights")
    write_json(after / "settings.json", settings)
    write_json(after / "review-template.json", {
        "results_sha256": sha256(after / "results.json"), "reviewer": None,
        "cases": [{"id": row["id"], "answer_correct": None, "reasoning_correct": None, "note": ""} for row in report["cases"]],
    })
    print(f"Completed without saving weights: {after}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Fixed eight-example / 50-update comparison, with no trained weights on disk."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig, set_seed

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


def evaluate_stage(model, tokenizer, cases, destination, common):
    destination.mkdir(exist_ok=False)
    (destination / "suite.snapshot.jsonl").write_bytes((ROOT / "geometry-transfer.eval.jsonl").read_bytes())
    settings = {**common, "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
                "model_state_sha256_before_evaluation": state_sha256(model)}
    write_json(destination / "settings.json", settings)
    report = {"summary": {}, "cases": [], "grading_policy": GRADING_POLICY}
    set_seed(42)
    for group in GROUP_COUNTS:
        print(f"{destination.name}: evaluating {group}", flush=True)
        result = evaluate_prerequisites(
            model, tokenizer, [row for row in cases if row["group"] == group], format_prompt, 128,
        )
        report["summary"].update(result["summary"])
        report["cases"].extend(result["cases"])
        write_json(destination / "results.json", report)
        print(json.dumps({"stage": destination.name, "group": group,
                          "exact_matches": sum(row["exact_reference_match"] for row in result["cases"])}), flush=True)
    settings["model_state_sha256_after_evaluation"] = state_sha256(model)
    settings["weights_unchanged_during_evaluation"] = settings["model_state_sha256_before_evaluation"] == settings["model_state_sha256_after_evaluation"]
    if not settings["weights_unchanged_during_evaluation"]:
        raise RuntimeError("Evaluation changed model weights")
    write_json(destination / "settings.json", settings)
    write_json(destination / "review-template.json", {
        "results_sha256": sha256(destination / "results.json"), "reviewer": None,
        "cases": [{"id": row["id"], "answer_correct": None, "reasoning_correct": None, "note": ""}
                  for row in report["cases"]],
    })
    return settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--experiment-dir", type=Path, required=True)
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "mps", "cuda"))
    parser.add_argument("--cpu-check", action="store_true", help="Spot-check two trained controls on CPU")
    args = parser.parse_args()
    root = args.experiment_dir
    protocol = json.loads((root / "protocol.json").read_text())
    manifest = json.loads((root / "source-manifest.json").read_text())
    for name, expected in manifest.items():
        if sha256(args.model / name) != expected:
            raise ValueError(f"Pinned source changed: {name}")
    for name, key in (("geometry-transfer.eval.jsonl", "suite_sha256"),
                      ("tinystories-geometry-pilot.en.jsonl", "dataset_sha256")):
        if sha256(ROOT / name) != protocol[key]:
            raise ValueError(f"Frozen input changed: {name}")
    training = read_rows(ROOT / "tinystories-geometry-pilot.en.jsonl")
    cases = read_rows(ROOT / "geometry-transfer.eval.jsonl")
    validate_suite(cases, training)
    by_id = {row["id"]: row for row in training}
    rows = [by_id[key] for key in PROBE_IDS]
    subset = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n"
    if hashlib.sha256(subset.encode()).hexdigest() != protocol["reference_subset_sha256"]:
        raise ValueError("Training subset changed")
    (root / "subset.jsonl").write_text(subset, encoding="utf-8")
    options = dict(trust_remote_code=False, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32, **options).to(choose_device(args.device))
    tokenizer = AutoTokenizer.from_pretrained(args.model, **options)
    model.generation_config = GenerationConfig.from_model_config(model.config)
    if tokenizer.eos_token_id is None or tokenizer.eos_token_id >= model.get_input_embeddings().num_embeddings:
        raise ValueError("Missing or invalid EOS token")
    training_args = SimpleNamespace(epochs=25, batch_size=4, learning_rate=5e-5, seed=42)
    if protocol["training"] != {**vars(training_args), "optimizer_updates": 50, "dtype": "float32"}:
        raise ValueError("The runner's fixed training settings do not match the frozen protocol")
    examples = encode_training_rows(subset, tokenizer, model.config.max_position_embeddings)
    common = {
        "repo_id": protocol["repo_id"], "revision": protocol["revision"],
        "model_class": type(model).__name__, "parameters": sum(p.numel() for p in model.parameters()),
        "dtype": str(next(model.parameters()).dtype), "actual_device": str(next(model.parameters()).device),
        "tokenizer_class": type(tokenizer).__name__, "tokenizer_length": len(tokenizer),
        "supervised_tokens_in_subset": sum(labels.ne(-100).sum().item() for _, labels in examples),
        "training": vars(training_args), "optimizer_updates": 50,
        "generation": {"do_sample": False, "use_cache": True, "max_new_tokens": 128, "seed": 42},
        "effective_generation_config": model.generation_config.to_dict(),
        "suite_sha256": protocol["suite_sha256"], "training_dataset_sha256": protocol["dataset_sha256"],
        "subset_sha256": protocol["reference_subset_sha256"],
        "torch_version": torch.__version__, "transformers_version": transformers.__version__,
        "runner_sha256": sha256(Path(__file__)),
        "training_helper_sha256": sha256(ROOT / "finetune_tinystories.py"),
        "evaluation_helper_sha256": sha256(ROOT / "pilot_validation.py"),
        "weights_saved": False, "target_question_used": False,
    }
    evaluate_stage(model, tokenizer, cases, root / "before", {**common, "training_already_performed": False})

    def progress(epoch, current_model, history):
        write_json(root / "training.json", history)

    print("Training exactly 25 epochs / 50 updates", flush=True)
    history = train(model, examples, tokenizer.eos_token_id, next(model.parameters()).device, training_args, progress)
    if len(history) != 25:
        raise RuntimeError("Incomplete fixed-budget training")
    model.zero_grad(set_to_none=True)
    probe = inspect_rows(model, tokenizer, rows, 128)
    write_json(root / "memorization.json", probe)
    print(json.dumps({"memorization": probe["summary"]}), flush=True)
    after = evaluate_stage(model, tokenizer, cases, root / "after", {**common, "training_already_performed": True})
    if args.cpu_check and next(model.parameters()).device.type != "cpu":
        print("Checking two trained controls on CPU", flush=True)
        checked = [rows[0], rows[2]]
        cpu = inspect_rows(model.to("cpu"), tokenizer, checked, 128)
        previous = {row["id"]: row for row in probe["cases"]}
        cpu["checked_ids"] = [row["id"] for row in checked]
        cpu["identical_token_ids_vs_training_device"] = all(
            a["token_ids"] == b["token_ids"]
            for case in cpu["cases"]
            for a, b in zip(case["generations"], previous[case["id"]]["generations"])
        )
        write_json(root / "cpu-spotcheck.json", cpu)
    write_json(root / "completed.json", {
        "optimizer_updates": 50, "epochs": 25, "weights_saved": False,
        "before_results_sha256": sha256(root / "before/results.json"),
        "after_results_sha256": sha256(root / "after/results.json"),
        "after_model_state_sha256": after["model_state_sha256_after_evaluation"],
        "semantic_review_required": True,
    })
    print(f"Completed: {root}; no trained checkpoint was written", flush=True)


if __name__ == "__main__":
    main()

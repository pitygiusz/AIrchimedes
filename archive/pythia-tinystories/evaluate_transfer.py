#!/usr/bin/env python3
"""Freeze, run and manually review a 26-question transfer test; no training."""

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from transfer_suite import GROUP_COUNTS, GRADING_POLICY, build_suite, validate_suite


ROOT = Path(__file__).resolve().parent
DEFAULT_SUITE = ROOT / "geometry-transfer.eval.jsonl"
DEFAULT_DATASET = ROOT / "tinystories-geometry-pilot.en.jsonl"
DEFAULT_MODEL = ROOT / "tinystories-memorization-20261211" / "model"


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def summarize_reviews(report, reviews):
    cases = {row["id"]: row for row in report["cases"]}
    grades = reviews["cases"]
    if not isinstance(reviews.get("reviewer"), str) or not reviews["reviewer"].strip():
        raise ValueError("A reviewer must be identified")
    if len(grades) != len(cases) or {row["id"] for row in grades} != set(cases):
        raise ValueError("Exactly one review is required for every case")
    totals = defaultdict(lambda: {"cases": 0, "answer_correct": 0, "reasoning_correct": 0, "full_pass": 0})
    details = []
    for grade in grades:
        if any(type(grade.get(key)) is not bool for key in ("answer_correct", "reasoning_correct")):
            raise ValueError(f"Missing boolean semantic grades: {grade['id']}")
        if not isinstance(grade.get("note"), str) or not grade["note"].strip():
            raise ValueError(f"Missing review explanation: {grade['id']}")
        case = cases[grade["id"]]
        full_pass = grade["answer_correct"] and grade["reasoning_correct"]
        details.append({**grade, "group": case["group"], "full_pass": full_pass})
        for group in (case["group"], "all"):
            totals[group]["cases"] += 1
            totals[group]["answer_correct"] += grade["answer_correct"]
            totals[group]["reasoning_correct"] += grade["reasoning_correct"]
            totals[group]["full_pass"] += full_pass
    return {"reviewer": reviews["reviewer"], "summary": dict(totals), "cases": details,
            "grading_policy": report["grading_policy"],
            "note": "Small, single-seed diagnostic of this eight-example checkpoint; not a quadrature or unseen-theorem test."}


def run(args):
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig, set_seed
    from finetune_tinystories import choose_device, format_prompt
    from pilot_validation import evaluate_prerequisites

    training_rows = read_rows(args.dataset)
    cases = read_rows(args.suite)
    validate_suite(cases, training_rows)
    weights = sorted(args.model.glob("*.safetensors"))
    if not weights:
        raise ValueError("Expected a local safetensors checkpoint")
    weight_hashes = {path.name: sha256(path) for path in weights}
    run_dir = args.run_dir or ROOT / ("tinystories-transfer-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_dir.mkdir(parents=True, exist_ok=False)
    snapshot = run_dir / "suite.snapshot.jsonl"
    snapshot.write_bytes(args.suite.read_bytes())
    settings = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": str(args.model.resolve()), "weights_sha256_before": weight_hashes,
        "suite": str(args.suite.resolve()), "suite_sha256": sha256(snapshot),
        "training_dataset_sha256": sha256(args.dataset),
        "runner_sha256": sha256(Path(__file__)),
        "suite_builder_sha256": sha256(ROOT / "transfer_suite.py"),
        "evaluation_helper_sha256": sha256(ROOT / "pilot_validation.py"),
        "torch_version": torch.__version__, "transformers_version": transformers.__version__,
        "generation": {"do_sample": False, "use_cache": True, "max_new_tokens": 128, "seed": 42},
        "group_counts": GROUP_COUNTS, "grading_policy": GRADING_POLICY,
        "training_performed": False, "target_question_used": False,
        "standard_generation": args.standard_generation,
    }
    # Freeze questions, criteria, weights fingerprint and generation settings
    # before loading the model or observing a single output.
    write_json(run_dir / "settings.json", settings)
    print(f"Frozen suite and protocol: {run_dir}", flush=True)
    options = dict(trust_remote_code=False, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, **options)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32, **options).to(choose_device(args.device))
    if args.standard_generation:
        model.generation_config = GenerationConfig.from_model_config(model.config)
    model.eval()
    model.generation_config.use_cache = True
    set_seed(42)
    settings["actual_device"] = str(next(model.parameters()).device)
    settings["parameters"] = sum(parameter.numel() for parameter in model.parameters())
    settings["dtype"] = str(next(model.parameters()).dtype)
    settings["effective_generation_config"] = model.generation_config.to_dict()
    write_json(run_dir / "settings.json", settings)
    report = {"summary": {}, "cases": [], "grading_policy": GRADING_POLICY}
    for group in GROUP_COUNTS:
        print(f"Evaluating {group}", flush=True)
        result = evaluate_prerequisites(model, tokenizer, [row for row in cases if row["group"] == group], format_prompt, 128)
        report["summary"].update(result["summary"])
        report["cases"].extend(result["cases"])
        write_json(run_dir / "results.json", report)
        print(json.dumps({"group": group, "cases": len(result["cases"]),
                          "exact_matches": sum(row["exact_reference_match"] for row in result["cases"])}), flush=True)
    settings["weights_sha256_after"] = {path.name: sha256(path) for path in weights}
    settings["weights_unchanged"] = weight_hashes == settings["weights_sha256_after"]
    write_json(run_dir / "settings.json", settings)
    if not settings["weights_unchanged"]:
        raise RuntimeError("Checkpoint files changed during evaluation")
    template = {
        "results_sha256": sha256(run_dir / "results.json"), "reviewer": None,
        "cases": [{"id": row["id"], "answer_correct": None, "reasoning_correct": None, "note": ""}
                  for row in report["cases"]],
    }
    write_json(run_dir / "review-template.json", template)
    print(f"Raw results: {run_dir / 'results.json'}; semantic review is still required.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prepare = actions.add_parser("prepare", help="Create the frozen suite; refuses to overwrite")
    prepare.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    prepare.add_argument("--suite", type=Path, default=DEFAULT_SUITE)
    execute = actions.add_parser("run", help="Inference only, on a local checkpoint")
    execute.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    execute.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    execute.add_argument("--suite", type=Path, default=DEFAULT_SUITE)
    execute.add_argument("--run-dir", type=Path)
    execute.add_argument("--device", default="auto", choices=("auto", "cpu", "mps", "cuda"))
    execute.add_argument("--standard-generation", action="store_true",
                         help="Reset repository-specific decoding penalties and sampling defaults")
    review = actions.add_parser("review", help="Validate manual grades and aggregate semantic scores; no inference")
    review.add_argument("--run-dir", type=Path, required=True)
    review.add_argument("--grades", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        training = read_rows(args.dataset)
        cases = build_suite(training)
        validate_suite(cases, training)
        with args.suite.open("x", encoding="utf-8") as destination:
            destination.write("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in cases))
        print(f"Frozen {len(cases)} cases: {args.suite}; SHA-256 {sha256(args.suite)}")
    elif args.action == "run":
        run(args)
    else:
        result_path = args.run_dir / "results.json"
        grades = json.loads(args.grades.read_text(encoding="utf-8"))
        if grades.get("results_sha256") != sha256(result_path):
            raise ValueError("Review does not match these exact raw results")
        report = json.loads(result_path.read_text(encoding="utf-8"))
        summary = summarize_reviews(report, grades)
        summary["results_sha256"] = sha256(result_path)
        summary["grades_sha256"] = sha256(args.grades)
        output = args.run_dir / "semantic-summary.json"
        if output.exists():
            raise FileExistsError("Semantic summary already exists; preserve the original review")
        write_json(output, summary)
        print(json.dumps(summary["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

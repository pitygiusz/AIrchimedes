#!/usr/bin/env python3
"""Fine-tune the pinned Pythia-410M base on all 100 approved geometry rows.

Generate the unchanged quadrature question before and after training. No
checkpoint selection or intermediate target-question evaluation is performed.
"""

import argparse
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import torch
import transformers
from huggingface_hub import snapshot_download
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer, GenerationConfig

from finetune_tinystories import (
    DEFAULT_DATA, TEST_QUESTION, choose_device, encode_training_rows,
    format_prompt, generate_answers, save_json, train,
)


ROOT = Path(__file__).resolve().parent
MODEL_ID = "EleutherAI/pythia-410m"
REVISION = "9879c9b5f8bea9051dcb0e68dff21493d67e9d4f"
CORPUS_SHA256 = "f10d09caa7a6e749c7a7447ec6a61e05b4bf149e5148a08d040d144a13c54dd3"
# Fingerprints of the pinned, unmodified base. In particular, a checkpoint
# previously fine-tuned on eight examples cannot silently be used here.
BASE_FILES = {
    "model.safetensors": "3e09001631bb18ec8a6f4522f8e6ab26a53099e69228f9822adc91bfbe27511b",
    "config.json": "d4c11e84a59c8af4d88446bba53b718f7aef740daa070ded08fd6a9a3aca4fc6",
    "tokenizer.json": "c24618a1b3e6a38167beff1c72cffd126c3a66254347304b50547d12c5f25624",
    "tokenizer_config.json": "70e38394e494931c6f773ba41e19460dd4436526b852207367f04341b4066d3f",
    "special_tokens_map.json": "6f50ab5a5a509a1c309d6171f339b196a900dc9c99ad0408ff23bb615fdae7ad",
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--model-cache", type=Path, default=ROOT / ".model-cache/pythia-410m")
    parser.add_argument("--run-dir", type=Path, help="New output directory; never overwritten")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "mps", "cuda"))
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--samples", type=int, default=4, help="Sampled answers in addition to one greedy answer")
    parser.add_argument("--offline", action="store_true", help="Require the existing pinned local base cache")
    parser.add_argument("--check-only", action="store_true", help="Check base files, all 100 rows and context; no model execution")
    parser.add_argument("--save-weights", action="store_true", help="Optional full checkpoint, roughly 1.6 GB")
    args = parser.parse_args(argv)
    if min(args.epochs, args.batch_size, args.max_new_tokens) < 1:
        parser.error("Epochs, batch size and generation length must be positive")
    if args.seed < 0 or args.samples < 0 or not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("Invalid seed, sample count or learning rate")
    return args


def resolve_base(args):
    directory = args.model_cache.resolve()
    missing = [name for name in BASE_FILES if not (directory / name).is_file()]
    if missing:
        if args.offline:
            raise FileNotFoundError(f"Pinned base cache is incomplete: {missing}")
        print(f"Downloading pinned base {MODEL_ID}@{REVISION}", flush=True)
        snapshot_download(MODEL_ID, revision=REVISION, local_dir=directory,
                          allow_patterns=list(BASE_FILES))
    print("Verifying base model SHA-256", flush=True)
    for name, expected in BASE_FILES.items():
        if sha256(directory / name) != expected:
            raise ValueError(f"Not the pinned base file: {directory / name}. Refusing a modified or fine-tuned checkpoint.")
    return directory, {"repo_id": MODEL_ID, "revision": REVISION,
                       "directory": str(directory), "verified_sha256": BASE_FILES}


def prepare(args):
    source = args.dataset.read_bytes()
    if hashlib.sha256(source).hexdigest() != CORPUS_SHA256:
        raise ValueError("Expected the approved 100-row corpus, not the eight-example subset or an edited dataset")
    rows = [json.loads(line) for line in source.splitlines() if line.strip()]
    if len(rows) != 100 or len({row["id"] for row in rows}) != 100:
        raise ValueError("Expected exactly 100 distinct approved records")
    normalize = lambda text: " ".join(text.casefold().split())
    if any(normalize(row["prompt"]) == normalize(TEST_QUESTION) for row in rows):
        raise ValueError("The target question must not be a training example")
    directory, provenance = resolve_base(args)
    options = dict(trust_remote_code=False, local_files_only=True)
    config = AutoConfig.from_pretrained(directory, **options)
    tokenizer = AutoTokenizer.from_pretrained(directory, **options)
    if tokenizer.eos_token_id is None:
        raise ValueError("Tokenizer must define EOS")
    examples = encode_training_rows(source, tokenizer, config.max_position_embeddings)
    inputs = tokenizer(format_prompt(TEST_QUESTION), return_tensors="pt",
                       add_special_tokens=False, return_token_type_ids=False)
    if inputs["input_ids"].shape[1] + args.max_new_tokens > config.max_position_embeddings:
        raise ValueError("Target prompt plus --max-new-tokens exceeds the model context")
    return SimpleNamespace(source=source, rows=rows, directory=directory,
                           provenance=provenance, tokenizer=tokenizer, examples=examples, inputs=inputs)


def format_answers(phase, answers):
    parts = [f"=== {phase} ==="]
    for row in answers:
        parts.append(f"\n[{row['mode']}; seed={row['seed']}; tokens={row['token_count']}; EOS={row['ended_with_eos']}]\n{row['answer']}\n")
    return "\n".join(parts)


def run(args, prepared):
    run_dir = args.run_dir or ROOT / ("pythia-full-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "dataset.snapshot.jsonl").write_bytes(prepared.source)
    device = choose_device(args.device)
    settings = {
        "status": "loading_base", "base_model": prepared.provenance,
        "training_examples": len(prepared.examples), "training_ids": [row["id"] for row in prepared.rows],
        "dataset": str(args.dataset.resolve()), "dataset_sha256": CORPUS_SHA256,
        "epochs": args.epochs, "batch_size": args.batch_size, "learning_rate": args.learning_rate,
        "seed": args.seed, "device": str(device), "dtype": "torch.float32",
        "planned_optimizer_updates": args.epochs * math.ceil(len(prepared.examples) / args.batch_size),
        "epochs_completed": 0, "checkpoint_selection": False,
        "max_new_tokens": args.max_new_tokens, "samples": args.samples,
        "sampling": {"temperature": 0.7, "top_p": 0.9, "top_k": 50},
        "test_prompt": format_prompt(TEST_QUESTION), "target_question_in_training": False,
        "target_evaluation_stages": ["before", "after_last_epoch"],
        "weights_saved": False, "weights_save_requested": args.save_weights,
        "torch_version": torch.__version__, "transformers_version": transformers.__version__,
        "script_sha256": sha256(Path(__file__)),
        "training_and_generation_helper_sha256": sha256(ROOT / "finetune_tinystories.py"),
    }
    save_json(run_dir / "settings.json", settings)
    print(f"Outputs: {run_dir.resolve()}", flush=True)
    print(f"Training on ALL {len(prepared.examples)} approved records; {settings['planned_optimizer_updates']} updates", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        prepared.directory, dtype=torch.float32, local_files_only=True, trust_remote_code=False,
    ).to(device)
    model.generation_config = GenerationConfig.from_model_config(model.config)
    settings.update(parameters=sum(p.numel() for p in model.parameters()),
                    model_class=type(model).__name__, effective_generation_config=model.generation_config.to_dict(),
                    status="generating_before")
    save_json(run_dir / "settings.json", settings)
    inputs = prepared.inputs.to(device)

    def persist_answer(phase, answers):
        save_json(run_dir / f"{phase}.json", answers)
        print(f"{phase}: answer {len(answers)}/{args.samples + 1} saved", flush=True)

    print("Generating baseline answers", flush=True)
    before = generate_answers(model, prepared.tokenizer, inputs, args,
                              on_answer=lambda answers: persist_answer("before", answers))
    save_json(run_dir / "before.json", before)
    before_text = format_answers("BEFORE FINE-TUNING", before)
    (run_dir / "answers.txt").write_text(before_text, encoding="utf-8")
    print(before_text, flush=True)
    settings["status"] = "training"
    save_json(run_dir / "settings.json", settings)

    def on_epoch(epoch, current_model, history):
        save_json(run_dir / "training.json", history)
        settings["epochs_completed"] = epoch
        save_json(run_dir / "settings.json", settings)

    train(model, prepared.examples, prepared.tokenizer.eos_token_id, device, args, on_epoch)
    model.zero_grad(set_to_none=True)
    settings["status"] = "generating_after"
    save_json(run_dir / "settings.json", settings)
    print("Generating answers after the last epoch", flush=True)
    after = generate_answers(model, prepared.tokenizer, inputs, args,
                             on_answer=lambda answers: persist_answer("after", answers))
    save_json(run_dir / "after.json", after)
    after_text = format_answers("AFTER FINE-TUNING ON ALL 100 RECORDS", after)
    (run_dir / "answers.txt").write_text(before_text + "\n\n" + after_text, encoding="utf-8")
    print(after_text, flush=True)
    save_json(run_dir / "review-template.json", {
        "note": "Assess ratio, proof, coverage of every chord and allowed premises separately. No automatic mathematical verdict is supplied.",
        "cases": [{"phase": phase, "mode": row["mode"], "seed": row["seed"],
                   "ratio_correct": None, "proof_correct": None, "all_chords_supported": None,
                   "allowed_premises_only": None, "notes": ""}
                  for phase, answers in (("before", before), ("after", after)) for row in answers],
    })
    settings["status"] = "complete"
    settings["answers_sha256"] = {"before": sha256(run_dir / "before.json"), "after": sha256(run_dir / "after.json")}
    save_json(run_dir / "settings.json", settings)
    if args.save_weights:
        try:
            model.save_pretrained(run_dir / "model", safe_serialization=True)
            prepared.tokenizer.save_pretrained(run_dir / "model")
        except Exception as exc:
            settings.update(status="complete_weights_save_failed", weights_save_error=str(exc))
            save_json(run_dir / "settings.json", settings)
            raise  # Raw answers and history are already safely on disk.
        settings["weights_saved"] = True
        save_json(run_dir / "settings.json", settings)
    print(f"Done. Read {run_dir.resolve() / 'after.json'} or answers.txt for the generated proof attempts.", flush=True)
    return run_dir


def main(argv=None):
    args = parse_args(argv)
    prepared = prepare(args)
    if args.check_only:
        print(json.dumps({"base": prepared.provenance, "training_examples": len(prepared.examples),
                          "epochs": args.epochs, "optimizer_updates": args.epochs * math.ceil(100 / args.batch_size),
                          "max_new_tokens": args.max_new_tokens, "model_executed": False}, indent=2))
        return
    run(args, prepared)


if __name__ == "__main__":
    main()

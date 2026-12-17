#!/usr/bin/env python3
"""Fine-tune a base model on geometry answers, then compare blind generations.

Requires Python 3.10+, PyTorch 2.6+, and Transformers 4.57.x.
Keep the geometry JSONL next to this file, or supply --dataset.
"""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import torch
import transformers
from torch.nn.utils.rnn import pad_sequence
from torch.utils.data import DataLoader
from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed

BASE_MODEL = "roneneldan/TinyStories-33M"
BASE_REVISION = "2ad0a164221b7c4d21cac7c46aec74f6f98dbfc8"
DEFAULT_DATA = Path(__file__).with_name("tinystories-geometry-pilot.en.jsonl")

TEST_QUESTION = (
    "Let AB be any chord of a parabola. Let P be the point on the arc from A "
    "to B where the tangent is parallel to AB. Find the ratio of the area "
    "between the arc and chord AB to the area of triangle ABP. "
    "Prove your answer for every chord AB."
)
IGNORE = -100


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--model", default=BASE_MODEL, help="HF model ID or local model folder")
    parser.add_argument("--revision", help="HF commit. The official default model is pinned.")
    parser.add_argument("--run-dir", type=Path, help="New directory for the raw run files")
    parser.add_argument("--cache-dir", type=Path, help="Optional Hugging Face model cache")
    parser.add_argument("--device", choices=("auto", "cpu", "mps", "cuda"), default="auto")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--samples", type=int, default=4,
                        help="Sampled generations per phase in addition to one greedy generation")
    parser.add_argument("--save-weights", action="store_true")
    parser.add_argument("--validation-suite", type=Path,
                        help="Held-out prerequisite JSONL; never added to training")
    parser.add_argument("--validation-max-new-tokens", type=int, default=128)
    parser.add_argument("--checkpoint-epochs", type=int, nargs="+", default=[],
                        help="Save weights and evaluate prerequisites after these epochs")
    parser.add_argument("--select-best-checkpoint", action="store_true",
                        help="Generate after.json from the checkpoint with lowest validation loss")
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.max_new_tokens) < 1:
        parser.error("epochs, batch size, and max new tokens must be positive")
    if args.samples < 0 or args.seed < 0 or args.learning_rate <= 0:
        parser.error("Samples and seed must be nonnegative and learning rate must be positive")
    if args.validation_max_new_tokens < 1:
        parser.error("Validation generation length must be positive")
    if any(epoch < 1 or epoch > args.epochs for epoch in args.checkpoint_epochs):
        parser.error("Checkpoint epochs must be between 1 and --epochs")
    if args.select_best_checkpoint and (not args.validation_suite or not args.checkpoint_epochs):
        parser.error("Selecting a checkpoint requires a validation suite and checkpoint epochs")
    return args


def choose_device(name):
    if name != "auto":
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def format_prompt(question):
    return f"Question: {question}\nAnswer:"


def encode_training_rows(source, tokenizer, context_length):
    examples = []
    for line_no, line in enumerate(source.splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        question, answer = row["prompt"].strip(), row["completion"].strip()
        if not question or not answer or question == TEST_QUESTION:
            raise ValueError(f"Invalid training example at line {line_no}")
        prefix = tokenizer.encode(format_prompt(question), add_special_tokens=False)
        completion = tokenizer.encode(" " + answer, add_special_tokens=False)
        completion.append(tokenizer.eos_token_id)
        if len(prefix) + len(completion) > context_length:
            raise ValueError(f"Training example {line_no} exceeds the model context")
        examples.append((
            torch.tensor(prefix + completion, dtype=torch.long),
            torch.tensor([IGNORE] * len(prefix) + completion, dtype=torch.long),
        ))
    if not examples:
        raise ValueError("The training dataset is empty")
    return examples


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


@torch.inference_mode()
def generate_answers(model, tokenizer, inputs, args, on_answer=None):
    model.eval()
    answers = []
    prefix_length = inputs["input_ids"].shape[1]
    for index in range(args.samples + 1):
        seed = args.seed + index
        set_seed(seed)
        sampling = {"temperature": 0.7, "top_p": 0.9} if index else {}
        output = model.generate(
            **inputs,
            do_sample=index != 0,
            max_new_tokens=args.max_new_tokens,
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.eos_token_id,
            **sampling,
        )
        new_ids = output[0, prefix_length:].tolist()
        answers.append({
            "mode": "sample" if index else "greedy",
            "seed": seed,
            "token_count": len(new_ids),
            "ended_with_eos": bool(new_ids and new_ids[-1] == tokenizer.eos_token_id),
            "answer": tokenizer.decode(new_ids, skip_special_tokens=True).strip(),
        })
        if on_answer is not None:
            on_answer(answers)
    return answers


def train(model, examples, pad_id, device, args, on_epoch=None):
    def collate(batch):
        ids, labels = zip(*batch)
        labels = pad_sequence(labels, batch_first=True, padding_value=IGNORE)
        lengths = torch.tensor([len(row) for row in ids])
        mask = torch.arange(labels.size(1)).unsqueeze(0) < lengths.unsqueeze(1)
        return {
            "input_ids": pad_sequence(ids, batch_first=True, padding_value=pad_id),
            "attention_mask": mask.long(),
            "labels": labels,
        }

    set_seed(args.seed)
    loader = DataLoader(
        examples, batch_size=args.batch_size, shuffle=True, collate_fn=collate,
        generator=torch.Generator().manual_seed(args.seed),
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, foreach=False)
    model.train()
    history = []
    for epoch in range(1, args.epochs + 1):
        model.train()
        loss_sum, token_count = 0.0, 0
        for batch in loader:
            answer_tokens = batch["labels"].ne(IGNORE).sum().item()
            batch = {key: value.to(device) for key, value in batch.items()}
            optimizer.zero_grad(set_to_none=True)
            loss = model(**batch, use_cache=False).loss
            loss_value = loss.item()
            if not torch.isfinite(loss).item():
                raise RuntimeError(f"Non-finite training loss at epoch {epoch}")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            loss_sum += loss_value * answer_tokens
            token_count += answer_tokens
        mean_loss = loss_sum / token_count
        history.append({"epoch": epoch, "train_loss": mean_loss})
        print(f"Epoch {epoch}/{args.epochs} | completion loss {mean_loss:.4f}", flush=True)
        if on_epoch is not None:
            on_epoch(epoch, model, history)
    return history


def main():
    args = parse_args()
    revision = args.revision or (BASE_REVISION if args.model == BASE_MODEL else None)
    device = choose_device(args.device)
    source = args.dataset.read_bytes()
    options = dict(revision=revision, cache_dir=args.cache_dir, trust_remote_code=False)
    print(f"Loading {args.model} on {device}", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, **options)
    model = AutoModelForCausalLM.from_pretrained(args.model, **options).to(device)
    if tokenizer.eos_token_id is None:
        raise ValueError("The tokenizer must define an end-of-text token")
    context_length = model.config.max_position_embeddings
    examples = encode_training_rows(source, tokenizer, context_length)
    evaluation_rows = None
    if args.validation_suite:
        from pilot_validation import load_suite
        training_rows = [json.loads(line) for line in source.splitlines() if line.strip()]
        evaluation_rows = load_suite(args.validation_suite, training_rows, TEST_QUESTION)
    prompt = format_prompt(TEST_QUESTION)
    inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(device)
    if inputs["input_ids"].shape[1] + args.max_new_tokens > context_length:
        raise ValueError("The test prompt and the requested output exceed the model context")

    run_dir = args.run_dir or Path("tinystories-pilot-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_dir.mkdir(parents=True, exist_ok=False)
    settings = {
        "model": args.model,
        "revision": getattr(model.config, "_commit_hash", None) or revision,
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "dataset": str(args.dataset),
        "dataset_sha256": hashlib.sha256(source).hexdigest(),
        "training_examples": len(examples),
        "device": str(device),
        "torch_version": torch.__version__,
        "transformers_version": transformers.__version__,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.learning_rate,
        "seed": args.seed,
        "max_new_tokens": args.max_new_tokens,
        "sample_count": args.samples,
        "temperature": 0.7,
        "top_p": 0.9,
        "test_prompt": prompt,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "checkpoint_epochs": sorted(set(args.checkpoint_epochs)),
        "validation_suite": str(args.validation_suite) if args.validation_suite else None,
        "validation_sha256": hashlib.sha256(args.validation_suite.read_bytes()).hexdigest() if args.validation_suite else None,
        "validation_max_new_tokens": args.validation_max_new_tokens,
        "select_best_checkpoint": args.select_best_checkpoint,
        "checkpoint_format": "weights and tokenizer only; no optimizer state for exact resumption",
    }
    save_json(run_dir / "settings.json", settings)

    print("Generating answers before fine-tuning", flush=True)
    save_json(run_dir / "before.json", generate_answers(model, tokenizer, inputs, args))

    comparisons = []

    def evaluate_epoch(epoch, current_model):
        from pilot_validation import evaluate_prerequisites
        print(f"Evaluating prerequisites at epoch {epoch}", flush=True)
        report = evaluate_prerequisites(
            current_model, tokenizer, evaluation_rows, format_prompt, args.validation_max_new_tokens,
        )
        report["epoch"] = epoch
        save_json(run_dir / f"validation-epoch-{epoch:02d}.json", report)
        comparisons.append({"epoch": epoch, **report["summary"]})
        save_json(run_dir / "comparison.json", comparisons)
        print(json.dumps({"epoch": epoch, **report["summary"]}), flush=True)

    def on_epoch(epoch, current_model, current_history):
        save_json(run_dir / "training.json", current_history)
        if epoch not in args.checkpoint_epochs:
            return
        checkpoint = run_dir / f"checkpoint-epoch-{epoch:02d}"
        current_model.save_pretrained(checkpoint, safe_serialization=True)
        tokenizer.save_pretrained(checkpoint)
        if evaluation_rows is not None:
            evaluate_epoch(epoch, current_model)

    if evaluation_rows is not None:
        evaluate_epoch(0, model)
    history = train(model, examples, tokenizer.eos_token_id, device, args, on_epoch=on_epoch)
    save_json(run_dir / "training.json", history)

    settings["after_generation_epoch"] = args.epochs
    if args.select_best_checkpoint:
        candidates = [row for row in comparisons if row["epoch"] in args.checkpoint_epochs]
        best = min(candidates, key=lambda row: (row["validation"]["completion_loss"], row["epoch"]))
        best_path = run_dir / f"checkpoint-epoch-{best['epoch']:02d}"
        model = AutoModelForCausalLM.from_pretrained(best_path, trust_remote_code=False).to(device)
        settings["after_generation_epoch"] = best["epoch"]
        settings["selection_metric"] = "minimum token-weighted held-out prerequisite completion loss; not target answer quality"
        save_json(run_dir / "selection.json", {
            "epoch": best["epoch"], "checkpoint": str(best_path),
            "validation_completion_loss": best["validation"]["completion_loss"],
            "metric": settings["selection_metric"],
            "target_answers_used_for_selection": False,
        })
        print(f"Selected epoch {best['epoch']} by prerequisite validation loss", flush=True)
    save_json(run_dir / "settings.json", settings)
    print("Generating answers after fine-tuning", flush=True)
    save_json(run_dir / "after.json", generate_answers(model, tokenizer, inputs, args))

    if args.save_weights:
        model.save_pretrained(run_dir / "model", safe_serialization=True)
        tokenizer.save_pretrained(run_dir / "model")
    print(f"Run files: {run_dir.resolve()}", flush=True)


if __name__ == "__main__":
    main()

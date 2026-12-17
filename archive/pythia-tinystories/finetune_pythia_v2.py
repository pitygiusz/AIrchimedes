#!/usr/bin/env python3
"""Train pinned Pythia on corpus v2. Test split and quadrature are not evaluated."""
import argparse
import fcntl
import json
import math
import shutil
from datetime import datetime
from pathlib import Path

import torch
import transformers
from torch.nn.utils.rnn import pad_sequence
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer, GenerationConfig, set_seed

from finetune_pythia import ROOT, resolve_base, sha256
from finetune_tinystories import choose_device, encode_training_rows
from v2_checkpoint import atomic_json, latest_checkpoint, restore_checkpoint, save_checkpoint


def corpus_data(directory):
    directory = Path(directory).resolve()
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest["version"] != "2.0" or manifest["model_input_fields"] != ["prompt", "completion"]:
        raise ValueError("Unsupported corpus manifest")
    if manifest["intended_training_split"] != "train.jsonl":
        raise ValueError("Only train.jsonl may be optimized")
    rows = {}
    seen_ids, seen_prompts, seen_families = set(), set(), {}
    for split, expected in (("train", 5000), ("validation", 500), ("test", 500)):
        path = directory / f"{split}.jsonl"
        if sha256(path) != manifest["files"][path.name]["sha256"]:
            raise ValueError(f"Corpus hash mismatch: {path}")
        values = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        if len(values) != expected or manifest["files"][path.name]["records"] != expected:
            raise ValueError(f"Wrong count in {split}")
        for row in values:
            question = " ".join(row["prompt"].casefold().split())
            family = row["family_id"]
            if row["split"] != split or row["id"] in seen_ids or question in seen_prompts:
                raise ValueError("Duplicate or misplaced corpus record")
            if family in seen_families and seen_families[family] != split:
                raise ValueError("A task family crosses splits")
            seen_ids.add(row["id"])
            seen_prompts.add(question)
            seen_families[family] = split
        if split != "test":
            rows[split] = values
    return rows, sha256(manifest_path)


def collate(examples, pad, device):
    ids, labels = zip(*examples)
    padded = pad_sequence(ids, batch_first=True, padding_value=pad)
    lengths = torch.tensor([len(row) for row in ids])
    mask = torch.arange(padded.shape[1]).unsqueeze(0) < lengths.unsqueeze(1)
    return {"input_ids": padded.to(device), "attention_mask": mask.long().to(device),
            "labels": pad_sequence(labels, batch_first=True, padding_value=-100).to(device)}


@torch.inference_mode()
def validation_loss(model, examples, pad, device, batch_size):
    model.eval()
    total, tokens = 0.0, 0
    for offset in range(0, len(examples), batch_size):
        batch = collate(examples[offset:offset+batch_size], pad, device)
        count = batch["labels"].ne(-100).sum().item()
        loss = model(**batch, use_cache=False).loss.item()
        if not math.isfinite(loss):
            raise RuntimeError("Non-finite validation loss")
        total += loss*count
        tokens += count
    return total/tokens


def required_checkpoint_space(model):
    weights = sum(value.numel()*value.element_size() for value in model.state_dict().values())
    moments = 2*sum(value.numel()*value.element_size() for value in model.parameters())
    return 2*(weights+moments) + 512*1024**2


def optimizer_update(model, optimizer, group, pad, device, microbatch):
    count = sum(labels.ne(-100).sum().item() for _, labels in group)
    optimizer.zero_grad(set_to_none=True)
    group_loss = 0.0
    for offset in range(0, len(group), microbatch):
        batch = collate(group[offset:offset+microbatch], pad, device)
        weight = batch["labels"].ne(-100).sum().item()/count
        loss = model(**batch, use_cache=False).loss
        if not torch.isfinite(loss).item():
            raise RuntimeError("Non-finite training loss")
        (loss*weight).backward()
        group_loss += loss.item()*weight
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    optimizer.step()
    return group_loss, count


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, default=ROOT/"corpus-v2")
    parser.add_argument("--model-cache", type=Path, default=ROOT/".model-cache/pythia-410m")
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--resume", type=Path, help="Existing run directory; restore latest complete checkpoint")
    parser.add_argument("--checkpoint-dir", type=Path, help="Optional storage root on another disk")
    parser.add_argument("--no-checkpoints", action="store_true", help="No restart protection or trained weights on disk")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--check-only", action="store_true", help="Verify manifest, base and token lengths without executing model")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=1, help="Microbatch size")
    parser.add_argument("--gradient-accumulation", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=2e-5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--save-every", type=int, default=250, help="Optimizer updates between restart checkpoints")
    parser.add_argument("--log-every", type=int, default=25)
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "mps", "cuda"))
    args = parser.parse_args(argv)
    if min(args.epochs, args.batch_size, args.gradient_accumulation, args.save_every, args.log_every) < 1:
        parser.error("Counts must be positive")
    if args.seed < 0 or not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("Invalid seed or learning rate")
    if args.resume and (args.run_dir or args.no_checkpoints or args.checkpoint_dir):
        parser.error("--resume uses storage and settings from the existing run")
    return args


def main(argv=None):
    args = parse_args(argv)
    run_dir = args.resume.resolve() if args.resume else args.run_dir or ROOT/("pythia-v2-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    previous = json.loads((run_dir/"settings.json").read_text()) if args.resume else None
    if previous:
        if previous["runner_sha256"] != sha256(Path(__file__)) or previous["transformers_version"] != transformers.__version__:
            raise ValueError("Resume requires the same trainer source and Transformers version")
        for key, value in previous["training"].items():
            setattr(args, key, value)
        args.corpus_dir = Path(previous["corpus_dir"])
        args.model_cache = Path(previous["model_cache"])
        args.device = previous["device"]
    rows, corpus_hash = corpus_data(args.corpus_dir)
    if previous and corpus_hash != previous["manifest_sha256"]:
        raise ValueError("Cannot resume on changed corpus")
    base, provenance = resolve_base(args)
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    config = AutoConfig.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    examples = {split: encode_training_rows("\n".join(json.dumps({"prompt": row["prompt"], "completion": row["completion"]}) for row in values),
                                            tokenizer, config.max_position_embeddings) for split, values in rows.items()}
    if args.check_only:
        print(json.dumps({"train": len(examples["train"]), "validation": len(examples["validation"]),
                          "test_used_for_optimization_or_model_evaluation": False,
                          "effective_batch": args.batch_size*args.gradient_accumulation,
                          "epochs": args.epochs, "model_executed": False}, indent=2))
        return
    if not args.resume:
        run_dir.mkdir(parents=True, exist_ok=False)
    with (run_dir/".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        checkpoint_root = Path(previous["checkpoint_root"]) if previous else (args.checkpoint_dir/run_dir.name if args.checkpoint_dir else run_dir/"checkpoints").resolve()
        checkpoint_root.mkdir(parents=True, exist_ok=True)
        if not args.resume and any(checkpoint_root.iterdir()):
            raise FileExistsError(f"Checkpoint directory is not empty: {checkpoint_root}")
        device = choose_device(args.device)
        # CPU config instantiation is not a training step; resume overwrites every tensor.
        if args.resume:
            checkpoint = latest_checkpoint(checkpoint_root)
            model = AutoModelForCausalLM.from_config(AutoConfig.from_pretrained(checkpoint), trust_remote_code=False).float().to(device)
        else:
            model = AutoModelForCausalLM.from_pretrained(base, dtype=torch.float32, local_files_only=True, trust_remote_code=False).to(device)
        model.generation_config = GenerationConfig.from_model_config(model.config)
        needed = required_checkpoint_space(model) if not args.no_checkpoints else 2*1024**3
        if args.resume:
            # One complete checkpoint already occupies disk; only its replacement
            # and the safety reserve need additional free space.
            needed -= sum(p.stat().st_size for p in checkpoint.rglob("*") if p.is_file())
        free = shutil.disk_usage(checkpoint_root).free
        if free < needed:
            raise OSError(f"Not enough free disk space BEFORE training: need about {needed/1024**3:.1f} GiB, available {free/1024**3:.1f} GiB. Free space or use --checkpoint-dir on another disk.")
        training = {key: getattr(args, key) for key in ("epochs","batch_size","gradient_accumulation","learning_rate","seed","save_every","log_every")}
        settings = previous or {"corpus_dir": str(args.corpus_dir.resolve()), "manifest_sha256": corpus_hash,
            "model_cache": str(base), "base": provenance, "training": training, "device": str(device),
            "checkpoint_root": str(checkpoint_root), "dtype": "float32", "torch_version": torch.__version__,
            "transformers_version": transformers.__version__, "train_count": 5000, "validation_count": 500,
            "test_evaluated": False, "quadrature_evaluated": False,
            "validation_metric": "token-weighted teacher-forced completion loss, NOT mathematical accuracy",
            "status": "training", "runner_sha256": sha256(Path(__file__))}
        atomic_json(run_dir/"settings.json", settings)
        optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, foreach=False)
        set_seed(args.seed)
        progress = {"epoch": 0, "cursor": 0, "step": 0, "loss_sum": 0.0, "tokens": 0, "history": []}
        if args.resume:
            progress = restore_checkpoint(checkpoint, model, optimizer)
            atomic_json(run_dir/"training.json", progress["history"])
        effective = args.batch_size*args.gradient_accumulation
        print(f"Run: {run_dir}; effective batch {effective}; resume step {progress['step']}", flush=True)
        while progress["epoch"] < args.epochs:
            epoch = progress["epoch"]
            order = torch.randperm(len(examples["train"]), generator=torch.Generator().manual_seed(args.seed+epoch)).tolist()
            model.train()
            while progress["cursor"] < len(order):
                group = [examples["train"][i] for i in order[progress["cursor"]:progress["cursor"]+effective]]
                group_loss, count = optimizer_update(model, optimizer, group, tokenizer.eos_token_id, device, args.batch_size)
                progress["cursor"] += len(group)
                progress["step"] += 1
                progress["loss_sum"] += group_loss*count
                progress["tokens"] += count
                if progress["step"] % args.log_every == 0:
                    print(f"epoch {epoch+1}/{args.epochs} | rows {progress['cursor']}/5000 | step {progress['step']} | loss {group_loss:.4f}", flush=True)
                end = progress["cursor"] == len(order)
                if end:
                    optimizer.zero_grad(set_to_none=True)
                    print("Measuring validation loss (no optimizer updates)", flush=True)
                    val = validation_loss(model, examples["validation"], tokenizer.eos_token_id, device, args.batch_size)
                    entry = {"epoch": epoch+1, "step": progress["step"], "train_loss": progress["loss_sum"]/progress["tokens"], "validation_loss": val}
                    progress["history"].append(entry)
                    atomic_json(run_dir/"training.json", progress["history"])
                    print(json.dumps(entry), flush=True)
                    progress.update(epoch=epoch+1, cursor=0, loss_sum=0.0, tokens=0)
                if not args.no_checkpoints and (end or progress["step"] % args.save_every == 0):
                    optimizer.zero_grad(set_to_none=True)
                    print(f"Saving restart checkpoint at step {progress['step']}", flush=True)
                    save_checkpoint(checkpoint_root, model, tokenizer, optimizer, progress)
                atomic_json(run_dir/"progress.json", {key: value for key, value in progress.items() if key != "history"})
                if end:
                    break
        settings["status"] = "complete"
        settings["completed_updates"] = progress["step"]
        atomic_json(run_dir/"settings.json", settings)
        print("Training complete. Validation loss is not a proof-correctness score. Test and quadrature were not evaluated.", flush=True)


if __name__ == "__main__":
    main()

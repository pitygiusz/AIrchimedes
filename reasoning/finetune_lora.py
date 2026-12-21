#!/usr/bin/env python3
"""LoRA fine-tuning of a Qwen3 model on the training split of geometry corpus v2.

  prepare  (Mac) check corpora v2 and v3 against their manifests, scan them for leaks, and
           write finetune/data/{train,validation}.jsonl with only prompt and completion:
           train = all of v3 train + 1500 v2 train records drawn per family in proportion;
           validation = all of v3 and v2 validation
  train    (GPU) LoRA on finetune/data/train.jsonl; validation loss without gradients
  merge    (GPU) fold the adapter into the base weights, so run_gpu.py measures the
           tuned model with the unchanged protocol

Only `prompt` and `completion` of the train splits reach the optimizer. Validation gives a
loss and nothing else. The test split, the diagnostic tasks, the protocol questions and the
reference proof are never model input; they are only read by `prepare` to check for overlap.

Each example is the Qwen3 chat turn of a non-thinking answer:
  <|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n{completion}<|im_end|>
The loss covers only `{completion}<|im_end|>`. The empty thinking block is input, never a
target, so the model is not taught to skip its reasoning. Whether it still reasons after
training must be checked (`run_gpu.py check` on the merged model) before any measurement.
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CORPUS = ROOT / "archive" / "pythia-tinystories" / "corpus-v2"
CORPUS_V3 = HERE / "corpus-v3"
CORPUS_V4 = HERE / "corpus-v4"
CORPUS_V5 = HERE / "corpus-v5"
CORPUS_V6 = HERE / "corpus-v6"
DATA = HERE / "finetune" / "data"
RUNS = HERE / "finetune"
RESULTS = HERE / "results-gpu"
MODELS = Path(os.environ.get("AIRCHIMEDES_MODELS", "/workspace/models"))
COUNTS = {"v2": {"train": 5000, "validation": 500}, "v3": {"train": 810, "validation": 100},
          "v4": {"train": 540, "validation": 100}, "v5": {"train": 594, "validation": 100},
          "v6": {"train": 516, "validation": 100}}
V2_SAMPLE = 1500
# Test material (AGENTS.md): result, 1/4 rule, 1/8 step, segment area. Case-insensitive.
FORBIDDEN = ["4/3", "four thirds", "four-thirds", "1/4", "one quarter", "one fourth", "a quarter of",
             "1/8", "one eighth", "one-eighth", "parabolic segment", "segment of a parabola",
             "segment of the parabola", "quadrature", "archimedes"]
THINK = "<think>\n\n</think>\n\n"
END = "<|im_end|>"
TOKENIZER_FILES = ["tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt",
                   "special_tokens_map.json", "added_tokens.json", "chat_template.jinja"]
DEFAULTS = {"epochs": 2, "lr": 1e-4, "micro_batch": 8, "accumulation": 2, "warmup": 0.03,
            "rank": 16, "alpha": 32, "dropout": 0.05, "max_tokens": 1024, "seed": 42,
            "targets": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def norm(text):
    return re.sub(r"\s+", " ", text.lower()).strip()


# ---------- prepare (Mac) ----------

def held_out_texts(root):
    """Texts that must never appear in training: protocol questions and diagnostic tasks."""
    proto = json.loads((root / "reasoning" / "protocol.json").read_text())
    texts = [v["question"] for v in proto["variants"].values()]
    texts += [r["question"] for r in read_jsonl(root / "reasoning" / "diagnostic" / "tasks.jsonl")]
    return texts


def leaks(rows, held_out):
    """Forbidden terms in prompt or completion, and held-out sentences contained in them."""
    sentences = {norm(s) for t in held_out for s in re.split(r"(?<=[.?!])\s+|\n+", t) if len(norm(s)) >= 40}
    found = []
    for r in rows:
        text = norm(r["prompt"] + " " + r["completion"])
        found += [(r["id"], term) for term in FORBIDDEN if term in text]
        found += [(r["id"], s[:60]) for s in sentences if s in text]
    return found


def checked_rows(corpus, version, split, held_out):
    """Records of one split, after manifest, split, uniqueness and leak checks."""
    manifest = json.loads((corpus / "manifest.json").read_text())
    if manifest.get("model_input_fields") != ["prompt", "completion"]:
        sys.exit(f"{corpus}: the manifest no longer limits model input to prompt and completion.")
    src, count = corpus / f"{split}.jsonl", COUNTS[version][split]
    if sha256(src) != manifest["files"][src.name]["sha256"]:
        sys.exit(f"{src} does not match the manifest.")
    rows = read_jsonl(src)
    if len(rows) != count or len({r["id"] for r in rows}) != count:
        sys.exit(f"{src}: expected {count} records with unique ids.")
    if any(r["split"] != split or not r["id"].startswith(f"{version}-{split}-") for r in rows):
        sys.exit(f"{src} holds a record of another split or corpus.")
    found = leaks(rows, held_out)
    if found:
        sys.exit(f"{src}: leak check failed, e.g. {found[:5]}")
    return rows, {"manifest_sha256": sha256(corpus / "manifest.json"), f"{split}_sha256": sha256(src)}


def stratified(rows, k, seed):
    """k records, each family in proportion to its size (largest remainder), drawn with a fixed seed."""
    families = {}
    for r in sorted(rows, key=lambda r: r["id"]):
        families.setdefault(r["family_id"], []).append(r)
    exact = {f: len(v) * k / len(rows) for f, v in families.items()}
    quota = {f: int(x) for f, x in exact.items()}
    for f in sorted(exact, key=lambda f: (quota[f] - exact[f], f))[:k - sum(quota.values())]:
        quota[f] += 1
    rng = random.Random(seed)
    chosen = [r for f in sorted(families) for r in rng.sample(families[f], quota[f])]
    return sorted(chosen, key=lambda r: r["id"]), quota


def where(path):
    path = path.resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def prepare(args):
    held_out = held_out_texts(ROOT)
    fields = ["id", "prompt", "completion"]
    v3_train, v3_meta = checked_rows(args.v3, "v3", "train", held_out)
    v3_val, meta = checked_rows(args.v3, "v3", "validation", held_out)
    v3_meta.update(meta)
    v2_train, v2_meta = checked_rows(args.v2, "v2", "train", held_out)
    v2_val, meta = checked_rows(args.v2, "v2", "validation", held_out)
    v2_meta.update(meta)
    sample, quota = stratified(v2_train, args.v2_sample, args.seed)
    splits = {"train": v3_train + sample, "validation": v3_val + v2_val}
    record = {"fields": fields, "model_input": ["prompt", "completion"], "forbidden_terms": FORBIDDEN,
              "sources": {"v3": {"corpus": where(args.v3), **v3_meta, "train_used": len(v3_train),
                                 "validation_used": len(v3_val)},
                          "v2": {"corpus": where(args.v2), **v2_meta, "train_used": len(sample),
                                 "validation_used": len(v2_val), "sample_seed": args.seed,
                                 "train_per_family": quota,
                                 "train_ids_sha256": hashlib.sha256("\n".join(r["id"] for r in sample)
                                                                    .encode()).hexdigest()}},
              "files": {}}
    args.out.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        out = args.out / f"{split}.jsonl"
        out.write_text("".join(json.dumps({k: r[k] for k in fields}, ensure_ascii=False) + "\n" for r in rows))
        record["files"][out.name] = {"records": len(rows), "sha256": sha256(out)}
    write_json(args.out / "data.json", record)
    print(f"Wrote {len(splits['train'])} training records ({len(v3_train)} v3 + {len(sample)} v2) and "
          f"{len(splits['validation'])} validation records to {args.out}")


def load_data(data, split):
    record = json.loads((data / "data.json").read_text())
    path = data / f"{split}.jsonl"
    meta = record["files"][path.name]
    if sha256(path) != meta["sha256"]:
        sys.exit(f"{path} does not match data.json: run `prepare` again.")
    rows = read_jsonl(path)
    allowed = ({"id", "prompt", "completion"}, {"id", "prompt", "reasoning", "completion"})
    if len(rows) != meta["records"] or any(set(r) not in allowed for r in rows):
        sys.exit(f"{path} has unexpected records.")
    return rows, meta["sha256"]


# ---------- tokenization ----------

def encode(tokenizer, prompt, completion, reasoning=None):
    """input ids and labels.

    Without reasoning: an empty thinking block as input; only the completion and <|im_end|> are targets.
    With reasoning (a trace written by the model): the thinking block, completion and <|im_end|> are targets.
    """
    head = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], add_generation_prompt=True,
                                         tokenize=True, return_dict=False, enable_thinking=True)
    if reasoning is None:
        think = tokenizer.encode(THINK, add_special_tokens=False)
        answer = tokenizer.encode(completion + END, add_special_tokens=False)
        return list(head) + think + answer, [-100] * (len(head) + len(think)) + answer
    target = tokenizer.encode(f"<think>\n{reasoning}\n</think>\n\n{completion}{END}", add_special_tokens=False)
    return list(head) + target, [-100] * len(head) + target


def example(tokenizer, row):
    return encode(tokenizer, row["prompt"], row["completion"], row.get("reasoning"))


def check_encoding(tokenizer, prompt, completion, reasoning=None):
    """The pieces must tokenize exactly as the model's own chat template renders the turn."""
    ids, _ = encode(tokenizer, prompt, completion, reasoning)
    turn = {"role": "assistant", "content": completion}
    if reasoning is not None:
        turn["reasoning_content"] = reasoning
    full = tokenizer.apply_chat_template([{"role": "user", "content": prompt}, turn], tokenize=True,
                                         return_dict=False)
    if list(full[:len(ids)]) != ids or tokenizer.decode(full[len(ids):]).strip():
        sys.exit("Training tokens differ from the chat template of this tokenizer.")


def batches(examples, size, generator):
    import torch
    order = torch.randperm(len(examples), generator=generator).tolist()
    return [[examples[i] for i in order[k:k + size]] for k in range(0, len(order), size)]


def collate(batch, pad):
    import torch
    width = max(len(ids) for ids, _ in batch)
    ids = torch.full((len(batch), width), pad)
    labels = torch.full((len(batch), width), -100)
    mask = torch.zeros((len(batch), width), dtype=torch.long)
    for k, (x, y) in enumerate(batch):
        ids[k, :len(x)], labels[k, :len(y)], mask[k, :len(x)] = torch.tensor(x), torch.tensor(y), 1
    return ids, mask, labels


def batch_loss(model, batch, pad, device):
    """Summed target-token loss and the number of target tokens."""
    import torch
    ids, mask, labels = (t.to(device) for t in collate(batch, pad))
    logits = model(input_ids=ids, attention_mask=mask).logits[:, :-1]
    target = labels[:, 1:]
    return chunked_loss(logits, target), int((target != -100).sum())


def _chunk_ce(logits, target):
    return torch_ce(logits.float().reshape(-1, logits.size(-1)), target.reshape(-1))


def torch_ce(logits, target):
    import torch
    return torch.nn.functional.cross_entropy(logits, target, ignore_index=-100, reduction="sum")


def chunked_loss(logits, target, chunk=1024):
    """Summed cross-entropy in float32, computed over position chunks.

    Round 4 (2026-12-20): one float32 copy of the logits of a 7500-token trace is about 4.2 GiB and ran
    an A40 out of memory. Each chunk is upcast inside a checkpoint, so only the model's own logits stay in
    memory and the float32 chunk is recomputed in the backward pass. Same loss up to float summation order.
    """
    import torch
    from torch.utils.checkpoint import checkpoint
    total = 0.0
    for s in range(0, logits.size(1), chunk):
        part, tgt = logits[:, s:s + chunk], target[:, s:s + chunk]
        if not bool((tgt != -100).any()):
            continue
        if torch.is_grad_enabled() and part.requires_grad:
            total = total + checkpoint(_chunk_ce, part, tgt, use_reentrant=False)
        else:
            total = total + _chunk_ce(part, tgt)
    if not torch.is_tensor(total):
        total = logits.sum() * 0.0
    return total


def validation_loss(model, examples, size, pad, device):
    import torch
    model.eval()
    total, count = 0.0, 0
    with torch.no_grad():
        for k in range(0, len(examples), size):
            loss, n = batch_loss(model, examples[k:k + size], pad, device)
            total, count = total + loss.item(), count + n
    model.train()
    return total / count


# ---------- train (GPU) ----------

def run_name(args):
    tag = f"-{args.tag}" if getattr(args, "tag", None) else ""
    return f"{args.model.split('/')[-1]}-lora{tag}-seed{args.seed}"


def base_model(name):
    path = MODELS / name.split("/")[-1]
    if not (path / "complete.json").exists():
        sys.exit(f"Base model not downloaded: run `run_gpu.py download {name}` first.")
    return path, json.loads((path / "complete.json").read_text())["revision"]


def remeasured(name, results):
    """The protocol re-measures the selected model with --seed 3 before any training."""
    run = results / f"{name.split('/')[-1]}-seed3"
    rows = read_jsonl(run / "premises.jsonl") if (run / "premises.jsonl").exists() else []
    return run if len(rows) >= 50 else None


def train(args):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    stem = run_name(args)
    out, weights = args.runs / stem, MODELS / f"{stem}-adapter"
    if (out / "settings.json").exists():
        sys.exit(f"{out} exists. Use another --seed; finished runs are never overwritten.")
    seed3 = remeasured(args.model, args.results)
    if seed3 is None and not args.skip_remeasure_check:
        sys.exit("No --seed 3 re-measurement with 50 premises answers in results-gpu. Run it first "
                 "(protocol), or pass --skip-remeasure-check for a technical rehearsal.")
    path, revision = base_model(args.model)
    train_rows, train_sha = load_data(args.data, "train")
    val_rows, val_sha = load_data(args.data, "validation")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(path)
    check_encoding(tokenizer, train_rows[0]["prompt"], train_rows[0]["completion"], train_rows[0].get("reasoning"))
    train_ex = [example(tokenizer, r) for r in train_rows]
    val_ex = [example(tokenizer, r) for r in val_rows]
    traces = "reasoning" in train_rows[0]
    longest = max(len(x) for x, _ in train_ex + val_ex)
    if longest > args.max_tokens:
        sys.exit(f"An example has {longest} tokens, above --max-tokens {args.max_tokens}.")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16 if device == "cuda" else torch.float32)
    model.to(device)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.rank, lora_alpha=args.alpha, lora_dropout=args.dropout,
                                             target_modules=args.targets, task_type="CAUSAL_LM"))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    steps = args.epochs * math.ceil(math.ceil(len(train_ex) / args.micro_batch) / args.accumulation)
    warmup = max(1, round(args.warmup * steps))
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: (s + 1) / warmup if s < warmup else max(0.0, (steps - s) / (steps - warmup)))

    settings = {
        "model": args.model, "revision": revision, "script_sha256": sha256(Path(__file__)),
        "data": {"train_sha256": train_sha, "validation_sha256": val_sha, "train_records": len(train_ex),
                 "validation_records": len(val_ex), "longest_tokens": longest,
                 "target_tokens": sum(sum(t != -100 for t in y) for _, y in train_ex)},
        "format": ("chat turn with the model's own reasoning; loss on thinking block, completion and <|im_end|>"
                   if traces else "chat turn, empty <think></think> as input, loss on completion and <|im_end|> only"),
        "data_dir": str(args.data), "tag": getattr(args, "tag", None),
        "remeasure_seed3": str(seed3) if seed3 else None,
        "skip_remeasure_check": args.skip_remeasure_check,
        "hyperparameters": {k: getattr(args, k) for k in DEFAULTS}, "optimizer_steps": steps,
        "warmup_steps": warmup, "trainable_parameters": trainable, "device": device,
        "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
        "torch": torch.__version__, "transformers": __import__("transformers").__version__,
        "peft": __import__("peft").__version__,
    }
    write_json(out / "settings.json", settings)
    history = out / "history.jsonl"
    pad = tokenizer.pad_token_id

    def log(entry):
        print(json.dumps(entry), flush=True)
        with history.open("a") as f:
            f.write(json.dumps(entry) + "\n")

    log({"epoch": 0, "validation_loss": validation_loss(model, val_ex, args.micro_batch, pad, device)})
    generator = torch.Generator().manual_seed(args.seed)
    step, start = 0, time.time()
    model.train()
    for epoch in range(1, args.epochs + 1):
        chunks = batches(train_ex, args.micro_batch, generator)
        groups = [chunks[k:k + args.accumulation] for k in range(0, len(chunks), args.accumulation)]
        for group in groups:
            tokens = sum(sum(t != -100 for t in y[1:]) for b in group for _, y in b)
            total = 0.0
            for b in group:
                loss, _ = batch_loss(model, b, pad, device)
                (loss / tokens).backward()
                total += loss.item()
            norm_ = torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
            optimizer.step()
            scheduler.step()
            optimizer.zero_grad(set_to_none=True)
            step += 1
            if step % args.log_every == 0 or step == steps:
                log({"step": step, "epoch": epoch, "loss": total / tokens, "grad_norm": float(norm_),
                     "lr": scheduler.get_last_lr()[0], "minutes": round((time.time() - start) / 60, 2)})
        model.save_pretrained(weights / f"epoch-{epoch}")
        log({"epoch": epoch, "validation_loss": validation_loss(model, val_ex, args.micro_batch, pad, device),
             "adapter_sha256": sha256(weights / f"epoch-{epoch}" / "adapter_model.safetensors"),
             "minutes": round((time.time() - start) / 60, 2)})
    print(f"Adapters in {weights}; settings and history in {out}")


# ---------- merge (GPU) ----------

def merge(args):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM

    stem = run_name(args)
    settings = json.loads((args.runs / stem / "settings.json").read_text())
    epoch = args.epoch or settings["hyperparameters"]["epochs"]
    adapter = MODELS / f"{stem}-adapter" / f"epoch-{epoch}"
    path, revision = base_model(args.model)
    if revision != settings["revision"]:
        sys.exit("The downloaded base model is not the revision the adapter was trained on.")
    target = MODELS / (stem if epoch == settings["hyperparameters"]["epochs"] else f"{stem}-epoch{epoch}")
    if (target / "complete.json").exists():
        sys.exit(f"{target} already exists.")
    digest = sha256(adapter / "adapter_model.safetensors")
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16)
    model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
    model.save_pretrained(target, safe_serialization=True, max_shard_size="5GB")
    # Tokenizer and generation settings are copied byte for byte, never re-saved.
    for f in TOKENIZER_FILES + ["generation_config.json"]:
        if (path / f).exists():
            shutil.copy(path / f, target / f)
    record = {"repo": f"{args.model}+lora", "revision": f"{revision}+adapter-sha256:{digest}",
              "base": args.model, "base_revision": revision, "adapter": str(adapter), "epoch": epoch}
    write_json(target / "complete.json", record)
    write_json(args.runs / stem / f"merged-epoch{epoch}.json", record)
    print(f"Merged model in {target}. Measure it with: run_gpu.py run {target.name} --seed 1")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    q = sub.add_parser("prepare")
    q.add_argument("--v2", type=Path, default=CORPUS)
    q.add_argument("--v3", type=Path, default=CORPUS_V3)
    q.add_argument("--v2-sample", type=int, default=V2_SAMPLE)
    q.add_argument("--seed", type=int, default=42)
    q.add_argument("--out", type=Path, default=DATA)
    q.set_defaults(fn=prepare)
    q = sub.add_parser("train")
    q.add_argument("model", help="e.g. Qwen/Qwen3-14B")
    for k, v in DEFAULTS.items():
        if k == "targets":
            q.add_argument("--targets", nargs="+", default=v)
        else:
            q.add_argument(f"--{k.replace('_', '-')}", type=type(v), default=v)
    q.add_argument("--log-every", type=int, default=10)
    q.add_argument("--data", type=Path, default=DATA)
    q.add_argument("--runs", type=Path, default=RUNS)
    q.add_argument("--results", type=Path, default=RESULTS)
    q.add_argument("--skip-remeasure-check", action="store_true")
    q.add_argument("--tag", help="names the run, e.g. traces: <model>-lora-traces-seed42")
    q.set_defaults(fn=train)
    q = sub.add_parser("merge")
    q.add_argument("model")
    q.add_argument("--seed", type=int, default=DEFAULTS["seed"])
    q.add_argument("--epoch", type=int, help="default: the last epoch")
    q.add_argument("--tag")
    q.add_argument("--runs", type=Path, default=RUNS)
    q.set_defaults(fn=merge)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Baseline test of unmodified Qwen3 reasoning models. No training happens here.

  download  fetch pinned model files to the external disk
  speed     time a neutral question, to estimate the length of a full run
  run       ask the protocol questions; resumes an interrupted run
  sheet     write a shuffled grading sheet without model names
  summary   combine automatic checks with manual grades
"""
import argparse
import hashlib
import json
import random
import re
import statistics
import sys
import time
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "protocol.json"
DISK = Path("/Volumes/KINGSTON")
MODELS = DISK / "AIrchimedes-models"
RESULTS = HERE / "results"
POINTS = ("split", "one_eighth", "one_eighth_proved", "sum", "limit", "conclusion")
NEUTRAL = "Prove that the sum of the angles of any convex hexagon is 720 degrees, and then find the sum for a convex 20-gon."


def protocol():
    raw = PROTOCOL.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def read_rows(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def split_answer(text):
    """(reasoning, answer). An unfinished reasoning block has no answer."""
    if "</think>" in text:
        head, tail = text.split("</think>", 1)
        return head.replace("<think>", "").strip(), tail.strip()
    return ("", text.strip()) if "<think>" not in text else (text.replace("<think>", "").strip(), "")


def ratio(answer):
    """The number on the last RATIO line, or None."""
    lines = re.findall(r"RATIO\W*?[:=]\s*(.+)", answer)
    if not lines:
        return None
    s = re.sub(r"\\[dt]?frac\s*\{\s*(\d+)\s*\}\s*\{\s*(\d+)\s*\}", r"\1/\2", lines[-1])
    m = re.search(r"(\d+(?:\.\d+)?)(?:\s*[/:]\s*(\d+(?:\.\d+)?))?", s)
    if not m or (m.group(2) and float(m.group(2)) == 0):
        return None
    return Fraction(m.group(1)) / Fraction(m.group(2) or 1)


def correct(value):
    return value is not None and abs(value - Fraction(4, 3)) < Fraction(1, 1000)


def flags(answer):
    """Hints for the grader only. They never decide a grade."""
    return {
        "mentions_calculus": bool(re.search(r"\\int|integra|derivative|∫", answer, re.I)),
        "mentions_coordinates": bool(re.search(r"y\s*=\s*[a-z]?\s*x\s*(\^|²)|coordinate", answer, re.I)),
        "mentions_archimedes": "archimedes" in answer.lower(),
        "mentions_quarter_or_eighth": bool(re.search(r"1\s*/\s*[48]|\{1\}\{[48]\}|quarter|eighth", answer, re.I)),
    }


def local_model(name):
    if not DISK.is_mount():
        sys.exit("The KINGSTON disk is not connected.")
    return MODELS / name.split("/")[-1]


def download(args):
    from huggingface_hub import HfApi, snapshot_download
    target = local_model(args.model)
    pin = target / "pinned.json"
    info = HfApi().model_info(args.model, revision=json.loads(pin.read_text())["revision"] if pin.exists() else None)
    target.mkdir(parents=True, exist_ok=True)
    write_json(pin, {"repo": args.model, "revision": info.sha})
    snapshot_download(args.model, revision=info.sha, local_dir=target)
    write_json(target / "complete.json", {"repo": args.model, "revision": info.sha})
    print(f"{args.model} at {info.sha} is ready in {target}")


class Runner:
    def __init__(self, name, sampling):
        import mlx.core as mx
        from mlx_lm import load
        from mlx_lm.sample_utils import make_sampler
        path = local_model(name)
        if not (path / "complete.json").exists():
            sys.exit(f"Model not downloaded: run `download {name}` first.")
        self.revision = json.loads((path / "complete.json").read_text())["revision"]
        self.mx, self.thinking = mx, sampling["enable_thinking"]
        self.model, self.tokenizer = load(str(path))
        self.sampler = make_sampler(temp=sampling["temperature"], top_p=sampling["top_p"], top_k=sampling["top_k"])

    def ask(self, question, n, max_tokens, seed):
        """n samples as dicts. Times run from the start of the batch, so they depend on batch size."""
        from mlx_lm.generate import BatchGenerator
        ids = self.tokenizer.apply_chat_template([{"role": "user", "content": question}], add_generation_prompt=True,
                                                 tokenize=True, return_dict=False, enable_thinking=self.thinking)
        end_think = self.tokenizer.convert_tokens_to_ids("</think>")
        self.mx.random.seed(seed)
        gen = BatchGenerator(self.model, stop_tokens=[[t] for t in self.tokenizer.eos_token_ids],
                             sampler=self.sampler, completion_batch_size=n)
        start = time.time()
        uids = gen.insert([list(ids)] * n, [max_tokens] * n)
        tokens, think, done = {u: [] for u in uids}, {}, {}
        while responses := gen.next_generated():
            now = round(time.time() - start, 2)
            for x in responses:
                if x.finish_reason != "stop":
                    tokens[x.uid].append(x.token)
                    if x.token == end_think and x.uid not in think:
                        think[x.uid] = (len(tokens[x.uid]), now)
                if x.finish_reason is not None:
                    done[x.uid] = (x.finish_reason, now)
        gen.close()
        return [sample(self.tokenizer.decode(tokens[u]), len(tokens[u]), think.get(u), *done[u]) for u in uids]


def sample(text, total, think, reason, seconds):
    """think is (tokens, seconds) at </think>, or None if reasoning never ended."""
    used, at = think or (total, seconds)
    return {"reasoning_tokens": used, "answer_tokens": total - used, "tokens": total,
            "reasoning_seconds": at, "answer_seconds": round(seconds - at, 2), "seconds": seconds,
            "reasoning_finished": think is not None, "truncated": reason == "length", "text": text}


def speed(args):
    proto, _ = protocol()
    runner = Runner(args.model, proto["sampling"])
    out = runner.ask(NEUTRAL, args.batch, args.tokens, 0)
    rate = sum(x["tokens"] for x in out) / max(x["seconds"] for x in out)
    worst = sum(v["samples"] * v["max_tokens"] for v in proto["variants"].values())
    print(f"{rate:.0f} tokens/s at batch {args.batch}. Full run at the token limit: at most about {worst / rate / 3600:.1f} h.")
    print("Memory peak: %.1f GB" % (runner.mx.get_peak_memory() / 1e9))


def chunk_seed(seed, variant, first):
    return int(hashlib.sha256(f"{seed}/{variant}/{first}".encode()).hexdigest()[:8], 16)


def run(args, make_runner=Runner):
    proto, digest = protocol()
    out = args.results / f"{args.model.split('/')[-1]}-seed{args.seed}"
    runner = make_runner(args.model, proto["sampling"])
    settings = {"model": args.model, "revision": runner.revision, "protocol_sha256": digest, "seed": args.seed,
                "batch": args.batch, "sampling": proto["sampling"]}
    out.mkdir(parents=True, exist_ok=True)
    if (out / "settings.json").exists():
        if json.loads((out / "settings.json").read_text()) != settings:
            sys.exit(f"{out} was made with different settings or a changed protocol. Use another --seed.")
    else:
        write_json(out / "settings.json", settings)
    for name, v in proto["variants"].items():
        path = out / f"{name}.jsonl"
        rows = read_rows(path)
        while len(rows) < v["samples"]:
            n = min(args.batch, v["samples"] - len(rows))
            answers = runner.ask(v["question"], n, v["max_tokens"], chunk_seed(args.seed, name, len(rows)))
            for x in answers:
                rows.append({"id": f"{name}-{len(rows):03d}", "batch_size": n, **x})
            # Whole-file replacement: a batch is either completely saved or repeated.
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            tmp.replace(path)
            print(f"{args.model} {name}: {len(rows)}/{v['samples']} ({max(x['seconds'] for x in answers) / 60:.1f} min)", flush=True)
    print(f"Saved in {out}")


def sheet(args):
    """Grading sheet: random order, no model name. The key is kept in a separate file."""
    target = args.results / "grading"
    if (target / "grades.jsonl").exists():
        sys.exit("A grading sheet already exists; it is not overwritten.")
    items = []
    for d in sorted(p.parent for p in args.results.glob("*/settings.json")):
        for variant in ("free", "premises"):
            items += [(d.name, variant, r) for r in read_rows(d / f"{variant}.jsonl")]
    if not items:
        sys.exit("No results to grade.")
    random.Random(0).shuffle(items)
    target.mkdir(exist_ok=True)
    key, grades, text = {}, [], []
    for i, (folder, variant, r) in enumerate(items):
        code, answer = f"g{i:04d}", split_answer(r["text"])[1]
        key[code] = [folder, r["id"]]
        empty = not answer
        grades.append({"code": code, "points": [] if empty else None, "violation": False if empty else None, "note": "no final answer" if empty else ""})
        if not empty:
            text.append(f"## {code} ({variant})\n\nhints: {json.dumps(flags(answer))}\n\n{answer}\n")
    write_json(target / "key.json", key)
    (target / "answers.md").write_text("\n".join(text))
    (target / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades))
    print(f"{len(text)} answers to grade in {target}; {len(items) - len(text)} have no final answer and score 0.")


def summary(args):
    key_path = args.results / "grading" / "key.json"
    key = json.loads(key_path.read_text()) if key_path.exists() else {}
    grades = {}
    for g in read_rows(args.results / "grading" / "grades.jsonl"):
        if g["points"] is not None:
            if set(g["points"]) - set(POINTS) or not isinstance(g["violation"], bool):
                sys.exit(f"Invalid grade: {g['code']}")
            grades[tuple(key[g["code"]])] = g
    report = []
    for d in sorted(p.parent for p in args.results.glob("*/settings.json")):
        for path in sorted(d.glob("*.jsonl")):
            rows, variant = read_rows(path), path.stem
            right = {r["id"]: correct(ratio(split_answer(r["text"])[1])) for r in rows}
            line = {"run": d.name, "variant": variant, "samples": len(rows), "correct_ratio": sum(right.values()),
                    "truncated": sum(r["truncated"] for r in rows),
                    "unfinished_reasoning": sum(not r["reasoning_finished"] for r in rows)}
            for k in ("reasoning_tokens", "answer_tokens", "reasoning_seconds", "answer_seconds"):
                line["median_" + k] = statistics.median(r[k] for r in rows)
            if variant != "knowledge":
                done = {r["id"]: grades[(d.name, r["id"])] for r in rows if (d.name, r["id"]) in grades}
                line["graded"] = len(done)
                if rows and len(done) == len(rows):
                    line["mean_points"] = round(sum(len(set(g["points"])) for g in done.values()) / len(rows), 2)
                    line["full_proofs"] = sum(len(set(g["points"])) == 6 and right[i] and
                                              not (variant == "premises" and g["violation"]) for i, g in done.items())
            report.append(line)
    print(json.dumps(report, indent=2))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    for name, fn in (("download", download), ("speed", speed), ("run", run)):
        q = sub.add_parser(name)
        q.add_argument("model", help="e.g. Qwen/Qwen3-0.6B")
        q.set_defaults(fn=fn)
        if name != "download":
            q.add_argument("--batch", type=int, default=4)
        if name == "speed":
            q.add_argument("--tokens", type=int, default=512)
        if name == "run":
            q.add_argument("--seed", type=int, default=1)
            q.add_argument("--results", type=Path, default=RESULTS)
    for name, fn in (("sheet", sheet), ("summary", summary)):
        q = sub.add_parser(name)
        q.add_argument("--results", type=Path, default=RESULTS)
        q.set_defaults(fn=fn)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

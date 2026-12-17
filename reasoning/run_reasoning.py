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
    def __init__(self, name, proto):
        import mlx.core as mx
        from mlx_lm import load
        from mlx_lm.sample_utils import make_sampler
        path, sampling = local_model(name), proto["sampling"]
        self.forced_end = proto["forced_end"]
        if not (path / "complete.json").exists():
            sys.exit(f"Model not downloaded: run `download {name}` first.")
        self.revision = json.loads((path / "complete.json").read_text())["revision"]
        self.mx, self.thinking = mx, sampling["enable_thinking"]
        self.model, self.tokenizer = load(str(path))
        self.sampler = make_sampler(temp=sampling["temperature"], top_p=sampling["top_p"], top_k=sampling["top_k"])

    def generate(self, prompts, limits):
        """One batch. Returns per prompt: tokens, time of each </think>, finish reason, time."""
        from mlx_lm.generate import BatchGenerator
        gen = BatchGenerator(self.model, stop_tokens=[[t] for t in self.tokenizer.eos_token_ids],
                             sampler=self.sampler, completion_batch_size=len(prompts))
        start = time.time()
        uids = gen.insert(prompts, limits)
        tokens, think, done = {u: [] for u in uids}, {}, {}
        while responses := gen.next_generated():
            now = time.time() - start
            for x in responses:
                if x.finish_reason != "stop":
                    tokens[x.uid].append(x.token)
                    if x.token == self.end_think:
                        think.setdefault(x.uid, now)
                if x.finish_reason is not None:
                    done[x.uid] = (x.finish_reason, now)
        gen.close()
        return [(tokens[u], think.get(u), *done[u]) for u in uids]

    def ask(self, question, n, max_reasoning, max_answer, seed):
        """n samples as dicts. Times depend on batch size."""
        ids = self.tokenizer.apply_chat_template([{"role": "user", "content": question}], add_generation_prompt=True,
                                                 tokenize=True, return_dict=False, enable_thinking=self.thinking)
        self.end_think = self.tokenizer.convert_tokens_to_ids("</think>")
        force = self.tokenizer.encode(self.forced_end, add_special_tokens=False)
        self.mx.random.seed(seed)
        return two_phase(self.generate, list(ids), n, max_reasoning, max_answer, self.end_think, force,
                         self.tokenizer.decode)


def two_phase(generate, ids, n, max_reasoning, max_answer, end_think, force, decode):
    """Reasoning up to its limit, then an answer with its own limit, even if reasoning had to be closed."""
    rows, todo = [], []
    for k, (tokens, at, reason, seconds) in enumerate(generate([list(ids)] * n, [max_reasoning] * n)):
        finished = end_think in tokens
        used = tokens.index(end_think) + 1 if finished else len(tokens)
        answer = tokens[used:]
        rows.append({"head": tokens[:used] + ([] if finished else force), "answer": answer[:max_answer],
                     "used": used, "finished": finished, "at": at if finished else seconds,
                     "extra": seconds - at if finished else 0.0, "cut": len(answer) > max_answer})
        if not finished or (reason == "length" and len(answer) < max_answer):
            todo.append(k)
        elif reason == "length":
            rows[k]["cut"] = True
    if todo:
        prompts = [list(ids) + rows[k]["head"] + rows[k]["answer"] for k in todo]
        limits = [max_answer - len(rows[k]["answer"]) for k in todo]
        for k, (tokens, _, reason, seconds) in zip(todo, generate(prompts, limits)):
            rows[k]["answer"] += tokens
            rows[k]["extra"] += seconds
            rows[k]["cut"] = reason == "length"
    return [{"reasoning_tokens": r["used"], "answer_tokens": len(r["answer"]),
             "reasoning_seconds": round(r["at"], 2), "answer_seconds": round(r["extra"], 2),
             "reasoning_finished": r["finished"], "answer_truncated": r["cut"],
             "text": decode(r["head"] + r["answer"])} for r in rows]


def speed(args):
    proto, _ = protocol()
    runner = Runner(args.model, proto)
    out = runner.ask(NEUTRAL, args.batch, args.tokens, args.tokens, 0)
    rate = sum(x["reasoning_tokens"] + x["answer_tokens"] for x in out) / max(
        x["reasoning_seconds"] + x["answer_seconds"] for x in out)
    for x in out:
        print({k: v for k, v in x.items() if k != "text"}, repr(x["text"][-120:]))
    worst = sum(v["samples"] * (v["max_reasoning_tokens"] + v["max_answer_tokens"]) for v in proto["variants"].values())
    print(f"{rate:.0f} tokens/s at batch {args.batch}. Full run at the token limit: at most about {worst / rate / 3600:.1f} h.")
    print("Memory peak: %.1f GB" % (runner.mx.get_peak_memory() / 1e9))


def chunk_seed(seed, variant, first):
    return int(hashlib.sha256(f"{seed}/{variant}/{first}".encode()).hexdigest()[:8], 16)


def run(args, make_runner=Runner):
    proto, digest = protocol()
    out = args.results / f"{args.model.split('/')[-1]}-seed{args.seed}"
    runner = make_runner(args.model, proto)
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
            answers = runner.ask(v["question"], n, v["max_reasoning_tokens"], v["max_answer_tokens"],
                                 chunk_seed(args.seed, name, len(rows)))
            for x in answers:
                rows.append({"id": f"{name}-{len(rows):03d}", "batch_size": n, **x})
            # Whole-file replacement: a batch is either completely saved or repeated.
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            tmp.replace(path)
            print(f"{args.model} {name}: {len(rows)}/{v['samples']} ({max(x['reasoning_seconds'] + x['answer_seconds'] for x in answers) / 60:.1f} min)", flush=True)
    print(f"Saved in {out}")


def sheet(args):
    """Grading sheet: random order, no model name. The key is kept in a separate file."""
    target = args.results / args.grading
    if (target / "grades.jsonl").exists():
        sys.exit("A grading sheet already exists; it is not overwritten.")
    items = []
    for d in runs(args):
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
    rubric = protocol()[0]["rubric"]
    head = ["# Grading sheet\n", "Grade only the text below each heading. In grades.jsonl set `points` to the list of "
            "points earned and `violation` to true or false.\n"]
    head += [f"- `{k}`: {v}" for k, v in rubric["points"].items()]
    head += ["", f"Other methods: {rubric['other_methods']}", "", f"Violation: {rubric['violation']}", ""]
    (target / "answers.md").write_text("\n".join(head + text))
    (target / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades))
    print(f"{len(text)} answers to grade in {target}; {len(items) - len(text)} have no final answer and score 0.")


def runs(args):
    """Run folders, optionally only those named with --runs."""
    found = sorted(p.parent for p in args.results.glob("*/settings.json"))
    if args.runs:
        missing = set(args.runs) - {d.name for d in found}
        if missing:
            sys.exit(f"No such runs: {sorted(missing)}")
        found = [d for d in found if d.name in args.runs]
    return found


def summary(args):
    key_path = args.results / args.grading / "key.json"
    key = json.loads(key_path.read_text()) if key_path.exists() else {}
    grades = {}
    for g in read_rows(args.results / args.grading / "grades.jsonl"):
        if g["points"] is not None:
            if set(g["points"]) - set(POINTS) or not isinstance(g["violation"], bool):
                sys.exit(f"Invalid grade: {g['code']}")
            grades[tuple(key[g["code"]])] = g
    report = []
    for d in runs(args):
        for path in sorted(d.glob("*.jsonl")):
            rows, variant = read_rows(path), path.stem
            right = {r["id"]: correct(ratio(split_answer(r["text"])[1])) for r in rows}
            line = {"run": d.name, "variant": variant, "samples": len(rows), "correct_ratio": sum(right.values()),
                    "answer_truncated": sum(r["answer_truncated"] for r in rows),
                    "forced_answer": sum(not r["reasoning_finished"] for r in rows)}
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
        q.add_argument("--runs", nargs="+", help="only these run folders, e.g. Qwen3-0.6B-seed1")
        q.add_argument("--grading", default="grading", help="folder of the grading sheet inside --results")
        q.set_defaults(fn=fn)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

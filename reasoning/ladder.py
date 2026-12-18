#!/usr/bin/env python3
"""Hint ladder on the premises question (plan in ladder.json). An assisted measurement, kept
apart from the protocol test. Level 0 is the plain premises variant, already measured.

  show     (any) print the question of every level
  download (GPU) fetch the model at the revision pinned in ladder.json (the one of the baseline runs)
  run      (GPU) ask every level with vLLM; resumes an interrupted run
  sheet    (any) shuffled grading sheet of all levels, without model or level names
  summary  (any) full proofs and points per level, from the grades
"""
import argparse
import collections
import hashlib
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_reasoning as rr  # noqa: E402

LADDER = HERE / "ladder.json"
RESULTS = HERE / "results-gpu"


def ladder():
    raw = LADDER.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def levels():
    """[(name, question)] for levels 1..n. Level k carries hints 1..k after the list of facts."""
    plan, _ = ladder()
    proto, digest = rr.protocol()
    if digest != plan["base"]["protocol_sha256"]:
        sys.exit("protocol.json changed since the ladder was frozen.")
    base = proto["variants"][plan["base"]["variant"]]["question"]
    cut = plan["base"]["insert_before"]
    if base.count(cut) != 1:
        sys.exit("The insertion point is not unique in the premises question.")
    head, tail = base.split(cut)
    out = []
    for k, step in enumerate(plan["steps"], 1):
        hints = "\n\n".join(s["hint"] for s in plan["steps"][:k])
        out.append((step["name"], f"{head}\n\n{hints}{cut}{tail}"))
    return out


def show(args):
    for name, q in levels():
        print(f"===== {name}\n{q}\n")


def download(args):
    import run_gpu as gpu
    pin = ladder()[0]["models"].get(args.model)
    if pin is None:
        sys.exit(f"{args.model} has no pinned revision in ladder.json.")
    target = gpu.local_model(args.model)
    target.mkdir(parents=True, exist_ok=True)
    if not (target / "pinned.json").exists():
        rr.write_json(target / "pinned.json", {"repo": args.model, "revision": pin})
    gpu.download(args)


def run(args, make_runner=None, describe=None):
    if make_runner is None:
        import run_gpu as gpu
        make_runner, describe = gpu.Runner, gpu.environment
    plan, digest = ladder()
    proto, proto_digest = rr.protocol()
    v = proto["variants"][plan["base"]["variant"]]
    out = args.results / f"ladder-{args.model.split('/')[-1]}-seed{args.seed}"
    todo = levels()
    pin = plan["models"].get(args.model)
    if pin is None:
        sys.exit(f"{args.model} has no pinned revision in ladder.json.")
    runner = make_runner(args.model, proto)
    if runner.revision != pin:
        sys.exit(f"Model revision {runner.revision} is not the pinned {pin}.")
    settings = {"model": args.model, "revision": runner.revision, "ladder_sha256": digest,
                "protocol_sha256": proto_digest, "seed": args.seed, "samples": plan["samples"],
                "sampling": proto["sampling"], "environment": describe()}
    out.mkdir(parents=True, exist_ok=True)
    if (out / "settings.json").exists():
        if json.loads((out / "settings.json").read_text()) != settings:
            sys.exit(f"{out} was made with different settings, ladder, protocol or machine. Use another --seed.")
    else:
        rr.write_json(out / "settings.json", settings)
    start = time.time()
    for name, question in todo:
        path = out / f"{name}.jsonl"
        rows = rr.read_rows(path)
        while len(rows) < plan["samples"]:
            n = min(args.batch, plan["samples"] - len(rows))
            answers = runner.ask(question, n, v["max_reasoning_tokens"], v["max_answer_tokens"],
                                 rr.chunk_seed(args.seed, name, len(rows)))
            rows += [{"id": f"{name}-{len(rows) + i:03d}", "batch_size": n, **x} for i, x in enumerate(answers)]
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            tmp.replace(path)
            print(f"{name}: {len(rows)}/{plan['samples']} ({(time.time() - start) / 60:.1f} min)", flush=True)
    print(f"Saved in {out}")


def sheet(args):
    """Answers of all levels in one random order; the level is only in key.json."""
    target = args.results / args.grading
    if (target / "grades.jsonl").exists():
        sys.exit("A grading sheet already exists; it is not overwritten.")
    items = []
    for folder in args.runs:
        for name, _ in levels():
            items += [(folder, r) for r in rr.read_rows(args.results / folder / f"{name}.jsonl")]
    if not items:
        sys.exit("No results to grade.")
    random.Random(0).shuffle(items)
    target.mkdir(exist_ok=True)
    key, grades, text = {}, [], []
    for i, (folder, r) in enumerate(items):
        code, answer = f"h{i:04d}", rr.split_answer(r["text"])[1]
        key[code] = [folder, r["id"]]
        empty = not answer
        grades.append({"code": code, "points": [] if empty else None, "violation": False if empty else None,
                       "note": "no final answer" if empty else ""})
        if not empty:
            text.append(f"## {code}\n\nhints: {json.dumps(rr.flags(answer))}\n\n{answer}\n")
    rr.write_json(target / "key.json", key)
    rubric = rr.protocol()[0]["rubric"]
    head = ["# Grading sheet: hint ladder (premises question with hints)\n",
            "Grade the text below each heading with the protocol rubric. A point counts only if the answer "
            "states and uses the step itself; hints given in the question earn nothing on their own.\n"]
    head += [f"- `{k}`: {v}" for k, v in rubric["points"].items()]
    head += ["", f"Other methods: {rubric['other_methods']}", "", f"Violation: {rubric['violation']}", ""]
    (target / "answers.md").write_text("\n".join(head + text))
    (target / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades))
    print(f"{len(text)} answers to grade in {target}; {len(items) - len(text)} have no final answer and score 0.")


def summary(args):
    key = json.loads((args.results / args.grading / "key.json").read_text())
    grades = {}
    for g in rr.read_rows(args.results / args.grading / "grades.jsonl"):
        if g["points"] is not None:
            if set(g["points"]) - set(rr.POINTS) or not isinstance(g["violation"], bool):
                sys.exit(f"Invalid grade: {g['code']}")
            grades[tuple(key[g["code"]])] = g
    report = []
    for folder in args.runs:
        for name, _ in levels():
            rows = rr.read_rows(args.results / folder / f"{name}.jsonl")
            right = {r["id"]: rr.correct(rr.ratio(rr.split_answer(r["text"])[1])) for r in rows}
            done = {r["id"]: grades[(folder, r["id"])] for r in rows if (folder, r["id"]) in grades}
            line = {"run": folder, "level": name, "samples": len(rows), "correct_ratio": sum(right.values()),
                    "forced_answer": sum(not r["reasoning_finished"] for r in rows), "graded": len(done)}
            if rows and len(done) == len(rows):
                line["mean_points"] = round(sum(len(set(g["points"])) for g in done.values()) / len(rows), 2)
                line["points"] = dict(collections.Counter(p for g in done.values() for p in set(g["points"])))
                line["violations"] = sum(g["violation"] for g in done.values())
                line["full_proofs"] = sum(len(set(g["points"])) == 6 and right[i] and not g["violation"]
                                          for i, g in done.items())
            report.append(line)
    print(json.dumps(report, indent=2))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    sub.add_parser("show").set_defaults(fn=show)
    q = sub.add_parser("download")
    q.add_argument("model", help="e.g. Qwen/Qwen3-14B")
    q.set_defaults(fn=download)
    q = sub.add_parser("run")
    q.add_argument("model", help="e.g. Qwen/Qwen3-14B")
    q.add_argument("--seed", type=int, default=1)
    q.add_argument("--batch", type=int, default=20)
    q.add_argument("--results", type=Path, default=RESULTS)
    q.set_defaults(fn=run)
    for name, fn in (("sheet", sheet), ("summary", summary)):
        q = sub.add_parser(name)
        q.add_argument("--results", type=Path, default=RESULTS)
        q.add_argument("--runs", nargs="+", required=True, help="e.g. ladder-Qwen3-14B-seed1")
        q.add_argument("--grading", required=True, help="folder of the grading sheet inside --results")
        q.set_defaults(fn=fn)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

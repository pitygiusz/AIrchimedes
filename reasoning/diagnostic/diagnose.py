#!/usr/bin/env python3
"""Measure a model on the 80 diagnostic tasks.

  run Qwen/Qwen3-0.6B    ask every task 3 times; resumes an interrupted run
  report                 share of correct answers per level and model

Only the final number is checked, not the justification.
"""
import argparse
import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_reasoning as rr  # noqa: E402

TASKS, RESULTS = HERE / "tasks.jsonl", HERE / "results"
SAMPLES, MAX_REASONING, MAX_ANSWER = 3, 4096, 1024


def answer(text):
    lines = re.findall(r"ANSWER\b.*", rr.split_answer(text)[1])
    return rr.ratio(lines[-1].replace("ANSWER", "RATIO", 1).replace(",", "")) if lines else None


def right(row, task):
    got = answer(row["text"])
    return got is not None and abs(got - Fraction(task["answer"])) < Fraction(1, 1000)


def run(args, make_runner=rr.Runner):
    tasks, proto = rr.read_rows(TASKS), rr.protocol()[0]
    out = args.results / f"{args.model.split('/')[-1]}-seed{args.seed}"
    runner = make_runner(args.model, proto)
    settings = {"model": args.model, "revision": runner.revision, "seed": args.seed, "samples": SAMPLES,
                "tasks_sha256": hashlib.sha256(TASKS.read_bytes()).hexdigest(), "sampling": proto["sampling"],
                "forced_end": proto["forced_end"], "limits": [MAX_REASONING, MAX_ANSWER]}
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "settings.json").exists():
        rr.write_json(out / "settings.json", settings)
    elif json.loads((out / "settings.json").read_text()) != settings:
        sys.exit(f"{out} was made with other settings or tasks. Use another --seed.")
    path = out / "answers.jsonl"
    rows = rr.read_rows(path)
    done = {r["id"] for r in rows}
    for t in tasks:
        if t["id"] in done:
            continue
        got = runner.ask(t["question"], SAMPLES, MAX_REASONING, MAX_ANSWER, rr.chunk_seed(args.seed, t["id"], 0))
        rows += [{"id": t["id"], "sample": i, **x} for i, x in enumerate(got)]
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        tmp.replace(path)
        print(f"{t['id']}: {sum(right(x, t) for x in got)}/{SAMPLES} correct", flush=True)


def report(args):
    tasks, table = {t["id"]: t for t in rr.read_rows(TASKS)}, []
    for path in sorted(args.results.glob("*/answers.jsonl")):
        for level in (1, 2, 3, 4):
            rows = [r for r in rr.read_rows(path) if tasks[r["id"]]["level"] == level]
            if rows:
                ok = sum(right(r, tasks[r["id"]]) for r in rows)
                table.append({"model": path.parent.name, "level": level, "answers": len(rows), "correct": ok,
                              "percent": round(100 * ok / len(rows)),
                              "no_number": sum(answer(r["text"]) is None for r in rows),
                              "forced": sum(not r["reasoning_finished"] for r in rows)})
                print(table[-1])
    return table


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    q = sub.add_parser("run")
    q.add_argument("model")
    q.add_argument("--seed", type=int, default=1)
    q.set_defaults(fn=run)
    sub.add_parser("report").set_defaults(fn=report)
    for s in sub.choices.values():
        s.add_argument("--results", type=Path, default=RESULTS)
    a = p.parse_args()
    a.fn(a)

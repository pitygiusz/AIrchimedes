#!/usr/bin/env python3
"""The premises question and the hint ladder with a longer reasoning limit (plan in long.json; round 4:
--plan long4.json, which adds level L1 and a base control on the ladder, in folders named long4-...).
Kept apart from the protocol test, whose limits do not change.

  show     (any) print every item's question and the limits
  run      (GPU) ask the items of the model's plan with vLLM; resumes an interrupted run.
           The base model at its pinned revision gets the "base" plan, a model fine-tuned from it
           (revision = pinned revision + adapter) the "tuned" plan.
  sheet    (any) one shuffled grading sheet of the given runs, without model or item names
  summary  (any) full proofs and points per run and item, from the grades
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
import ladder as lad  # noqa: E402
import run_reasoning as rr  # noqa: E402

PLAN = HERE / "long.json"
RESULTS = HERE / "results-gpu"


def set_plan(path):
    global PLAN
    PLAN = Path(path) if Path(path).is_absolute() else HERE / Path(path).name


def plan():
    raw = PLAN.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def questions():
    """{item: question}, after checking that protocol.json and ladder.json are the frozen ones."""
    p, _ = plan()
    proto, digest = rr.protocol()
    if digest != p["base"]["protocol_sha256"]:
        sys.exit("protocol.json changed since long.json was frozen.")
    if lad.ladder()[1] != p["base"]["ladder_sha256"]:
        sys.exit("ladder.json changed since long.json was frozen.")
    levels = dict(lad.levels())
    out = {}
    for name, item in p["items"].items():
        out[name] = proto["variants"][name]["question"] if item["source"] == "protocol" else levels[name]
    return out


def kind(revision):
    """'base' or 'tuned' for a revision derived from a pinned model, else None."""
    for pin in plan()[0]["models"].values():
        if revision == pin:
            return "base"
        if revision.startswith(f"{pin}+adapter-sha256:"):
            return "tuned"
    return None


def show(args):
    p, digest = plan()
    print(f"{PLAN.name} {digest[:12]}: limits {p['limits']}, context {p['context']}")
    for name, q in questions().items():
        print(f"===== {name} ({p['items'][name]['samples']} samples)\n{q}\n")


def run(args, make_runner=None, describe=None):
    import run_gpu as gpu
    if make_runner is None:
        make_runner, describe = gpu.Runner, gpu.environment
    p, digest = plan()
    qs = questions()
    gpu.CONTEXT = p["context"]          # Runner and environment() read it
    proto, proto_digest = rr.protocol()
    runner = make_runner(args.model, proto)
    which = kind(runner.revision)
    if which is None:
        sys.exit(f"Revision {runner.revision} is neither a pinned model in long.json nor fine-tuned from one.")
    out = args.results / f"{p.get('prefix', 'long')}-{args.model.split('/')[-1]}-seed{args.seed}"
    lim = p["limits"]
    settings = {"model": args.model, "revision": runner.revision, "plan": which, "long_sha256": digest,
                "protocol_sha256": proto_digest, "seed": args.seed, "limits": lim, "context": p["context"],
                "sampling": proto["sampling"], "environment": describe()}
    out.mkdir(parents=True, exist_ok=True)
    if (out / "settings.json").exists():
        if json.loads((out / "settings.json").read_text()) != settings:
            sys.exit(f"{out} was made with different settings, plan or machine. Use another --seed.")
    else:
        rr.write_json(out / "settings.json", settings)
    start = time.time()
    for name in p["plans"][which]:
        path, total = out / f"{name}.jsonl", p["items"][name]["samples"]
        rows = rr.read_rows(path)
        while len(rows) < total:
            n = min(args.batch, total - len(rows))
            answers = runner.ask(qs[name], n, lim["max_reasoning_tokens"], lim["max_answer_tokens"],
                                 rr.chunk_seed(args.seed, f"long-{name}", len(rows)))
            rows += [{"id": f"{name}-{len(rows) + i:03d}", "batch_size": n, **x} for i, x in enumerate(answers)]
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            tmp.replace(path)
            print(f"{name}: {len(rows)}/{total} ({(time.time() - start) / 60:.1f} min)", flush=True)
    print(f"Saved in {out}")


def items_of(folder):
    p = plan()[0]
    return [n for n in p["items"] if (folder / f"{n}.jsonl").exists()]


def sheet(args):
    """Answers of all runs and items in one random order; run and item are only in key.json."""
    target = args.results / args.grading
    if (target / "grades.jsonl").exists():
        sys.exit("A grading sheet already exists; it is not overwritten.")
    items = []
    for folder in args.runs:
        for name in items_of(args.results / folder):
            items += [(folder, r) for r in rr.read_rows(args.results / folder / f"{name}.jsonl")]
    if not items:
        sys.exit("No results to grade.")
    random.Random(0).shuffle(items)
    target.mkdir(exist_ok=True)
    key, grades, text = {}, [], []
    for i, (folder, r) in enumerate(items):
        code, answer = f"x{i:04d}", rr.split_answer(r["text"])[1]
        key[code] = [folder, r["id"]]
        empty = not answer
        grades.append({"code": code, "points": [] if empty else None, "violation": False if empty else None,
                       "note": "no final answer" if empty else ""})
        if not empty:
            text.append(f"## {code}\n\nhints: {json.dumps(rr.flags(answer))}\n\n{answer}\n")
    rr.write_json(target / "key.json", key)
    rubric = rr.protocol()[0]["rubric"]
    head = ["# Grading sheet: long reasoning limit (premises question, some with hints)\n",
            "Grade the text below each heading with the protocol rubric. Some questions carried hints; a hint "
            "earns nothing on its own: the answer must state and use the step itself.\n"]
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
        for name in items_of(args.results / folder):
            rows = rr.read_rows(args.results / folder / f"{name}.jsonl")
            right = {r["id"]: rr.correct(rr.ratio(rr.split_answer(r["text"])[1])) for r in rows}
            done = {r["id"]: grades[(folder, r["id"])] for r in rows if (folder, r["id"]) in grades}
            line = {"run": folder, "item": name, "samples": len(rows), "correct_ratio": sum(right.values()),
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
    q = sub.add_parser("run")
    q.add_argument("model", help="Qwen/Qwen3-14B, or a merged model such as Qwen3-14B-lora-circle-seed42")
    q.add_argument("--seed", type=int, default=1)
    q.add_argument("--batch", type=int, default=50)
    q.add_argument("--results", type=Path, default=RESULTS)
    q.set_defaults(fn=run)
    for name, fn in (("sheet", sheet), ("summary", summary)):
        q = sub.add_parser(name)
        q.add_argument("--results", type=Path, default=RESULTS)
        q.add_argument("--runs", nargs="+", required=True, help="e.g. long-Qwen3-14B-seed1")
        q.add_argument("--grading", required=True, help="folder of the grading sheet inside --results")
        q.set_defaults(fn=fn)
    p.add_argument("--plan", type=Path, default=PLAN, help="frozen plan file (round 4: long4.json)")
    args = p.parse_args()
    set_plan(args.plan)
    args.fn(args)


if __name__ == "__main__":
    main()

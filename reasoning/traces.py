#!/usr/bin/env python3
"""Reasoning traces written by the model itself, as training data (plan in FINETUNE.md, round 2).

  tasks     (Mac) choose the prompts and write finetune/traces/tasks.jsonl
  generate  (GPU) sample k answers per task with thinking on, with vLLM, into <out>/raw.jsonl
  filter    (any) keep at most one checked trace per task; write <out>/data/{train,validation}.jsonl
            and data.json in the format finetune_lora.py loads
  devcheck  (GPU) development measurement of a model: diagnostic tasks and the test split of
            corpus v3 (round 2) or v4 (round 3), never the protocol question

Tasks:
  v2  records with numeric claims; the model gets the plain question. A trace is kept only if
      every claimed value appears in its final answer.
  v3  every record; the model also gets the corpus proof as a reference and is asked to work the
      problem itself. The trace is trained with the plain question only. Values are checked where
      the record has claims; traces of records without claims are kept unverified (marked).
  v4  (round 3) every record of corpus v4, as v3. Leak check with the v4 list (XII.2 allowed,
      no parabola).
Recipes: round2 = v3 + 500 v2 (train), v3 + 100 v2 (validation); round3 = all of v4 train and
validation. Limits are set per call and recorded; the defaults are those of round 2.
Every kept trace passes the leak check on reasoning and answer, has no mention of the reference
(with filter --scrub, sentences of the reasoning that mention it are cut out; the answer must not),
finished its reasoning and answer on its own, and is in English.
"""
import argparse
import hashlib
import json
import random
import re
import sys
import time
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "corpus-v3"))
sys.path.insert(0, str(HERE / "corpus-v4"))
import build_v3 as v3  # noqa: E402
import build_v4 as v4  # noqa: E402
import finetune_lora as fl  # noqa: E402

TRACES = HERE / "finetune" / "traces"
TASKS = TRACES / "tasks.jsonl"
RECIPES = {   # per split, per source: number of records (None: all); hint mode for v3 and v4
    "round2": {"train": {"v3": None, "v2": 500}, "validation": {"v3": None, "v2": 100}},
    "round3": {"train": {"v4": None}, "validation": {"v4": None}},
}
SPLITS = ("train", "validation")
SOURCES = ("v2", "v3", "v4")
HINT = ("\n\nA reference solution is given below. Do not copy it and do not mention it: think the problem through "
        "yourself, then write a complete proof in your final answer.\n\nReference solution:\n{reference}")
FINAL = "\n\nGive the full reasoning in your final answer."
MENTIONS = ["reference", "hint", "given solution", "provided solution", "solution above", "solution below"]
LIMITS = {"reasoning": 4096, "answer": 1024}   # defaults (round 2); --reasoning and --answer change them
PROMPT_ROOM = 3072    # tokens left for the prompt with its reference: context = limits + this
NON_EUCLID = re.compile(   # pi, coordinates, axes, points as number pairs, circle equations
    r"\\pi\b|π|3\.14|coordinat|\b[xy]-axis|\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\)"
    r"|\(\s*[a-z]\s*,\s*[a-z]\s*\)|x\^2\s*\+\s*y\^2", re.I)
FILTER_RULES = 2   # 2 (2026-12-19): values written as \frac{a}{b} are read; round 2 data used rules 1
SAMPLING = {"temperature": 0.6, "top_p": 0.95, "top_k": 20}   # the protocol's sampling settings


# ---------- tasks (Mac) ----------

def claim_values(row):
    return [c["value"] for c in row.get("numeric_claims", [])]


def tasks(args):
    held_out = fl.held_out_texts(fl.ROOT)
    corpora = {"v2": args.v2, "v3": args.v3, "v4": getattr(args, "v4", fl.CORPUS_V4)}
    out = []
    for split, counts in RECIPES[getattr(args, "recipe", "round2")].items():
        for source, n in counts.items():
            rows, _ = fl.checked_rows(corpora[source], source, split, held_out)
            if source == "v2":
                rows, _ = fl.stratified([r for r in rows if r["numeric_claims"]], n, args.seed)
                out += [{"id": r["id"], "split": split, "source": "v2", "mode": "plain",
                         "prompt": r["prompt"] + FINAL, "gen_prompt": r["prompt"] + FINAL,
                         "claims": claim_values(r), "reference_words": len(r["completion"].split())} for r in rows]
                continue
            if n is not None:
                rows, _ = fl.stratified(rows, n, args.seed)
            out += [{"id": r["id"], "split": split, "source": source, "mode": "hint",
                     "prompt": r["prompt"] + FINAL,
                     "gen_prompt": r["prompt"] + FINAL + HINT.format(reference=r["completion"]),
                     "claims": claim_values(r), "reference_words": len(r["completion"].split())} for r in rows]
    for t in out:
        if leak_terms(t["gen_prompt"], t["source"]):
            sys.exit(f"{t['id']}: leak in a task prompt")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in out))
    print(f"{len(out)} tasks in {args.out}: " + ", ".join(
        f"{s} {sum(t['split'] == s for t in out)}" for s in SPLITS))


def leak_terms(text, source="v3"):
    """v4 has its own list (XII.2 allowed, no parabola); v2 and v3 traces use the v3 list."""
    return v4.leak_terms(text) if source == "v4" else v3.leak_terms(text)


def limits(args):
    return {"reasoning": getattr(args, "reasoning", LIMITS["reasoning"]), "answer": getattr(args, "answer", LIMITS["answer"])}


# ---------- generation (GPU) ----------

class Generator:
    """One vLLM engine; every prompt in one batch, k samples each, thinking on, one phase."""

    def __init__(self, model, lim=LIMITS):
        import run_gpu as rg
        from vllm import LLM, SamplingParams
        path = rg.local_model(model)
        self.revision = json.loads((path / "complete.json").read_text())["revision"]
        self.params, self.limits = SamplingParams, lim
        self.llm = LLM(model=str(path), dtype="bfloat16", max_model_len=lim["reasoning"] + lim["answer"] + PROMPT_ROOM,
                       gpu_memory_utilization=0.9, generation_config="vllm")
        self.tokenizer = self.llm.get_tokenizer()
        eos = json.loads((path / "generation_config.json").read_text())["eos_token_id"]
        self.eos = sorted({eos} if isinstance(eos, int) else set(eos))

    def __call__(self, prompts, k, seed):
        ids = [self.tokenizer.apply_chat_template([{"role": "user", "content": p}], add_generation_prompt=True,
                                                  tokenize=True, return_dict=False, enable_thinking=True)
               for p in prompts]
        params = [self.params(n=k, max_tokens=self.limits["reasoning"] + self.limits["answer"], seed=seed + i,
                              stop_token_ids=self.eos, **SAMPLING) for i in range(len(prompts))]
        outs = self.llm.generate([{"prompt_token_ids": x} for x in ids], params, use_tqdm=True)
        return [[{"text": self.tokenizer.decode(o.token_ids, skip_special_tokens=False),
                  "tokens": len(o.token_ids), "finish": o.finish_reason} for o in out.outputs] for out in outs]


def generate(args, make=Generator):
    rows = fl.read_jsonl(args.tasks)
    args.out.mkdir(parents=True, exist_ok=True)
    lim = limits(args)
    gen = make(args.model, lim)
    start = time.time()
    samples = gen([t["gen_prompt"] for t in rows], args.k, args.seed)
    raw = [{"id": t["id"], "sample": j, **s} for t, ss in zip(rows, samples) for j, s in enumerate(ss)]
    (args.out / "raw.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in raw))
    fl.write_json(args.out / "generation.json", {
        "model": args.model, "revision": gen.revision, "tasks_sha256": fl.sha256(args.tasks), "k": args.k,
        "seed": args.seed, "sampling": SAMPLING, "limits": lim, "minutes": round((time.time() - start) / 60, 1),
        "raw_sha256": fl.sha256(args.out / "raw.jsonl")})
    print(f"{len(raw)} samples in {args.out / 'raw.jsonl'}")


# ---------- filter (any machine) ----------

NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:\s*(?:/|:)\s*\d+(?:\.\d+)?)?")


def numbers(text):
    """Every number in the text as a Fraction; a/b and a : b count as one number."""
    found = set()
    for m in NUMBER.finditer(text.replace(",", "")):
        parts = re.split(r"\s*[/:]\s*", m.group())
        try:
            value = Fraction(parts[0]) / (Fraction(parts[1]) if len(parts) == 2 else 1)
        except (ZeroDivisionError, ValueError):
            continue
        found.add(value)
        found.update(Fraction(p) for p in parts)
    return found


def latex_fractions(text):
    """\\frac{a}{b} and \\dfrac{a}{b} as a/b, so numbers() reads them."""
    return re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r"\1/\2", text)


def split_trace(text):
    """(reasoning, answer) of one sample, or None if it did not close its reasoning itself."""
    if text.count("</think>") != 1:
        return None
    head, tail = text.split("</think>", 1)
    reasoning = head.replace("<think>", "").strip()
    answer = tail.replace("<|im_end|>", "").replace("<|endoftext|>", "").strip()
    return (reasoning, answer) if reasoning and answer else None


def scrub_mentions(reasoning):
    """The reasoning without its sentences that mention the reference (round 3 and later, --scrub)."""
    pieces = re.split(r"((?<=[.!?])\s+|\n+)", reasoning)
    kept = []
    for i in range(0, len(pieces), 2):
        if not any(m in pieces[i].lower() for m in MENTIONS):
            kept.append(pieces[i] + (pieces[i + 1] if i + 1 < len(pieces) else ""))
    return re.sub(r"\n{3,}", "\n\n", "".join(kept)).strip()


def trace_parts(sample, scrub=False):
    """(reasoning, answer) as trained: with --scrub the reasoning loses its sentences about the reference."""
    parts = split_trace(sample["text"])
    if parts is not None and scrub:
        parts = (scrub_mentions(parts[0]), parts[1])
    return parts


def verdict(task, sample, max_tokens=None, scrub=False, euclid=None):
    """'ok', 'unverified' or the reason for rejection. A mention of the reference in the answer
    always rejects; with scrub, one in the reasoning is cut out instead. euclid='answer' rejects
    pi or coordinates in the answer, euclid='all' in the reasoning too."""
    if sample["finish"] != "stop":
        return "unfinished"
    if max_tokens is not None and sample["tokens"] > max_tokens:
        return "too long to train"
    parts = trace_parts(sample, scrub)
    if parts is None:
        return "no closed reasoning"
    reasoning, answer = parts
    if not reasoning:
        return "mentions the reference"
    text = (reasoning + " " + answer).lower()
    if re.search(r"[　-鿿]", text):
        return "not English"
    if leak_terms(reasoning + " " + answer, task.get("source", "v3")):
        return "leak"
    if any(m in text for m in MENTIONS):
        return "mentions the reference"
    if euclid and NON_EUCLID.search(answer if euclid == "answer" else reasoning + " " + answer):
        return "pi or coordinates"
    if len(answer.split()) < max(40, task["reference_words"] // 2):
        return "answer too short"
    if task["claims"]:
        got = numbers(latex_fractions(answer))
        if not all(Fraction(v) in got for v in task["claims"]):
            return "wrong or missing value"
        return "ok"
    return "unverified"


def filter_(args):
    tasks = {t["id"]: t for t in fl.read_jsonl(args.tasks)}
    raw = fl.read_jsonl(args.raw)
    kept, reasons = {}, {}
    for s in sorted(raw, key=lambda r: (r["id"], r["sample"])):
        scrub = getattr(args, "scrub", False)
        v = verdict(tasks[s["id"]], s, getattr(args, "max_tokens", None), scrub, getattr(args, "euclid", None))
        reasons[v] = reasons.get(v, 0) + 1
        if v in ("ok", "unverified") and s["id"] not in kept:
            reasoning, answer = trace_parts(s, scrub)
            kept[s["id"]] = {"id": s["id"], "prompt": tasks[s["id"]]["prompt"], "reasoning": reasoning,
                             "completion": answer, "checked": v == "ok"}
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    record = {"tasks_sha256": fl.sha256(args.tasks), "raw_sha256": fl.sha256(args.raw), "verdicts": reasons,
              "max_tokens": getattr(args, "max_tokens", None), "scrub": getattr(args, "scrub", False),
              "euclid": getattr(args, "euclid", None),
              "rules": FILTER_RULES,
              "fields": ["id", "prompt", "reasoning", "completion"], "files": {}}
    for split in SPLITS:
        rows = [kept[i] for i in sorted(kept) if tasks[i]["split"] == split]
        path = out / f"{split}.jsonl"
        path.write_text("".join(json.dumps({k: r[k] for k in record["fields"]}, ensure_ascii=False) + "\n"
                                for r in rows))
        record["files"][path.name] = {
            "records": len(rows), "sha256": fl.sha256(path), "checked": sum(r["checked"] for r in rows),
            "tasks": sum(t["split"] == split for t in tasks.values()),
            "by_source": {s: sum(tasks[r["id"]]["source"] == s for r in rows) for s in SOURCES}}
    fl.write_json(out / "data.json", record)
    print(json.dumps({"verdicts": reasons, **{k: v["records"] for k, v in record["files"].items()}}))


def combine(args):
    """Several filtered data folders as one (e.g. round 3 and round 2 traces); ids stay unique."""
    record = {"parts": [], "fields": ["id", "prompt", "reasoning", "completion"], "files": {}}
    rows = {split: [] for split in SPLITS}
    for folder in args.data:
        part = json.loads((folder / "data.json").read_text())
        record["parts"].append({"folder": str(folder), "data_sha256": fl.sha256(folder / "data.json"),
                                **{k: part.get(k) for k in ("tasks_sha256", "raw_sha256", "rules", "scrub", "euclid")}})
        for split in SPLITS:
            got, _ = fl.load_data(folder, split)
            rows[split] += got
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        ids = [r["id"] for r in rows[split]]
        if len(ids) != len(set(ids)):
            sys.exit(f"{split}: the same id comes from two folders")
        path = out / f"{split}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sorted(rows[split], key=lambda r: r["id"])))
        record["files"][path.name] = {"records": len(rows[split]), "sha256": fl.sha256(path)}
    fl.write_json(out / "data.json", record)
    print(json.dumps({k: v["records"] for k, v in record["files"].items()}))


# ---------- devcheck (GPU) ----------

def dev_tasks(test="v3"):
    """Diagnostic tasks (final number checked) and the test split of corpus v3 or v4 (values checked where claimed)."""
    diag = [{"id": t["id"], "prompt": t["question"], "answer": t["answer"], "kind": "diagnostic"}
            for t in fl.read_jsonl(HERE / "diagnostic" / "tasks.jsonl")]
    corpus = {"v3": fl.CORPUS_V3, "v4": fl.CORPUS_V4}[test]
    rows = [{"id": r["id"], "prompt": r["prompt"] + FINAL, "claims": claim_values(r), "kind": f"{test}-test",
             "family": r["family_id"]} for r in fl.read_jsonl(corpus / "test.jsonl")]
    return diag + rows


def score(task, text):
    parts = split_trace(text)
    answer = parts[1] if parts else ""
    if task["kind"] == "diagnostic":
        # The ANSWER line the task asks for; Qwen3 often gives only \boxed{...}, which counts too.
        lines = re.findall(r"ANSWER\b.*", answer) or re.findall(r"\\boxed\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", answer)
        got = numbers(latex_fractions(lines[-1])) if lines else set()
        return Fraction(task["answer"]) in got
    got = numbers(latex_fractions(answer))
    return bool(task["claims"]) and all(Fraction(v) in got for v in task["claims"])


def scored(rows, tasks):
    """Mark each sample correct or not and sum up per task kind (v3 test: per family)."""
    by_id = {t["id"]: t for t in tasks}
    out, report = [], {}
    for row in rows:
        t = by_id[row["id"]]
        parts = split_trace(row["text"])
        ok = score(t, row["text"])
        out.append({"id": row["id"], "sample": row["sample"], "correct": ok,
                    **{k: v for k, v in row.items() if k not in ("id", "sample", "correct")}})
        key = t["kind"] if t["kind"] == "diagnostic" else f"{t['kind']} {t['family']}"
        r = report.setdefault(key, {"samples": 0, "correct": 0, "closed_reasoning": 0, "answer_words": []})
        r["samples"] += 1
        r["correct"] += ok
        r["closed_reasoning"] += parts is not None
        r["answer_words"].append(len(parts[1].split()) if parts else 0)
    for r in report.values():
        words = sorted(r.pop("answer_words"))
        r["median_answer_words"] = words[len(words) // 2]
    return out, report


def rescore(args):
    """Score a finished devcheck again with the current rules; the first report is kept as report-first.json."""
    rows = fl.read_jsonl(args.out / "answers.jsonl")
    rows, report = scored(rows, dev_tasks(json.loads((args.out / "report.json").read_text()).get("test", "v3")))
    first = args.out / "report-first.json"
    if not first.exists():
        first.write_bytes((args.out / "report.json").read_bytes())
    record = json.loads(first.read_text())
    record.update(report=report, rescored=time.strftime("%Y-%m-%d %H:%M:%S"))
    (args.out / "answers.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    fl.write_json(args.out / "report.json", record)
    print(json.dumps(report, indent=1))


def devcheck(args, make=Generator):
    test, lim = getattr(args, "test", "v3"), limits(args)
    tasks = dev_tasks(test)
    gen = make(args.model, lim)
    samples = gen([t["prompt"] for t in tasks], args.k, args.seed)
    rows = [{"id": t["id"], "sample": j, **s} for t, ss in zip(tasks, samples) for j, s in enumerate(ss)]
    rows, report = scored(rows, tasks)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "answers.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    fl.write_json(args.out / "report.json", {"model": args.model, "revision": gen.revision, "k": args.k,
                                              "seed": args.seed, "limits": lim, "test": test, "report": report})
    print(json.dumps(report, indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    q = sub.add_parser("tasks")
    q.add_argument("--v2", type=Path, default=fl.CORPUS)
    q.add_argument("--v3", type=Path, default=fl.CORPUS_V3)
    q.add_argument("--v4", type=Path, default=fl.CORPUS_V4)
    q.add_argument("--recipe", choices=sorted(RECIPES), default="round2")
    q.add_argument("--seed", type=int, default=42)
    q.add_argument("--out", type=Path, default=TASKS)
    q.set_defaults(fn=tasks)
    q = sub.add_parser("generate")
    q.add_argument("model")
    q.add_argument("--tasks", type=Path, default=TASKS)
    q.add_argument("--k", type=int, default=2)
    q.add_argument("--seed", type=int, default=42)
    q.add_argument("--reasoning", type=int, default=LIMITS["reasoning"], help="most tokens in the thinking block")
    q.add_argument("--answer", type=int, default=LIMITS["answer"])
    q.add_argument("--out", type=Path, required=True)
    q.set_defaults(fn=generate)
    q = sub.add_parser("filter")
    q.add_argument("--tasks", type=Path, default=TASKS)
    q.add_argument("--raw", type=Path, required=True)
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--max-tokens", type=int, help="drop samples longer than this (to fit training memory)")
    q.add_argument("--scrub", action="store_true",
                   help="cut sentences that mention the reference out of the reasoning instead of dropping the trace")
    q.add_argument("--euclid", choices=("answer", "all"),
                   help="drop traces that use pi or coordinates: in the answer, or anywhere")
    q.set_defaults(fn=filter_)
    q = sub.add_parser("combine", help="join filtered data folders into one")
    q.add_argument("--data", type=Path, nargs="+", required=True)
    q.add_argument("--out", type=Path, required=True)
    q.set_defaults(fn=combine)
    q = sub.add_parser("devcheck")
    q.add_argument("model")
    q.add_argument("--k", type=int, default=3)
    q.add_argument("--seed", type=int, default=7)
    q.add_argument("--test", choices=["v3", "v4"], default="v3", help="test split of this corpus")
    q.add_argument("--reasoning", type=int, default=LIMITS["reasoning"])
    q.add_argument("--answer", type=int, default=LIMITS["answer"])
    q.add_argument("--out", type=Path, required=True)
    q.set_defaults(fn=devcheck)
    q = sub.add_parser("rescore", help="score a finished devcheck again (answers.jsonl in --out)")
    q.add_argument("--out", type=Path, required=True)
    q.set_defaults(fn=rescore)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

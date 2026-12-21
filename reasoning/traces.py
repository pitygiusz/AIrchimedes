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
  v5  (round 4) every record of corpus v5, as v4, with the same leak list.
Recipes: round2 = v3 + 500 v2 (train), v3 + 100 v2 (validation); round3 = all of v4 train and
validation; round4 = all of v5 train and validation; pilot4 = 70 v5 train tasks, 5 per family (yield trial). Limits are set per call and recorded; the defaults are those of round 2.
Every kept trace passes the leak check on reasoning and answer, has no mention of the reference
(with filter --scrub, sentences of the reasoning that mention it are cut out; the answer must not),
finished its reasoning and answer on its own, and is in English. With filter --overwrite (round 4),
an answer that replaces its own result with an "expected" or "known" one is dropped: phrases of
such a switch, or a final \boxed{} value that is not one of the task's values.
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
sys.path.insert(0, str(HERE / "corpus-v5"))
sys.path.insert(0, str(HERE / "corpus-v6"))
import build_v3 as v3  # noqa: E402
import build_v4 as v4  # noqa: E402
import build_v5 as v5  # noqa: E402
import build_v6 as v6  # noqa: E402
import finetune_lora as fl  # noqa: E402

TRACES = HERE / "finetune" / "traces"
TASKS = TRACES / "tasks.jsonl"
RECIPES = {   # per split, per source: number of records (None: all); hint mode for v3 and v4
    "round2": {"train": {"v3": None, "v2": 500}, "validation": {"v3": None, "v2": 100}},
    "round3": {"train": {"v4": None}, "validation": {"v4": None}},
    "round4": {"train": {"v5": None}, "validation": {"v5": None}},
    "round5": {"train": {"v6": None}, "validation": {"v6": None}},
    "pilot4": {"train": {"v5": 70}},
}
SPLITS = ("train", "validation")
SOURCES = ("v2", "v3", "v4", "v5", "v6")
HINT = ("\n\nA reference solution is given below. Do not copy it and do not mention it: think the problem through "
        "yourself, then write a complete proof in your final answer.\n\nReference solution:\n{reference}")
HINT_TEACHER = ("\n\nA reference solution is given below. Do not copy it and do not mention it. Write natural, "
                "thorough step-by-step reasoning inside your thinking block (checking intermediate steps and "
                "explicitly rejecting plausible mistakes such as false similarity, treating a chord midpoint as "
                "an arc midpoint, confusing a midline with a sagitta, subtracting sub-regions instead of adding, "
                "or using coordinates/pi). Then write the complete synthetic proof in your final answer."
                "\n\nReference solution:\n{reference}")
FINAL = "\n\nGive the full reasoning in your final answer."
MENTIONS = ["reference", "hint", "given solution", "provided solution", "solution above", "solution below"]
LIMITS = {"reasoning": 4096, "answer": 1024}   # defaults (round 2); --reasoning and --answer change them
PROMPT_ROOM = 3072    # tokens left for the prompt with its reference: context = limits + this
NON_EUCLID = re.compile(   # pi, coordinates, axes, points as number pairs, circle equations
    r"\\pi\b|π|3\.14|coordinat|\b[xy]-axis|\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?\s*\)"
    r"|\(\s*[a-z]\s*,\s*[a-z]\s*\)|x\^2\s*\+\s*y\^2", re.I)
FILTER_RULES = 2   # 2 (2026-12-19): values written as \frac{a}{b} are read; round 2 data used rules 1
# The answer switches away from its own result (found in blind grading of rounds 2 and 3b; checked on their
# answers: 15 of 21 known switches caught, 1 of 1251 round-3b training traces, itself a switch). Words of a
# proof by contradiction ("this contradicts the earlier result") and "the problem states that" are not here.
OVERWRITE = re.compile(
    r"\bwait\b|\bcorrection\b|\bstill not\b|\bexpected (?:answer|result|ratio)\b"
    r"|(?:states?|says|specifies) that the (?:answer|ratio|result) is|\b(?:the )?correct interpretation\b"
    r"|\bapparent contradiction\b|contradicts? (?:the |a |our )?(?:known|expected|standard|classical|well-known)"
    r"|\b(?:this|that) (?:is|was|seems|would be) (?:incorrect|wrong|not correct|inconsistent)|\bis inconsistent with\b"
    r"|\bcorrect (?:answer|result|ratio|value) (?:is|should be)|\bmust be wrong\b|\bmiscalculat|\bre-?evaluat"
    r"|\bon closer (?:inspection|analysis)|\bthis suggests that the (?:correct|actual|intended)"
    r"|\b(?:however|but),? the (?:correct|actual|intended) (?:answer|ratio|result|approach)"
    r"|\bthe (?:hint|recursive structure) (?:and [^.]{0,40})?suggests?", re.I)
SAMPLING = {"temperature": 0.6, "top_p": 0.95, "top_k": 20}   # the protocol's sampling settings

# Round 4: steps an answer of these v5 families must contain (each item: one of the patterns), because the
# values alone can be right without them (blind grading of 3b: the shape of the answer was learned, not the
# proof). Every reference proof of v5 passes its own check (test_traces).
STRUCTURE = {
    "f_finish": [r"parallelogram", r"more than (?:one )?half|greater than (?:one )?half",
                 r"2\s*\^\s*\(?n|2\^\{n\}|doubl",
                 r"contradict[\s\S]*contradict|neither[\s\S]*greater[\s\S]*nor[\s\S]*less"
                 r"|not (?:be )?greater[\s\S]*not (?:be )?less|not (?:be )?less[\s\S]*not (?:be )?greater"],
    "f_route": [r"parallelogram", r"similar|equiangular|proportional|intercept"],
    "f_route_letters": [r"parallelogram", r"similar|equiangular|proportional|intercept",
                        r"cancel|does not depend|independent of|neither h nor a|for every"],
    "f_open_split": [r"rectangle|parallelogram", r"more than (?:one )?half|greater than (?:one )?half",
                     r"less than any|smaller than any|below any|as close|as small as"],
    "g_power_step_letters": [r"parallelogram", r"equiangular|proportional|intercept",
                             r"cancel|neither h nor a|does not appear|independent of|for every"],
    "g_power_midpoint": [r"parallelogram", r"midline|midpoint",
                         r"not (?:be )?similar|not similar|do not match|without assuming similarity"],
    "g_power_fractional": [r"parallelogram", r"equiangular|proportional|intercept",
                           r"cancel|both h and a|for every"],
    "g_open_koch": [r"the plan\.", r"contradict[\s\S]*contradict|neither[\s\S]*greater[\s\S]*nor[\s\S]*less"
                    r"|cannot be greater[\s\S]*cannot be less"],
    "g_open_selfsimilar": [r"the plan\.", r"similar",
                           r"contradict[\s\S]*contradict|cannot be greater[\s\S]*cannot be less"],
    "g_open_circle_exhaust": [r"the plan\.", r"rectangle|parallelogram",
                              r"more than (?:one )?half|greater than (?:one )?half",
                              r"smaller than any|below any|less than any"],
    "g_double_reductio": [r"parallelogram", r"more than (?:one )?half|greater than (?:one )?half",
                          r"contradict[\s\S]*contradict|neither[\s\S]*greater[\s\S]*nor[\s\S]*less"],
    "g_curr_guided": [r"similar", r"contradict[\s\S]*contradict|cannot be greater[\s\S]*cannot be less"],
    "g_curr_partial": [r"similar", r"contradict[\s\S]*contradict|cannot be greater[\s\S]*cannot be less"],
    "g_curr_open": [r"the plan\.", r"similar",
                    r"contradict[\s\S]*contradict|cannot be greater[\s\S]*cannot be less"],
}
STRUCTURE["restricted_f_route"] = STRUCTURE["f_route"]
STRUCTURE["restricted_g_power_step"] = STRUCTURE["g_power_step_letters"]


def missing_step(task, answer):
    """The first required step (pattern list) that the answer lacks, or None."""
    family = task["id"].split("-")[2] if task.get("source") in ("v5", "v6") else None
    for options in STRUCTURE.get(family, []):
        if not re.search(options, answer.lower()):
            return options
    return None


# ---------- tasks (Mac) ----------

# v5 families whose first claim (the next triangle : the first) is a step of the proof that the question does
# not ask for; the round-4 yield trial showed correct answers that leave it implicit. It still counts as a
# value of the task for the overwrite check.
UNASKED_FIRST = {"e_generations", "restricted_e_generations", "f_open_split"}


def all_values(row):
    return [c["value"] for c in row.get("numeric_claims", [])]


def claim_values(row):
    """The values an answer must contain."""
    values = all_values(row)
    if row.get("id", "").startswith("v5-") and row.get("family_id") in UNASKED_FIRST:
        return values[1:]
    return values


def tasks(args):
    held_out = fl.held_out_texts(fl.ROOT)
    corpora = {"v2": args.v2, "v3": args.v3, "v4": getattr(args, "v4", fl.CORPUS_V4),
               "v5": getattr(args, "v5", fl.CORPUS_V5), "v6": getattr(args, "v6", fl.CORPUS_V6)}
    hint_tpl = HINT_TEACHER if getattr(args, "teacher_style", False) else HINT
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
                     "gen_prompt": r["prompt"] + FINAL + hint_tpl.format(reference=r["completion"]),
                     "claims": claim_values(r), "values": all_values(r),
                     "reference_words": len(r["completion"].split())} for r in rows]
    families = getattr(args, "families", None)
    if families:
        unknown = set(families) - {family_of(t) for t in out}
        if unknown:
            sys.exit(f"no such family in the recipe: {sorted(unknown)}")
        out = [t for t in out if family_of(t) in families]
    for t in out:
        if leak_terms(t["gen_prompt"], t["source"]):
            sys.exit(f"{t['id']}: leak in a task prompt")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in out))
    print(f"{len(out)} tasks in {args.out}: " + ", ".join(
        f"{s} {sum(t['split'] == s for t in out)}" for s in SPLITS))


def family_of(task):
    return task["id"].split("-")[2]


WEAK = 0.15   # round 4: a family below this share of accepted samples in the yield trial gets k = 3 more


def leak_terms(text, source="v3"):
    """v4 and v5 have their own list (XII.2 allowed, no parabola); v6 adds koch/fractal; v2 and v3 use v3."""
    if source == "v6":
        return v6.leak_terms(text)
    return v4.leak_terms(text) if source in ("v4", "v5") else v3.leak_terms(text)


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


# Round 4: families aimed at the gaps found in blind grading get one try more when they fail.
GAP_FAMILIES = {"f_open_split", "f_route", "restricted_f_route", "f_route_letters", "f_finish", "f_check_claim",
                "f_compose", "e_generations"}


def generate_retry(args, rows, gen):
    """One sample per task per round; the next round only for tasks with no accepted sample yet, up to
    --tries (--tries-gap for GAP_FAMILIES). Samples are judged with the filter's own rules, which the later
    `filter` call must repeat. Every sample is kept; raw.jsonl is written after each round."""
    judge = dict(max_tokens=None, scrub=args.scrub, euclid=args.euclid, overwrite=args.overwrite,
                 structure=args.structure)
    limit = {t["id"]: args.tries_gap if family_of(t) in GAP_FAMILIES else args.tries for t in rows}
    done, raw, rounds = set(), [], []
    for r in range(max(limit.values())):
        pending = [t for t in rows if t["id"] not in done and limit[t["id"]] > r]
        if not pending:
            break
        out = gen([t["gen_prompt"] for t in pending], 1, args.seed + 100003 * r)
        accepted = 0
        for t, ss in zip(pending, out):
            s = {"id": t["id"], "sample": r, **ss[0]}
            raw.append(s)
            if verdict(t, s, **judge) in ("ok", "unverified"):
                done.add(t["id"])
                accepted += 1
        rounds.append({"round": r + 1, "tasks": len(pending), "accepted": accepted})
        (args.out / "raw.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in raw))
        print(f"round {r + 1}: {accepted} of {len(pending)} accepted, {len(done)} of {len(rows)} tasks done")
    return raw, {"tries": args.tries, "tries_gap": args.tries_gap, "gap_families": sorted(GAP_FAMILIES),
                 "judge": {k: v for k, v in judge.items() if k != "max_tokens"}, "rounds": rounds}


def generate(args, make=Generator):
    rows = fl.read_jsonl(args.tasks)
    args.out.mkdir(parents=True, exist_ok=True)
    lim = limits(args)
    gen = make(args.model, lim)
    start = time.time()
    retry = None
    if getattr(args, "retry", False):
        raw, retry = generate_retry(args, rows, gen)
    else:
        samples = gen([t["gen_prompt"] for t in rows], args.k, args.seed)
        raw = [{"id": t["id"], "sample": j, **s} for t, ss in zip(rows, samples) for j, s in enumerate(ss)]
        (args.out / "raw.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in raw))
    fl.write_json(args.out / "generation.json", {
        "model": args.model, "revision": gen.revision, "tasks_sha256": fl.sha256(args.tasks),
        "k": None if retry else args.k, "retry": retry,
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


def boxed_value(answer):
    """The number in the last \\boxed{} of the answer, or None if there is none or it is not one number."""
    found = re.findall(r"\\boxed\{((?:[^{}]|\{[^{}]*\})*)\}", answer)
    if not found:
        return None
    text = latex_fractions(found[-1]).replace("RATIO:", "").replace("\\", "").replace("$", "").strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:[/:]\s*(\d+(?:\.\d+)?))?", text)
    if not m:
        return None
    return Fraction(m.group(1)) / (Fraction(m.group(2)) if m.group(2) else 1)


def overwrites(task, answer):
    """True if the answer switches away from its own result (phrases), or boxes a value the task does not have.
    In f_check_claim the answer has to name the claimed and the correct value ("the claim states that the ratio
    is", "the correct ratio is"), so only the boxed value is checked there (round-4 yield trial)."""
    if family_of(task) not in ("f_check_claim", "g_power_pitfall_check") and OVERWRITE.search(answer):
        return True
    value = boxed_value(answer)
    values = task.get("values") or task["claims"]
    return bool(values) and value is not None and value not in {Fraction(v) for v in values}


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


def verdict(task, sample, max_tokens=None, scrub=False, euclid=None, overwrite=False, structure=False):
    """'ok', 'unverified' or the reason for rejection. A mention of the reference in the answer
    always rejects; with scrub, one in the reasoning is cut out instead. euclid='answer' rejects
    pi or coordinates in the answer, euclid='all' in the reasoning too. overwrite rejects an answer
    that replaces its own result."""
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
    if overwrite and overwrites(task, answer):
        return "overwrites its result"
    if structure and missing_step(task, answer):
        return "misses a required step"
    if task["claims"]:
        got = numbers(latex_fractions(answer))
        if not all(Fraction(v) in got for v in task["claims"]):
            return "wrong or missing value"
        return "ok"
    return "unverified"


def filter_(args):
    tasks = {t["id"]: t for t in fl.read_jsonl(args.tasks)}
    raws = args.raw if isinstance(args.raw, list) else [args.raw]
    raw = []
    for i, path in enumerate(raws):   # extra runs (more samples for weak families) keep distinct sample numbers
        raw += [{**s, "sample": s["sample"] + 1000 * i} for s in fl.read_jsonl(path)]
    kept, reasons, by_family = {}, {}, {}
    for s in sorted(raw, key=lambda r: (r["id"], r["sample"])):
        scrub = getattr(args, "scrub", False)
        v = verdict(tasks[s["id"]], s, getattr(args, "max_tokens", None), scrub, getattr(args, "euclid", None),
                    getattr(args, "overwrite", False), getattr(args, "structure", False))
        reasons[v] = reasons.get(v, 0) + 1
        fam = by_family.setdefault(family_of(tasks[s["id"]]), {"samples": 0, "accepted": 0})
        fam["samples"] += 1
        fam["accepted"] += v in ("ok", "unverified")
        if v in ("ok", "unverified") and s["id"] not in kept:
            reasoning, answer = trace_parts(s, scrub)
            kept[s["id"]] = {"id": s["id"], "prompt": tasks[s["id"]]["prompt"], "reasoning": reasoning,
                             "completion": answer, "checked": v == "ok"}
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    for f in by_family.values():
        f["yield"] = round(f["accepted"] / f["samples"], 3)
    record = {"tasks_sha256": fl.sha256(args.tasks),
              "raw_sha256": fl.sha256(raws[0]) if len(raws) == 1 else [fl.sha256(r) for r in raws],
              "verdicts": reasons, "by_family": by_family,
              "weak_families": sorted(f for f, v in by_family.items() if v["yield"] < WEAK),
              "max_tokens": getattr(args, "max_tokens", None), "scrub": getattr(args, "scrub", False),
              "euclid": getattr(args, "euclid", None), "overwrite": getattr(args, "overwrite", False),
              "structure": getattr(args, "structure", False), "rules": FILTER_RULES,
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
    print(json.dumps({"verdicts": reasons, "weak_families": record["weak_families"],
                      **{k: v["records"] for k, v in record["files"].items()}}))


def take_stratified(rows, k, seed):
    """k training traces, each corpus family (source and family from the id) in proportion to its size."""
    keyed = [{**r, "family_id": "-".join(r["id"].split("-")[:3])} for r in rows]
    chosen, _ = fl.stratified(keyed, k, seed)
    return [{x: v for x, v in r.items() if x != "family_id"} for r in chosen]


def combine(args):
    """Several filtered data folders as one (e.g. round 3 and round 2 traces); ids stay unique."""
    record = {"parts": [], "fields": ["id", "prompt", "reasoning", "completion"], "files": {}}
    rows = {split: [] for split in SPLITS}
    take = getattr(args, "take", None) or [0] * len(args.data)
    if len(take) != len(args.data):
        sys.exit("--take needs one number per --data folder (0 keeps all)")
    for folder, k in zip(args.data, take):
        part = json.loads((folder / "data.json").read_text())
        record["parts"].append({"folder": str(folder), "data_sha256": fl.sha256(folder / "data.json"),
                                "train_taken": k or "all", "seed": getattr(args, "seed", 42),
                                **{k: part.get(k) for k in ("tasks_sha256", "raw_sha256", "rules", "scrub", "euclid", "overwrite", "structure")}})
        for split in SPLITS:
            got, _ = fl.load_data(folder, split)
            if split == "train" and k and k < len(got):
                got = take_stratified(got, k, getattr(args, "seed", 42))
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
    corpus = {"v3": fl.CORPUS_V3, "v4": fl.CORPUS_V4, "v5": fl.CORPUS_V5, "v6": fl.CORPUS_V6}[test]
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
    q.add_argument("--v5", type=Path, default=fl.CORPUS_V5)
    q.add_argument("--v6", type=Path, default=fl.CORPUS_V6)
    q.add_argument("--recipe", choices=sorted(RECIPES), default="round2")
    q.add_argument("--teacher-style", action="store_true",
                   help="use HINT_TEACHER prompt asking for natural self-checking reasoning without coordinates/pi")
    q.add_argument("--families", nargs="+", help="keep only these families (round 4: extra samples for weak ones)")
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
    q.add_argument("--retry", action="store_true",
                   help="round 4: one sample per round, a new round only for tasks without an accepted sample "
                        "(judged with the filter flags below; --k is then ignored)")
    q.add_argument("--tries", type=int, default=2, help="with --retry: most samples per task")
    q.add_argument("--tries-gap", type=int, default=3, help="with --retry: most samples for GAP_FAMILIES")
    q.add_argument("--scrub", action="store_true", help="with --retry: as in filter")
    q.add_argument("--euclid", choices=["answer", "all"], help="with --retry: as in filter")
    q.add_argument("--overwrite", action="store_true", help="with --retry: as in filter")
    q.add_argument("--structure", action="store_true", help="with --retry: as in filter")
    q.set_defaults(fn=generate)
    q = sub.add_parser("filter")
    q.add_argument("--tasks", type=Path, default=TASKS)
    q.add_argument("--raw", type=Path, nargs="+", required=True,
                   help="one or more raw.jsonl files of the same tasks (e.g. the main run and an extra run)")
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--max-tokens", type=int, help="drop samples longer than this (to fit training memory)")
    q.add_argument("--scrub", action="store_true",
                   help="cut sentences that mention the reference out of the reasoning instead of dropping the trace")
    q.add_argument("--euclid", choices=("answer", "all"),
                   help="drop traces that use pi or coordinates: in the answer, or anywhere")
    q.add_argument("--overwrite", action="store_true",
                   help="drop answers that replace their own result with an 'expected' or 'known' one (round 4)")
    q.add_argument("--structure", action="store_true",
                   help="v5 families f_finish, f_route, f_route_letters, f_open_split: drop answers without the "
                        "required steps (round 4)")
    q.set_defaults(fn=filter_)
    q = sub.add_parser("combine", help="join filtered data folders into one")
    q.add_argument("--data", type=Path, nargs="+", required=True)
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--take", type=int, nargs="+",
                   help="per --data folder: training traces to keep, stratified by family (0 keeps all); "
                        "round 4 keeps about 500 of round 3b")
    q.add_argument("--seed", type=int, default=42)
    q.set_defaults(fn=combine)
    q = sub.add_parser("devcheck")
    q.add_argument("model")
    q.add_argument("--k", type=int, default=3)
    q.add_argument("--seed", type=int, default=7)
    q.add_argument("--test", choices=["v3", "v4", "v5", "v6"], default="v3", help="test split of this corpus")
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

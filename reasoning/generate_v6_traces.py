"""Resumable Pass 2 enrichment workflow for corpus v6 teacher traces (4-part deliberation schema).

Enforces:
  - 4 structured thinking fields with JSON Schema minLength joined into <think>...</think>
  - standard traces.py filter (max_tokens=7000, scrub=True, euclid='all', overwrite=True, structure=True)
  - HARD MINIMUM 300 words in <think> reasoning
  - automatic colon-notation guard for claims containing forbidden substrings (e.g. 841/4200 -> 841 : 4200)
  - all attempts logged to raw-all-attempts.jsonl; raw.jsonl excludes <300w samples that would shadow retries
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(WORKSPACES[0])
sys.path.insert(0, str(ROOT / "reasoning"))
import finetune_lora as fl  # noqa: E402
import traces as tr  # noqa: E402

TASKS_PATH = ROOT / "reasoning" / "finetune" / "traces" / "round5" / "tasks.jsonl"
OUT_DIR = ROOT / "reasoning" / "finetune" / "traces" / "round5" / "v6"
RAW_PATH = OUT_DIR / "raw.jsonl"
ALL_PATH = OUT_DIR / "raw-all-attempts.jsonl"
GEN_PATH = OUT_DIR / "generation.json"

JUDGE = dict(max_tokens=7000, scrub=True, euclid="all", overwrite=True, structure=True)
MIN_REASONING_WORDS = 300
FORBIDDEN_SUBS = ("1/4", "3/4", "1/8", "3/8", "4/3")

BATCH_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "setup_and_plan": {"type": "string", "minLength": 250},
            "step_by_step_derivation": {"type": "string", "minLength": 600},
            "pitfall_checks": {"type": "string", "minLength": 450},
            "verification_and_double_check": {"type": "string", "minLength": 300},
            "answer": {"type": "string", "minLength": 300},
        },
        "required": [
            "id",
            "setup_and_plan",
            "step_by_step_derivation",
            "pitfall_checks",
            "verification_and_double_check",
            "answer",
        ],
    },
}

SYSTEM_RULES = """You are generating authentic, LONG, exploratory synthetic geometry reasoning traces for a dataset.
Do NOT call any file or shell tools. Return ONLY the JSON array via the finish tool with one object per task matching the exact schema.

For EACH task, fill the 4 deliberation fields (which will be concatenated into `<think>...</think>`) in plain, flowing first-person conversational prose — **NO markdown headings, NO bullet lists, and NO field labels inside the text**, so they read seamlessly as natural Qwen3-style internal thinking (~450–800 words total):
1. `setup_and_plan` (>= 250 chars): restate the figure, given lengths/laws, what we must find/prove, and the initial synthetic geometric plan.
2. `step_by_step_derivation` (>= 600 chars): work out every auxiliary construction, parallel line, proportion, parallelogram, area comparison, and exact fraction arithmetic step by step (showing numerator/denominator products and simplifications explicitly).
3. `pitfall_checks` (>= 450 chars): explicitly test, catch, and reject **at least 2 concrete mistakes** that students/models actually make, e.g.:
   - "Wait — could triangle AQP be similar to APB? Let me check..."
   - "Careful — QY is not half of PV (that is PZ, and we must subtract PW, or in reverse order for k = 1/2)..."
   - "Wait — do we subtract the smaller segments from the triangle? No, they lie outside the triangle inside the whole..."
   - "Careful — remember the 2^n (or d^n) branching factor when summing across stages..."
   - "Wait — comparing only heights without checking bases gives the wrong ratio..."
4. `verification_and_double_check` (>= 300 chars): independently verify every intermediate ratio and final claim, check signs and ordering, and confirm the argument is purely synthetic and self-contained.

5. `answer` (>= 300 chars, >= min_answer_words and >= 40 words):
   - Write a complete, rigorous, self-contained synthetic proof in English.
   - Include EVERY exact value listed in `required_claims` (use colon notation `a : b` whenever instructed by a CRITICAL FORMAT RULE!).
   - Do NOT use overwrite/doubt phrases inside `answer` (forbidden in `answer`: "wait", "correction", "still not", "expected answer", "expected result", "expected ratio", "apparent contradiction", "must be wrong", "miscalculat", "re-evaluate", "on closer inspection", "correct interpretation", "correct answer is", "correct ratio is", "however, the correct", "but, the correct"). Put all self-checks ONLY in the 4 thinking fields!
   - Preserve required structural elements in `answer`:
     * For `g_open_koch`, `g_open_selfsimilar`, `g_open_circle_exhaust`, and `g_curr_open`: `answer` MUST start with literally `The plan.`
     * For `g_power_step_letters`, `restricted_g_power_step`, `g_power_midpoint`, `g_power_fractional`: include the parallelogram step, the equiangular/proportional/intercept or midline step, and explicitly state that lengths cancel / result holds for every such figure (or that the triangles are not similar for `g_power_midpoint`).
     * For `g_open_koch`, `g_open_selfsimilar`, `g_double_reductio`, `g_curr_guided`, `g_curr_partial`, `g_curr_open`: include parallelogram / more-than-half where relevant, similarity where relevant, and BOTH contradictions explicitly ("cannot be greater ... contradiction ... cannot be less ... contradiction").
     * For `g_open_circle_exhaust`: start with `The plan.`, include rectangle/parallelogram, "more than half", and "smaller than any" / "below any" / "less than any".
     * For restricted-facts tasks (tasks whose prompt lists numbered facts `1. ... 2. ...`): cite every fact by `(fact k)` in `answer` and end `answer` with `Only the listed facts were used.`

STRICT ANTI-REJECTION RULES (apply to ALL 5 text fields):
1. NO analytic geometry, NO `x-axis`, NO `y-axis`, NO `pi`, NO `π`, NO `3.14`, NO `x^2 + y^2`.
   **CRITICAL**: NEVER write the literal words `coordinate`, `coordinates`, `coordinate-free`, `coordinated`, or `coordinat` ANYWHERE in any field — not even to say "without coordinates"! Say "purely synthetic" or "purely geometric" instead.
   **CRITICAL**: NEVER write ANY parenthesized pair of letters or numbers like `(a, b)`, `(h, a)`, `(x, y)`, `(p, q)`, `(m, n)`, `(1, 2)`, `(0, 0)` anywhere in any field! Write "a and b" or "h and a" instead.
2. NEVER write any of these words/phrases anywhere in any field:
   `reference`, `hint`, `given solution`, `provided solution`, `solution above`, `solution below`.
3. NEVER write any forbidden word or substring anywhere in any field (case-insensitive):
   `parabola`, `parabolic`, `archimedes`, `quadrature`, `quarter`, `eighth`, `pyramid`, `prism`, `koch`, `fractal`, `curve`, `axis`, `xii.3`, `xii.4`, `xii.5`, `three quarters`, `one quarter`, `one fourth`, `a quarter of`, `one eighth`, `four thirds`, `four-thirds`, `proposition 17`..`proposition 24`.
4. **CRITICAL SUBSTRING RULE**: NEVER write ANY slash-fraction containing the substrings `1/4`, `3/4`, `1/8`, `3/8`, or `4/3` anywhere (including `1/49`, `1/81`, `841/4200`, `3/40`, `4/31`, etc.)!
   - When a fraction contains one of those substrings (like `841/4200`), write it with a colon as `841 : 4200` (NEVER with a slash!).
   - Keep powers symbolic like `(1/9)^2` instead of writing `1/81`, or write `1 to 81` / `1 : 81`!
5. Pure English only (no CJK characters).
6. Omit `\\boxed{}` unless it contains strictly a single valid claim value (without forbidden substrings).
"""


def format_guard_notes(task):
    notes = []
    for cl in task.get("claims", []):
        for sub in FORBIDDEN_SUBS:
            if sub in cl:
                colon = cl.replace("/", " : ")
                notes.append(
                    f'CRITICAL FORMAT RULE: Write the ratio {cl} ONLY with a colon as "{colon}" '
                    f'(NEVER with a slash "{cl}", which contains the forbidden substring "{sub}").'
                )
                break
    return "\n".join(notes)


def build_batch_prompt(batch, last_reasons=None):
    parts = [SYSTEM_RULES, "\n=== TASKS ==="]
    for t in batch:
        fam = tr.family_of(t)
        fb = ""
        if last_reasons and t["id"] in last_reasons:
            fb = f"\nRETRY FEEDBACK (previous attempt rejected for: `{last_reasons[t['id']]}` — fix this strictly!)"
        guard = format_guard_notes(t)
        guard_line = f"\n{guard}" if guard else ""
        parts.append(
            f"\n--- TASK id={t['id']} family={fam} min_answer_words={max(40, t['reference_words'] // 2)} ---"
            f"\nrequired_claims: {json.dumps(t['claims'])}"
            f"{guard_line}"
            f"{fb}"
            f"\nPROMPT (with reference solution for checking — DO NOT copy or mention it):\n{t['gen_prompt']}\n"
        )
    parts.append(
        "\nReturn ONLY the JSON array containing one complete object per task above via finish."
    )
    return "\n".join(parts)


def make_chunks(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def judge_with_length(task, rec):
    v = tr.verdict(task, rec, **JUDGE)
    if v not in ("ok", "unverified"):
        if v == "leak":
            parts = tr.trace_parts(rec, scrub=True)
            hits = tr.leak_terms(parts[0] + " " + parts[1], task.get("source", "v6")) if parts else []
            return v, f"leak ({hits})"
        return v, v
    parts = tr.trace_parts(rec, scrub=True)
    rw = len(parts[0].split()) if parts else 0
    if rw < MIN_REASONING_WORDS:
        return "reasoning too short", f"reasoning too short ({rw} words < {MIN_REASONING_WORDS})"
    return v, None


def load_existing(task_by_id):
    done = set()
    last_reason = {}
    next_sample = Counter()
    verdicts = Counter()
    if RAW_PATH.exists():
        for rec in fl.read_jsonl(RAW_PATH):
            tid = rec["id"]
            if tid not in task_by_id:
                continue
            next_sample[tid] = max(next_sample[tid], rec["sample"] + 1)
            v, detail = judge_with_length(task_by_id[tid], rec)
            verdicts[v] += 1
            if detail is None:
                done.add(tid)
                last_reason.pop(tid, None)
            else:
                last_reason[tid] = detail
    return done, last_reason, next_sample, verdicts


def assemble_reasoning(item):
    fields = ("setup_and_plan", "step_by_step_derivation", "pitfall_checks", "verification_and_double_check")
    chunks = [str(item.get(f, "")).strip() for f in fields]
    if not all(chunks):
        return ""
    return "\n\n".join(chunks)


async def run_phase(phase_name, pending, task_by_id, done, last_reason, next_sample, verdicts,
                    batch_size, wave_size, model, stop_if_wave1_below=None):
    phase(phase_name)
    batches = make_chunks(pending, batch_size)
    waves = make_chunks(batches, wave_size)
    log(f"{phase_name}: {len(pending)} pending tasks, {len(batches)} batches (size {batch_size}), "
        f"{len(waves)} waves (concurrency {wave_size}), model={model}")

    for wi, wave in enumerate(waves, 1):
        quota_hits = []

        async def process_batch(batch):
            try:
                prompt = build_batch_prompt(batch, last_reason)
                return await agent(
                    prompt=prompt,
                    schema=BATCH_SCHEMA,
                    role=f"{phase_name} W{wi} ({len(batch)} tasks)",
                    type_name="self",
                    model=model,
                )
            except Exception as exc:
                msg = str(exc)
                log(f"ERROR in {phase_name} wave {wi} batch {[t['id'] for t in batch]}: {msg}")
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                    quota_hits.append(msg)
                return []

        results = await parallel(wave, process_batch)
        wave_sent = 0
        wave_ok = 0
        wave_reasons = Counter()
        raw_lines = []
        all_lines = []
        for batch, out in zip(wave, results):
            returned = {}
            if isinstance(out, list):
                for item in out:
                    if isinstance(item, dict) and "id" in item:
                        returned[item["id"]] = item
            for t in batch:
                tid = t["id"]
                wave_sent += 1
                item = returned.get(tid)
                reasoning = assemble_reasoning(item) if item else ""
                answer = str(item.get("answer", "")).strip() if item else ""
                if not item or not reasoning or not answer:
                    wave_reasons["missing_from_batch"] += 1
                    last_reason[tid] = "missing_from_batch"
                    continue
                text = f"<think>\n{reasoning}\n</think>\n\n{answer}<|im_end|>"
                rec = {
                    "id": tid,
                    "sample": next_sample[tid],
                    "text": text,
                    "tokens": max(1, int(len(text.split()) * 1.35)),
                    "finish": "stop",
                }
                next_sample[tid] += 1
                line = json.dumps(rec, ensure_ascii=False)
                all_lines.append(line)
                v, detail = judge_with_length(t, rec)
                verdicts[v] += 1
                wave_reasons[v] += 1
                # Write to raw.jsonl only if fully accepted (>=300w) OR rejected by traces.py verdict
                # (never write <300w samples that traces.py filter would accept over later long retries)
                if v != "reasoning too short":
                    raw_lines.append(line)
                if detail is None:
                    done.add(tid)
                    last_reason.pop(tid, None)
                    wave_ok += 1
                else:
                    last_reason[tid] = detail

        if all_lines:
            with open(ALL_PATH, "a", encoding="utf-8") as f:
                f.write("\n".join(all_lines) + "\n")
        if raw_lines:
            with open(RAW_PATH, "a", encoding="utf-8") as f:
                f.write("\n".join(raw_lines) + "\n")

        rate = (wave_ok / wave_sent) if wave_sent else 0.0
        log(f"{phase_name} wave {wi}/{len(waves)}: {wave_ok}/{wave_sent} ok ({rate:.1%}), "
            f"total done {len(done)}/{len(task_by_id)}, wave_reasons={dict(wave_reasons)}")

        if stop_if_wave1_below is not None and wi == 1 and rate < stop_if_wave1_below:
            raise RuntimeError(
                f"Wave 1 acceptance {rate:.1%} below threshold {stop_if_wave1_below:.0%}; "
                f"reasons={dict(wave_reasons)}. Stopping to inspect prompt."
            )
        if len(quota_hits) >= max(2, len(wave) // 2):
            raise RuntimeError(f"Quota reached in {phase_name} wave {wi}: {quota_hits[0]}")


async def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tasks = fl.read_jsonl(TASKS_PATH)
    task_by_id = {t["id"]: t for t in tasks}
    done, last_reason, next_sample, verdicts = load_existing(task_by_id)
    seeded = len(done)
    log(f"Loaded {len(tasks)} tasks; seeded long accepted={seeded}, existing samples={sum(next_sample.values())}")

    pending = [t for t in tasks if t["id"] not in done]
    if pending:
        await run_phase(
            "Pass2-R1", pending, task_by_id, done, last_reason, next_sample, verdicts,
            batch_size=3, wave_size=10, model="flash",
            stop_if_wave1_below=0.60,
        )

    pending = [t for t in tasks if t["id"] not in done]
    if pending:
        await run_phase(
            "Pass2-Retry1", pending, task_by_id, done, last_reason, next_sample, verdicts,
            batch_size=2, wave_size=10, model="flash",
        )

    pending = [t for t in tasks if t["id"] not in done]
    if pending:
        await run_phase(
            "Pass2-Retry2", pending, task_by_id, done, last_reason, next_sample, verdicts,
            batch_size=2, wave_size=10, model="pro",
        )

    elapsed = round((time.time() - t0) / 60, 1)
    gen_meta = {
        "model": "Antigravity workflow agents (model tiers: flash primary, pro retry; platform-managed, unpinned revision)",
        "teacher_workflow": "reasoning/generate_v6_traces.py",
        "note": "External teacher traces; verify provider Terms of Service before public model/data distribution.",
        "pass1_archive": "raw-pass1.jsonl",
        "pre_k32_fix_archive": "raw-pre-k32-fix.jsonl",
        "all_attempts_log": "raw-all-attempts.jsonl",
        "seeded_long_before_run": seeded,
        "min_reasoning_words": MIN_REASONING_WORDS,
        "tasks_sha256": fl.sha256(TASKS_PATH),
        "raw_sha256": fl.sha256(RAW_PATH) if RAW_PATH.exists() else None,
        "total_tasks": len(tasks),
        "accepted_tasks": len(done),
        "total_samples_in_raw": int(sum(1 for _ in open(RAW_PATH, encoding="utf-8"))) if RAW_PATH.exists() else 0,
        "minutes": elapsed,
        "judge": JUDGE,
        "verdict_counts": dict(verdicts),
    }
    fl.write_json(GEN_PATH, gen_meta)
    log(f"FINISHED PASS 2: {len(done)}/{len(tasks)} accepted (>=300w reasoning), {elapsed} min")
    print(json.dumps(gen_meta, indent=2))


await main()

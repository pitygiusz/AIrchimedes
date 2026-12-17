"""Read-only prerequisite evaluation; reference answers are never training data."""

import json
import math
from collections import defaultdict

import torch


CONTROL_IDS = (
    "foundation-segments-01", "foundation-triangles-02", "parallel-cut-01",
    "half-parallelogram-02", "area-ratio-01", "equiangular-01", "finite-sum-01",
    "exhaustion-02", "chord-midpoint-01", "chord-converse-01",
    "tangent-intercept-01", "squared-ordinates-01",
)


def load_suite(path, training_rows, target_question):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("The validation suite is empty")
    normalize = lambda text: " ".join(text.casefold().split())
    forbidden = {normalize(row["prompt"]) for row in training_rows} | {normalize(target_question)}
    seen = set()
    training_ids = {row["id"] for row in training_rows}
    for row in rows:
        prompt = normalize(row["prompt"])
        if not prompt or prompt in forbidden or prompt in seen:
            raise ValueError(f"Empty, overlapping or duplicate validation prompt: {row['id']}")
        if not row["completion"].strip() or not row["source_ids"] or not set(row["source_ids"]) <= training_ids:
            raise ValueError(f"Invalid validation reference or source IDs: {row['id']}")
        seen.add(prompt)
        row["split"] = "validation"
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate validation IDs")
    by_id = {row["id"]: row for row in training_rows}
    for control_id in CONTROL_IDS:
        if control_id not in by_id:
            continue
        source = by_id[control_id]
        rows.append({**source, "group": "training-control", "split": "training-control"})
    return rows


@torch.inference_mode()
def evaluate_prerequisites(model, tokenizer, rows, format_prompt, max_new_tokens):
    """Teacher-forced reference loss and greedy free generation, reported separately."""
    model.eval()
    device = next(model.parameters()).device
    results = []
    totals = defaultdict(lambda: {"loss_sum": 0.0, "answer_tokens": 0, "cases": 0})
    for row in rows:
        # Only the question is supplied to generate. The reference is used in a
        # separate inference-only loss call, never in an optimizer or a prompt.
        inputs = tokenizer(format_prompt(row["prompt"]), return_tensors="pt",
                           add_special_tokens=False, return_token_type_ids=False).to(device)
        prefix_length = inputs["input_ids"].shape[1]
        completion = tokenizer.encode(" " + row["completion"].strip(), add_special_tokens=False) + [tokenizer.eos_token_id]
        if prefix_length + max(max_new_tokens, len(completion)) > model.config.max_position_embeddings:
            raise ValueError(f"Validation example exceeds context: {row['id']}")
        ids = torch.cat((inputs["input_ids"], torch.tensor([completion], device=device)), dim=1)
        labels = ids.clone()
        labels[:, :prefix_length] = -100
        loss = model(input_ids=ids, attention_mask=torch.ones_like(ids), labels=labels, use_cache=False).loss.item()
        if not math.isfinite(loss):
            raise RuntimeError(f"Non-finite validation loss: {row['id']}")
        generated = model.generate(
            **inputs, do_sample=False, max_new_tokens=max_new_tokens,
            pad_token_id=tokenizer.eos_token_id, eos_token_id=tokenizer.eos_token_id,
        )
        new_ids = generated[0, prefix_length:].tolist()
        answer = tokenizer.decode(new_ids, skip_special_tokens=True).strip()
        results.append({
            **row, "reference_loss": loss, "reference_tokens": len(completion),
            "answer": answer, "token_count": len(new_ids),
            "ended_with_eos": bool(new_ids and new_ids[-1] == tokenizer.eos_token_id),
            "exact_reference_match": " ".join(answer.split()) == " ".join(row["completion"].split()),
            "semantic_grade": None,
        })
        keys = [row["split"]]
        if row["split"] == "validation":
            keys.append("validation/" + row["group"])
        for key in keys:
            totals[key]["loss_sum"] += loss * len(completion)
            totals[key]["answer_tokens"] += len(completion)
            totals[key]["cases"] += 1
    summary = {
        key: {"completion_loss": value["loss_sum"] / value["answer_tokens"],
              "cases": value["cases"], "answer_tokens": value["answer_tokens"]}
        for key, value in totals.items()
    }
    return {"summary": summary, "cases": results,
            "note": "Exact match is not semantic accuracy. Semantic grades require review against each rubric."}

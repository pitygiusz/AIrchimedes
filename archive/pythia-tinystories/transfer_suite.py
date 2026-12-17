"""Predeclared single-factor transfer cases derived from approved training rows."""

import re
from collections import Counter

from probe_memorization import PROBE_IDS


GROUP_COUNTS = {"control": 8, "renaming": 5, "numbers": 5, "paraphrase": 8}
GRADING_POLICY = {
    "answer_correct": "All requested conclusions must be correct for the current labels and data, without contradictory conclusions. Accept equivalent ratios and valid alternative formulations.",
    "reasoning_correct": "A relevant valid explanation must establish the answer with correct correspondences and arithmetic. Copying an old answer or merely naming a rule is insufficient.",
    "full_pass": "answer_correct AND reasoning_correct; exact text match is only a diagnostic",
    "partial_credit": "Record the two booleans separately and explain missing or incorrect elements. A lucky correct number is not a full pass.",
    "review": "Review the entire answer against the frozen criteria, not just keywords. No automatic semantic judge is used.",
    "leakage_audit": "Only definitions, triangle areas, proportions, strip exhaustion and approved chord properties. No parabolic-segment area, target coefficient, recursive inscribed triangles or target exhaustion argument.",
}

RUBRICS = {
    "foundation-segments-01": (
        "Segment AB contains endpoints A and B and every point of the line between them.",
        "Distinguishes the bounded segment from the full line, which extends beyond the stations."),
    "foundation-triangles-02": (
        "The height is CH.", "CH is the perpendicular distance from C to the line containing AB."),
    "parallel-cut-01": (
        "EC = 14.", "Uses AD : DB = AE : EC from the parallel cut; DB is twice AD, so EC is twice AE."),
    "half-parallelogram-02": (
        "The triangle has area 26.", "Same base and perpendicular height imply half the parallelogram area, 52/2."),
    "area-ratio-01": (
        "The second triangle has area 35.", "Equal heights imply the area ratio equals the base ratio; 21 times 5/3 = 35."),
    "exhaustion-02": (
        "Gives a step at least 4 with a correctly calculated positive remainder below 2. A later valid step is acceptable; the question does not require the first step.",
        "Each cut leaves one third; successive remainders begin 27, 9, 3, 1."),
    "chord-midpoint-01": (
        "AM = MB.", "Applies chord bisection: AB is parallel to the tangent at P, so the axis-parallel line through P bisects AB at M."),
    "squared-ordinates-01": (
        "PV : PW = 4 : 9, or an equivalent ratio in this order.",
        "Uses PV : PW = AV squared : CW squared and squares 2 and 3 to obtain 4 and 9."),
}

# Word-boundary, simultaneous substitutions avoid chained renaming and preserve
# the indefinite article 'A' in the station question.
RENAMINGS = {
    "foundation-segments-01": {"A and B": "K and L", "A, B": "K, L", "AB": "KL"},
    "foundation-triangles-02": {"ABC": "KLM", "CH": "MN", "AB": "KL", "C": "M"},
    "parallel-cut-01": {"ABC": "KLM", "D": "N", "E": "R", "AB": "KL", "AC": "KM", "DE": "NR", "BC": "LM", "AD": "KN", "DB": "NL", "AE": "KR", "EC": "RM"},
    "chord-midpoint-01": {"P": "U", "AB": "KL", "M": "N", "AM": "KN", "MB": "NL"},
    "squared-ordinates-01": {"AB": "KL", "CD": "MN", "P": "U", "V": "H", "W": "J", "AV": "KH", "CW": "MJ", "PV": "UH", "PW": "UJ"},
}
NUMBERS = {
    "parallel-cut-01": {"5": "4", "10": "8", "7": "9", "14": "18"},
    "half-parallelogram-02": {"52": "74", "26": "37"},
    "area-ratio-01": {"3": "4", "5": "7", "21": "24", "35": "42"},
    "exhaustion-02": {"81": "243"},
    "squared-ordinates-01": {"2": "4", "3": "5", "4": "16", "9": "25"},
}
PARAPHRASES = {
    "foundation-segments-01": "A railway is represented by an infinite straight line, with stations A and B marked on it. Describe exactly which points belong to segment AB, and distinguish that segment from the whole line.",
    "foundation-triangles-02": "Consider triangle ABC with AB chosen as the base. CH is perpendicular to the line AB. Identify the height from C and explain your choice.",
    "parallel-cut-01": "In triangle ABC, points D and E are on AB and AC respectively, and DE runs parallel to BC. Given AD = 5, DB = 10 and AE = 7, determine EC and explain your calculation.",
    "half-parallelogram-02": "A triangle and a parallelogram stand on the same base. The triangle's third corner is on the line of the parallelogram's opposite side. If the parallelogram's area is 52, what is the triangle's area, and why?",
    "area-ratio-01": "The perpendicular heights of two triangles agree. Their base lengths, in order, are 3 and 5 units. The area on base 3 is 21. Calculate the area on base 5 and explain the proportional relationship.",
    "exhaustion-02": "Begin with a strip 81 units long. At each cut, discard two thirds of the length still present. Exhibit a number of cuts leaving less than 2 units, and justify it using the remainders.",
    "chord-midpoint-01": "On a parabola, AB is a chord parallel to the tangent at P. Draw through P a line in the direction of the axis, meeting AB at M. Explain why the two lengths AM and MB must be equal.",
    "squared-ordinates-01": "Chords AB and CD of one parabola have the direction of the tangent at P. The line through P in the axis direction crosses them at V and W. Given half-chord lengths AV = 2 and CW = 3, determine the ordered ratio PV to PW and justify it.",
}


def substitute(text, mapping):
    pattern = r"\b(?:" + "|".join(re.escape(key) for key in sorted(mapping, key=len, reverse=True)) + r")\b"
    return re.sub(pattern, lambda match: mapping[match.group()], text)


def build_suite(training_rows):
    by_id = {row["id"]: row for row in training_rows}
    cases = []

    def add(source_id, group, prompt, completion, answer, reasoning, transformation):
        source = by_id[source_id]
        cases.append({
            "id": f"{group}/{source_id}", "source_id": source_id,
            "theorems": source["theorems"], "group": group, "split": group,
            "prompt": prompt, "completion": completion,
            "answer_criteria": answer, "reasoning_criteria": reasoning,
            "transformation": transformation,
        })

    for source_id in PROBE_IDS:
        source = by_id[source_id]
        add(source_id, "control", source["prompt"], source["completion"], *RUBRICS[source_id], {"kind": "unchanged"})
    for source_id, mapping in RENAMINGS.items():
        source = by_id[source_id]
        texts = [source["prompt"], source["completion"], *RUBRICS[source_id]]
        add(source_id, "renaming", *(substitute(text, mapping) for text in texts),
            {"kind": "simultaneous_label_substitution", "mapping": mapping})
    for source_id, mapping in NUMBERS.items():
        source = by_id[source_id]
        texts = [source["prompt"], source["completion"], *RUBRICS[source_id]]
        texts = [substitute(text, mapping) for text in texts]
        if source_id == "exhaustion-02":
            texts[1] = source["completion"].replace("27, 9, 3, and 1", "81, 27, 9, 3, and 1").replace("fourth", "fifth")
            texts[2] = "Gives a step at least 5 with a correctly calculated positive remainder below 2. A later valid step is acceptable."
            texts[3] = "Each cut leaves one third; successive remainders begin 81, 27, 9, 3, 1."
        add(source_id, "numbers", *texts, {"kind": "numeric_data_and_recalculated_reference", "mapping": mapping})
    for source_id in PROBE_IDS:
        add(source_id, "paraphrase", PARAPHRASES[source_id], by_id[source_id]["completion"],
            *RUBRICS[source_id], {"kind": "wording_only"})
    return cases


def validate_suite(cases, training_rows):
    # Validate the frozen file against its predeclared construction, rather than
    # allowing an arbitrary file to acquire the interpretation of this experiment.
    if cases != build_suite(training_rows):
        raise ValueError("Suite differs from the predeclared single-factor construction")
    if Counter(row["group"] for row in cases) != GROUP_COUNTS:
        raise ValueError("Expected 8 controls, 5 renamings, 5 numeric changes and 8 paraphrases")
    normalize = lambda text: " ".join(text.casefold().split())
    training_prompts = {normalize(row["prompt"]) for row in training_rows}
    prompts = set()
    for row in cases:
        key = normalize(row["prompt"])
        if key in prompts or (row["group"] != "control" and key in training_prompts):
            raise ValueError(f"Duplicate or training-overlapping variant: {row['id']}")
        prompts.add(key)
    if len({row["id"] for row in cases}) != 26:
        raise ValueError("Expected 26 distinct IDs")

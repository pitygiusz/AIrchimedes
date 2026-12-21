#!/usr/bin/env python3
"""Build corpus v6: teacher-targeted synthetic corpus across 4 pillars (design in DESIGN.md).

  python3 reasoning/corpus-v6/build_v6.py          writes train/validation/test.jsonl and manifest.json

Pillars:
  1. Prop. 19-21 step on other power/root laws (k != 2; k = 5 strictly held out in test).
  2. Unprompted recursive filling (prompts never mention splitting, midpoints, next triangles, or series).
  3. Double reductio (Prop. 23-24) on general series and regions.
  4. Curriculum from L4 (guided) down to L0 (open, premises-style restricted facts).

No parabola, no k = 2, no banned values or forbidden substrings. Deterministic for a given --seed.
"""
import argparse
import hashlib
import json
import math
import random
import re
import sys
from fractions import Fraction as Fr
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "corpus-v3"))
sys.path.insert(0, str(HERE.parent / "corpus-v4"))
sys.path.insert(0, str(HERE.parent / "corpus-v5"))
import build_v3 as v3  # noqa: E402
import build_v4 as v4  # noqa: E402
import build_v5 as v5  # noqa: E402
import finetune_lora as fl  # noqa: E402

VERSION = "v6"
EXTRA_FORBIDDEN = list(v4.EXTRA_FORBIDDEN) + ["koch", "fractal"]
FORBIDDEN_RE = list(v4.FORBIDDEN_RE)
BANNED_VALUES = set(v4.BANNED_VALUES)
WRONG_ANSWERS = set(v5.WRONG_ANSWERS)
ENDINGS = v4.ENDINGS
BANNED_WORDS = ("parabol", "pyramid", "prism", "quarter", "eighth", "archimedes", "curve", "axis", "koch", "fractal")
fmt, ratio, labels, claim, Cite, reduced = v3.fmt, v3.ratio, v3.labels, v3.claim, v3.Cite, v4.reduced

FACTS = dict(v5.FACTS)
FACTS.update({
    "power_law": "For a chord and its diameter bisector, distances from the vertex along the diameter are in the "
                 "stated power ratio of the corresponding half-chords parallel to the chord.",
    "midpoint_thm": "In any triangle, the segment connecting the midpoints of two sides runs parallel to the "
                    "remaining side and has half its length.",
    "parallelogram_area": "A triangle on the same base as a parallelogram and between the same parallels is half "
                          "of it.",
    "similar_areas": "Similar regions or triangles are to one another as the squares on corresponding sides.",
    "root_law": "For a chord and its diameter bisector, the squares of distances from the vertex along the "
                "diameter are in the stated ratio of the half-chords (or cubes of the half-chords).",
    "convex_inside": "Each arc segment lies inside the parallelogram on its chord whose opposite side lies on "
                     "the parallel tangent at its apex.",
    "doubles_series": "A finite geometric progression can be summed by multiplying by its ratio and subtracting.",
})


def leak_terms(text):
    low = text.lower()
    hits = list(v4.leak_terms(text))
    for w in ("koch", "fractal"):
        if w in low:
            hits.append(w)
    return hits


def bad_substring(text, held_out=None):
    low = text.lower()
    if leak_terms(text):
        return True
    for intro in v4.D_INTRO:
        low = low.replace(intro.lower(), "")
    for word in BANNED_WORDS:
        if word in low:
            return True
    if held_out is not None and fl.leaks([{"id": "tmp", "prompt": text, "completion": ""}], held_out):
        return True
    return False


def ratios_ok(claims, extra=()):
    vals = [Fr(cl["value"]) for cl in claims if cl["kind"] == "ratio"] + [Fr(x) for x in extra]
    for v in vals:
        if v <= 0 or v in BANNED_VALUES or (1 / v) in BANNED_VALUES:
            return False
    return True


def not_wrong(v):
    return Fr(v) not in WRONG_ANSWERS and Fr(v) not in BANNED_VALUES


def restricted(base):
    def family(rng, _c):
        cite = Cite(True)
        prompt, proof, params_, claims, theorems = base(rng, cite)
        facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
        return (f"{prompt}\n\n{rng.choice(v4.D_INTRO)}\n\n{facts}",
                proof + "\n\nOnly the listed facts were used.",
                params_, claims, theorems)
    family.base = base
    return family


# ---------- Pillar 1: Prop. 19-21 step on other power/root laws (k != 2) ----------

POWERS_TRAIN = (3, 4)


def clean_t_pair(rng, e):
    """(m, n) with m != n, coprime, t = m/(m+n), giving clean non-banned ratios for power e."""
    while True:
        m = rng.randint(1, 7)
        n = rng.randint(1, 7)
        if m == n or math.gcd(m, n) != 1:
            continue
        t = Fr(m, m + n)
        te = t ** e
        qy = t - te
        tri = qy / 2
        check = {t, 1 / t, te, 1 / te, qy, 1 / qy, tri, 1 / tri, 2 * tri, 1 / (2 * tri)}
        if not (check & BANNED_VALUES) and not any(bad_substring(fmt(x)) for x in (t, te, qy, tri)):
            return m, n


def power_step_core(rng, c, e_pool=POWERS_TRAIN):
    """Symbolic power-law derivation for PV : PW = VA^e : WQ^e (e != 2, Y not midpoint)."""
    e = rng.choice(e_pool)
    m, n_ = clean_t_pair(rng, e)
    t = Fr(m, m + n_)
    te = t ** e
    h = t - te
    tri = h / 2
    names = dict(zip("ABPVYQWZ", labels(rng, 8, avoid="ahe")))
    A, B, P, V, Y, Q, W, Z = (names[x] for x in "ABPVYQWZ")
    power_name = {3: "cubes", 4: "fourth powers", 5: "fifth powers", 6: "sixth powers"}[e]
    prompt = (f"A figure is bounded by a chord {A}{B} and a convex arc. {V} is the midpoint of {A}{B}, {P} is the "
              f"point of the arc on the line through {V} that bisects chords parallel to {A}{B}, and {P}{V} = h, "
              f"{V}{A} = a. For any point {W} on {P}{V} with half-chord {W}{Q} parallel to {A}{B} ({Q} on the arc "
              f"on the side of {A}), the distances from {P} satisfy {P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e}, "
              f"that is, as the {power_name} of the half-chords. Point {Y} lies on {P}{A} with {P}{Y} : {Y}{A} = "
              f"{m} : {n_}; the line through {Y} parallel to {P}{V} meets the arc at {Q}, and {Q}{W} is parallel "
              f"to {A}{B}. Express {P}{W} and {Q}{Y} in terms of h, and find the ratio of triangle {A}{Q}{P} to "
              f"triangle {A}{P}{B}, for every such figure.")
    proof = (f"Let the line through {Y} parallel to {A}{B} meet {P}{V} at {Z}. In triangle {P}{V}{A}, {Z}{Y} is "
             f"parallel to {V}{A}, so {c('intercept', f'{P}{Z} : {P}{V} = {P}{Y} : {P}{A}')} = {m} : {m + n_}, "
             f"and since triangles {P}{Z}{Y} and {P}{V}{A} are equiangular, "
             f"{c('equiangular', f'{Z}{Y} : {V}{A} is the same ratio')}. Thus {P}{Z} = ({fmt(t)}) h and "
             f"{Z}{Y} = ({fmt(t)}) a.\n\n"
             f"Since {Q}{Y} is parallel to {P}{V} and {W}{Q} is parallel to {Z}{Y}, quadrilateral {W}{Q}{Y}{Z} "
             f"is a parallelogram, so {c('opposite_sides', f'{W}{Q} = {Z}{Y} = ({fmt(t)}) a and {Q}{Y} = {W}{Z}')}.\n\n"
             f"Check the midpoint pitfall first: {Y} does not bisect {P}{A}, and {Q} is not the midpoint of the "
             f"arc {A}{P}; we must not assume {Q}{Y} = ({fmt(t)}) {P}{V} either, because {Q} lies on the arc while "
             f"{Y} lies on the chord {A}{P}.\n\n"
             f"Now apply the stated law. {c('power_law', f'{P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e}')} = "
             f"a^{e} : (({fmt(t)}) a)^{e} = 1 : ({fmt(t)})^{e} = 1 : {fmt(te)}. The length a cancels, so "
             f"{P}{W} = ({fmt(te)}) h.\n\n"
             f"Since 0 < {fmt(t)} < 1 and {e} > 1, we have {fmt(te)} < {fmt(t)}, so {W} lies between {P} and {Z} "
             f"and {Q}{Y} = {W}{Z} = {P}{Z} - {P}{W} = ({fmt(t)} - {fmt(te)}) h = ({fmt(h)}) h.\n\n"
             f"Now the areas. We must not claim triangle {A}{Q}{P} is similar to triangle {A}{P}{B} (their angles "
             f"and base-to-height ratios do not match). Instead, the line {Q}{Y} is parallel to {P}{V} and cuts "
             f"triangle {A}{Q}{P} into triangles {P}{Q}{Y} and {A}{Q}{Y} sharing base {Q}{Y}. Their heights over "
             f"the line {Q}{Y} are the distances of {P} and {A} from it, which add up to the distance d of {A} "
             f"from line {P}{V} (the height of triangle {A}{P}{V} over {P}{V}). By "
             f"{c('triangle_area', 'a triangle being half its base times its height')} and "
             f"{c('area_add', 'additivity of non-overlapping areas')}, {A}{Q}{P} = (1/2) {Q}{Y} * d and "
             f"{A}{P}{V} = (1/2) {P}{V} * d, so {A}{Q}{P} : {A}{P}{V} = {Q}{Y} : {P}{V} = {fmt(h)}. Since {V} is "
             f"the midpoint of {A}{B}, {c('equal_heights', 'triangles of equal height are as their bases')}, "
             f"giving {A}{P}{B} = 2 * {A}{P}{V}. Hence\n\n"
             f"{A}{Q}{P} : {A}{P}{B} = {fmt(h)} : 2 = {ratio(tri)}.\n\n"
             f"Neither h nor a appears in the final ratio: it holds for every such figure and every chord {A}{B}.")
    claims = [claim(f"{P}{W} / {P}{V}", "t**e", {"t": t, "e": e}, te),
              claim(f"{Q}{Y} / {P}{V}", "t-t**e", {"t": t, "e": e}, h),
              claim(f"{A}{Q}{P} / {A}{P}{B}", "(t-t**e)/2", {"t": t, "e": e}, tri)]
    return prompt, proof, {"m": m, "n": n_, "e": e}, claims, [
        "Euclid VI.2", "Euclid VI.4", "Euclid I.34", "Euclid VI.1", "Euclid I.41"]


def g_power_step_letters(rng, c):
    return power_step_core(rng, c, POWERS_TRAIN)


def restricted_g_power_step(rng, c):
    return restricted(power_step_core)(rng, c)


def g_power_midpoint(rng, c, e=6, force_restricted=False):
    """Power law e (default 6 in train, 5 in held-out test) with Y strictly the midpoint of PA (t = 1/2)."""
    symbolic = rng.random() < 0.5
    denom = 2 ** e
    t = Fr(1, 2)
    te = Fr(1, denom)
    h_frac = t - te
    tri = h_frac / 2
    two_tri = h_frac
    power_name = {5: "fifth powers", 6: "sixth powers"}[e]
    avoid = "ahe" if symbolic else ""
    names = dict(zip("ABPVYQWZR", labels(rng, 9, avoid=avoid)))
    A, B, P, V, Y, Q, W, Z, R = (names[x] for x in "ABPVYQWZR")
    if symbolic:
        dims = f"{P}{V} = h and {V}{A} = a"
        ask = f"Express {P}{W} and {Q}{Y} in terms of h"
        pw_txt, qy_txt, z_txt, wq_txt = f"({fmt(te)}) h", f"({fmt(h_frac)}) h", "(1/2) h", "(1/2) a"
        law_calc = f"a^{e} : ((1/2) a)^{e} = 1 : 1/{denom}"
        qy_calc = f"{P}{Z} - {P}{W} = (1/2 - 1/{denom}) h = ({fmt(h_frac)}) h"
        claims = [claim(f"{P}{W} / {P}{V}", "t**e", {"t": t, "e": e}, te),
                  claim(f"{Q}{Y} / {P}{V}", "t-t**e", {"t": t, "e": e}, h_frac),
                  claim(f"{A}{Q}{P} / {A}{P}{B}", "(t-t**e)/2", {"t": t, "e": e}, tri),
                  claim(f"({A}{Q}{P} + {B}{R}{P}) / {A}{P}{B}", "t-t**e", {"t": t, "e": e}, two_tri)]
        params_ = {"e": e, "symbolic": True}
    else:
        s = rng.choice([3, 5, 7, 9, 11, 13, 15, 17, 19, 21])
        u = rng.choice([3, 5, 7, 9, 11, 13, 15, 17, 19, 23, 25])
        pv, va = denom * s, 2 * u
        pz, pw, qy = pv // 2, s, pv // 2 - s
        dims = f"{P}{V} = {pv} and {V}{A} = {va}"
        ask = f"Find {P}{W} and {Q}{Y}"
        pw_txt, qy_txt, z_txt, wq_txt = str(pw), str(qy), str(pz), str(u)
        law_calc = f"{va}^{e} : {u}^{e} = 2^{e} : 1 = {denom} : 1"
        qy_calc = f"{P}{Z} - {P}{W} = {pz} - {pw} = {qy}"
        claims = [claim(f"{P}{W}", "s", {"s": s}, pw, "magnitude"),
                  claim(f"{Q}{Y}", "qy", {"qy": qy}, qy, "magnitude"),
                  claim(f"{A}{Q}{P} / {A}{P}{B}", "(t-t**e)/2", {"t": t, "e": e}, tri),
                  claim(f"({A}{Q}{P} + {B}{R}{P}) / {A}{P}{B}", "t-t**e", {"t": t, "e": e}, two_tri)]
        params_ = {"e": e, "symbolic": False, "pv": pv, "va": va}
    prompt = (f"A figure is bounded by a chord {A}{B} and a convex arc. {V} is the midpoint of {A}{B}, {P} is the "
              f"point of the arc on the line through {V} that bisects chords parallel to {A}{B}, with {dims}. "
              f"For any point {W} on {P}{V} with half-chord {W}{Q} parallel to {A}{B}, the distances from {P} "
              f"satisfy {P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e} (as the {power_name} of the half-chords). Let {Y} "
              f"be the midpoint of {P}{A}; the line through {Y} parallel to {P}{V} meets the arc at {Q}, and {Q}{W} "
              f"is parallel to {A}{B}. Point {R} is constructed in the same way over {P}{B}. {ask}, and find the "
              f"ratio of triangle {A}{Q}{P} to triangle {A}{P}{B}, and of triangles {A}{Q}{P} and {B}{R}{P} together "
              f"to triangle {A}{P}{B}.")
    proof = (f"Let the line through {Y} parallel to {A}{B} meet {P}{V} at {Z}. Since {Y} is the midpoint of {P}{A} "
             f"and {Z}{Y} is parallel to {V}{A}, {Z} is the midpoint of {P}{V} by "
             f"{c('intercept', 'a parallel line cutting two sides of a triangle proportionally')}, and by "
             f"{c('midpoint_thm', 'the midline theorem')} {Z}{Y} is half of {V}{A}: {P}{Z} = {z_txt} and "
             f"{Z}{Y} = {wq_txt}.\n\n"
             f"Since {Q}{Y} is parallel to {P}{V} and {W}{Q} is parallel to {Z}{Y}, {W}{Q}{Y}{Z} is a parallelogram, "
             f"so {c('opposite_sides', f'{W}{Q} = {Z}{Y} = {wq_txt} and {Q}{Y} = {W}{Z}')}.\n\n"
             f"Be careful here: {Q}{Y} is not half of {P}{V} (that is {P}{Z}, not {Q}{Y}), and {W} is not the "
             f"midpoint of {P}{V}. Instead, apply the stated law directly: "
             f"{c('power_law', f'{P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e}')} = {law_calc}. Hence {P}{W} = {pw_txt}.\n\n"
             f"Therefore {Q}{Y} = {W}{Z} = {qy_calc}. Notice that {Q}{Y} is ({fmt(h_frac)}) of {P}{V}.\n\n"
             f"Now compare areas without assuming similarity (triangle {A}{Q}{P} is not similar to {A}{P}{B}). "
             f"The line {Q}{Y} is parallel to {P}{V} and divides triangle {A}{Q}{P} into triangles {P}{Q}{Y} and "
             f"{A}{Q}{Y} on common base {Q}{Y}. Their heights over line {Q}{Y} sum to the distance d of {A} from "
             f"line {P}{V}, which is the height of triangle {A}{P}{V} over {P}{V}. By "
             f"{c('triangle_area', 'half base times height')} and {c('area_add', 'additivity of areas')}, "
             f"{A}{Q}{P} = (1/2) {Q}{Y} * d and {A}{P}{V} = (1/2) {P}{V} * d, so {A}{Q}{P} : {A}{P}{V} = "
             f"{Q}{Y} : {P}{V} = {fmt(h_frac)}. Since {V} bisects {A}{B}, "
             f"{c('equal_heights', 'triangles of equal height are as their bases')}, giving {A}{P}{B} = 2 * {A}{P}{V}. "
             f"Thus {A}{Q}{P} : {A}{P}{B} = {fmt(h_frac)} : 2 = {ratio(tri)}.\n\n"
             f"By symmetry the construction over {P}{B} gives {B}{R}{P} : {A}{P}{B} = {ratio(tri)} as well, so "
             f"together ({A}{Q}{P} + {B}{R}{P}) : {A}{P}{B} = {ratio(two_tri)}.")
    theorems = ["Euclid VI.2", "Euclid I.34", "Euclid VI.1", "Euclid I.41"]
    if force_restricted:
        cite = Cite(True)
        # Re-run with tracked cite inside restricted wrapper below
        raise AssertionError("use restricted() wrapper")
    return prompt, proof, params_, claims, theorems


FRAC_PAIRS = [(1, 3), (2, 3), (1, 5), (2, 5), (3, 5), (4, 5), (2, 7), (3, 7), (5, 7), (6, 7), (3, 10), (7, 10)]


def g_power_fractional(rng, c):
    """Fractional power law k = 3/2 (strictly convex outward arc) using exact squares t = p^2/q^2.

    Consumes the same rng.choice call as the initial v6 release so the 20 existing k = 3/2 records
    and every subsequent family keep their exact seeds and IDs; the invalid k = 1/2 branch was removed.
    """
    _unused = rng.choice(["3/2", "1/2"])
    kind = "3/2"
    while True:
        p, q = rng.choice(FRAC_PAIRS)
        if math.gcd(p, q) != 1:
            continue
        t = Fr(p * p, q * q)
        pw = Fr(p ** 3, q ** 3)
        qy = t - pw
        tri = qy / 2
        if qy > 0 and ratios_ok([{"kind": "ratio", "value": fmt(x)} for x in (t, pw, qy, tri)]):
            if not any(bad_substring(fmt(x)) for x in (t, pw, qy, tri)):
                break
    names = dict(zip("ABPVYQWZ", labels(rng, 8, avoid="ahe")))
    A, B, P, V, Y, Q, W, Z = (names[x] for x in "ABPVYQWZ")
    m, n_ = t.numerator, t.denominator - t.numerator
    law_stmt = f"{P}{V}^2 : {P}{W}^2 = {V}{A}^3 : {W}{Q}^3"
    law_step = (f"{P}{V}^2 : {P}{W}^2 = a^3 : (({fmt(t)}) a)^3 = 1 : ({fmt(t)})^3 = "
                f"1 : ({fmt(Fr(p, q))})^6, so taking positive ratios {P}{V} : {P}{W} = 1 : ({fmt(Fr(p, q))})^3 = "
                f"1 : {fmt(pw)}")
    order_step = (f"Since 0 < {fmt(Fr(p, q))} < 1, we have ({fmt(Fr(p, q))})^3 < ({fmt(Fr(p, q))})^2, so "
                  f"{P}{W} < {P}{Z} and {Q}{Y} = {W}{Z} = {P}{Z} - {P}{W} = ({fmt(t)} - {fmt(pw)}) h = ({fmt(qy)}) h")
    desc = "a convex arc"
    prompt = (f"A figure is bounded by a chord {A}{B} and {desc}. {V} is the midpoint of {A}{B}, {P} lies on "
              f"the line through {V} that bisects chords parallel to {A}{B}, and {P}{V} = h, {V}{A} = a. For any "
              f"point {W} on {P}{V} with half-chord {W}{Q} parallel to {A}{B}, {law_stmt}. Point {Y} lies on {P}{A} "
              f"with {P}{Y} : {Y}{A} = {m} : {n_}; the line through {Y} parallel to {P}{V} meets the arc at {Q}, "
              f"and {Q}{W} is parallel to {A}{B}. Express {P}{W} and {Q}{Y} in terms of h, and find the ratio of "
              f"triangle {A}{Q}{P} to triangle {A}{P}{B}, for every such figure.")
    proof = (f"Let the line through {Y} parallel to {A}{B} meet {P}{V} at {Z}. In triangle {P}{V}{A}, {Z}{Y} is "
             f"parallel to {V}{A}, so {c('intercept', f'{P}{Z} : {P}{V} = {P}{Y} : {P}{A}')} = {m} : {m + n_} = "
             f"{fmt(t)}, and by {c('equiangular', 'equiangular triangles')} {Z}{Y} : {V}{A} = {fmt(t)}. Hence "
             f"{P}{Z} = ({fmt(t)}) h and {Z}{Y} = ({fmt(t)}) a.\n\n"
             f"Quadrilateral {W}{Q}{Y}{Z} has opposite sides parallel ({Q}{Y} parallel to {P}{V}, {W}{Q} parallel "
             f"to {Z}{Y}), so it is a parallelogram and "
             f"{c('opposite_sides', f'{W}{Q} = {Z}{Y} = ({fmt(t)}) a and {Q}{Y} = {W}{Z}')}.\n\n"
             f"Apply the stated law: {c('root_law', law_step)}. So {P}{W} = ({fmt(pw)}) h.\n\n"
             f"{order_step}.\n\n"
             f"Now the areas. Line {Q}{Y} is parallel to {P}{V} and separates triangle {A}{Q}{P} into triangles "
             f"{P}{Q}{Y} and {A}{Q}{Y} on common base {Q}{Y}; their heights over line {Q}{Y} add up to the "
             f"distance d of {A} from line {P}{V}. By {c('triangle_area', 'half base times height')} and "
             f"{c('area_add', 'additivity of areas')}, {A}{Q}{P} : {A}{P}{V} = {Q}{Y} : {P}{V} = {fmt(qy)}. "
             f"Since {V} bisects {A}{B}, {c('equal_heights', 'triangles of equal height are as their bases')} "
             f"gives {A}{P}{B} = 2 * {A}{P}{V}. Therefore\n\n"
             f"{A}{Q}{P} : {A}{P}{B} = {fmt(qy)} : 2 = {ratio(tri)}.\n\n"
             f"Both h and a cancel, so this holds for every such figure.")
    claims = [claim(f"{P}{W} / {P}{V}", "pw", {"pw": pw}, pw),
              claim(f"{Q}{Y} / {P}{V}", "qy", {"qy": qy}, qy),
              claim(f"{A}{Q}{P} / {A}{P}{B}", "qy/2", {"qy": qy}, tri)]
    return prompt, proof, {"p": p, "q": q, "k": kind}, claims, [
        "Euclid VI.2", "Euclid VI.4", "Euclid I.34", "Euclid VI.1"]


PITFALL_KINDS = ("wrong_midline", "false_similarity", "wrong_half_chord", "wrong_ratio_const")


def g_power_pitfall_check(rng, c):
    """Refute concrete Round-4 errors on e in {3, 4} power-law figures."""
    e = rng.choice(POWERS_TRAIN)
    m, n_ = clean_t_pair(rng, e)
    t = Fr(m, m + n_)
    te = t ** e
    h = t - te
    tri = h / 2
    kind = rng.choice(PITFALL_KINDS)
    names = dict(zip("ABPVYQWZ", labels(rng, 8, avoid="ahe")))
    A, B, P, V, Y, Q, W, Z = (names[x] for x in "ABPVYQWZ")
    power_name = {3: "cubes", 4: "fourth powers"}[e]
    if kind == "wrong_midline":
        wrong = t / 2
        said = (f"{Q}{Y} = ({fmt(t)}) {P}{V}, because {Z}{Y} is parallel to {V}{A} and {Q} sits on line {P}{Z}, "
                f"so {A}{Q}{P} : {A}{P}{B} = {fmt(wrong)}")
        why = (f"In fact {P}{Z} = ({fmt(t)}) h, not {Q}{Y}. The point {Q} lies on the arc at distance "
               f"{P}{W} = ({fmt(te)}) h from {P}, so {Q}{Y} = {P}{Z} - {P}{W} = ({fmt(h)}) h, strictly less than "
               f"({fmt(t)}) h.")
    elif kind == "false_similarity":
        wrong = t * t
        said = (f"triangle {A}{Q}{P} is similar to triangle {A}{P}{B} with side ratio {fmt(t)}, so "
                f"{A}{Q}{P} : {A}{P}{B} = {fmt(wrong)}")
        why = (f"The triangles are not similar: their heights along {P}{V} and the base ratio do not match, "
               f"and {Q} does not force matching angles. The actual ratio comes from the parallel line {Q}{Y} "
               f"cutting {A}{Q}{P} along base {Q}{Y}, giving {Q}{Y} : (2 {P}{V}) = {ratio(tri)}.")
    elif kind == "wrong_half_chord":
        wrong = (t - (t / 2) ** e) / 2
        said = (f"{W}{Q} is half of {Z}{Y}, namely ({fmt(t / 2)}) a, which leads to {A}{Q}{P} : {A}{P}{B} = "
                f"{fmt(wrong)}")
        why = (f"Quadrilateral {W}{Q}{Y}{Z} is a parallelogram ({Q}{Y} parallel to {P}{V}, {W}{Q} parallel to "
               f"{Z}{Y}), so its opposite sides are equal: {W}{Q} = {Z}{Y} = ({fmt(t)}) a, not half of it.")
    else:
        wrong = t
        said = (f"since {Q}{Y} : {P}{V} = {fmt(h)}, the ratio {A}{Q}{P} : {A}{P}{B} is directly {fmt(t)} "
                f"by comparing bases {P}{Y} : {P}{A}")
        why = (f"Comparing {P}{Y} : {P}{A} ignores both the factor of 2 between {A}{P}{B} and {A}{P}{V} and the "
               f"actual height {Q}{Y} = ({fmt(h)}) h. The correct area ratio is {Q}{Y} : (2 {P}{V}) = {ratio(tri)}.")
    # Ensure wrong value isn't banned or equal to WRONG_ANSWERS / true
    if wrong == tri or not not_wrong(wrong) or bad_substring(fmt(wrong)):
        return g_power_pitfall_check(rng, c)
    prompt = (f"A figure is bounded by a chord {A}{B} and a convex arc. {V} is the midpoint of {A}{B}, {P} lies on "
              f"the line through {V} bisecting chords parallel to {A}{B}, with {P}{V} = h, {V}{A} = a, and "
              f"{P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e} (distances from {P} as the {power_name} of half-chords). "
              f"{Y} lies on {P}{A} with {P}{Y} : {Y}{A} = {m} : {n_}; the line through {Y} parallel to {P}{V} meets "
              f"the arc at {Q}, and {Q}{W} is parallel to {A}{B}. Someone claims that {said}. Check the claim by "
              f"computing from scratch and state the true ratio {A}{Q}{P} : {A}{P}{B}.")
    proof = (f"Compute independently. Draw {Z}{Y} parallel to {A}{B} meeting {P}{V} at {Z}. By "
             f"{c('intercept', 'proportional division')} and {c('equiangular', 'equiangular triangles')}, "
             f"{P}{Z} = ({fmt(t)}) h and {Z}{Y} = ({fmt(t)}) a. Since {W}{Q}{Y}{Z} is a parallelogram, "
             f"{c('opposite_sides', f'{W}{Q} = {Z}{Y} = ({fmt(t)}) a and {Q}{Y} = {W}{Z}')}.\n\n"
             f"By the stated law, {c('power_law', f'{P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e}')} = "
             f"1 : {fmt(te)}, so {P}{W} = ({fmt(te)}) h and {Q}{Y} = {P}{Z} - {P}{W} = ({fmt(h)}) h.\n\n"
             f"Splitting triangle {A}{Q}{P} along {Q}{Y} parallel to {P}{V} gives {A}{Q}{P} : {A}{P}{V} = "
             f"{Q}{Y} : {P}{V} = {fmt(h)}, and since {V} bisects {A}{B}, {A}{P}{B} = 2 * {A}{P}{V}, so "
             f"{A}{Q}{P} : {A}{P}{B} = {ratio(tri)}.\n\n"
             f"The claim gives {fmt(wrong)}, whereas the computation gives {fmt(tri)}. The claim is false, and "
             f"the computed ratio {fmt(tri)} stands. {why}")
    claims = [claim(f"{P}{W} / {P}{V}", "t**e", {"t": t, "e": e}, te),
              claim(f"{Q}{Y} / {P}{V}", "t-t**e", {"t": t, "e": e}, h),
              claim(f"{A}{Q}{P} / {A}{P}{B}", "(t-t**e)/2", {"t": t, "e": e}, tri)]
    return prompt, proof, {"m": m, "n": n_, "e": e, "pitfall": kind}, claims, [
        "Euclid VI.2", "Euclid VI.4", "Euclid I.34", "Euclid VI.1"]


# ---------- Pillar 2: Unprompted recursive filling ----------

KOCH_CONFIGS = [
    (3, 2, 3), (3, 3, 3), (3, 4, 3),
    (5, 2, 2), (5, 2, 3), (5, 3, 2), (5, 3, 3),
    (5, 5, 2), (5, 5, 3), (5, 6, 2), (5, 6, 3),
    (6, 5, 2), (6, 5, 3), (4, 3, 3), (4, 5, 3),
]


def double_reductio_text(c, total_name, base_name, q, M_ratio, q_name=None):
    q_s = fmt(q)
    M_s = fmt(M_ratio)
    return (f"Let s_n be the sum of all pieces through stage n, and let M = ({M_s}) {base_name}. "
            f"{c('series', 'Multiplying the finite geometric sum by its ratio and subtracting')} gives the "
            f"exact identity s_n + (({q_s}) / (1 - {q_s})) * (stage-n addition) = M, so s_n < M for every n and "
            f"M - s_n = ({fmt(q / (1 - q))}) * (stage-n addition).\n\n"
            f"{total_name} cannot be greater than M. Suppose {total_name} > M. Because each stage removes more "
            f"than half of what remains, {c('halving', 'the remainder eventually falls below any given magnitude')}. "
            f"Thus for some n the uncovered remainder {total_name} - s_n < {total_name} - M, implying s_n > M, "
            f"which contradicts s_n < M.\n\n"
            f"{total_name} cannot be less than M. Suppose {total_name} < M. Since {q_s} is at most one half, "
            f"the gap M - s_n decreases by at least a factor of two (in fact multiplied by {q_s}) at each stage, "
            f"so for some n we get M - s_n < M - {total_name}, implying s_n > {total_name}. But the non-overlapping "
            f"pieces lie inside {total_name}, so {c('area_add', 'a part is less than the whole')} gives "
            f"s_n < {total_name}, a contradiction.\n\n"
            f"Therefore {total_name} = M = ({M_s}) {base_name}.")


def g_open_koch(rng, c):
    """Unprompted recursive filling of a stepped polygonal star figure."""
    while True:
        s, m, b = rng.choice(KOCH_CONFIGS)
        first = Fr(b, s * s)
        q = Fr(m, s * s)
        if q >= Fr(1, 2):
            continue
        add_total = Fr(b, s * s - m)
        total = 1 + add_total
        vals = [first, q, add_total, total, q / (1 - q)]
        if ratios_ok([], extra=vals) and all(not_wrong(v) for v in (q, add_total, total)):
            if not any(bad_substring(fmt(v)) for v in vals):
                break
    A, B, C = labels(rng, 3)
    T = f"T"
    prompt = (f"Start with triangle {A}{B}{C} of area {T}. On each of {b} chosen outer sides, attach outward a "
              f"similar triangle of linear scale 1/{s} (lying inside a bounding cap of less than twice its area "
              f"on that side). In turn, along the boundary of each attached triangle and its side, {m} outer "
              f"segments each receive a further similar triangle scaled down by 1/{s} in the same way, and this "
              f"construction continues without end. Let F be the whole resulting non-overlapping figure. Find the "
              f"ratio of F to triangle {A}{B}{C}.")
    q_s = fmt(q)
    proof = (f"The plan. Decompose F by stages starting from the base triangle {A}{B}{C} and adding each "
             f"generation of non-overlapping outer triangles, bound the remaining cap at every stage using the "
             f"bounding area, sum the finite progression, and prove exact equality by double contradiction.\n\n"
             f"First stage. Each triangle attached at stage 1 is similar to {A}{B}{C} with linear scale 1/{s}, so "
             f"by {c('similar_areas', 'similar triangles are as the squares on corresponding sides')} its area is "
             f"(1/{s})^2 * {T} = (1/{s * s}) {T}. There are {b} such triangles, giving stage-1 area "
             f"a_1 = ({fmt(first)}) {T}.\n\n"
             f"Later stages. Each stage replaces every previous added triangle by {m} outer segments, each carrying "
             f"a similar triangle scaled by 1/{s} (area factor 1/{s * s}). Thus the total area added at stage n + 1 "
             f"is {m} * (1/{s * s}) = {q_s} times the area added at stage n: a_n = ({fmt(first)}) * ({q_s})^(n-1) {T}.\n\n"
             f"Finite sum. By {c('series', 'multiplying the finite sum by its ratio and subtracting')}, the area "
             f"of the base triangle plus the first n stages is s_n = {T} + ({fmt(first)}) {T} * (1 - ({q_s})^n) / "
             f"(1 - {q_s}). Since ({fmt(first)}) / (1 - {q_s}) = {fmt(add_total)}, this simplifies to "
             f"s_n = ({fmt(total)}) {T} - ({fmt(add_total)}) * ({q_s})^n {T}. Setting M = ({fmt(total)}) {T}, "
             f"we have s_n < M for every n and M - s_n = ({fmt(add_total)}) * ({q_s})^n {T}.\n\n"
             f"Each stage covers more than half of the remaining cap on every active segment (each attached "
             f"triangle exceeds half of its bounding cap, and {q_s} < 1/2). Thus F cannot be greater than M: if "
             f"F > M, by {c('halving', 'repeatedly removing more than half leaves less than any given magnitude')} "
             f"some stage would leave F - s_n < F - M, so s_n > M, contradicting s_n < M. Likewise F cannot be "
             f"less than M: if F < M, since {q_s} < 1/2 the gap M - s_n eventually drops below M - F, giving "
             f"s_n > F, contradicting {c('area_add', 'a part is less than the whole')} (s_n < F).\n\n"
             f"Hence F = ({fmt(total)}) {T}, so F : {A}{B}{C} = {ratio(total)}.")
    claims = [claim("ratio of consecutive stages", "m/s**2", {"m": m, "s": s}, q),
              claim("F / T", "1+b/(s**2-m)", {"b": b, "s": s, "m": m}, total)]
    return prompt, proof, {"s": s, "m": m, "b": b}, claims, [
        "Euclid VI.19", "Euclid IX.35", "Euclid X.1", "common notion 5"]


SELFSIM_TRAIN = [
    (1, 5, 2), (2, 5, 2), (1, 6, 2), (2, 7, 2), (3, 7, 2), (3, 10, 2),
    (3, 11, 2), (4, 11, 2), (5, 11, 2), (5, 12, 2),
    (1, 5, 3), (2, 7, 3), (1, 6, 3), (3, 10, 3), (3, 11, 3), (4, 11, 3),
]


def selfsim_region_core(rng, c, pool, mode="open", force_d=None):
    """Self-similar region S over base AB and apex P, with d similar sub-regions of linear scale u/v."""
    while True:
        u, v, d = rng.choice(pool)
        if force_d is not None:
            d = force_d
        r = Fr(u * u, v * v)
        q = d * r
        if q >= Fr(1, 2):
            continue
        M_ratio = Fr(1) / (1 - q)
        vals = [Fr(u, v), r, q, M_ratio, q / (1 - q)]
        if ratios_ok([], extra=vals) and all(not_wrong(x) for x in (q, M_ratio)):
            if not any(bad_substring(fmt(x)) for x in vals):
                break
    if d == 2:
        A, B, P, E, G = labels(rng, 5)
        sub_desc = f"over the two sides {A}{P} and {P}{B}"
        sub_names = f"on {A}{P} and {P}{B}"
        poly_name = f"triangle {A}{B}{P}"
        par_desc = f"inside the parallelogram {A}{B}{G}{E} on base {A}{B} with {P} on {E}{G}"
        count_word = "two"
    elif d == 3:
        A, B, P, Q, E, G = labels(rng, 6)
        sub_desc = f"over the three outer sides {A}{P}, {P}{Q} and {Q}{B}"
        sub_names = f"on {A}{P}, {P}{Q} and {Q}{B}"
        poly_name = f"quadrilateral {A}{B}{Q}{P}"
        par_desc = (f"inside a bounding region on {A}{B} of area less than twice {poly_name} "
                    f"(the base figure {poly_name} takes more than half of S)")
        count_word = "three"
    else:
        raise ValueError(d)
    T = "T"
    if mode == "open":
        prompt = (f"A region S is bounded by a base {A}{B} and a convex arch forming {poly_name} of area {T}. "
                  f"The region lies {par_desc}. Outside {poly_name} lie {count_word} non-overlapping smaller "
                  f"regions {sub_desc}, each geometrically similar to S with linear scale {u} : {v} relative to "
                  f"{A}{B}. Find the exact ratio of S to {poly_name}.")
    elif mode == "L4":
        prompt = (f"A region S is bounded by base {A}{B} and a convex arch forming {poly_name} of area {T}, "
                  f"lying {par_desc}. Outside {poly_name} lie {count_word} smaller regions {sub_desc}, each "
                  f"similar to S with linear scale {u} : {v}. Find S : {poly_name}.\n\n"
                  f"Hints: (1) Split S into {poly_name} and the {count_word} similar sub-regions {sub_names}, "
                  f"and repeat on each. (2) Use similarity of areas to find each new piece as a fraction of its "
                  f"parent, and sum the geometric progression across stages. (3) Show {poly_name} is more than "
                  f"half of S (using the parallelogram), and close with double contradiction that S is neither "
                  f"greater nor less than the sum.")
    elif mode == "L3":
        prompt = (f"A region S is bounded by base {A}{B} and a convex arch forming {poly_name} of area {T}, "
                  f"lying {par_desc}. Outside {poly_name} lie {count_word} smaller regions {sub_desc}, each "
                  f"similar to S with linear scale {u} : {v}. Find S : {poly_name}.\n\n"
                  f"Hints: (1) Split S into {poly_name} and the {count_word} smaller regions {sub_names}, "
                  f"repeating inductively. (2) Compute the area ratio of one sub-triangle to its parent from "
                  f"the linear scale {u} : {v}.")
    elif mode == "L2":
        prompt = (f"A region S is bounded by base {A}{B} and a convex arch forming {poly_name} of area {T}, "
                  f"lying {par_desc}. Outside {poly_name} lie {count_word} smaller regions {sub_desc}, each "
                  f"similar to S with linear scale {u} : {v}. Find S : {poly_name}.\n\n"
                  f"Hints: Split S into {poly_name} and the {count_word} smaller regions {sub_names}. Each "
                  f"inscribed piece in a sub-region has {fmt(r)} of its parent's area; prove this ratio from "
                  f"the given linear scale, then finish the proof.")
    elif mode == "L1":
        prompt = (f"A region S is bounded by base {A}{B} and a convex arch forming {poly_name} of area {T}, "
                  f"lying {par_desc}. Outside {poly_name} lie {count_word} smaller regions {sub_desc}, each "
                  f"similar to S with linear scale {u} : {v}. Find S : {poly_name}.\n\n"
                  f"Hint: Begin by splitting S into {poly_name} and the {count_word} smaller regions {sub_names}, "
                  f"and apply the same construction inside them.")
    else:
        raise ValueError(mode)
    poly_cap = poly_name[0].upper() + poly_name[1:]
    half_text = (f"{poly_cap} shares base {A}{B} with parallelogram {A}{B}{G}{E} and has vertex {P} on the "
                 f"opposite side {E}{G}, so by {c('parallelogram_area', 'a triangle between the same parallels is half the parallelogram')} "
                 f"{poly_name} = (1/2) {A}{B}{G}{E}. Since S lies inside {A}{B}{G}{E}, "
                 f"{c('area_add', 'a part is less than the whole')} gives S < {A}{B}{G}{E}, hence {poly_name} > (1/2) S."
                 if d == 2 else
                 f"By the given enclosure, {poly_name} is more than half of S (and each scaled copy takes more "
                 f"than half of its own sub-region).")
    proof = (f"The plan. Decompose S into {poly_name} and the {count_word} non-overlapping sub-regions {sub_names}, "
             f"find the stage area ratio from similarity, sum the finite progression, verify that each stage "
             f"removes more than half of what remains, and close by double contradiction.\n\n"
             f"The split. {c('area_add', 'Areas of non-overlapping parts add')}, so S = {poly_name} plus the "
             f"{count_word} smaller regions {sub_names}. They are added to {poly_name}, never subtracted.\n\n"
             f"Area ratio. Each smaller region is similar to S with linear scale {u} : {v}, so its inscribed "
             f"base piece is similar to {poly_name} with the same linear scale. By "
             f"{c('similar_areas', 'similar figures are as the squares on corresponding sides')}, each new piece "
             f"has area ({u}/{v})^2 = {fmt(r)} of its parent's area.\n\n"
             f"Counting stages. Stage 0 is {poly_name} (area {T}). Each piece spawns {d} new pieces at the next "
             f"stage, so stage n adds {d}^n pieces of area ({fmt(r)})^n {T} each, giving total stage-n area "
             f"({fmt(q)})^n {T}. The progression ratio is {d} * {fmt(r)} = {fmt(q)} (remembering to multiply by "
             f"the branching factor {d}).\n\n"
             f"More than half. {half_text} Repeating this inside every sub-region shows that each stage removes "
             f"more than half of what remains of S.\n\n"
             f"Finite sum and double contradiction. "
             f"{double_reductio_text(c, 'S', T, q, M_ratio)}\n\n"
             f"Thus S : {poly_name} = {ratio(M_ratio)}.")
    claims = [claim("area ratio per piece", "u**2/v**2", {"u": u, "v": v}, r),
              claim("progression ratio", "d*u**2/v**2", {"d": d, "u": u, "v": v}, q),
              claim("S / T", "1/(1-d*u**2/v**2)", {"d": d, "u": u, "v": v}, M_ratio)]
    params_ = {"u": u, "v": v, "d": d, "curriculum_level": "L0" if mode == "open" else mode}
    return prompt, proof, params_, claims, [
        "Euclid VI.19", "Euclid I.41", "Euclid IX.35", "Euclid X.1", "common notion 5"]


def g_open_selfsimilar(rng, c):
    return selfsim_region_core(rng, c, SELFSIM_TRAIN, mode="open")


def g_open_circle_exhaust(rng, c):
    """Open circular segment exhaustion task (no split/midpoint/series hints in prompt)."""
    t, L, n = v5.setup(rng)
    n["tan"] = True
    A, B, P, D, V, Q, Y, O, R = (n[x] for x in "ABPDVQYOR")
    prompt = (f"In a circle with centre {O}, chord {A}{B} cuts off a segment smaller than a semicircle. "
              f"Point {P} lies on the arc where the tangent is parallel to {A}{B}. The diameter {P}{D} = {L['PD']} "
              f"meets {A}{B} at {V} with {P}{V} = {L['PV']}. Find two exact bounds between which the ratio of "
              f"the circular segment on {A}{B} to triangle {A}{P}{B} must lie, and prove how repeated refinement "
              f"makes the gap between the bounds smaller than any given magnitude.")
    text, r, big, small = v5.areas(c, L, n, t)
    whole = c("area_add", "areas of non-overlapping parts add, and a part is less than the whole")
    proof = (f"The plan. Divide the segment along chords {A}{P} and {P}{B} into triangle {A}{P}{B} and two "
             f"smaller segments on {A}{P} and {P}{B}, place points {Q} and {R} on those arcs where their tangents "
             f"are parallel to {A}{P} and {P}{B} (with {Y} the midpoint of {A}{P}), compute both new triangles, "
             f"and trap the whole segment between an inscribed lower bound and a parallelogram upper bound.\n\n"
             f"Since {whole}, segment = {A}{P}{B} + segment on {A}{P} + segment on {P}{B}.\n\n"
             f"{v5.chain(c, L, n)}\n\n{text}\n\n"
             f"Lower bound. Triangles {A}{Q}{P} and {B}{R}{P} lie inside the two smaller segments, so "
             f"segment > {A}{P}{B} + {A}{Q}{P} + {B}{R}{P} = {big} + {2 * small} = {big + 2 * small}.\n\n"
             f"Upper bound. {v5.more_half(c, n, A, P, Q)} Thus segment on {A}{P} < 2 * {A}{Q}{P}, and similarly "
             f"on {P}{B}, so segment < {A}{P}{B} + 2 * ({A}{Q}{P} + {B}{R}{P}) = {big} + {4 * small} = "
             f"{big + 4 * small}.\n\n"
             f"Dividing by {A}{P}{B} = {big}, the ratio lies strictly between {fmt(1 + 2 * r)} and "
             f"{fmt(1 + 4 * r)}.\n\n"
             f"Closing the gap. Repeating the exact same step on the four smaller segments on {A}{Q}, {Q}{P}, "
             f"{P}{R} and {R}{B} — and so on — always removes more than half of what remains (each triangle is "
             f"half of its tangent rectangle, which encloses its segment). By "
             f"{c('halving', 'what is left falls below any given magnitude when more than half is taken each time')}, "
             f"the difference between the upper and lower bounds shrinks below any chosen positive area. On a "
             f"circle the ratio changes at each stage and must be recomputed from the new lengths.")
    ps = {"s": small, "t": big}
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", ps, r),
              claim("lower bound", "(t+2*s)/t", ps, 1 + 2 * r),
              claim("upper bound", "(t+4*s)/t", ps, 1 + 4 * r)]
    return prompt, proof, v5.params(t), claims, [
        "Euclid III.18", "Euclid III.3", "Euclid VI.8", "Euclid I.47", "Euclid I.41", "Euclid X.1", "common notion 5"]


# ---------- Pillar 3: Double reductio (Prop. 23-24) ----------

def reductio_params(rng):
    while True:
        b = rng.choice([2, 3])
        den = rng.randint(6, 23)
        num = rng.randint(1, den // (2 * b))
        r = Fr(num, den)
        q = b * r
        if q >= Fr(1, 2) or math.gcd(num, den) != 1:
            continue
        M_ratio = Fr(1) / (1 - q)
        rem_factor = q / (1 - q)
        vals = [r, q, M_ratio, rem_factor]
        if ratios_ok([], extra=vals) and all(not_wrong(x) for x in (r, q, M_ratio)):
            if not any(bad_substring(fmt(x)) for x in vals):
                return b, r, q, M_ratio, rem_factor


def g_double_reductio(rng, c):
    """Explicit finite-sum identity s_n + (q/(1-q)) a_n = M and double reductio (Prop. 23-24)."""
    b, r, q, M_ratio, rem_factor = reductio_params(rng)
    A, B, P = labels(rng, 3)
    T = "T"
    prompt = (f"A convex region S sits on base {A}{B} inside a parallelogram whose opposite side is tangent at "
              f"{P}, with inscribed triangle {A}{B}{P} of area {T}. Repeatedly inscribing triangles inside the "
              f"remaining smaller regions adds {b} new triangles for every triangle of the previous stage, each "
              f"with area {fmt(r)} of its parent, and every inscribed triangle is more than half of its own "
              f"region. Prove by the finite-sum identity and double contradiction that S = ({fmt(M_ratio)}) {T}.")
    proof = (f"Stage count. Stage 0 is triangle {A}{B}{P} (area {T}). Because each triangle gives rise to {b} "
             f"new triangles each of ratio {fmt(r)}, stage n adds a_n = ({b}^n) * ({fmt(r)})^n {T} = "
             f"({fmt(q)})^n {T}. Thus the common ratio of stage totals is q = {b} * {fmt(r)} = {fmt(q)}.\n\n"
             f"Finite-sum identity (adding the remaining-tail term). Let s_n = {T} + a_1 + ... + a_n and "
             f"M = {T} / (1 - {fmt(q)}) = ({fmt(M_ratio)}) {T}. By "
             f"{c('series', 'multiplying the sum by q and subtracting')}, (1 - {fmt(q)}) s_n = {T} - {fmt(q)} a_n, "
             f"so adding ({fmt(rem_factor)}) a_n to both sides yields the exact identity:\n\n"
             f"s_n + ({fmt(rem_factor)}) a_n = ({fmt(M_ratio)}) {T} = M.\n\n"
             f"In particular, since a_n > 0, we have s_n < M for every n, and M - s_n = ({fmt(rem_factor)}) a_n.\n\n"
             f"Each triangle occupies half of its tangent parallelogram (by "
             f"{c('parallelogram_area', 'triangle and parallelogram on the same base between parallels')}), which "
             f"contains its region, so each stage removes more than half of the remaining area.\n\n"
             f"First contradiction: suppose S > M. Let d = S - M > 0. By "
             f"{c('halving', 'taking more than half repeatedly leaves less than any given magnitude')}, there exists "
             f"n with S - s_n < d = S - M, which implies s_n > M. This contradicts s_n < M.\n\n"
             f"Second contradiction: suppose S < M. Let d = M - S > 0. Since {fmt(q)} < 1/2, the term "
             f"({fmt(rem_factor)}) a_n is multiplied by {fmt(q)} (less than one half) at each step, so for some n "
             f"we have M - s_n = ({fmt(rem_factor)}) a_n < d = M - S, giving s_n > S. Yet the inscribed triangles "
             f"are non-overlapping parts of S, so {c('area_add', 'a part is less than the whole')} gives s_n < S. "
             f"Contradiction.\n\n"
             f"Since S is neither greater than M nor less than M, we conclude S = M = ({fmt(M_ratio)}) {T}, so "
             f"S : {A}{B}{P} = {ratio(M_ratio)}.")
    claims = [claim("progression ratio", "b*r", {"b": b, "r": r}, q),
              claim("tail factor", "q/(1-q)", {"q": q}, rem_factor),
              claim("S / T", "1/(1-q)", {"q": q}, M_ratio)]
    return prompt, proof, {"b": b, "r": fmt(r)}, claims, [
        "Euclid I.41", "Euclid IX.35", "Euclid X.1", "common notion 5"]


# ---------- Pillar 4: Curriculum L4 -> L0 ----------

CURR_STATE = {"idx": 0}


def g_curr_guided(rng, c):
    mode = "L4" if (rng.random() < 0.5) else "L3"
    return selfsim_region_core(rng, c, SELFSIM_TRAIN, mode=mode, force_d=2)


def g_curr_partial(rng, c):
    mode = "L2" if (rng.random() < 0.5) else "L1"
    return selfsim_region_core(rng, c, SELFSIM_TRAIN, mode=mode, force_d=2)


def g_curr_open(rng, c):
    cite = Cite(True)
    prompt, proof, params_, claims, theorems = selfsim_region_core(rng, cite, SELFSIM_TRAIN, mode="open", force_d=2)
    facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
    return (f"{prompt}\n\n{rng.choice(v4.D_INTRO)}\n\n{facts}",
            proof + "\n\nOnly the listed facts were used.",
            params_, claims, theorems)


# ---------- Validation ----------

def v_power_numeric(rng, c):
    """Concrete integer lengths for power laws e in {3, 4}, t != 1/2."""
    e = rng.choice(POWERS_TRAIN)
    m, n_ = clean_t_pair(rng, e)
    d = m + n_
    t = Fr(m, d)
    te = t ** e
    h = t - te
    tri = h / 2
    s_scale = rng.choice([2, 3, 5, 7])
    u_scale = rng.choice([3, 5, 7, 11])
    pv = s_scale * (d ** e)
    va = u_scale * d
    pz = int(pv * t)
    zy = int(va * t)
    pw = int(pv * te)
    qy = pz - pw
    names = dict(zip("ABPVYQWZ", labels(rng, 8)))
    A, B, P, V, Y, Q, W, Z = (names[x] for x in "ABPVYQWZ")
    power_name = {3: "cubes", 4: "fourth powers"}[e]
    prompt = (f"A figure is bounded by a chord {A}{B} and a convex arc. {V} is the midpoint of {A}{B}, {P} lies "
              f"on the line through {V} bisecting chords parallel to {A}{B}, with {P}{V} = {pv} and {V}{A} = {va}. "
              f"Distances from {P} satisfy {P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e} (as the {power_name} of "
              f"half-chords). Point {Y} lies on {P}{A} with {P}{Y} : {Y}{A} = {m} : {n_}; the line through {Y} "
              f"parallel to {P}{V} meets the arc at {Q}, and {Q}{W} is parallel to {A}{B}. Find {P}{W}, {Q}{Y}, "
              f"and the ratio of triangle {A}{Q}{P} to triangle {A}{P}{B}.")
    proof = (f"Draw {Z}{Y} parallel to {A}{B} meeting {P}{V} at {Z}. By "
             f"{c('intercept', 'proportional division')} and {c('equiangular', 'equiangular triangles')}, "
             f"{P}{Z} = {pv} * {m}/{d} = {pz} and {Z}{Y} = {va} * {m}/{d} = {zy}.\n\n"
             f"Since {W}{Q}{Y}{Z} is a parallelogram, {c('opposite_sides', f'{W}{Q} = {Z}{Y} = {zy} and {Q}{Y} = {W}{Z}')}.\n\n"
             f"By the stated law, {P}{V} : {P}{W} = {va}^{e} : {zy}^{e} = {d}^{e} : {m}^{e}, so "
             f"{P}{W} = {pv} * {m}^{e}/{d}^{e} = {pw}. Then {Q}{Y} = {P}{Z} - {P}{W} = {pz} - {pw} = {qy}.\n\n"
             f"Splitting {A}{Q}{P} along {Q}{Y} parallel to {P}{V} gives {A}{Q}{P} : {A}{P}{V} = {Q}{Y} : {P}{V} "
             f"= {qy} : {pv}. Since {V} bisects {A}{B}, {A}{P}{B} = 2 * {A}{P}{V}, so "
             f"{A}{Q}{P} : {A}{P}{B} = {qy} : {2 * pv}{reduced(qy, 2 * pv)}.")
    claims = [claim(f"{P}{W}", "pw", {"pw": pw}, pw, "magnitude"),
              claim(f"{Q}{Y}", "qy", {"qy": qy}, qy, "magnitude"),
              claim(f"{A}{Q}{P} / {A}{P}{B}", "qy/(2*pv)", {"qy": qy, "pv": pv}, tri)]
    return prompt, proof, {"m": m, "n": n_, "e": e, "pv": pv, "va": va}, claims, [
        "Euclid VI.2", "Euclid VI.4", "Euclid I.34", "Euclid VI.1"]


def v_curr_three_way(rng, c):
    """Open L0 self-similar exhaustion with d = 3 sub-regions."""
    cite = Cite(True)
    pool3 = [x for x in SELFSIM_TRAIN if x[2] == 3]
    prompt, proof, params_, claims, theorems = selfsim_region_core(rng, cite, pool3, mode="open", force_d=3)
    facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
    return (f"{prompt}\n\n{rng.choice(v4.D_INTRO)}\n\n{facts}",
            proof + "\n\nOnly the listed facts were used.",
            params_, claims, theorems)


# ---------- Test: Held-out Transfer Suite (k = 5 STRICTLY HERE ONLY) ----------

def t_transfer_k5_letters(rng, c):
    return power_step_core(rng, c, e_pool=(5,))


def t_transfer_k5_midpoint(rng, c):
    if rng.random() < 0.5:
        return g_power_midpoint(rng, c, e=5)
    cite = Cite(True)
    prompt, proof, params_, claims, theorems = g_power_midpoint(rng, cite, e=5)
    facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
    return (f"{prompt}\n\n{rng.choice(v4.D_INTRO)}\n\n{facts}",
            proof + "\n\nOnly the listed facts were used.",
            params_, claims, theorems)


HELDOUT_SCALES = [(3, 13, 3), (4, 13, 3), (5, 13, 3), (2, 9, 3), (4, 15, 3), (3, 13, 2), (2, 9, 2), (4, 15, 2)]


def t_transfer_open_exhaust(rng, c):
    """Held-out L0 open exhaustion with scale factors disjoint from train."""
    cite = Cite(True)
    prompt, proof, params_, claims, theorems = selfsim_region_core(rng, cite, HELDOUT_SCALES, mode="open")
    facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
    return (f"{prompt}\n\n{rng.choice(v4.D_INTRO)}\n\n{facts}",
            proof + "\n\nOnly the listed facts were used.",
            params_, claims, theorems)


FAMILIES = {
    "train": {
        "P1": [g_power_step_letters, g_power_midpoint, g_power_fractional, restricted_g_power_step,
               g_power_pitfall_check],
        "P2": [g_open_koch, g_open_selfsimilar, g_open_circle_exhaust],
        "P3": [g_double_reductio],
        "P4": [g_curr_guided, g_curr_partial, g_curr_open],
    },
    "validation": {
        "V": [v_power_numeric, v_curr_three_way],
    },
    "test": {
        "T": [t_transfer_k5_letters, t_transfer_k5_midpoint, t_transfer_open_exhaust],
    },
}

QUOTAS = {
    "train": {
        "g_power_step_letters": 54,
        "g_power_midpoint": 54,
        "g_power_fractional": 42,
        "restricted_g_power_step": 42,
        "g_power_pitfall_check": 36,
        "g_open_koch": 42,
        "g_open_selfsimilar": 42,
        "g_open_circle_exhaust": 36,
        "g_double_reductio": 42,
        "g_curr_guided": 36,
        "g_curr_partial": 36,
        "g_curr_open": 54,
    },
    "validation": {
        "v_power_numeric": 50,
        "v_curr_three_way": 50,
    },
    "test": {
        "t_transfer_k5_letters": 40,
        "t_transfer_k5_midpoint": 40,
        "t_transfer_open_exhaust": 40,
    },
}

RESTRICTED_FAMILIES = {"restricted_g_power_step", "g_curr_open", "v_curr_three_way", "t_transfer_open_exhaust"}


def build(seed):
    held_out = fl.held_out_texts(fl.ROOT)
    rng = random.Random(seed)
    out, seen = {}, set()
    for split, groups in FAMILIES.items():
        rows = []
        for category, fns in groups.items():
            for fn in fns:
                name = fn.__name__
                want = QUOTAS[split][name]
                made, tries = 0, 0
                while made < want:
                    tries += 1
                    if tries > 400 * want:
                        sys.exit(f"{name}: cannot make {want} distinct clean records (made {made}).")
                    gseed = rng.randrange(2 ** 32)
                    style = made % len(ENDINGS)
                    prompt, completion, params_, claims, theorems = fn(random.Random(gseed), Cite(False))
                    # Append wording ending cleanly before numbered facts if present
                    if "\n\n" in prompt and any(intro in prompt for intro in v4.D_INTRO):
                        prompt = prompt.replace("\n\n", f" {ENDINGS[style]}\n\n", 1)
                    elif "\n\nHints:" in prompt or "\n\nHint:" in prompt:
                        prompt = prompt.replace("\n\n", f" {ENDINGS[style]}\n\n", 1)
                    else:
                        prompt = f"{prompt} {ENDINGS[style]}"
                    key = fl.norm(prompt)
                    if key in seen:
                        continue
                    if not ratios_ok(claims):
                        continue
                    if bad_substring(prompt + " " + completion, held_out=held_out):
                        continue
                    # Double check exact claim presence in completion
                    seen.add(key)
                    rid = f"{VERSION}-{split}-{name}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
                    rows.append({
                        "id": rid, "split": split, "category": category, "family_id": name,
                        "wording_style": style, "generation_seed": gseed, "theorems": theorems,
                        "prompt": prompt, "completion": completion, "parameters": params_,
                        "numeric_claims": claims,
                    })
                    made += 1
        found = fl.leaks(rows, held_out)
        if found:
            sys.exit(f"Leak check failed in {split}: {found[:5]}")
        out[split] = rows
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, default=HERE)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    splits = build(args.seed)
    files = {}
    for split, rows in splits.items():
        path = args.out / f"{split}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        files[path.name] = {
            "records": len(rows), "sha256": fl.sha256(path), "bytes": path.stat().st_size,
            "families": sorted({r["family_id"] for r in rows}),
        }
    fl.write_json(args.out / "manifest.json", {
        "version": "6.0", "seed": args.seed, "generator": "build_v6.py",
        "generator_sha256": fl.sha256(Path(__file__)), "files": files,
        "model_input_fields": ["prompt", "completion"],
        "metadata_not_for_model_prompt": [
            "category", "family_id", "wording_style", "generation_seed", "theorems",
            "parameters", "numeric_claims", "split",
        ],
        "forbidden_terms": fl.FORBIDDEN + EXTRA_FORBIDDEN,
        "forbidden_patterns": FORBIDDEN_RE,
        "banned_values": sorted(fmt(v) for v in BANNED_VALUES),
        "held_out_power": 5,
        "quotas": QUOTAS,
    })
    print(", ".join(f"{k}: {v['records']}" for k, v in files.items()))


if __name__ == "__main__":
    main()

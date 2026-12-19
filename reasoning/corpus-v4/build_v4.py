#!/usr/bin/env python3
"""Build corpus v4: the circle and Euclid XII.2 (design in DESIGN.md).

  python3 reasoning/corpus-v4/build_v4.py          writes train/validation/test.jsonl and manifest.json

The same chain of steps the premises question needs, on a figure known before Archimedes:
squared half-chords give lengths, lengths give areas of triangles, an inscribed triangle takes
more than half of its segment, and the double reductio of Euclid XII.2 closes the argument.
No parabola at all. Deterministic for a given --seed; families are split whole.
"""
import argparse
import hashlib
import json
import random
import re
import sys
from fractions import Fraction as Fr
from math import isqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "corpus-v3"))
import build_v3 as v3  # noqa: E402
import finetune_lora as fl  # noqa: E402

VERSION = "v4"
# v3's list, with Euclid XII.2 now allowed (decision of 2026-12-18), and no parabola anywhere.
EXTRA_FORBIDDEN = [w for w in v3.EXTRA_FORBIDDEN if w != "xii.2"] + ["parabola", "parabolic"]
FORBIDDEN_RE = v3.FORBIDDEN_RE
BANNED_VALUES = v3.BANNED_VALUES
ENDINGS = v3.ENDINGS
fmt, ratio, labels, claim, Cite = v3.fmt, v3.ratio, v3.labels, v3.claim, v3.Cite

FACTS = {
    "perp_bisect": "A diameter perpendicular to a chord bisects the chord and the arc it cuts off.",
    "semicircle": "The angle in a semicircle is a right angle.",
    "right_mean": "In a right triangle, the perpendicular from the right angle to the hypotenuse is the mean "
                  "proportional between the two parts into which it cuts the hypotenuse.",
    "tangent": "The line through the end of a diameter perpendicular to it touches the circle there.",
    "area_add": v3.FACTS["area_add"],
    "parallels": "A triangle on the same base as a parallelogram and between the same parallels is half of it.",
    "triangle_area": "The area of a triangle is half the rectangle on its base and its height.",
    "within": "An arc cut off by a chord, less than a semicircle, lies between the chord and the tangent "
              "parallel to it, and between the perpendiculars to the chord at its ends.",
    "halving": v3.FACTS["halving"],
    "fourth": "For any three magnitudes, the first two of the same kind, there is a fourth with the first to the "
              "second as the third to the fourth.",
    "alternate": "If four magnitudes of one kind are proportional, they are also proportional alternately.",
    "polygons": "Similar polygons inscribed in circles are to one another as the squares on the diameters.",
    "more_half": "A triangle inscribed in a segment less than a semicircle, with its vertex at the midpoint of the "
                 "arc, is more than half of the segment; a square inscribed in a circle is more than half of the "
                 "circle.",
    "circles": "Circles are to one another as the squares on their diameters.",
    "pythagoras": "In a right triangle the square on the hypotenuse equals the sum of the squares on the legs.",
}
D_INTRO = v3.D_INTRO


def reduced(x, y):
    """' = n : m' when x : y is not already in lowest terms, else ''."""
    r = Fr(x, y)
    return "" if (r.numerator, r.denominator) == (x, y) else f" = {ratio(r)}"


def chords(d):
    """Points of a diameter of length d whose perpendicular half-chord is a whole number: [(a, half)]."""
    return [(a, isqrt(a * (d - a))) for a in range(1, d) if isqrt(a * (d - a)) ** 2 == a * (d - a)]


DIAMETERS = [d for d in range(10, 70) if len(chords(d)) >= 4]


def half_chord_step(c, D, E, A, V, a, b, s=None):
    """The proof that VA^2 = DV * VE, with the numbers if given."""
    text = (f"The diameter {D}{E} is perpendicular to the chord, so "
            f"{c('perp_bisect', 'it bisects the chord')}. The angle {D}{A}{E} stands in a semicircle, so "
            f"{c('semicircle', 'it is a right angle')}, and {A}{V} is the perpendicular from that right angle to "
            f"the hypotenuse {D}{E}; hence {c('right_mean', f'{A}{V} is the mean proportional between {D}{V} and {V}{E}')}"
            f": {D}{V} : {V}{A} = {V}{A} : {V}{E}, that is {V}{A}^2 = {D}{V} * {V}{E}")
    if s is not None:
        text += f" = {a} * {b} = {a * b}, so {V}{A} = {s}"
    return text + "."


# ---------- A: squared half-chords give lengths ----------

def a_half_chord(rng, c):
    d = rng.choice(DIAMETERS)
    a, s = rng.choice(chords(d))
    b = d - a
    D, E, A, B, V = labels(rng, 5)
    prompt = (f"{D}{E} is a diameter of a circle, with {D}{E} = {d}. A chord {A}{B} is perpendicular to {D}{E} and "
              f"meets it at {V}, with {D}{V} = {a}. Find {V}{A} and the length of the chord {A}{B}, and prove the rule "
              f"you use.")
    proof = (f"{V}{E} = {D}{E} - {D}{V} = {d} - {a} = {b}.\n\n"
             f"{half_chord_step(c, D, E, A, V, a, b, s)}\n\n"
             f"Since {V} is the midpoint of {A}{B}, {A}{B} = 2 * {V}{A} = {2 * s}. The rule holds for every chord "
             f"perpendicular to a diameter: the square on the half-chord equals the rectangle on the two parts of "
             f"the diameter.")
    params = {"a": a, "b": b}
    claims = [claim(f"{V}{A}^2", "a*b", params, a * b, "magnitude"),
              claim(f"{A}{B}", "2*s", {"s": s}, 2 * s, "magnitude")]
    return prompt, proof, {"d": d, "a": a}, claims, ["Euclid III.3", "Euclid III.31", "Euclid VI.8"]


def a_chord_ratio(rng, c):
    while True:
        d = rng.randint(7, 30)
        a1, a2 = sorted(rng.sample(range(1, d), 2))
        p, q = a1 * (d - a1), a2 * (d - a2)
        r = Fr(p, q)
        if r != 1 and r not in BANNED_VALUES and 1 / r not in BANNED_VALUES:
            break
    D, E, A, B, C, F, V, W = labels(rng, 8)
    prompt = (f"In a circle with diameter {D}{E} = {d}, the chords {A}{B} and {C}{F} are perpendicular to {D}{E} at "
              f"{V} and {W}, with {D}{V} = {a1} and {D}{W} = {a2}. Find the ratio of the squares on the half-chords "
              f"{V}{A} and {W}{C}, and say which chord is longer.")
    proof = (f"{V}{E} = {d - a1} and {W}{E} = {d - a2}.\n\n"
             f"For the chord {A}{B}: {half_chord_step(c, D, E, A, V, a1, d - a1)} So {V}{A}^2 = {a1} * {d - a1} = "
             f"{p}.\n\n"
             f"The same argument for {C}{F}, with the right angle {D}{C}{E}, gives {W}{C}^2 = {D}{W} * {W}{E} = "
             f"{a2} * {d - a2} = {q}.\n\n"
             f"Therefore {V}{A}^2 : {W}{C}^2 = {p} : {q}{reduced(p, q)}, and the chord "
             f"{A + B if p > q else C + F} is the longer, since its half-chord has the larger square.")
    params = {"p": p, "q": q}
    claims = [claim(f"{V}{A}^2 / {W}{C}^2", "p/q", params, r)]
    return prompt, proof, {"d": d, "a1": a1, "a2": a2}, claims, ["Euclid III.31", "Euclid VI.8"]


# ---------- B: lengths give areas of triangles ----------

def b_apex(rng, c):
    while True:
        d = rng.randint(5, 30)
        a = rng.randint(1, d - 1)
        r, f = Fr(a, d - a), Fr(a, d)
        if r != 1 and not {r, 1 / r, f, 1 - f} & BANNED_VALUES:
            break
    D, E, A, B, V = labels(rng, 5)
    prompt = (f"{D}{E} is a diameter of a circle, with {D}{E} = {d}, and the chord {A}{B} is perpendicular to it at "
              f"{V}, with {D}{V} = {a}. Find the ratio of triangle {A}{D}{B} to triangle {A}{E}{B}, and what "
              f"fraction of the quadrilateral {A}{D}{B}{E} each of them is.")
    eq = c("triangle_area", "the area of a triangle is half its base times its height")
    proof = (f"Both triangles have the base {A}{B}. Since {D}{E} is perpendicular to {A}{B} at {V}, the height of "
             f"{A}{D}{B} from {D} is {D}{V} = {a}, and the height of {A}{E}{B} from {E} is {V}{E} = {d} - {a} = "
             f"{d - a}.\n\n"
             f"As {eq}, with the same base the two triangles are as their heights: {A}{D}{B} : {A}{E}{B} = "
             f"{D}{V} : {V}{E} = {a} : {d - a}{reduced(a, d - a)}.\n\n"
             f"The quadrilateral {A}{D}{B}{E} is made of these two triangles, which do not overlap, so "
             f"{c('area_add', 'its area is their sum')}, and its height on {A}{B} is in all {D}{E} = {d}. Hence "
             f"{A}{D}{B} is {fmt(f)} of the quadrilateral and {A}{E}{B} is {fmt(1 - f)} of it.")
    params = {"a": a, "d": d}
    claims = [claim(f"{A}{D}{B} / {A}{E}{B}", "a/(d-a)", params, r),
              claim(f"{A}{D}{B} / {A}{D}{B}{E}", "a/d", params, f),
              claim(f"{A}{E}{B} / {A}{D}{B}{E}", "(d-a)/d", params, 1 - f)]
    return prompt, proof, {"d": d, "a": a}, claims, ["Euclid I.41", "Euclid VI.1"]


def two_chords(rng):
    while True:
        d = rng.choice(DIAMETERS)
        (a, s), (b, t) = sorted(rng.sample(chords(d), 2))
        r = Fr(s * a, t * b)
        if r != 1 and r not in BANNED_VALUES and 1 / r not in BANNED_VALUES:
            return d, a, s, b, t, r


def b_two_chords(rng, c):
    d, a, s, b, t, r = two_chords(rng)
    D, E, A, B, C, F, V, W = labels(rng, 8)
    prompt = (f"{D}{E} is a diameter of a circle, with {D}{E} = {d}. The chords {A}{B} and {C}{F} are both "
              f"perpendicular to {D}{E}, meeting it at {V} and {W}, with {D}{V} = {a} and {D}{W} = {b}. Find the "
              f"areas of triangles {A}{D}{B} and {C}{D}{F}, and their ratio.")
    proof = (f"First the half-chords. {half_chord_step(c, D, E, A, V, a, d - a, s)} In the same way, with the right "
             f"angle {D}{C}{E}, {W}{C}^2 = {D}{W} * {W}{E} = {b} * {d - b} = {t * t}, so {W}{C} = {t}. Hence "
             f"{A}{B} = {2 * s} and {C}{F} = {2 * t}.\n\n"
             f"Next the heights. {D}{E} is perpendicular to both chords, so the height of triangle {A}{D}{B} from "
             f"{D} is {D}{V} = {a}, and that of {C}{D}{F} is {D}{W} = {b}.\n\n"
             f"Since {c('triangle_area', 'a triangle is half the rectangle on its base and height')}, "
             f"{A}{D}{B} = (1/2) * {2 * s} * {a} = {s * a} and {C}{D}{F} = (1/2) * {2 * t} * {b} = {t * b}.\n\n"
             f"So {A}{D}{B} : {C}{D}{F} = {s * a} : {t * b}{reduced(s * a, t * b)}. The ratio is compounded of the ratio of the "
             f"half-chords, {s} : {t}, and the ratio of the heights, {a} : {b}.")
    params = {"s": s, "t": t, "a": a, "b": b}
    claims = [claim(f"{A}{D}{B}", "s*a", params, s * a, "magnitude"),
              claim(f"{C}{D}{F}", "t*b", params, t * b, "magnitude"),
              claim(f"{A}{D}{B} / {C}{D}{F}", "(s*a)/(t*b)", params, r)]
    return prompt, proof, {"d": d, "a": a, "b": b}, claims, ["Euclid III.31", "Euclid VI.8", "Euclid I.41"]


# ---------- C: the inscribed figure takes more than half ----------

def c_more_than_half(rng, c):
    A, B, P, V, G, H, X = labels(rng, 7)
    prompt = (f"A chord {A}{B} cuts off a segment of a circle smaller than a semicircle, and {P} is the midpoint "
              f"of its arc. Prove that triangle {A}{P}{B} is more than half of the segment, and describe what is "
              f"left of the segment when the triangle is taken away.")
    proof = (f"Draw the diameter perpendicular to {A}{B}, meeting it at {V}. "
             f"{c('perp_bisect', 'It bisects the chord and the arc')}, so it passes through {P}, the midpoint of "
             f"the arc. The line through {P} perpendicular to that diameter "
             f"{c('tangent', 'touches the circle at the end of the diameter')}, so the tangent at {P} is parallel "
             f"to {A}{B}.\n\n"
             f"Draw the perpendiculars to {A}{B} at {A} and {B}, meeting the tangent at {G} and {H}. Then "
             f"{A}{B}{H}{G} is a rectangle. Since the segment is less than a semicircle, "
             f"{c('within', 'its arc lies between the chord and the tangent, and between the two perpendiculars')}, "
             f"so the whole segment lies inside the rectangle; as {c('area_add', 'a part is less than the whole')}, "
             f"the segment is less than the rectangle {A}{B}{H}{G}.\n\n"
             f"Triangle {A}{P}{B} has the base {A}{B} and its vertex {P} on {G}{H}, which is parallel to {A}{B}. "
             f"So {c('parallels', 'it is half of the parallelogram on the same base between the same parallels')}: "
             f"{A}{P}{B} = (1/2) {A}{B}{H}{G}. Hence {A}{P}{B} = (1/2) {A}{B}{H}{G} > (1/2) segment, that is, the "
             f"triangle is more than half of the segment.\n\n"
             f"What is left are the two segments cut off by the chords {A}{P} and {P}{B}, each smaller than a "
             f"semicircle. The same construction applies to each of them, with the midpoints of their arcs, and "
             f"again takes more than half of each. So at every step more than half of what remains is taken "
             f"away.")
    return prompt, proof, {}, [], ["Euclid III.1", "Euclid III.16", "Euclid I.41", "Euclid XII.2 (step)"]


def c_square_half(rng, c):
    A, B, C, D, E, F, G, H, O = labels(rng, 9)
    prompt = (f"The square {A}{B}{C}{D} is inscribed in a circle with centre {O}. Prove that the square is more "
              f"than half of the circle.")
    proof = (f"The diagonals {A}{C} and {B}{D} of the square are equal and bisect each other at right angles, so "
             f"their common midpoint is equally far from {A}, {B}, {C} and {D}. A point from which more than two "
             f"equal straight lines fall to a circle is its centre, so this point is {O}, and {A}{C}, {B}{D} are "
             f"diameters.\n\n"
             f"At {A}, {B}, {C}, {D} draw the lines perpendicular to these diameters; "
             f"{c('tangent', 'each touches the circle')}. They form a square {E}{F}{G}{H} around the circle, each "
             f"side parallel to a diagonal of {A}{B}{C}{D} and equal to the diameter.\n\n"
             f"The diagonal {B}{D} cuts {A}{B}{C}{D} into triangles {A}{B}{D} and {C}{B}{D}, and cuts {E}{F}{G}{H} "
             f"into two parallelograms on the base {B}{D}, one through {A} and one through {C}. Each triangle has "
             f"the base {B}{D} and lies between the same parallels as its parallelogram, so "
             f"{c('parallels', 'it is half of that parallelogram')}. Adding, "
             f"{c('area_add', 'areas of non-overlapping parts add')}, so the square {A}{B}{C}{D} is half of the "
             f"square {E}{F}{G}{H}.\n\n"
             f"The circle lies inside {E}{F}{G}{H} and is a part of it, so it is less than {E}{F}{G}{H}. Therefore "
             f"{A}{B}{C}{D} = (1/2) {E}{F}{G}{H} > (1/2) circle.")
    return prompt, proof, {}, [], ["Euclid III.31", "Euclid III.16", "Euclid I.41", "Euclid XII.2 (step)"]


# ---------- D: Euclid XII.2 by exhaustion ----------

DIAMETER_PAIRS = [(p, q) for p in range(2, 10) for q in range(p + 1, 12)
                  if Fr(p, q).denominator == q and Fr(p * p, q * q) not in BANNED_VALUES
                  and Fr(q * q, p * p) not in BANNED_VALUES]


def d_circles(rng, c):
    p, q = rng.choice(DIAMETER_PAIRS)
    K, L, S, T = labels(rng, 4, avoid="PDE")
    prompt = (f"Two circles {K} and {L} have diameters d and e. Prove by the method of exhaustion that circle {K} is "
              f"to circle {L} as d^2 to e^2. Then, if d = {p} and e = {q}, give the ratio of the circles.")
    halving = c("halving", "what is left falls below any given magnitude when at least half is taken each time")
    proof = (f"Suppose the ratio is not d^2 : e^2. {c('fourth', 'There is a fourth proportional')}, an area {S} "
             f"with d^2 : e^2 = {K} : {S}, and {S} is either less than {L} or greater.\n\n"
             f"Case {S} < {L}. Inscribe a square in {L}; then bisect each arc and join, giving a regular polygon with "
             f"twice as many sides, and so on. {c('more_half', 'The square is more than half of the circle, and each triangle added on a side is more than half of its segment')}"
             f", so each step takes away more than half of what is left of {L} outside the polygon. Since "
             f"{halving}, some polygon P_{L} leaves less than the difference {L} - {S}: {L} - P_{L} < {L} - {S}, "
             f"so P_{L} > {S}.\n\n"
             f"Inscribe in {K} a polygon P_{K} similar to P_{L}. "
             f"{c('polygons', 'Similar inscribed polygons are as the squares on the diameters')}, so P_{K} : P_{L} "
             f"= d^2 : e^2 = {K} : {S}, and {c('alternate', 'alternately')} P_{K} : {K} = P_{L} : {S}. But P_{K} "
             f"lies inside {K}, and {c('area_add', 'a part is less than the whole')}, so P_{K} < {K}; hence "
             f"P_{L} < {S}. This contradicts P_{L} > {S}.\n\n"
             f"Case {S} > {L}. Inverting, e^2 : d^2 = {S} : {K}. Take {T} with {S} : {K} = {L} : {T}. Since "
             f"{S} > {L}, also {K} > {T}. Then e^2 : d^2 = {L} : {T} with {T} < {K}, which is the first case with "
             f"the two circles exchanged, and it is impossible for the same reason.\n\n"
             f"So {S} is neither less nor greater than {L}: circle {K} : circle {L} = d^2 : e^2. With d = {p} and "
             f"e = {q}, the circles are as {p * p} : {q * q}.")
    params = {"p": p, "q": q}
    claims = [claim(f"{K} / {L}", "p**2/q**2", params, Fr(p * p, q * q))]
    return prompt, proof, params, claims, ["Euclid XII.1", "Euclid XII.2", "Euclid X.1", "double reductio"]


# ---------- held-out families ----------

def v_semicircles(rng, c):
    k = rng.randint(1, 6)
    x, y, z = rng.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25)])
    x, y, z = k * x, k * y, k * z
    A, B, C = labels(rng, 3)
    prompt = (f"Triangle {A}{B}{C} has a right angle at {A}, with {A}{B} = {x}, {A}{C} = {y} and {B}{C} = {z}. "
              f"Semicircles are drawn on the three sides as diameters. Find what fraction of the semicircle on "
              f"{B}{C} each of the other two is, and prove that the two together equal it.")
    fx, fy = Fr(x * x, z * z), Fr(y * y, z * z)
    proof = (f"A semicircle is half of the circle on the same diameter, and "
             f"{c('circles', 'circles are as the squares on their diameters')}, so the halves are in the same "
             f"ratio: semicircles are as the squares on their diameters.\n\n"
             f"Hence the semicircle on {A}{B} is to the semicircle on {B}{C} as {x}^2 : {z}^2 = {x * x} : {z * z}, "
             f"so it is {fmt(fx)} of it; the semicircle on {A}{C} is {y}^2 : {z}^2 = {y * y} : {z * z}, that is "
             f"{fmt(fy)} of it.\n\n"
             f"{c('pythagoras', 'By the theorem on the right triangle')}, {B}{C}^2 = {A}{B}^2 + {A}{C}^2: "
             f"{z * z} = {x * x} + {y * y}. So {fmt(fx)} + {fmt(fy)} = {fmt(fx + fy)}: the two smaller semicircles "
             f"together equal the semicircle on {B}{C}, for every right triangle.")
    params = {"x": x, "y": y, "z": z}
    claims = [claim(f"semicircle {A}{B} / semicircle {B}{C}", "x**2/z**2", params, fx),
              claim(f"semicircle {A}{C} / semicircle {B}{C}", "y**2/z**2", params, fy)]
    return prompt, proof, params, claims, ["Euclid XII.2", "Euclid I.47"]


def v_diameter(rng, c):
    d = rng.choice(DIAMETERS)
    a, s = rng.choice(chords(d))
    D, E, A, B, V = labels(rng, 5)
    prompt = (f"A chord {A}{B} of a circle has length {2 * s}. The diameter {D}{E} is perpendicular to it at {V}, "
              f"with {D}{V} = {a}. Find {V}{E} and the diameter of the circle.")
    proof = (f"{c('perp_bisect', 'The diameter perpendicular to the chord bisects it')}, so {V}{A} = {s}. The angle "
             f"{D}{A}{E} is {c('semicircle', 'in a semicircle, hence right')}, and {A}{V} is the perpendicular from "
             f"it to {D}{E}, so {c('right_mean', 'it is the mean proportional between the parts of the hypotenuse')}"
             f": {V}{A}^2 = {D}{V} * {V}{E}.\n\n"
             f"So {s * s} = {a} * {V}{E}, and {V}{E} = {fmt(Fr(s * s, a))}. The diameter is {D}{E} = {D}{V} + "
             f"{V}{E} = {a} + {fmt(Fr(s * s, a))} = {d}.")
    params = {"s": s, "a": a}
    claims = [claim(f"{V}{E}", "s**2/a", params, Fr(s * s, a), "magnitude"),
              claim(f"{D}{E}", "a + s**2/a", params, d, "magnitude")]
    return prompt, proof, {"s": s, "a": a}, claims, ["Euclid III.31", "Euclid VI.8"]


def t_ring(rng, c):
    while True:
        q, p = sorted(rng.sample(range(2, 12), 2))
        r = Fr(p * p - q * q, q * q)
        if r not in BANNED_VALUES and 1 / r not in BANNED_VALUES and Fr(q * q, p * p) not in BANNED_VALUES:
            break
    K, L = labels(rng, 2, avoid="DE")
    prompt = (f"Two circles {K} and {L} have the same centre; {K} has diameter {p} and {L} has diameter {q}. Find "
              f"the ratio of the ring between them to the smaller circle {L}, and prove it.")
    proof = (f"{c('circles', 'Circles are as the squares on their diameters')}, so {K} : {L} = {p}^2 : {q}^2 = "
             f"{p * p} : {q * q}. Write {L} = {q * q}u and {K} = {p * p}u for an area u.\n\n"
             f"The circle {L} lies inside {K}, and {c('area_add', 'areas of non-overlapping parts add')}: {K} is the "
             f"ring together with {L}. So the ring is {K} - {L} = {p * p - q * q}u.\n\n"
             f"Therefore ring : {L} = {p * p - q * q} : {q * q}{reduced(p * p - q * q, q * q)}.")
    params = {"p": p, "q": q}
    claims = [claim(f"ring / {L}", "(p**2-q**2)/q**2", params, r)]
    return prompt, proof, params, claims, ["Euclid XII.2"]


def t_trapezoid(rng, c):
    while True:
        d = rng.choice(DIAMETERS)
        (a, s), (b, t) = sorted(rng.sample(chords(d), 2))
        if b <= a or s == t:
            continue
        trap, tri = (s + t) * (b - a), s * a
        r = Fr(trap, tri)
        if r not in BANNED_VALUES and 1 / r not in BANNED_VALUES:
            break
    D, E, A, B, C, F, V, W = labels(rng, 8)
    prompt = (f"{D}{E} is a diameter of a circle, {D}{E} = {d}. The parallel chords {A}{B} and {C}{F} are "
              f"perpendicular to it at {V} and {W}, with {D}{V} = {a} and {D}{W} = {b}. Find the ratio of the "
              f"trapezoid {A}{B}{F}{C} to triangle {A}{D}{B}.")
    proof = (f"{half_chord_step(c, D, E, A, V, a, d - a, s)} In the same way {W}{C}^2 = {b} * {d - b} = {t * t}, "
             f"so {W}{C} = {t}; the chords are {2 * s} and {2 * t}.\n\n"
             f"The triangle {A}{D}{B} has base {2 * s} and height {D}{V} = {a}, so "
             f"{c('triangle_area', 'its area is half the rectangle on base and height')}: {s * a}.\n\n"
             f"The trapezoid has parallel sides {2 * s} and {2 * t} and height {V}{W} = {b} - {a} = {b - a}. A "
             f"diagonal cuts it into two triangles with these bases and this height, so "
             f"{c('area_add', 'adding their areas')} it is (1/2)({2 * s} + {2 * t}) * {b - a} = "
             f"{(s + t) * (b - a)}.\n\n"
             f"So trapezoid : triangle = {(s + t) * (b - a)} : {s * a}{reduced((s + t) * (b - a), s * a)}.")
    params = {"s": s, "t": t, "a": a, "b": b}
    claims = [claim("trapezoid / triangle", "((s+t)*(b-a))/(s*a)", params, r)]
    return prompt, proof, {"d": d, "a": a, "b": b}, claims, ["Euclid III.31", "Euclid VI.8", "Euclid I.41"]


# ---------- E: restricted to a numbered list of facts ----------

def restricted(base):
    def family(rng, _c):
        cite = Cite(True)
        prompt, proof, params, claims, theorems = base(rng, cite)
        facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
        intro = rng.choice(D_INTRO)
        return (f"{prompt}\n\n{intro}\n\n{facts}", proof + "\n\nOnly the listed facts were used.", params, claims,
                theorems)
    family.base = base
    return family


FAMILIES = {
    "train": {"A": [a_half_chord, a_chord_ratio], "B": [b_apex, b_two_chords],
              "C": [c_more_than_half, c_square_half], "D": [d_circles],
              "E": [restricted(b_two_chords), restricted(c_more_than_half), restricted(d_circles)]},
    "validation": {"A": [v_diameter], "D": [v_semicircles]},
    "test": {"B": [t_trapezoid], "D": [t_ring]},
}
PER_FAMILY = {"train": 54, "validation": 50, "test": 50}


def family_name(fn):
    return f"restricted_{fn.base.__name__}" if hasattr(fn, "base") else fn.__name__


def leak_terms(text):
    t = fl.norm(text)
    return [w for w in fl.FORBIDDEN + EXTRA_FORBIDDEN if w in t] + [p for p in FORBIDDEN_RE if re.search(p, t)]


def build(seed):
    held_out = fl.held_out_texts(fl.ROOT)
    rng = random.Random(seed)
    out, seen = {}, set()
    for split, groups in FAMILIES.items():
        rows = []
        for category, fns in groups.items():
            for fn in fns:
                name = family_name(fn)
                made, tries = 0, 0
                while made < PER_FAMILY[split]:
                    tries += 1
                    if tries > 100 * PER_FAMILY[split]:
                        sys.exit(f"{name}: cannot make {PER_FAMILY[split]} distinct clean records.")
                    gseed = rng.randrange(2 ** 32)
                    style = made % len(ENDINGS)
                    prompt, completion, params, claims, theorems = fn(random.Random(gseed), Cite(False))
                    prompt = f"{prompt} {ENDINGS[style]}" if category != "E" else prompt.replace(
                        "\n\n", f" {ENDINGS[style]}\n\n", 1)
                    key = fl.norm(prompt)
                    if key in seen or leak_terms(prompt + " " + completion):
                        continue
                    seen.add(key)
                    rid = f"{VERSION}-{split}-{name}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
                    rows.append({"id": rid, "split": split, "category": category, "family_id": name,
                                 "wording_style": style, "generation_seed": gseed, "theorems": theorems,
                                 "prompt": prompt, "completion": completion, "parameters": params,
                                 "numeric_claims": claims})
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
    splits = build(args.seed)
    files = {}
    for split, rows in splits.items():
        path = args.out / f"{split}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        files[path.name] = {"records": len(rows), "sha256": fl.sha256(path), "bytes": path.stat().st_size,
                            "families": sorted({r["family_id"] for r in rows})}
    fl.write_json(args.out / "manifest.json", {
        "version": "4.0", "seed": args.seed, "generator": "build_v4.py",
        "generator_sha256": fl.sha256(Path(__file__)), "files": files,
        "model_input_fields": ["prompt", "completion"],
        "metadata_not_for_model_prompt": ["category", "family_id", "wording_style", "generation_seed", "theorems",
                                          "parameters", "numeric_claims", "split"],
        "forbidden_terms": fl.FORBIDDEN + EXTRA_FORBIDDEN, "forbidden_patterns": FORBIDDEN_RE,
        "banned_values": sorted(fmt(v) for v in BANNED_VALUES),
    })
    print(", ".join(f"{k}: {v['records']}" for k, v in files.items()))


if __name__ == "__main__":
    main()

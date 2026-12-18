#!/usr/bin/env python3
"""Build corpus v3: general, multi-step proofs to add to corpus v2 (design in DESIGN.md).

  python3 reasoning/corpus-v3/build_v3.py          writes train/validation/test.jsonl and manifest.json

Deterministic for a given --seed. Families are split whole: a family is in exactly one split.
Every record passes the leak check of finetune_lora.py plus the extra terms below; numeric
claims are recomputed with exact fractions by the tests (test_build_v3.py).
"""
import argparse
import hashlib
import json
import random
import re
import sys
from fractions import Fraction as Fr
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import finetune_lora as fl  # noqa: E402

EXTRA_FORBIDDEN = ["3/4", "three quarters", "quarter", "eighth", "pyramid", "xii.2", "xii.3", "xii.4", "xii.5"]
FORBIDDEN_RE = [r"proposition\s+(1[7-9]|2[0-4])\b"]
# Ratios that are the test's numbers or their complements; never a result in v3.
BANNED_VALUES = {Fr(1, 4), Fr(3, 4), Fr(1, 8), Fr(4, 3), Fr(4), Fr(8), Fr(3, 8), Fr(1, 16), Fr(16)}
LETTERS = "ABCDEFGHJLMNPQRSTUVWXYZ"
ENDINGS = ["Give a complete proof.", "Write out the full argument, not only the result.",
           "Prove it, justifying every step."]
FACTS = {
    "equal_heights": "Two triangles of the same height have areas in the same ratio as their bases.",
    "area_add": "The area of a figure made of non-overlapping parts is the sum of their areas, and a part is less "
                "than the whole.",
    "diagonal": "A diagonal cuts a parallelogram into two triangles of equal area.",
    "parallel_dist": "All points of a line parallel to a given line are at the same distance from that line.",
    "similar": "The areas of similar triangles are in the duplicate ratio of corresponding sides, that is, as the "
               "squares of those sides.",
    "halving": "If from a magnitude at least half is taken away, then at least half of the rest, and so on, the "
               "rest falls below any magnitude chosen in advance.",
    "progression": "A finite geometric progression can be summed by multiplying it by its ratio and subtracting.",
    "bisect": "For a point of a parabola whose tangent is parallel to a chord, the line through that point "
              "parallel to the axis passes through the midpoint of the chord.",
    "squares": "On the line through a point of a parabola parallel to the axis, the distances from that point to "
               "two chords parallel to the tangent there are as the squares of their half-chords.",
}
D_INTRO = ["Use only the following facts, and refer to them by number. Do not use coordinates.",
           "Your proof may rely on these facts alone; cite each by its number. No coordinates or equations of "
           "curves.",
           "Allowed facts are listed below; use nothing else and name the fact at each step. Avoid coordinates."]


def fmt(x):
    x = Fr(x)
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def ratio(x):
    x = Fr(x)
    return f"{x.numerator} : {x.denominator}"


def labels(rng, n, avoid=""):
    return rng.sample([c for c in LETTERS if c not in avoid], n)


class Cite:
    """In family D the proof names facts by number; elsewhere by a short phrase."""

    def __init__(self, numbered):
        self.numbered, self.used = numbered, []

    def __call__(self, key, phrase):
        if not self.numbered:
            return phrase
        if key not in self.used:
            self.used.append(key)
        return f"{phrase} (fact {self.used.index(key) + 1})"


def claim(quantity, expression, params, value, kind="ratio"):
    """kind: "ratio" (never one of BANNED_VALUES) or "magnitude" (a length or a sum, any value)."""
    return {"quantity": quantity, "kind": kind, "expression": expression,
            "params": {k: fmt(v) for k, v in params.items()}, "value": fmt(value)}


# ---------- A: areas, no parabola ----------

def a_bases(rng, c):
    while True:
        m, n = rng.randint(1, 9), rng.randint(1, 9)
        if m != n and Fr(m, n).denominator == n and not {Fr(m, m + n), Fr(n, m + n), Fr(m, n)} & BANNED_VALUES:
            break
    X, Y, Z, W = labels(rng, 4)
    prompt = (f"In triangle {X}{Y}{Z}, point {W} lies on side {Y}{Z} with {Y}{W} : {W}{Z} = {m} : {n}. Prove that "
              f"triangle {X}{Y}{W} is to triangle {X}{W}{Z} as {m} to {n}, and find what fraction of triangle "
              f"{X}{Y}{Z} each of them is.")
    proof = (f"Let h be the distance from {X} to the line {Y}{Z}. Triangles {X}{Y}{W} and {X}{W}{Z} have their "
             f"bases {Y}{W} and {W}{Z} on that line and the common vertex {X}, so both have height h. "
             f"{c('equal_heights', 'Triangles with equal heights are as their bases')}, so triangle {X}{Y}{W} : "
             f"triangle {X}{W}{Z} = {Y}{W} : {W}{Z} = {m} : {n}.\n\n"
             f"The two triangles do not overlap and together make up triangle {X}{Y}{Z}, so "
             f"{c('area_add', 'their areas add')}: {X}{Y}{Z} = {X}{Y}{W} + {X}{W}{Z}. Write {X}{Y}{W} = {m}u and "
             f"{X}{W}{Z} = {n}u for an area u. Then {X}{Y}{Z} = {m + n}u, so triangle {X}{Y}{W} is "
             f"{fmt(Fr(m, m + n))} of triangle {X}{Y}{Z} and triangle {X}{W}{Z} is {fmt(Fr(n, m + n))} of it.\n\n"
             f"Only the ratio of the bases was used, so this holds for every triangle and every such point {W}.")
    claims = [claim(f"{X}{Y}{W} / {X}{Y}{Z}", "m/(m+n)", {"m": m, "n": n}, Fr(m, m + n)),
              claim(f"{X}{W}{Z} / {X}{Y}{Z}", "n/(m+n)", {"m": m, "n": n}, Fr(n, m + n))]
    return prompt, proof, {"m": m, "n": n}, claims, ["Euclid VI.1"]


def a_medians(rng, c):
    A, B, C, D, E, F, G = labels(rng, 7)
    prompt = (f"The medians {A}{D}, {B}{E} and {C}{F} of triangle {A}{B}{C} meet at {G}. Prove that they divide "
              f"the triangle into six triangles of equal area, whatever the shape of {A}{B}{C}.")
    eq = c("equal_heights", "triangles with equal heights are as their bases")
    add = c("area_add", "areas of non-overlapping parts add")
    proof = (f"Here {D}, {E}, {F} are the midpoints of {B}{C}, {C}{A}, {A}{B}. Triangles {G}{B}{D} and {G}{D}{C} "
             f"have equal bases {B}{D} = {D}{C} on the line {B}{C} and the same vertex {G}, so the same height; "
             f"since {eq}, they are equal. Call each x. In the same way {G}{C}{E} = {G}{E}{A} = y and "
             f"{G}{A}{F} = {G}{F}{B} = z.\n\n"
             f"For the same reason the median {A}{D} halves the triangle: {A}{B}{D} = {A}{D}{C}. As {add}, "
             f"{A}{B}{D} = {G}{A}{F} + {G}{F}{B} + {G}{B}{D} = 2z + x and {A}{D}{C} = {G}{D}{C} + {G}{C}{E} + "
             f"{G}{E}{A} = x + 2y. Hence 2z + x = x + 2y, so z = y.\n\n"
             f"Likewise the median {B}{E} gives {B}{C}{E} = {B}{E}{A}, where {B}{C}{E} = {G}{B}{D} + {G}{D}{C} + "
             f"{G}{C}{E} = 2x + y and {B}{E}{A} = {G}{E}{A} + {G}{A}{F} + {G}{F}{B} = y + 2z. Hence x = z.\n\n"
             f"So x = y = z: the six triangles are equal, each one sixth of triangle {A}{B}{C}. Nothing depended on "
             f"the shape of the triangle.")
    return prompt, proof, {}, [], ["Euclid VI.1", "medians"]


def a_parallelogram(rng, c):
    A, B, C, D, E = labels(rng, 5)
    prompt = (f"{A}{B}{C}{D} is a parallelogram and {E} is any point on the line {A}{D}. Prove that triangle "
              f"{E}{B}{C} has half the area of the parallelogram.")
    proof = (f"Draw the diagonal {A}{C}. {c('diagonal', 'A diagonal bisects a parallelogram')}, so triangle "
             f"{A}{B}{C} is half of {A}{B}{C}{D}.\n\n"
             f"Triangles {A}{B}{C} and {E}{B}{C} have the same base {B}{C}. Their vertices {A} and {E} lie on the "
             f"line {A}{D}, which is parallel to {B}{C} because opposite sides of a parallelogram are parallel; "
             f"{c('parallel_dist', 'points of a parallel line are equally far from it')}, so the two triangles "
             f"have equal heights. {c('equal_heights', 'Triangles with equal heights are as their bases')}, and "
             f"the bases are the same, so {E}{B}{C} = {A}{B}{C}.\n\n"
             f"Therefore triangle {E}{B}{C} is half of the parallelogram {A}{B}{C}{D}, wherever {E} is on the "
             f"line {A}{D}, inside the side or beyond it.")
    return prompt, proof, {}, [], ["Euclid I.34", "Euclid I.37", "Euclid I.41"]


def a_trapezoid(rng, c):
    A, B, C, D, O = labels(rng, 5)
    prompt = (f"In trapezoid {A}{B}{C}{D} the sides {A}{B} and {C}{D} are parallel, and the diagonals {A}{C} and "
              f"{B}{D} meet at {O}. Prove that triangles {A}{O}{D} and {B}{O}{C} have equal areas.")
    proof = (f"Triangles {A}{B}{D} and {A}{B}{C} have the same base {A}{B}. Their third vertices {D} and {C} lie on "
             f"the line {C}{D}, parallel to {A}{B}, so "
             f"{c('parallel_dist', 'they are equally far from it')} and the triangles have equal heights. "
             f"{c('equal_heights', 'Triangles with equal heights are as their bases')}, so {A}{B}{D} = {A}{B}{C}."
             f"\n\nThe point {O} lies on both diagonals. Triangle {A}{B}{D} is made of {A}{O}{B} and {A}{O}{D}, "
             f"and triangle {A}{B}{C} of {A}{O}{B} and {B}{O}{C}; {c('area_add', 'areas of such parts add')}. "
             f"Taking the common triangle {A}{O}{B} from both equal areas leaves {A}{O}{D} = {B}{O}{C}.")
    return prompt, proof, {}, [], ["Euclid I.37"]


SIDE_RATIOS = [Fr(3, 2), Fr(3), Fr(5, 3), Fr(5, 2), Fr(2, 3), Fr(1, 3), Fr(3, 5), Fr(5), Fr(2, 5)]


def a_similar(rng, c):
    while True:
        p, q = rng.choice(SIDE_RATIOS), rng.choice(SIDE_RATIOS)
        if p * q not in (2, Fr(1, 2), 1) and not {p * p, q * q, (p * q) ** 2} & BANNED_VALUES:
            break
    A, B, C, D, E, F, G, H, K = labels(rng, 9)
    prompt = (f"Triangle {A}{B}{C} is similar to triangle {D}{E}{F}, with {A}{B} : {D}{E} = {ratio(p)}, and "
              f"triangle {D}{E}{F} is similar to triangle {G}{H}{K}, with {D}{E} : {G}{H} = {ratio(q)} (vertices "
              f"correspond in the order written). Find the ratio of the areas of {A}{B}{C} and {G}{H}{K}.")
    sim = c("similar", "similar triangles are as the squares on corresponding sides")
    proof = (f"Since {sim}, {A}{B}{C} : {D}{E}{F} = ({A}{B} : {D}{E})^2 = {ratio(p * p)}, and "
             f"{D}{E}{F} : {G}{H}{K} = ({D}{E} : {G}{H})^2 = {ratio(q * q)}.\n\n"
             f"Compounding the two ratios, {A}{B}{C} : {G}{H}{K} = {fmt(p * p)} * {fmt(q * q)} = "
             f"{ratio((p * q) ** 2)}.\n\n"
             f"Check: the angles of {A}{B}{C} equal those of {D}{E}{F}, which equal those of {G}{H}{K}, so "
             f"{A}{B}{C} is similar to {G}{H}{K} directly, with {A}{B} : {G}{H} = {fmt(p)} * {fmt(q)} = "
             f"{ratio(p * q)}; squaring gives the same {ratio((p * q) ** 2)}.")
    claims = [claim("area ratio", "(p*q)**2", {"p": p, "q": q}, (p * q) ** 2)]
    return prompt, proof, {"p": fmt(p), "q": fmt(q)}, claims, ["Euclid VI.19", "Euclid VI.21"]


def a_cevian(rng, c):
    while True:
        m, n, p, q = (rng.randint(1, 7) for _ in range(4))
        vals = {Fr(m, m + n), Fr(q, p + q), Fr(m * q, (m + n) * (p + q)), Fr(m * p, (m + n) * (p + q))}
        if m != n and p != q and not vals & BANNED_VALUES:
            break
    A, B, C, D, E = labels(rng, 5)
    abd, ebd, abe = Fr(m, m + n), Fr(m * q, (m + n) * (p + q)), Fr(m * p, (m + n) * (p + q))
    prompt = (f"In triangle {A}{B}{C}, point {D} divides {B}{C} with {B}{D} : {D}{C} = {m} : {n}, and point {E} "
              f"divides {A}{D} with {A}{E} : {E}{D} = {p} : {q}. Express the areas of triangles {E}{B}{D} and "
              f"{A}{B}{E} as fractions of triangle {A}{B}{C}.")
    eq = c("equal_heights", "triangles with equal heights are as their bases")
    add = c("area_add", "areas of non-overlapping parts add")
    proof = (f"Triangles {A}{B}{D} and {A}{D}{C} share the vertex {A} and have bases on {B}{C}, so they have the "
             f"same height; since {eq}, {A}{B}{D} : {A}{D}{C} = {m} : {n}. As {add}, {A}{B}{C} = {A}{B}{D} + "
             f"{A}{D}{C}, so {A}{B}{D} = {fmt(abd)} of {A}{B}{C}.\n\n"
             f"Inside {A}{B}{D}, triangles {A}{B}{E} and {E}{B}{D} share the vertex {B} and have bases {A}{E} and "
             f"{E}{D} on the line {A}{D}, so again they have the same height and are as {A}{E} : {E}{D} = "
             f"{p} : {q}. Together they make {A}{B}{D}, so {E}{B}{D} = {q}/{p + q} of {A}{B}{D} and {A}{B}{E} = "
             f"{p}/{p + q} of it.\n\n"
             f"Therefore {E}{B}{D} = {q}/{p + q} * {fmt(abd)} = {fmt(ebd)} of {A}{B}{C}, and {A}{B}{E} = "
             f"{p}/{p + q} * {fmt(abd)} = {fmt(abe)} of {A}{B}{C}.")
    params = {"m": m, "n": n, "p": p, "q": q}
    claims = [claim(f"{A}{B}{D} / {A}{B}{C}", "m/(m+n)", params, abd),
              claim(f"{E}{B}{D} / {A}{B}{C}", "m*q/((m+n)*(p+q))", params, ebd),
              claim(f"{A}{B}{E} / {A}{B}{C}", "m*p/((m+n)*(p+q))", params, abe)]
    return prompt, proof, params, claims, ["Euclid VI.1"]


# ---------- B: limits and exhaustion, no parabola ----------

def b_halving(rng, c):
    b = rng.choice([2, 3])
    part = {2: "at least half", 3: "at least two thirds"}[b]
    M, E = labels(rng, 2, avoid="R")    # R_k names the remainders
    prompt = (f"From a magnitude {M}, {part} is removed; from what remains, {part} is removed again, and so on. "
              f"Let {E} be any magnitude of the same kind, however small. Prove that after enough steps the "
              f"remainder is smaller than {E}. You may use that some multiple of any magnitude exceeds any other "
              f"magnitude of the same kind.")
    proof = (f"Let R_0 = {M} and let R_k be what remains after k steps. At each step {part} of the current "
             f"remainder is removed, so at most 1/{b} of it is left: R_(k+1) <= R_k / {b}. Repeating this, "
             f"R_k <= {M} / {b}^k for every k.\n\n"
             f"Some multiple of {E} exceeds {M}: choose a whole number m with m * {E} > {M}. Next, {b}^k > k for "
             f"every k >= 1: it holds for k = 1, and if {b}^k >= k + 1 then {b}^(k+1) >= 2 * {b}^k >= {b}^k + 1 >= "
             f"k + 2. Hence {b}^m * {E} > m * {E} > {M}, that is {M} / {b}^m < {E}.\n\n"
             f"Therefore R_m <= {M} / {b}^m < {E}. Every later remainder is smaller still, because each step only "
             f"removes. So the remainder becomes, and stays, smaller than {E}, however small {E} was chosen.")
    return prompt, proof, {"b": b}, [], ["Euclid X.1"]


SERIES_RATIOS = [Fr(1, 3), Fr(2, 5), Fr(1, 6), Fr(1, 7), Fr(2, 7)]


def series_values(r):
    return Fr(1) / (1 - r), r / (1 - r)


def b_exhaustion(rng, c):
    r = rng.choice(SERIES_RATIOS)
    total, tail = series_values(r)
    assert not {r, total, tail} & BANNED_VALUES
    S, A = labels(rng, 2, avoid="K")
    p, q = r.numerator, r.denominator
    prompt = (f"A figure {S} is filled step by step with non-overlapping pieces lying inside it. The first piece has "
              f"area {A}, and each later piece is {fmt(r)} of the piece before it, so the pieces are {A}, "
              f"({fmt(r)}){A}, ({fmt(r)})^2 {A}, and so on. After every step, the part of {S} not yet covered is at "
              f"most half of what was uncovered before that step. Prove that the area of {S} is {fmt(total)} times "
              f"{A}.")
    halving = c("halving", "the remainder falls below any given magnitude when at least half is removed each time")
    proof = (f"Write s_n = {A} + ({fmt(r)}){A} + ... + ({fmt(r)})^n {A} for the first n + 1 pieces, and "
             f"K = ({fmt(total)}){A}.\n\n"
             f"The sum with its remainder. {c('progression', 'Multiply by the ratio and subtract')}: "
             f"({fmt(r)})s_n = ({fmt(r)}){A} + ... + ({fmt(r)})^(n+1) {A}, so s_n - ({fmt(r)})s_n = "
             f"{A} - ({fmt(r)})^(n+1) {A}, that is ({fmt(1 - r)})s_n = {A} - ({fmt(r)})^(n+1) {A}. Dividing by "
             f"{fmt(1 - r)}: s_n + ({fmt(total)})({fmt(r)})^(n+1) {A} = K. Since ({fmt(total)})({fmt(r)}) = "
             f"{fmt(tail)}, this reads s_n + ({fmt(tail)})({fmt(r)})^n {A} = K. So s_n < K for every n, and "
             f"K - s_n = ({fmt(tail)})({fmt(r)})^n {A}.\n\n"
             f"{S} is not greater than K. Suppose {S} > K. The uncovered part {S} - s_n is at least halved at every "
             f"step, so since {halving}, it becomes smaller than the magnitude {S} - K. For such n, s_n > K, "
             f"contradicting s_n < K.\n\n"
             f"{S} is not less than K. Suppose {S} < K. The difference K - s_n = ({fmt(tail)})({fmt(r)})^n {A} is "
             f"multiplied by {fmt(r)} at each step, and {fmt(r)} is at most one half, so for the same reason it "
             f"becomes smaller than K - {S}. For such n, s_n > {S}. But the pieces lie inside {S} without "
             f"overlapping, and {c('area_add', 'a part is less than the whole')}, so s_n cannot exceed {S}. "
             f"Contradiction.\n\n"
             f"Therefore the area of {S} is K = ({fmt(total)}){A}.")
    claims = [claim("area of figure / first piece", "1/(1-r)", {"r": r}, total),
              claim("remainder factor", "r/(1-r)", {"r": r}, tail)]
    return prompt, proof, {"r": fmt(r)}, claims, ["Euclid X.1", "Euclid IX.35", "double reductio"]


def b_series(rng, c):
    r = rng.choice(SERIES_RATIOS)
    total, tail = series_values(r)
    p, q = r.numerator, r.denominator
    n, k = rng.randint(2, 4), rng.randint(1, 3)
    a = k * q ** n * (q - p)
    terms = [a * r ** i for i in range(n + 1)]
    assert all(t.denominator == 1 for t in terms) and (a * total).denominator == 1
    last = terms[-1]
    prompt = (f"Let a be any magnitude. Prove that for every n, a + ({fmt(r)})a + ({fmt(r)})^2 a + ... + "
              f"({fmt(r)})^n a, together with {fmt(tail)} of the last term ({fmt(r)})^n a, equals {fmt(total)} a. "
              f"Then check it for a = {a} and n = {n}.")
    proof = (f"Let s = a + ({fmt(r)})a + ... + ({fmt(r)})^n a. "
             f"{c('progression', 'Multiply by the ratio and subtract')}: ({fmt(r)})s = ({fmt(r)})a + ... + "
             f"({fmt(r)})^(n+1) a, and all middle terms cancel, so s - ({fmt(r)})s = a - ({fmt(r)})^(n+1) a.\n\n"
             f"The left side is ({fmt(1 - r)})s. Dividing by {fmt(1 - r)} gives s = ({fmt(total)})a - "
             f"({fmt(total)})({fmt(r)})^(n+1) a. Now ({fmt(total)})({fmt(r)}) = {fmt(tail)}, so "
             f"({fmt(total)})({fmt(r)})^(n+1) a = ({fmt(tail)})({fmt(r)})^n a, which is {fmt(tail)} of the last "
             f"term. Moving it to the left: s + ({fmt(tail)})({fmt(r)})^n a = ({fmt(total)})a, for every n.\n\n"
             f"Check with a = {a}, n = {n}: the terms are {', '.join(fmt(t) for t in terms)}, with sum "
             f"{fmt(sum(terms))}; {fmt(tail)} of the last term {fmt(last)} is {fmt(tail * last)}; and "
             f"{fmt(sum(terms))} + {fmt(tail * last)} = {fmt(sum(terms) + tail * last)} = {fmt(total)} * {a}.")
    params = {"r": r, "a": a, "n": n}
    claims = [claim("sum of terms", "sum(a*r**i for i in range(n+1))", params, sum(terms), "magnitude"),
              claim("sum plus remainder", "a/(1-r)", params, a * total, "magnitude")]
    assert sum(terms) + tail * last == a * total
    return prompt, proof, {"r": fmt(r), "a": a, "n": n}, claims, ["Euclid IX.35", "geometric progression"]


def b_staircase(rng, c):
    A, B, C = labels(rng, 3, avoid="KPQT")    # names used in the proof
    prompt = (f"Triangle {A}{B}{C} has a right angle at {B}, with {B}{C} = w and {B}{A} = h. Divide {B}{C} into n "
              f"equal parts and build, on each part, rectangles inside the triangle and rectangles covering it, "
              f"as in a staircase. Using these staircases and the method of exhaustion (two contradictions), prove "
              f"that the area of the triangle is half of w * h.")
    proof = (f"Strip number k (k = 1, ..., n) has width w/n. Along it the height of the triangle falls from "
             f"h(n - k + 1)/n to h(n - k)/n. The inner rectangle on it has height h(n - k)/n and lies inside the "
             f"triangle; the outer rectangle has height h(n - k + 1)/n and covers that strip of the triangle.\n\n"
             f"The inner staircase has area P_n = (w/n)(h/n)(0 + 1 + ... + (n - 1)) = wh(n - 1)/(2n), and the "
             f"outer one Q_n = (w/n)(h/n)(1 + 2 + ... + n) = wh(n + 1)/(2n). Let K = wh/2. Then P_n < K < Q_n and "
             f"Q_n - P_n = wh/n. Since {c('area_add', 'a part is less than the whole')}, P_n <= T <= Q_n, where T "
             f"is the area of the triangle.\n\n"
             f"Suppose T > K. Some multiple of T - K exceeds wh, so for large n, wh/n < T - K. Then T - P_n <= "
             f"Q_n - P_n < T - K, so P_n > K, contradicting P_n < K.\n\n"
             f"Suppose T < K. For large n, wh/n < K - T, so Q_n - T <= Q_n - P_n < K - T and Q_n < K, contradicting "
             f"Q_n > K.\n\nHence T = K = wh/2.")
    return prompt, proof, {}, [], ["exhaustion", "double reductio"]


# ---------- C: parabola, lengths and directions only ----------

def c_midpoints(rng, c):
    A, B, C, D, Q = labels(rng, 5)
    prompt = (f"Chords {A}{B} and {C}{D} of a parabola are parallel, and the tangent at the point {Q} of the "
              f"parabola is parallel to them. Prove that the midpoints of both chords lie on the line through {Q} "
              f"parallel to the axis.")
    bis = c("bisect", "the line through it parallel to the axis bisects the chord")
    proof = (f"The tangent at {Q} is parallel to {A}{B}. For a point whose tangent is parallel to a chord, {bis}; "
             f"so the line through {Q} parallel to the axis passes through the midpoint of {A}{B}.\n\n"
             f"The tangent at {Q} is also parallel to {C}{D}, since {C}{D} is parallel to {A}{B}. Applying the same "
             f"property to {C}{D}, the same line passes through the midpoint of {C}{D}.\n\n"
             f"Both midpoints therefore lie on the one line through {Q} parallel to the axis. The argument works "
             f"for any chord parallel to {A}{B}, so all their midpoints lie on that line.")
    return prompt, proof, {}, [], ["parabola: chord bisection"]


def c_tangents(rng, c):
    A, B, Q, V, T, U = labels(rng, 6)
    prompt = (f"{A}{B} is a chord of a parabola, and the tangent at {Q} is parallel to {A}{B}. The line through {Q} "
              f"parallel to the axis meets {A}{B} at {V}, the tangent at {A} at {T}, and the tangent at {B} at "
              f"{U}. Prove that {T} and {U} are the same point, and that {Q} is the midpoint of {T}{V}.")
    proof = (f"By the tangent-intercept property, applied to the end {A} of the chord, {T}{Q} = {Q}{V}. Applied to "
             f"the end {B}, it gives {U}{Q} = {Q}{V}.\n\n"
             f"On the line through {Q} there are exactly two points at distance {Q}{V} from {Q}: {V} itself and the "
             f"point on the other side of {Q}. {T} is not {V}: the tangent at {A} meets the line {A}{B} only at "
             f"{A}, and {V}, being the midpoint of {A}{B} by the chord-bisection property, is not {A}. So {T} is "
             f"the point on the other side of {Q}. For the same reason {U} is that point as well.\n\n"
             f"Hence {T} = {U}: the tangents at the two ends of the chord meet on the line through {Q} parallel "
             f"to the axis, and {Q} is the midpoint of {T}{V}, since {T}{Q} = {Q}{V} with {Q} between them.")
    return prompt, proof, {}, [], ["parabola: tangent intercept", "parabola: chord bisection"]


HALF_CHORD = [Fr(3), Fr(5), Fr(3, 2), Fr(5, 2), Fr(1, 3), Fr(2, 3), Fr(5, 3), Fr(7, 3)]


def c_squares(rng, c):
    while True:
        k = rng.choice(HALF_CHORD)
        if k * k not in BANNED_VALUES:
            break
    s = rng.randint(1, 6)
    va, wd = k.denominator * s, k.numerator * s
    qv = k.denominator ** 2 * rng.randint(1, 5)
    qw = qv * k * k
    Q, V, W, A, D = labels(rng, 5)
    prompt = (f"Two chords of a parabola are parallel to the tangent at {Q}. The line through {Q} parallel to the "
              f"axis meets them at {V} and {W}; {A} is an end of the first chord and {D} an end of the second. "
              f"Given {V}{A} = {va}, {W}{D} = {wd} and {Q}{V} = {qv}, find {Q}{W}, and state the general rule when "
              f"{W}{D} is k times {V}{A}.")
    sq = c("squares", "the distances from the point to the chords are as the squares of the half-chords")
    bis = c("bisect", f"the line through {Q} parallel to the axis bisects each of them")
    proof = (f"Both chords are parallel to the tangent at {Q}, so {bis}; hence {V} and {W} are their midpoints and {V}{A}, {W}{D} are half-chords.\n\n"
             f"On this line {sq}: {Q}{V} : {Q}{W} = {V}{A}^2 : {W}{D}^2 = {va * va} : {wd * wd}. So "
             f"{Q}{W} = {Q}{V} * {fmt(Fr(wd * wd, va * va))} = {qv} * {fmt(Fr(wd * wd, va * va))} = {fmt(qw)}.\n\n"
             f"In general, if {W}{D} = k * {V}{A}, then {W}{D}^2 = k^2 * {V}{A}^2, so {Q}{W} = k^2 * {Q}{V}. "
             f"Here k = {fmt(k)}, k^2 = {fmt(k * k)}, and {fmt(k * k)} * {qv} = {fmt(qw)}.")
    params = {"va": va, "wd": wd, "qv": qv}
    claims = [claim(f"{Q}{W}", "qv*wd**2/va**2", params, qw, "magnitude")]
    return prompt, proof, params, claims, ["parabola: squared half-chords"]


def c_chain(rng, c):
    while True:
        k = rng.choice(HALF_CHORD)
        if k * k not in BANNED_VALUES:
            break
    qv = k.denominator ** 2 * rng.randint(1, 4)
    qw = qv * k * k
    A, B, C, D, Q, V, W, T = labels(rng, 8)
    prompt = (f"{A}{B} is a chord of a parabola and the tangent at {Q} is parallel to it; the line through {Q} "
              f"parallel to the axis meets {A}{B} at {V}, with {Q}{V} = {qv}. A second chord {C}{D}, parallel to "
              f"{A}{B}, meets that line at {W}, and {W}{C} is {fmt(k)} times {V}{A}. The tangent at {C} meets the "
              f"line at {T}. Find {Q}{W} and {Q}{T}.")
    proof = (f"Both chords are parallel to the tangent at {Q}, so the line through {Q} parallel to the axis bisects "
             f"each: {V}{A} and {W}{C} are half-chords. By the squared half-chord property, {Q}{V} : {Q}{W} = "
             f"{V}{A}^2 : {W}{C}^2 = 1 : {fmt(k * k)}, so {Q}{W} = {fmt(k * k)} * {qv} = {fmt(qw)}.\n\n"
             f"The tangent-intercept property, applied to chord {C}{D} and its end {C}, gives {T}{Q} = {Q}{W}, so "
             f"{Q}{T} = {fmt(qw)}, with {T} on the other side of {Q} from {W}.")
    params = {"k": k, "qv": qv}
    claims = [claim(f"{Q}{W}", "k**2*qv", params, qw, "magnitude")]
    return prompt, proof, {"k": fmt(k), "qv": qv}, claims, ["parabola: squared half-chords", "parabola: tangent intercept"]


def c_converse(rng, c):
    E, F, G, H, Q = labels(rng, 5)
    prompt = (f"The line through the point {Q} of a parabola parallel to the axis bisects two different chords "
              f"{E}{F} and {G}{H}. Prove that {E}{F} and {G}{H} are parallel to each other and to the tangent at "
              f"{Q}.")
    proof = (f"By the converse of the chord-bisection property, if the line through a point of a parabola parallel "
             f"to the axis bisects a chord, the tangent at that point is parallel to the chord. The line through "
             f"{Q} bisects {E}{F}, so the tangent at {Q} is parallel to {E}{F}. It also bisects {G}{H}, so the "
             f"tangent at {Q} is parallel to {G}{H}.\n\n"
             f"Two lines parallel to the same line are parallel to each other, so {E}{F} is parallel to {G}{H}, "
             f"and both are parallel to the tangent at {Q}.")
    return prompt, proof, {}, [], ["parabola: chord bisection, converse"]


# ---------- D: proofs restricted to a numbered list of facts ----------

def restricted(base):
    def family(rng, _c):
        cite = Cite(True)
        prompt, proof, params, claims, theorems = base(rng, cite)
        facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
        intro = rng.choice(D_INTRO)
        return (f"{prompt}\n\n{intro}\n\n{facts}", proof + "\n\nOnly the listed facts were used.", params, claims,
                theorems)
    return family


FAMILIES = {
    "train": {"A": [a_bases, a_medians, a_parallelogram, a_similar, a_cevian],
              "B": [b_halving, b_exhaustion, b_series], "C": [c_midpoints, c_tangents, c_squares],
              "D": [restricted(a_bases), restricted(a_parallelogram), restricted(b_exhaustion),
                    restricted(c_squares)]},
    "validation": {"A": [a_trapezoid], "C": [c_converse]},
    "test": {"B": [b_staircase], "C": [c_chain]},
}
PER_FAMILY = {"train": 54, "validation": 50, "test": 50}


def family_name(fn, category):
    name = fn.__qualname__.split(".")[0]
    if category == "D":
        name = "restricted_" + fn.__closure__[0].cell_contents.__name__
    return name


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
                name = family_name(fn, category)
                made = 0
                while made < PER_FAMILY[split]:
                    gseed = rng.randrange(2 ** 32)
                    style = made % len(ENDINGS)
                    prompt, completion, params, claims, theorems = fn(random.Random(gseed), Cite(False))
                    prompt = f"{prompt} {ENDINGS[style]}" if category != "D" else prompt.replace(
                        "\n\n", f" {ENDINGS[style]}\n\n", 1)
                    key = fl.norm(prompt)
                    if key in seen or leak_terms(prompt + " " + completion):
                        continue
                    seen.add(key)
                    rid = f"v3-{split}-{name}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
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
        "version": "3.0", "seed": args.seed, "generator": "build_v3.py",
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

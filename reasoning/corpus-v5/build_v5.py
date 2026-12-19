#!/usr/bin/env python3
"""Build corpus v5: the next triangle in a segment of a circle (design in DESIGN.md).

  python3 reasoning/corpus-v5/build_v5.py          writes train/validation/test.jsonl and manifest.json

The step that no model took on the parabola (the area of the next inscribed triangle, from the
squared half-chords) worked on the circle, with numbers, plus two families against the errors
seen in blind grading: subtracting the smaller segments, and replacing a computed value with an
"expected" one. No parabola; the v4 leak list and banned values. Deterministic for a given --seed.

Geometry. Circle with centre O and radius R; chord AB, P the midpoint of its arc, the diameter PD
perpendicular to AB at V; Q the midpoint of the arc AP, Y the midpoint of the chord AP. If the
angle AOQ has cosine a/c and sine b/c (a Pythagorean triple) and R = c^2 k, every length is a whole
number: VA = 2abk, PV = 2b^2 k, VD = 2a^2 k, AP = 2bck, AY = bck, OY = ack, QY = c(c-a)k.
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
sys.path.insert(0, str(HERE.parent / "corpus-v3"))
sys.path.insert(0, str(HERE.parent / "corpus-v4"))
import build_v3 as v3  # noqa: E402
import build_v4 as v4  # noqa: E402
import finetune_lora as fl  # noqa: E402

VERSION = "v5"
EXTRA_FORBIDDEN = v4.EXTRA_FORBIDDEN
FORBIDDEN_RE = v4.FORBIDDEN_RE
BANNED_VALUES = v4.BANNED_VALUES
ENDINGS = v4.ENDINGS
fmt, ratio, labels, claim, Cite, reduced = v3.fmt, v3.ratio, v3.labels, v3.claim, v3.Cite, v4.reduced

# Triples (a, b, c), a > b, with cos AOQ = a/c: the segment is less than a semicircle, and the next
# triangle is at least 0.17 of the previous one (DESIGN.md, safeguard 1).
SMALL = [(4, 3, 5), (21, 20, 29), (55, 48, 73), (72, 65, 97)]
# Drawing weights and the largest scale k per triple: small numbers are favoured, so that the model's own
# arithmetic is not the main reason a trace is rejected (the triple 120-119-169 gave diameters over 10^5).
WEIGHTS = {(4, 3, 5): (8, 6), (21, 20, 29): (6, 3), (55, 48, 73): (3, 1), (72, 65, 97): (3, 1),
           (3, 4, 5): (8, 6), (20, 21, 29): (6, 3), (48, 55, 73): (3, 1), (65, 72, 97): (3, 1)}
LARGE = [(3, 4, 5), (20, 21, 29), (48, 55, 73), (65, 72, 97)]   # a < b: larger than a semicircle (validation)
MIN_RATIO = Fr(17, 100)

FACTS = dict(v4.FACTS)
FACTS.update({
    "mean_side": "In a right triangle with the perpendicular drawn from the right angle to the hypotenuse, each "
                 "leg is the mean proportional between the whole hypotenuse and the part of it next to that leg.",
    "equal_arcs": "In a circle, equal arcs are cut off by equal chords.",
    "similar": v3.FACTS["similar"],
    "equal_heights": v3.FACTS["equal_heights"],
    "intercept": "A line parallel to one side of a triangle cuts the other two sides proportionally.",
    "radius_tangent": "The tangent to a circle is perpendicular to the radius at the point of contact.",
    "equiangular": "In equiangular triangles the sides about the equal angles are proportional.",
    "opposite_sides": "Opposite sides of a parallelogram are equal.",
    "series": "The sum of finitely many terms of a geometric progression is found by multiplying it by the ratio "
              "and subtracting.",
})
TANGENT_SHARE = 0.4   # share of circle records that name P and Q by their tangents, as the test question does

# f_route: Archimedes' construction on a circle. Y divides AP with PY : PA = t (never one half), the line
# through Y parallel to the diameter meets the arc at Q, and QW is parallel to AB. Each entry gives sin and
# cos of the angles POA and POQ and the smallest radius that makes every length whole. Chosen so that
# triangle AQP : APB differs by at least 15% from t(1 - t)/2, the value a curve with fact 8 would give.
ROUTE = [((Fr(12, 13), Fr(5, 13)), (Fr(5, 13), Fr(12, 13)), 39, 3),
         ((Fr(12, 13), Fr(5, 13)), (Fr(33, 65), Fr(56, 65)), 65, 2),
         ((Fr(12, 13), Fr(5, 13)), (Fr(3, 5), Fr(4, 5)), 65, 2),
         ((Fr(4, 5), Fr(3, 5)), (Fr(36, 85), Fr(77, 85)), 85, 2),
         ((Fr(15, 17), Fr(8, 17)), (Fr(8, 17), Fr(15, 17)), 85, 2),
         ((Fr(4, 5), Fr(3, 5)), (Fr(8, 17), Fr(15, 17)), 85, 2),
         ((Fr(24, 25), Fr(7, 25)), (Fr(3, 5), Fr(4, 5)), 100, 1),
         ((Fr(12, 13), Fr(5, 13)), (Fr(120, 169), Fr(119, 169)), 169, 1),
         ((Fr(84, 85), Fr(13, 85)), (Fr(36, 85), Fr(77, 85)), 595, 1)]
ROUTE_MIN_GAP = Fr(15, 100)


def lengths(a, b, c, k):
    R = c * c * k
    return {"R": R, "PD": 2 * R, "PV": 2 * b * b * k, "VD": 2 * a * a * k, "VA": 2 * a * b * k,
            "AP": 2 * b * c * k, "AY": b * c * k, "OY": a * c * k, "QY": c * (c - a) * k}


def next_ratio(a, b, c):
    """Triangle AQP : triangle APB."""
    return Fr(b * c * c * (c - a), 4 * a * b ** 3)


def setup(rng, triples=SMALL):
    a, b, c = rng.choices(triples, weights=[WEIGHTS[t][0] for t in triples])[0]
    k = rng.randint(1, WEIGHTS[(a, b, c)][1])
    names = dict(zip("ABPDVQYORGH", labels(rng, 11)))
    names["tan"] = rng.random() < TANGENT_SHARE
    return (a, b, c, k), lengths(a, b, c, k), names


def arc_point(n, X, Y):
    """The point of an arc named as in the test question (by its tangent) or as its midpoint."""
    if n.get("tan"):
        return f"the point of the arc {X}{Y} at which the tangent is parallel to {X}{Y}"
    return f"the midpoint of the arc {X}{Y}"


def data_sentence(L, n):
    A, B, P, D, V, Q, Y, O = (n[x] for x in "ABPDVQYO")
    if n.get("tan"):
        return (f"In a circle with centre {O}, {P} is {arc_point(n, A, B)}, and the segment on {A}{B} is smaller "
                f"than a semicircle. The diameter {P}{D} = {L['PD']} meets {A}{B} at {V}, with {P}{V} = {L['PV']}. "
                f"{Q} is {arc_point(n, A, P)}, and {Y} is the midpoint of the chord {A}{P}.")
    return (f"In a circle with centre {O}, the diameter {P}{D} = {L['PD']} is perpendicular to the chord {A}{B} at "
            f"{V}, with {P}{V} = {L['PV']}, so that {P} is the midpoint of the arc {A}{B}. {Q} is the midpoint of the "
            f"arc {A}{P} and {Y} the midpoint of the chord {A}{P}.")


def tangent_points(c, n):
    """Why the points named by their tangents are the midpoints of their arcs."""
    A, B, P, D, Q, O = (n[x] for x in "ABPDQO")
    return (f"To begin with, the points {P} and {Q}. {c('radius_tangent', f'The tangent at {P} is perpendicular to the radius {O}{P}')}, "
            f"and it is parallel to {A}{B}, so the diameter {P}{D} is perpendicular to {A}{B}; "
            f"{c('perp_bisect', 'a diameter perpendicular to a chord bisects the chord and its arc')}, so {P} is the "
            f"midpoint of the arc {A}{B}. In the same way the tangent at {Q} is parallel to {A}{P}, so the diameter "
            f"through {Q} is perpendicular to {A}{P}, and {Q} is the midpoint of the arc {A}{P}.\n\n")


def chain(c, L, n):
    """From the diameter and PV to VA, AP and QY, every step proved."""
    A, B, P, D, V, Q, Y, O = (n[x] for x in "ABPDVQYO")
    return (f"{tangent_points(c, n) if n.get('tan') else ''}First the half-chord. {V}{D} = {P}{D} - {P}{V} = {L['PD']} - {L['PV']} = {L['VD']}. The diameter is "
            f"perpendicular to {A}{B}, so {c('perp_bisect', 'it bisects the chord and its arc')}. The angle {P}{A}{D} "
            f"stands in a semicircle, so {c('semicircle', 'it is a right angle')}, and {A}{V} is the perpendicular "
            f"from it to the hypotenuse {P}{D}; hence {c('right_mean', f'{A}{V} is the mean proportional between {P}{V} and {V}{D}')}: "
            f"{V}{A}^2 = {P}{V} * {V}{D} = {L['PV']} * {L['VD']} = {L['VA'] ** 2}, so {V}{A} = {L['VA']} and "
            f"{A}{B} = {2 * L['VA']}.\n\n"
            f"Next the chord {A}{P}. In the same right triangle {P}{A}{D}, "
            f"{c('mean_side', f'the leg {A}{P} is the mean proportional between the hypotenuse {P}{D} and the part {P}{V}')}"
            f": {A}{P}^2 = {P}{V} * {P}{D} = {L['PV']} * {L['PD']} = {L['AP'] ** 2}, so {A}{P} = {L['AP']} and "
            f"{A}{Y} = {L['AY']}.\n\n"
            f"Then the height of {Q} over {A}{P}. The diameter through {Q} is perpendicular to {A}{P}, because "
            f"{c('perp_bisect', 'the diameter that bisects an arc bisects its chord at right angles')}; so it passes "
            f"through {Y}. In the right triangle {O}{Y}{A}, {O}{A} is a radius, {L['R']}, and "
            f"{c('pythagoras', 'the square on the hypotenuse is the sum of the squares on the legs')}: "
            f"{O}{Y}^2 = {O}{A}^2 - {A}{Y}^2 = {L['R'] ** 2} - {L['AY'] ** 2} = {L['OY'] ** 2}, so {O}{Y} = {L['OY']}. "
            f"Hence {Q}{Y} = {O}{Q} - {O}{Y} = {L['R']} - {L['OY']} = {L['QY']}.")


def areas(c, L, n, t):
    """Triangle APB, triangle AQP, their ratio and the twin triangle BRP."""
    A, B, P, V, Q, Y, R = (n[x] for x in "ABPVQYR")
    r = next_ratio(*t[:3])
    big, small = L["VA"] * L["PV"], L["AY"] * L["QY"]
    text = (f"Now the areas. {P}{V} is perpendicular to {A}{B}, so it is the height of triangle {A}{P}{B}, and "
            f"{c('triangle_area', 'a triangle is half the rectangle on its base and height')}: {A}{P}{B} = (1/2) * "
            f"{2 * L['VA']} * {L['PV']} = {big}. In the same way {Q}{Y} is perpendicular to {A}{P}, so "
            f"{A}{Q}{P} = (1/2) * {L['AP']} * {L['QY']} = {small}.\n\n"
            f"So {A}{Q}{P} : {A}{P}{B} = {small} : {big} = {ratio(r)}. The ratio comes from the heights and the bases "
            f"together: {Q}{Y} : {P}{V} = {L['QY']} : {L['PV']} and {A}{P} : {A}{B} = {L['AP']} : {2 * L['VA']}.\n\n"
            f"Let {R} be the midpoint of the arc {P}{B}. The arcs {A}{P} and {P}{B} are equal, so "
            f"{c('equal_arcs', f'the chords {A}{P} and {P}{B} are equal')}, and the same construction on {P}{B} gives the "
            f"same lengths; triangle {B}{R}{P} = {small} as well.")
    if n.get("tan"):
        text = text.replace(f"Let {R} be the midpoint of the arc {P}{B}. ",
                            f"{R} is the midpoint of the arc {P}{B}, as {Q} is of {A}{P}. ")
    return text, r, big, small


def more_half(c, n, X, Y, M):
    """Triangle XMY is more than half of the segment on XY: half of the rectangle on XY up to the tangent at M."""
    G, H = n["G"], n["H"]
    return (f"The diameter through {M} is perpendicular to {X}{Y}, so "
            f"{c('tangent', f'the line through {M} parallel to {X}{Y} touches the circle there')}. Let the "
            f"perpendiculars to {X}{Y} at {X} and {Y} meet this tangent at {G} and {H}. Since "
            f"{c('within', f'the arc lies between the chord {X}{Y} and the tangent, and between the two perpendiculars')}, "
            f"the segment on {X}{Y} lies inside the rectangle {X}{Y}{H}{G}, and "
            f"{c('area_add', 'a part is less than the whole')}. Triangle {X}{M}{Y} has the base {X}{Y} and its vertex "
            f"on {G}{H}, so {c('parallels', 'it is half of the parallelogram on the same base between the same parallels')}"
            f". Hence {X}{M}{Y} = (1/2) {X}{Y}{H}{G} > (1/2) segment on {X}{Y}: the triangle is more than half of its "
            f"segment.")


# ---------- train ----------

def e_sagitta(rng, c):
    t, L, n = setup(rng)
    A, P, Q, V, Y = (n[x] for x in "APQVY")
    prompt = f"{data_sentence(L, n)} Find {V}{A}, the chord {A}{P} and the height {Q}{Y}, proving each step."
    proof = chain(c, L, n)
    claims = [claim(f"{V}{A}", "2*a*b*k", dict(zip("abk", (t[0], t[1], t[3]))), L["VA"], "magnitude"),
              claim(f"{A}{P}", "2*b*c*k", dict(zip("bck", t[1:])), L["AP"], "magnitude"),
              claim(f"{Q}{Y}", "c*(c-a)*k", {"a": t[0], "c": t[2], "k": t[3]}, L["QY"], "magnitude")]
    return prompt, proof, params(t), claims, ["Euclid III.3", "Euclid III.31", "Euclid VI.8", "Euclid I.47"]


def params(t):
    return dict(zip("abck", t))


def e_next_triangle(rng, c):
    t, L, n = setup(rng)
    A, B, P, Q, R = (n[x] for x in "ABPQR")
    prompt = (f"{data_sentence(L, n)} Let {R} be {arc_point(n, P, B)}. Find the ratio of triangle "
              f"{A}{Q}{P} to triangle {A}{P}{B}, and of the two triangles {A}{Q}{P} and {B}{R}{P} together to "
              f"{A}{P}{B}.")
    text, r, big, small = areas(c, L, n, t)
    proof = (f"{chain(c, L, n)}\n\n{text}\n\nTogether {A}{Q}{P} + {B}{R}{P} = {2 * small}, and "
             f"{2 * small} : {big} = {ratio(2 * r)}.")
    ps = {"s": small, "t": big}
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", ps, r), claim(f"({A}{Q}{P} + {B}{R}{P}) / {A}{P}{B}", "2*s/t", ps, 2 * r)]
    return prompt, proof, params(t), claims, ["Euclid III.3", "Euclid VI.8", "Euclid I.47", "Euclid I.41", "Euclid III.29"]


def e_generations(rng, c):
    t, L, n = setup(rng)
    A, B, P, Q, R = (n[x] for x in "ABPQR")
    prompt = (f"{data_sentence(L, n)} Let {R} be {arc_point(n, P, B)}. The triangles {A}{P}{B}, {A}{Q}{P} "
              f"and {B}{R}{P} form the pentagon {A}{Q}{P}{R}{B} inscribed in the segment on {A}{B}. Find the ratio of "
              f"the pentagon to triangle {A}{P}{B}, and show that at each step more than half of what is left of the "
              f"segment is taken.")
    text, r, big, small = areas(c, L, n, t)
    halving = c("halving", "what is left falls below any given magnitude when more than half is taken each time")
    proof = (f"{chain(c, L, n)}\n\n{text}\n\n"
             f"The pentagon is made of the three triangles, which do not overlap, so "
             f"{c('area_add', 'its area is their sum')}: {big} + {small} + {small} = {big + 2 * small}, and "
             f"pentagon : {A}{P}{B} = {big + 2 * small} : {big} = {ratio(1 + 2 * r)}.\n\n"
             f"Each step takes more than half of what is left. {more_half(c, n, A, B, P)} What is left are the "
             f"segments on {A}{P} and {P}{B}, each smaller than a semicircle, and the same argument with the "
             f"tangents at {Q} and {R} shows that {A}{Q}{P} and {B}{R}{P} are more than half of these. What is "
             f"left then are four segments, on {A}{Q}, {Q}{P}, {P}{R} and {R}{B}, and the same construction takes more "
             f"than half of each of them. Since {halving}, the inscribed polygons come as near to the segment as we "
             f"please, though in a circle each new ratio has to be computed again from the lengths.")
    ps = {"s": small, "t": big}
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", ps, r), claim(f"pentagon / {A}{P}{B}", "(t+2*s)/t", ps, 1 + 2 * r)]
    return prompt, proof, params(t), claims, ["Euclid VI.8", "Euclid I.47", "Euclid I.41", "Euclid X.1",
                                              "Euclid XII.2 (step)"]


def f_compose(rng, c):
    t, L, n = setup(rng)
    A, B, P, Q, R = (n[x] for x in "ABPQR")
    prompt = (f"{data_sentence(L, n)} Let {R} be {arc_point(n, P, B)}. Using only the triangles "
              f"{A}{P}{B}, {A}{Q}{P} and {B}{R}{P}, find two numbers between which the ratio of the segment on "
              f"{A}{B} to triangle {A}{P}{B} must lie, and prove both bounds.")
    text, r, big, small = areas(c, L, n, t)
    whole = c("area_add", "areas of non-overlapping parts add, and a part is less than the whole")
    proof = (f"{chain(c, L, n)}\n\n{text}\n\n"
             f"Now the bookkeeping. The segment on {A}{B} is made of triangle {A}{P}{B} and the two smaller segments on "
             f"{A}{P} and {P}{B}, which do not overlap; since {whole}, segment = {A}{P}{B} + segment on {A}{P} + "
             f"segment on {P}{B}. The smaller segments are added to the triangle, not taken away: the segment contains "
             f"the triangle, so it is larger than it.\n\n"
             f"Lower bound. Triangle {A}{Q}{P} is a part of the segment on {A}{P}, so it is less than it; the same "
             f"holds for {B}{R}{P}. Hence segment > {A}{P}{B} + {A}{Q}{P} + {B}{R}{P} = {big} + {2 * small} = "
             f"{big + 2 * small}.\n\n"
             f"Upper bound. {more_half(c, n, A, P, Q)} So segment on {A}{P} < 2 * {A}{Q}{P}, and likewise on "
             f"{P}{B}. Hence segment < {A}{P}{B} + 2 * "
             f"({A}{Q}{P} + {B}{R}{P}) = {big} + {4 * small} = {big + 4 * small}.\n\n"
             f"Dividing by {A}{P}{B} = {big}: the ratio of the segment to {A}{P}{B} lies between "
             f"{fmt(1 + 2 * r)} and {fmt(1 + 4 * r)}.")
    ps = {"s": small, "t": big}
    claims = [claim("lower bound", "(t+2*s)/t", ps, 1 + 2 * r), claim("upper bound", "(t+4*s)/t", ps, 1 + 4 * r)]
    return prompt, proof, params(t), claims, ["Euclid I.41", "Euclid VI.8", "Euclid I.47", "Euclid XII.2 (step)",
                                              "common notion 5"]


POWERS = (3, 4)   # the law of the figure in f_route_letters: never 2


def letters_pair(rng):
    """Y divides PA with PY : PA = t (never one half) and the law has power e (never 2); the results
    t - t^e and (t - t^e)/2 must not be banned values."""
    while True:
        m, n = rng.randint(1, 5), rng.randint(1, 5)
        e = rng.choice(POWERS)
        t = Fr(m, m + n)
        if m == n or t.denominator != m + n:
            continue
        h, r = t - t ** e, (t - t ** e) / 2
        if not ({h, r, 1 / h, 1 / r, t, 1 / t} & BANNED_VALUES):
            return m, n, e


def f_route_letters(rng, c):
    """The route of f_route in letters, on a figure whose law has a power other than two: the general step
    that the numbers of f_route only show case by case."""
    m, n_, e = letters_pair(rng)
    t = Fr(m, m + n_)
    names = dict(zip("ABPVYQWZ", labels(rng, 8, avoid="ahe")))
    A, B, P, V, Y, Q, W, Z = (names[x] for x in "ABPVYQWZ")
    power = {3: "cubes", 4: "fourth powers"}[e]
    h = t - t ** e
    prompt = (f"A figure is bounded by a chord {A}{B} and an arc. {V} is the midpoint of {A}{B}, {P} is the point of "
              f"the arc on the line through {V} that bisects the chords parallel to {A}{B}, and {P}{V} = h, {V}{A} = a. "
              f"The figure has this property: if {W} lies on {P}{V} and {W}{Q} is a half-chord parallel to {A}{B}, "
              f"with {Q} on the arc on the side of {A}, then {P}{V} : {P}{W} = {V}{A}^{e} : {W}{Q}^{e}, that is, the "
              f"distances from {P} are as the {power} of the half-chords. {Y} lies on {P}{A} with {P}{Y} : {Y}{A} = "
              f"{m} : {n_}; the line through {Y} parallel to {P}{V} meets the arc at {Q}, and {Q}{W} is parallel to "
              f"{A}{B}. Express {P}{W} and {Q}{Y} in terms of h, and find the ratio of triangle {A}{Q}{P} to triangle "
              f"{A}{P}{B}, for every such figure.")
    proof = (f"Let the line through {Y} parallel to {A}{B} meet {P}{V} at {Z}. In triangle {P}{V}{A}, {Z}{Y} is "
             f"parallel to {V}{A}, so {c('intercept', f'{P}{Z} : {P}{V} = {P}{Y} : {P}{A}')} = {m} : {m + n_}, and "
             f"since the triangles {P}{Z}{Y} and {P}{V}{A} are equiangular, "
             f"{c('equiangular', f'{Z}{Y} : {V}{A} is the same ratio')}. Hence {P}{Z} = ({fmt(t)}) h and {Z}{Y} = "
             f"({fmt(t)}) a.\n\n"
             f"{Q}{Y} is parallel to {P}{V} and {W}{Q} to {Z}{Y}, so {W}{Q}{Y}{Z} is a parallelogram, and "
             f"{c('opposite_sides', f'{W}{Q} = {Z}{Y} = ({fmt(t)}) a and {Q}{Y} = {W}{Z}')}.\n\n"
             f"Now the property of the figure. {W}{Q} is a half-chord parallel to {A}{B}, so {P}{V} : {P}{W} = "
             f"{V}{A}^{e} : {W}{Q}^{e} = a^{e} : (({fmt(t)}) a)^{e} = 1 : ({fmt(t)})^{e} = 1 : {fmt(t ** e)}. The "
             f"length a cancels, so {P}{W} = {fmt(t ** e)} h.\n\n"
             f"Then {Q}{Y} = {W}{Z} = {P}{Z} - {P}{W} = ({fmt(t)} - {fmt(t ** e)}) h = {fmt(h)} h.\n\n"
             f"Now the areas. The line {Q}{Y} is parallel to {P}{V} and cuts triangle {A}{Q}{P} into the triangles "
             f"{P}{Q}{Y} and {A}{Q}{Y}, which have the common base {Q}{Y}. Their heights over the line {Q}{Y} are the "
             f"distances of {P} and of {A} from it; since {Q}{Y} is parallel to {P}{V}, these add up to the distance "
             f"of {A} from the line {P}{V}, call it d, which is the height of triangle {A}{P}{V} over {P}{V}. Since "
             f"{c('triangle_area', 'a triangle is half the rectangle on its base and height')} and "
             f"{c('area_add', 'areas of non-overlapping parts add')}, {A}{Q}{P} = (1/2) {Q}{Y} * d and {A}{P}{V} = "
             f"(1/2) {P}{V} * d, so {A}{Q}{P} : {A}{P}{V} = {Q}{Y} : {P}{V} = {fmt(h)}. {V} is the midpoint of "
             f"{A}{B}, so {c('equal_heights', 'triangles of the same height are as their bases')} and {A}{P}{B} = "
             f"2 * {A}{P}{V}. Hence\n\n"
             f"{A}{Q}{P} : {A}{P}{B} = {fmt(h)} : 2 = {ratio(h / 2)}.\n\n"
             f"Neither h nor a appears in the result: for every figure with this property, and every chord {A}{B}, "
             f"the ratio is the same. It comes from the power {e} in the property and from where {Y} divides "
             f"{P}{A}.")
    claims = [claim(f"{P}{W} / {P}{V}", "t**e", {"t": t, "e": e}, t ** e),
              claim(f"{Q}{Y} / {P}{V}", "t-t**e", {"t": t, "e": e}, h),
              claim(f"{A}{Q}{P} / {A}{P}{B}", "(t-t**e)/2", {"t": t, "e": e}, h / 2)]
    return prompt, proof, {"m": m, "n": n_, "e": e}, claims, ["Euclid VI.2", "Euclid VI.4", "Euclid I.34",
                                                               "Euclid VI.1", "Euclid I.41"]


def f_open_split(rng, c):
    """The question asks only for bounds; the proof chooses the split at P and the next triangles itself."""
    t, L, n = setup(rng)
    n["tan"] = True
    A, B, P, D, V, Q, Y, O, R = (n[x] for x in "ABPDVQYOR")
    prompt = (f"In a circle with centre {O}, a chord {A}{B} cuts off a segment smaller than a semicircle, and {P} is "
              f"{arc_point(n, A, B)}. The diameter through {P} is {P}{D} = {L['PD']}, and it meets {A}{B} at {V} with "
              f"{P}{V} = {L['PV']}. Using only triangles inscribed in the segment, find two numbers between which the "
              f"ratio of the segment to triangle {A}{P}{B} must lie, and explain how the bounds can be brought as "
              f"close together as we please.")
    text, r, big, small = areas(c, L, n, t)
    whole = c("area_add", "areas of non-overlapping parts add, and a part is less than the whole")
    proof = (f"The plan. The chords {A}{P} and {P}{B} split the segment into triangle {A}{P}{B} and two smaller "
             f"segments, on {A}{P} and on {P}{B}. These three parts do not overlap and fill the segment, and since "
             f"{whole}, segment = {A}{P}{B} + segment on {A}{P} + segment on {P}{B}. Each smaller segment is treated "
             f"in the same way: let {Q} be {arc_point(n, A, P)}, {R} {arc_point(n, P, B)}, and {Y} the midpoint of "
             f"{A}{P}. The triangles {A}{Q}{P} and {B}{R}{P} are the next ones.\n\n"
             f"{chain(c, L, n)}\n\n{text}\n\n"
             f"Lower bound. Triangle {A}{Q}{P} is a part of the segment on {A}{P}, and {B}{R}{P} of the segment on "
             f"{P}{B}; so segment > {A}{P}{B} + {A}{Q}{P} + {B}{R}{P} = {big} + {2 * small} = {big + 2 * small}.\n\n"
             f"Upper bound. {more_half(c, n, A, P, Q)} So segment on {A}{P} < 2 * {A}{Q}{P}, and likewise on "
             f"{P}{B}. Hence segment < {A}{P}{B} + 2 * ({A}{Q}{P} + {B}{R}{P}) = {big} + {4 * small} = "
             f"{big + 4 * small}.\n\n"
             f"Dividing by {A}{P}{B} = {big}: the ratio of the segment to {A}{P}{B} lies between {fmt(1 + 2 * r)} and "
             f"{fmt(1 + 4 * r)}.\n\n"
             f"Bringing the bounds together. The same split applies to the four segments on {A}{Q}, {Q}{P}, {P}{R} and "
             f"{R}{B}, and so on. At each stage the lower bound is the inscribed polygon, and the upper bound is the "
             f"polygon with the triangles of the last stage counted once more; the difference is the area of those "
             f"triangles. Each of them is more than half of its segment, so at every stage more than half of what is "
             f"left is taken, and since {c('halving', 'what is left falls below any given magnitude when more than half is taken each time')}, "
             f"the difference between the bounds can be made smaller than any given area. On a circle the ratio of "
             f"each new triangle to the one it stands on changes from stage to stage, so each stage must be computed "
             f"from its own lengths.")
    ps = {"s": small, "t": big}
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", ps, r), claim("lower bound", "(t+2*s)/t", ps, 1 + 2 * r),
              claim("upper bound", "(t+4*s)/t", ps, 1 + 4 * r)]
    return prompt, proof, params(t), claims, ["Euclid III.18", "Euclid III.3", "Euclid VI.8", "Euclid I.47",
                                              "Euclid I.41", "Euclid X.1", "common notion 5"]


# f_finish keeps r away from the test's ratio (no 1/7, 1/9, 2/13, 2/15) and never ends on a wrong answer seen in
# blind grading (5/7, 9/7, 4/5, 2/3, 2), so that training does not make those answers more familiar.
FINISH_GAP = (Fr(1, 10), Fr(1, 6))
WRONG_ANSWERS = {Fr(5, 7), Fr(9, 7), Fr(4, 5), Fr(2, 3), Fr(2)}


def finish_ratio(rng):
    """r for f_finish: 2r at most one half, and none of r, 2r, 1/(1 - 2r), 2r/(1 - 2r) a banned value."""
    while True:
        q = rng.randint(5, 16)
        p = rng.randint(1, q // 4)
        r = Fr(p, q)
        if r.denominator != q or 2 * r > Fr(1, 2):
            continue
        vals = {r, 2 * r, 1 / (1 - 2 * r), 2 * r / (1 - 2 * r)}
        if FINISH_GAP[0] < r < FINISH_GAP[1] or 1 / (1 - 2 * r) in WRONG_ANSWERS:
            continue
        if not (vals | {1 / v for v in vals}) & BANNED_VALUES:
            return r


def f_finish(rng, c):
    """Exhaustion carried to the end: more than half each time, 2^n triangles at step n, the series, and the
    double contradiction. The ratio r is given; the figure is not a circle."""
    r = finish_ratio(rng)
    A, B, P = labels(rng, 3)
    T = "T"
    K = Fr(1) / (1 - 2 * r)
    prompt = (f"A region S is bounded by a chord {A}{B} and a convex arc from {A} to {B}. {P} is the point of the arc "
              f"at which the tangent is parallel to {A}{B}, and the region lies inside the parallelogram on {A}{B} whose "
              f"opposite side lies on that tangent. Triangle {A}{B}{P} has area {T}. The chords {A}{P} and {P}{B} cut "
              f"off two smaller regions of the same kind; in each a triangle is inscribed in the same way, and so on, "
              f"and every region of every step has the same properties. Suppose each new triangle has {fmt(r)} of the "
              f"area of the triangle on whose side it stands. Find the area of S in terms of {T}, and prove it.")
    proof = (f"The split. The chords {A}{P} and {P}{B} cut S into triangle {A}{B}{P} and the two smaller regions on "
             f"{A}{P} and {P}{B}. These parts do not overlap and fill S, so since "
             f"{c('area_add', 'areas of non-overlapping parts add, and a part is less than the whole')}, S = "
             f"{A}{B}{P} + region on {A}{P} + region on {P}{B}. The smaller regions are added to the triangle, not "
             f"taken away.\n\n"
             f"More than half. Triangle {A}{B}{P} has the base {A}{B} and its vertex on the opposite side of the "
             f"parallelogram, so {c('parallels', 'it is half of the parallelogram on the same base between the same parallels')}"
             f". The region lies inside the parallelogram, so it is less than it, and the triangle is more than half "
             f"of the region. The same holds for every later triangle in its own region, so at every step more than "
             f"half of what is left of S is taken.\n\n"
             f"Counting. Each triangle has two sides other than its base, and over each of them the next step "
             f"places one triangle with {fmt(r)} of its area. So step 1 adds 2 triangles of {fmt(r)} {T} each, step 2 "
             f"adds 4 of ({fmt(r)})^2 {T} each, and step n adds 2^n triangles of ({fmt(r)})^n {T} each, together "
             f"({fmt(2 * r)})^n {T}. The ratio of the progression is 2 * {fmt(r)} = {fmt(2 * r)}, not {fmt(r)}: the "
             f"number of triangles doubles at every step.\n\n"
             f"The sum. Let s_n = {T} + ({fmt(2 * r)}) {T} + ... + ({fmt(2 * r)})^n {T} be the triangles of the first "
             f"n steps, and M = {T} / (1 - {fmt(2 * r)}) = {fmt(K)} {T}. "
             f"{c('series', 'Multiplying by the ratio and subtracting')}: (1 - {fmt(2 * r)}) s_n = {T} - "
             f"({fmt(2 * r)})^(n+1) {T}, so s_n + M ({fmt(2 * r)})^(n+1) = M. Hence s_n < M for every n, and "
             f"M - s_n = M ({fmt(2 * r)})^(n+1).\n\n"
             f"S is not greater than M. Suppose S > M. More than half of what is left is taken at every step, and "
             f"{c('halving', 'what is left falls below any given magnitude when more than half is taken each time')}; "
             f"so for some n the uncovered part S - s_n is less than S - M, that is, s_n > M. This contradicts s_n < M."
             f"\n\n"
             f"S is not less than M. Suppose S < M. The difference M - s_n is multiplied by {fmt(2 * r)} at each step, "
             f"and {fmt(2 * r)} is at most one half, so for the same reason it falls below M - S for some n; then "
             f"s_n > S. But the triangles lie inside S without overlapping, and a part is less than the whole, so "
             f"s_n < S. Contradiction.\n\n"
             f"Therefore S = M = {fmt(K)} {T}, that is, S : {A}{B}{P} = {ratio(K)}.")
    claims = [claim("ratio of the progression", "2*r", {"r": r}, 2 * r), claim("S / T", "1/(1-2*r)", {"r": r}, K)]
    return prompt, proof, {"r": fmt(r)}, claims, ["Euclid I.41", "Euclid X.1", "Euclid IX.35", "common notion 5"]


WRONG = ("heights", "half_chords", "half_arc", "subtract", "similar")


def f_check_claim(rng, c):
    t, L, n = setup(rng)
    A, B, P, Q, R, V, Y = (n[x] for x in "ABPQRVY")
    kind = rng.choices(WRONG, weights=[1, 1, 1, 1, 2])[0]
    text, r, big, small = areas(c, L, n, t)
    if kind == "similar":
        wrong = Fr(L["AP"] ** 2, (2 * L["VA"]) ** 2)
        said = (f"triangle {A}{Q}{P} is {fmt(wrong)} of triangle {A}{P}{B}, because the two triangles are similar, "
                f"with {A}{P} corresponding to {A}{B}, so they are as {A}{P}^2 : {A}{B}^2")
        why = (f"Similar triangles would have their heights in the same ratio as their bases, but {Q}{Y} : {P}{V} = "
               f"{ratio(Fr(L['QY'], L['PV']))} while {A}{P} : {A}{B} = {ratio(Fr(L['AP'], 2 * L['VA']))}. So the "
               f"triangles are not similar, and the rule of the squares on corresponding sides does not apply; the "
               f"ratio has to be computed from a base and a height.")
    elif kind == "heights":
        wrong = Fr(L["QY"], L["PV"])
        said = f"triangle {A}{Q}{P} is {fmt(wrong)} of triangle {A}{P}{B}, because that is the ratio of their heights"
        why = (f"The claim compares only the heights {Q}{Y} and {P}{V}; it forgets that the bases {A}{P} and "
               f"{A}{B} differ, and triangles are as base and height together.")
    elif kind == "half_chords":
        wrong = Fr(L["AY"] ** 2, L["VA"] ** 2)
        said = (f"triangle {A}{Q}{P} is {fmt(wrong)} of triangle {A}{P}{B}, because that is the ratio of the squares "
                f"on their half-bases")
        why = ("The claim treats the triangles as if they were similar; they are not, so their areas are not as the "
               "squares on corresponding sides.")
    elif kind == "half_arc":
        wrong = Fr(1, 2)
        said = f"triangle {A}{Q}{P} is half of triangle {A}{P}{B}, because {Q} halves the arc {A}{P}"
        why = "Halving an arc does not halve an area; the area has to be computed from a base and a height."
    else:
        wrong = None
        said = (f"the segment on {A}{B} equals triangle {A}{P}{B} minus the two smaller segments on {A}{P} and "
                f"{P}{B}, so the segment is less than the triangle")
        why = ("The claim takes the smaller segments away instead of adding them: the segment contains the triangle, "
               "and the two smaller segments lie outside the triangle but inside the segment.")
    prompt = (f"{data_sentence(L, n)} Let {R} be {arc_point(n, P, B)}. Someone claims that {said}. Check "
              f"the claim by computing, and state the correct relation.")
    if wrong is not None:
        verdict = (f"The computation gives {A}{Q}{P} : {A}{P}{B} = {fmt(r)}, while the claim says {fmt(wrong)}. These "
                   f"differ, so the claim is false, and the computed value {fmt(r)} stands. {why}")
        ps = {"s": small, "t": big}
        claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", ps, r)]
    else:
        verdict = (f"The claim is false. {why} Since "
                   f"{c('area_add', 'areas of non-overlapping parts add, and a part is less than the whole')}, the "
                   f"segment on {A}{B} = {A}{P}{B} + segment on {A}{P} + segment on {P}{B}, and each smaller segment "
                   f"contains its triangle. So segment > {A}{P}{B} + {A}{Q}{P} + {B}{R}{P} = {big} + {2 * small} = "
                   f"{big + 2 * small}, that is, more than {fmt(1 + 2 * r)} of {A}{P}{B}, not less than it.")
        ps = {"s": small, "t": big}
        claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", ps, r),
                  claim("lower bound", "(t+2*s)/t", ps, 1 + 2 * r)]
    proof = f"{chain(c, L, n)}\n\n{text}\n\n{verdict}"
    return prompt, proof, {**params(t), "wrong": kind}, claims, ["Euclid VI.8", "Euclid I.47", "Euclid I.41"]


def route_lengths(entry, k):
    (sA, cA), (sQ, cQ), base, _ = entry
    R = base * k
    t = sQ / sA
    L = {"R": R, "PD": 2 * R, "PV": R * (1 - cA), "VD": R * (1 + cA), "VA": R * sA, "WQ": R * sQ, "OW": R * cQ,
         "PW": R * (1 - cQ), "t": t}
    L["PZ"] = t * L["PV"]
    L["QY"] = L["PZ"] - L["PW"]
    return {x: (int(v) if x != "t" else v) for x, v in L.items()}


def f_route(rng, c):
    """The construction of the new triangle from a point Y of AP, on a circle, with Y never the midpoint."""
    entry = rng.choice(ROUTE)
    k = rng.randint(1, entry[3])
    L = route_lengths(entry, k)
    n = dict(zip("ABPDVYQWZO", labels(rng, 10)))
    A, B, P, D, V, Y, Q, W, Z, O = (n[x] for x in "ABPDVYQWZO")
    t = L["t"]
    m, rest = t.numerator, t.denominator - t.numerator
    big, small = L["VA"] * L["PV"], Fr(L["QY"] * L["VA"], 2)
    r = Fr(L["QY"], 2 * L["PV"])
    prompt = (f"In a circle with centre {O}, the diameter {P}{D} = {L['PD']} is perpendicular to the chord {A}{B} at "
              f"{V}, with {P}{V} = {L['PV']}, so the segment on {A}{B} is smaller than a semicircle. {Y} lies on the "
              f"chord {A}{P} with {P}{Y} : {Y}{A} = {m} : {rest}. The line through {Y} parallel to {P}{D} meets the arc "
              f"{A}{P} at {Q}, and the line through {Q} parallel to {A}{B} meets {P}{D} at {W}. Find {W}{Q}, {P}{W} "
              f"and {Q}{Y}, and the ratio of triangle {A}{Q}{P} to triangle {A}{P}{B}.")
    proof = (f"First the half-chord. {V}{D} = {P}{D} - {P}{V} = {L['PD']} - {L['PV']} = {L['VD']}. "
             f"{c('perp_bisect', f'The diameter is perpendicular to {A}{B}, so it bisects it')}, and {A}{B} = 2 * "
             f"{V}{A}. The angle {P}{A}{D} stands in a semicircle, so {c('semicircle', 'it is a right angle')}, and "
             f"{c('right_mean', f'{A}{V} is the mean proportional between {P}{V} and {V}{D}')}: {V}{A}^2 = {P}{V} * "
             f"{V}{D} = {L['PV']} * {L['VD']} = {L['VA'] ** 2}, so {V}{A} = {L['VA']}.\n\n"
             f"Next the point {Y}. Let the line through {Y} parallel to {A}{B} meet {P}{D} at {Z}. In triangle "
             f"{P}{V}{A}, {Z}{Y} is parallel to {V}{A}, so {c('intercept', f'{P}{Z} : {P}{V} = {P}{Y} : {P}{A}')} = "
             f"{m} : {m + rest}, and since the triangles {P}{Z}{Y} and {P}{V}{A} are equiangular, "
             f"{c('equiangular', f'{Z}{Y} : {V}{A} is the same ratio')}. Hence {P}{Z} = {L['PV']} * {m}/{m + rest} = "
             f"{L['PZ']} and {Z}{Y} = {L['VA']} * {m}/{m + rest} = {L['WQ']}.\n\n"
             f"Then {W}{Q}. {Q}{Y} is parallel to {P}{D} and {W}{Q} to {Z}{Y}, so {W}{Q}{Y}{Z} is a parallelogram, and "
             f"{c('opposite_sides', f'{W}{Q} = {Z}{Y} = {L['WQ']} and {Q}{Y} = {W}{Z}')}.\n\n"
             f"Then {P}{W}. {W}{Q} is parallel to {A}{B}, so it is perpendicular to {P}{D}. In the right triangle "
             f"{O}{W}{Q}, {O}{Q} is a radius, {L['R']}, and {c('pythagoras', 'the square on the hypotenuse is the sum of the squares on the legs')}: "
             f"{O}{W}^2 = {O}{Q}^2 - {W}{Q}^2 = {L['R'] ** 2} - {L['WQ'] ** 2} = {L['OW'] ** 2}, so {O}{W} = {L['OW']}, "
             f"and {P}{W} = {O}{P} - {O}{W} = {L['R']} - {L['OW']} = {L['PW']}.\n\n"
             f"Then {Q}{Y}. {Q}{Y} = {W}{Z} = {P}{Z} - {P}{W} = {L['PZ']} - {L['PW']} = {L['QY']}.\n\n"
             f"Now the areas. The line {Q}{Y} is parallel to {P}{V} and cuts triangle {A}{Q}{P} into the triangles "
             f"{P}{Q}{Y} and {A}{Q}{Y}, which have the common base {Q}{Y}. Their heights over the line {Q}{Y} are the "
             f"distances of {P} and of {A} from it, {Z}{Y} and {V}{A} - {Z}{Y}, which add up to {V}{A}. Since "
             f"{c('triangle_area', 'a triangle is half the rectangle on its base and height')} and "
             f"{c('area_add', 'areas of non-overlapping parts add')}, {A}{Q}{P} = (1/2) * {Q}{Y} * {V}{A} = (1/2) * "
             f"{L['QY']} * {L['VA']} = {fmt(small)}. In the same way {A}{P}{B} = (1/2) * {A}{B} * {P}{V} = {V}{A} * "
             f"{P}{V} = {L['VA']} * {L['PV']} = {big}.\n\n"
             f"So {A}{Q}{P} : {A}{P}{B} = {Q}{Y} : 2 {P}{V} = {L['QY']} : {2 * L['PV']}{reduced(L['QY'], 2 * L['PV'])}. "
             f"The ratio depends on where {Y} divides {A}{P} and on the circle; it is computed from the lengths, not "
             f"assumed.")
    claims = [claim(f"{W}{Q}", "R*s", {"R": L["R"], "s": entry[1][0]}, L["WQ"], "magnitude"),
              claim(f"{P}{W}", "R*(1-c)", {"R": L["R"], "c": entry[1][1]}, L["PW"], "magnitude"),
              claim(f"{Q}{Y}", "q", {"q": L["QY"]}, L["QY"], "magnitude"),
              claim(f"{A}{Q}{P} / {A}{P}{B}", "q/(2*v)", {"q": L["QY"], "v": L["PV"]}, r)]
    params_ = {"sA": fmt(entry[0][0]), "cA": fmt(entry[0][1]), "sQ": fmt(entry[1][0]), "cQ": fmt(entry[1][1]),
               "R": L["R"], "t": fmt(t)}
    return prompt, proof, params_, claims, ["Euclid III.3", "Euclid III.31", "Euclid VI.8", "Euclid VI.2",
                                            "Euclid VI.4", "Euclid I.34", "Euclid I.47", "Euclid I.41"]


def square_pair(rng):
    while True:
        p, q = rng.sample(range(2, 13), 2)
        k = Fr(p, q)
        if k.denominator == q and k not in (2, Fr(1, 2)) and not {k * k, 1 / (k * k)} & BANNED_VALUES:
            return p, q


def f_square_law(rng, c):
    p, q = square_pair(rng)
    if rng.random() < 0.5:
        X, Y, Z, U, W, S = labels(rng, 6)
        m = rng.randint(1, 9) * q * q
        prompt = (f"Triangles {X}{Y}{Z} and {U}{W}{S} are similar, with {X}{Y} corresponding to {U}{W}, and "
                  f"{X}{Y} : {U}{W} = {p} : {q}. The area of {U}{W}{S} is {m}. Find the ratio of the areas and the "
                  f"area of {X}{Y}{Z}.")
        proof = (f"{c('similar', 'Similar triangles are as the squares on corresponding sides')}, so {X}{Y}{Z} : "
                 f"{U}{W}{S} = {X}{Y}^2 : {U}{W}^2 = {p}^2 : {q}^2 = {p * p} : {q * q}.\n\n"
                 f"The side ratio is {p} : {q}, so the area ratio is its square, not the ratio itself: "
                 f"{X}{Y}{Z} = {m} * {p * p}/{q * q} = {fmt(Fr(m * p * p, q * q))}.")
        claims = [claim(f"{X}{Y}{Z} / {U}{W}{S}", "p**2/q**2", {"p": p, "q": q}, Fr(p * p, q * q)),
                  claim(f"{X}{Y}{Z}", "m*p**2/q**2", {"m": m, "p": p, "q": q}, Fr(m * p * p, q * q), "magnitude")]
        theorems = ["Euclid VI.19"]
    else:
        K, L = labels(rng, 2, avoid="DE")
        prompt = (f"Circle {K} is to circle {L} as {p * p} : {q * q}. Find the ratio of their diameters, and prove "
                  f"the rule you use.")
        proof = (f"{c('circles', 'Circles are to one another as the squares on their diameters')}: if the diameters "
                 f"are d and e, then {K} : {L} = d^2 : e^2 = {p * p} : {q * q}.\n\n"
                 f"{p * p} = {p}^2 and {q * q} = {q}^2, and two squares are in the ratio of the squares of their sides; "
                 f"so d : e = {p} : {q}. If d were greater than {fmt(Fr(p, q))} e, its square would be greater than "
                 f"{fmt(Fr(p * p, q * q))} e^2, and if less, less; so d : e = {p} : {q} exactly.")
        claims = [claim("d / e", "p/q", {"p": p, "q": q}, Fr(p, q))]
        theorems = ["Euclid XII.2", "Euclid VI.20"]
    return prompt, proof, {"p": p, "q": q}, claims, theorems


def apex_pair(rng):
    while True:
        m, n = rng.randint(1, 30), rng.randint(2, 40)
        one, two = Fr(m, 2 * n), Fr(m, n)
        if m != n and not {one, two, 1 / one, 1 / two} & BANNED_VALUES:
            return m, n


def apex_proof(c, n, m, pv, split=None):
    A, B, P, V, Q, Y = (n[x] for x in "ABPVQY")
    y = (f"{Y} is the midpoint of {A}{P}, so the triangles {A}{Q}{Y} and {Y}{Q}{P} have equal bases {A}{Y} = "
         f"{Y}{P} and the same vertex {Q}; {c('equal_heights', 'triangles of the same height are as their bases')}, "
         f"so they are equal and {A}{Q}{P} = 2 * {A}{Q}{Y}.") if split is None else (
         f"The triangles {A}{Q}{Y} and {Y}{Q}{P} have the same vertex {Q} and bases {A}{Y} : {Y}{P} = {split[0]} : "
         f"{split[1]}; {c('equal_heights', 'triangles of the same height are as their bases')}, so {A}{Q}{P} = "
         f"{A}{Q}{Y} * {split[0] + split[1]}/{split[0]}.")
    h = ("one half" if split is None else f"{split[0]}/{split[0] + split[1]}")
    return (f"{y} In the same way {V} is the midpoint of {A}{B}, so {A}{P}{B} = 2 * {A}{P}{V}.\n\n"
            f"Compare {A}{Q}{Y} with {A}{P}{V}. Their bases {Q}{Y} and {P}{V} lie on parallel lines. Drop the "
            f"perpendicular from {A} to the line {P}{V}; the line {Q}{Y} cuts it, and since "
            f"{c('intercept', 'a line parallel to one side of a triangle cuts the other two sides proportionally')}, "
            f"the height of {A} over the line {Q}{Y} is {h} of its height over the line {P}{V}, in the ratio "
            f"{A}{Y} : {A}{P}. {c('triangle_area', 'A triangle is half the rectangle on its base and height')}, so "
            f"{A}{Q}{Y} : {A}{P}{V} is compounded of {Q}{Y} : {P}{V} = {m} : {pv} and the ratio of the heights.")


def f_apex_line(rng, c):
    m, pv = apex_pair(rng)
    n = dict(zip("ABPVQYR", labels(rng, 7)))
    A, B, P, V, Q, Y, R = (n[x] for x in "ABPVQYR")
    one, two = Fr(m, 2 * pv), Fr(m, pv)
    prompt = (f"In triangle {A}{P}{B}, {V} is the midpoint of {A}{B} and {P}{V} = {pv}. {Y} is the midpoint of "
              f"{A}{P}. The line through {Y} parallel to {P}{V} meets, on the far side of {A}{P} from {B}, a point "
              f"{Q} with {Q}{Y} = {m}. A point {R} is placed in the same way over {P}{B}. Find the ratio of triangle "
              f"{A}{Q}{P} to triangle {A}{P}{B}, and of {A}{Q}{P} and {B}{R}{P} together to {A}{P}{B}.")
    proof = (f"{apex_proof(c, n, m, pv)}\n\n"
             f"The heights are as 1 : 2, so {A}{Q}{Y} : {A}{P}{V} = {m} * 1 : {pv} * 2 = {m} : {2 * pv}. Doubling both, "
             f"{A}{Q}{P} : {A}{P}{B} = {m} : {2 * pv}{reduced(m, 2 * pv)}.\n\n"
             f"The construction over {P}{B} is the same with {B} in place of {A}, so {B}{R}{P} : {A}{P}{B} is the same, "
             f"and together {A}{Q}{P} + {B}{R}{P} : {A}{P}{B} = {m} : {pv}{reduced(m, pv)}. Only the lengths "
             f"{Q}{Y} and {P}{V} enter; the ratio is {Q}{Y} : 2 {P}{V} whatever the shape of the triangle.")
    ps = {"m": m, "n": pv}
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "m/(2*n)", ps, one),
              claim(f"({A}{Q}{P} + {B}{R}{P}) / {A}{P}{B}", "m/n", ps, two)]
    return prompt, proof, ps, claims, ["Euclid VI.1", "Euclid VI.2", "Euclid I.41"]


# ---------- validation ----------

def v_from_chord(rng, c):
    t, L, n = setup(rng)
    A, B, P, D, V = (n[x] for x in "ABPDV")
    r = next_ratio(*t[:3])
    prompt = (f"A chord {A}{B} = {2 * L['VA']} of a circle cuts off a segment whose height is {P}{V} = {L['PV']}, "
              f"where {P} is the midpoint of the arc and {V} of the chord. Find the diameter, and the ratio of the "
              f"triangle inscribed in the segment on {A}{P} (with its vertex at the midpoint of that arc) to triangle "
              f"{A}{P}{B}.")
    proof = (f"Extend {P}{V} to the diameter {P}{D}. {c('right_mean', 'The half-chord is the mean proportional between the parts of the diameter')}"
             f": {V}{A}^2 = {P}{V} * {V}{D}, so {V}{D} = {L['VA'] ** 2}/{L['PV']} = {L['VD']} and {P}{D} = "
             f"{L['PD']}.\n\n{chain(c, L, n)}\n\n{areas(c, L, n, t)[0]}")
    claims = [claim(f"{P}{D}", "PV+VA**2/PV", {"PV": L["PV"], "VA": L["VA"]}, L["PD"], "magnitude"),
              claim("next / APB", "r", {"r": r}, r)]
    return prompt, proof, params(t), claims, ["Euclid VI.8", "Euclid I.47"]


def v_larger_segment(rng, c):
    t, L, n = setup(rng, LARGE)
    A, B, P, Q = (n[x] for x in "ABPQ")
    prompt = (f"{data_sentence(L, n)} Here the segment on {A}{B} is larger than a semicircle. Find the ratio of "
              f"triangle {A}{Q}{P} to triangle {A}{P}{B}.")
    text, r, big, small = areas(c, L, n, t)
    proof = f"{chain(c, L, n)}\n\n{text}"
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "s/t", {"s": small, "t": big}, r)]
    return prompt, proof, params(t), claims, ["Euclid VI.8", "Euclid I.47"]


# ---------- test ----------

def t_two_circles(rng, c):
    a, b, cc = rng.choice(SMALL[:2])
    k1, k2 = rng.sample(range(1, 4), 2)
    L1, L2 = lengths(a, b, cc, k1), lengths(a, b, cc, k2)
    n = dict(zip("ABPDVQYOR", labels(rng, 9)))
    r = next_ratio(a, b, cc)
    prompt = (f"Two circles have diameters {L1['PD']} and {L2['PD']}. In each, a chord is drawn perpendicular to a "
              f"diameter, cutting off a segment of height {L1['PV']} in the first and {L2['PV']} in the second. In "
              f"each segment, triangle {n['A']}{n['P']}{n['B']} has its vertex at the midpoint of the arc, and a "
              f"second triangle is inscribed in the segment on {n['A']}{n['P']} in the same way. Compare the ratio "
              f"of the second triangle to the first in the two circles.")
    proof = (f"First circle.\n\n{chain(c, L1, n)}\n\n{areas(c, L1, n, (a, b, cc, k1))[0]}\n\n"
             f"Second circle: every length is {k2}/{k1} of the first, so both triangles are ({k2}/{k1})^2 of the first "
             f"ones and the ratio is the same, {fmt(r)}.")
    claims = [claim("ratio in both circles", "r", {"r": r}, r)]
    return prompt, proof, {"a": a, "b": b, "c": cc, "k1": k1, "k2": k2}, claims, ["Euclid VI.8", "Euclid VI.20"]


def t_apex_general(rng, c):
    m, pv = apex_pair(rng)
    while True:
        s1, s2 = rng.randint(1, 5), rng.randint(1, 5)
        if s1 != s2:
            break
    n = dict(zip("ABPVQY", labels(rng, 6)))
    A, B, P, V, Q, Y = (n[x] for x in "ABPVQY")
    one = Fr(m, 2 * pv)
    prompt = (f"In triangle {A}{P}{B}, {V} is the midpoint of {A}{B} and {P}{V} = {pv}. {Y} lies on {A}{P} with "
              f"{A}{Y} : {Y}{P} = {s1} : {s2}. The line through {Y} parallel to {P}{V} meets, on the far side of "
              f"{A}{P} from {B}, a point {Q} with {Q}{Y} = {m}. Find the ratio of triangle {A}{Q}{P} to triangle "
              f"{A}{P}{B}.")
    proof = (f"{apex_proof(c, n, m, pv, (s1, s2))}\n\n"
             f"So {A}{Q}{Y} : {A}{P}{V} = {m} * {s1} : {pv} * {s1 + s2}, and {A}{Q}{P} : {A}{P}{B} = "
             f"({A}{Q}{Y} * {s1 + s2}/{s1}) : (2 * {A}{P}{V}) = {m} : {2 * pv}{reduced(m, 2 * pv)}. The position of "
             f"{Y} does not matter.")
    claims = [claim(f"{A}{Q}{P} / {A}{P}{B}", "m/(2*n)", {"m": m, "n": pv}, one)]
    return prompt, proof, {"m": m, "n": pv, "s1": s1, "s2": s2}, claims, ["Euclid VI.1", "Euclid VI.2"]


# ---------- restricted ----------

def restricted(base):
    def family(rng, _c):
        cite = Cite(True)
        prompt, proof, params_, claims, theorems = base(rng, cite)
        facts = "\n".join(f"{i + 1}. {FACTS[k]}" for i, k in enumerate(cite.used))
        return (f"{prompt}\n\n{rng.choice(v4.D_INTRO)}\n\n{facts}", proof + "\n\nOnly the listed facts were used.",
                params_, claims, theorems)
    family.base = base
    return family


FAMILIES = {
    "train": {"S": [e_sagitta, e_next_triangle, e_generations], "F": [f_compose, f_check_claim, f_square_law,
                                                                     f_apex_line, f_route, f_open_split, f_finish,
                                                                     f_route_letters],
              "E": [restricted(e_next_triangle), restricted(e_generations), restricted(f_route)]},
    "validation": {"S": [v_from_chord, v_larger_segment]},
    "test": {"S": [t_two_circles], "F": [t_apex_general]},
}
PER_FAMILY = {"train": 54, "validation": 50, "test": 50}
# Variant A of round 4: half size for the families that repeat what v4 and round 3b already practised;
# the families aimed at the gaps found in blind grading keep 54 (7 x 54 + 6 x 27 = 540).
HALF = {"e_sagitta", "e_next_triangle", "f_square_law", "f_apex_line", "restricted_e_next_triangle",
        "restricted_e_generations"}


def quota(split, name):
    return PER_FAMILY[split] // 2 if split == "train" and name in HALF else PER_FAMILY[split]


def family_name(fn):
    return f"restricted_{fn.base.__name__}" if hasattr(fn, "base") else fn.__name__


def leak_terms(text):
    return v4.leak_terms(text)


def ratios_ok(claims):
    for cl in claims:
        if cl["kind"] == "ratio":
            v = Fr(cl["value"])
            if v in BANNED_VALUES or (v != 0 and 1 / v in BANNED_VALUES):
                return False
    return True


def build(seed):
    held_out = fl.held_out_texts(fl.ROOT)
    rng = random.Random(seed)
    out, seen = {}, set()
    for split, groups in FAMILIES.items():
        rows = []
        for category, fns in groups.items():
            for fn in fns:
                name = family_name(fn)
                made, tries, want = 0, 0, quota(split, name)
                while made < want:
                    tries += 1
                    if tries > 200 * want:
                        sys.exit(f"{name}: cannot make {want} distinct clean records.")
                    gseed = rng.randrange(2 ** 32)
                    style = made % len(ENDINGS)
                    prompt, completion, params_, claims, theorems = fn(random.Random(gseed), Cite(False))
                    prompt = f"{prompt} {ENDINGS[style]}" if category != "E" else prompt.replace(
                        "\n\n", f" {ENDINGS[style]}\n\n", 1)
                    key = fl.norm(prompt)
                    if key in seen or leak_terms(prompt + " " + completion) or not ratios_ok(claims):
                        continue
                    seen.add(key)
                    rid = f"{VERSION}-{split}-{name}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
                    rows.append({"id": rid, "split": split, "category": category, "family_id": name,
                                 "wording_style": style, "generation_seed": gseed, "theorems": theorems,
                                 "prompt": prompt, "completion": completion, "parameters": params_,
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
        "version": "5.0", "seed": args.seed, "generator": "build_v5.py",
        "generator_sha256": fl.sha256(Path(__file__)), "files": files,
        "model_input_fields": ["prompt", "completion"],
        "metadata_not_for_model_prompt": ["category", "family_id", "wording_style", "generation_seed", "theorems",
                                          "parameters", "numeric_claims", "split"],
        "forbidden_terms": fl.FORBIDDEN + EXTRA_FORBIDDEN, "forbidden_patterns": FORBIDDEN_RE,
        "banned_values": sorted(fmt(v) for v in BANNED_VALUES), "min_next_ratio_train": fmt(MIN_RATIO),
        "half_size_families": sorted(HALF),
    })
    print(", ".join(f"{k}: {v['records']}" for k, v in files.items()))


if __name__ == "__main__":
    main()

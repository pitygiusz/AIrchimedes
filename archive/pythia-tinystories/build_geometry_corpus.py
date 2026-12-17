#!/usr/bin/env python3
"""Reproducible, template-derived geometry corpus with exact arithmetic checks.

Only prompt/completion are model-facing. Provenance, parameters and checks are
research metadata. This is not a formally verified proof corpus.
"""

import argparse
import ast
import hashlib
import json
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ORIGINAL = ROOT / "tinystories-geometry-pilot.en.jsonl"
ORIGINAL_SHA = "f10d09caa7a6e749c7a7447ec6a61e05b4bf149e5148a08d040d144a13c54dd3"
COUNTS = {
    "train": {"foundations": 1000, "euclid": 2000, "composition": 1500, "conics": 500},
    "validation": {"foundations": 100, "euclid": 200, "composition": 150, "conics": 50},
    "test": {"foundations": 100, "euclid": 200, "composition": 150, "conics": 50},
}
LABELS = "ABCDEFGHJKLMNPQRSTUVWXYZ"


@dataclass(frozen=True)
class Family:
    split: str
    category: str
    kind: str
    source_ids: tuple


FAMILIES = []


def register(split, category, definitions):
    for line in definitions.strip().splitlines():
        kind, sources = line.strip().split(":")
        FAMILIES.append(Family(split, category, kind, tuple(sources.split(","))))


register("train", "foundations", """
segment_join:foundation-segments-03
midpoint_total:foundation-segments-04
height_identify:foundation-triangles-02
rectangle_measures:foundation-parallelograms-03,foundation-regions-02
ratio_order:foundation-ratios-01
square_double:foundation-squares-02
area_union:foundation-regions-03
area_inclusion:foundation-regions-04
typed_ratio:foundation-regions-02,foundation-ratios-01
chord_arc:foundation-curves-02
""")
register("validation", "foundations", """
missing_part:foundation-segments-03
midpoint_extension:foundation-segments-04,foundation-segments-03
external_height:foundation-triangles-03
squares_ratio:foundation-squares-03
""")
register("test", "foundations", """
interior_endpoint:foundation-segments-02,foundation-segments-03
area_after_cut:foundation-parallelograms-04
ratio_scale:foundation-ratios-04
base_swap:foundation-triangles-01,foundation-triangles-02
""")
register("train", "euclid", """
bisect_construct:bisect-02
parallel_construct:parallel-01
opposite_sides:parallelogram-01,parallelogram-04
same_base:same-base-01
equal_bases:equal-bases-01
half_parallelogram:half-parallelogram-01
equal_height_ratio:area-ratio-01
cut_direct:parallel-cut-01
similar_side:equiangular-01
finite_sum:finite-sum-01
exhaust_strip:exhaustion-02
cut_converse:parallel-cut-02
""")
register("validation", "euclid", """
diagonal_areas:parallelogram-02,parallelogram-03
three_vertices:same-base-04
base_from_areas:area-ratio-01
similar_perimeter:equiangular-04
""")
register("test", "euclid", """
midpoint_location:bisect-04
opposite_angle_sum:parallelogram-04
parallelogram_from_triangle:half-parallelogram-03
cut_total:parallel-cut-04
""")
register("train", "composition", """
construct_median_area:bisect-01,equal-bases-02
diagonal_then_median:parallelogram-02,equal-bases-02
similar_right_area:equiangular-01,parallelogram-02,foundation-parallelograms-03
cut_then_area:parallel-cut-01,area-ratio-01
partition_parallelogram:half-parallelogram-01,area-ratio-01
shift_then_median:same-base-01,equal-bases-02
opposite_side_area:parallelogram-01,half-parallelogram-01,foundation-parallelograms-03
similar_then_midline:equiangular-01,parallel-cut-03
progression_perimeters:equiangular-01,finite-sum-01
progression_rectangles:foundation-parallelograms-03,foundation-regions-03,finite-sum-01
exhaust_then_square:exhaustion-02,foundation-squares-01
opposite_bases_area:parallelogram-01,area-ratio-01
""")
register("validation", "composition", """
converse_then_area:parallel-cut-02,same-base-01
parallelogram_then_exhaust:half-parallelogram-03,exhaustion-03
opposite_then_similarity:parallelogram-01,equiangular-01
""")
register("test", "composition", """
construct_parallel_area:parallel-01,same-base-01
opposite_progression:parallelogram-01,finite-sum-01
bisect_parallel_cut:bisect-01,parallel-01,parallel-cut-03
""")
register("train", "conics", """
chord_half:chord-midpoint-02
chord_converse:chord-converse-01
intercept_forward:tangent-intercept-01
intercept_reverse:tangent-intercept-02
squared_ratio:squared-ordinates-01
squared_distance:squared-ordinates-02
""")
register("validation", "conics", """
two_chord_bisections:chord-midpoint-03
intercept_midpoint:tangent-intercept-03
unequal_chord_halves:chord-converse-04
""")
register("test", "conics", """
two_chord_converses:chord-converse-02
intercept_comparison:tangent-intercept-04
inverse_half_chord:squared-ordinates-01
""")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate_expression(expression, parameters):
    """Exact arithmetic with a closed AST whitelist, never Python eval."""
    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return Fraction(node.value)
        if isinstance(node, ast.Name):
            return Fraction(parameters[node.id])
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow) and right.denominator == 1 and 0 <= right <= 8:
                return left ** int(right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sqrt" and len(node.args) == 1 and not node.keywords:
            value = visit(node.args[0])
            if value < 0:
                raise ValueError("Negative square root")
            top, bottom = math.isqrt(value.numerator), math.isqrt(value.denominator)
            if top * top != value.numerator or bottom * bottom != value.denominator:
                raise ValueError("Non-rational square root")
            return Fraction(top, bottom)
        raise ValueError(f"Forbidden expression node: {ast.dump(node)}")
    return visit(ast.parse(expression, mode="eval").body)


def numeric_expression(expression, parameters):
    """Render a fully substituted exact calculation, with explicit grouping."""
    def show(node):
        if isinstance(node, ast.Name):
            value = Fraction(parameters[node.id])
            return str(value) if value.denominator == 1 else f"({value})"
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return str(node.value)
        if isinstance(node, ast.BinOp):
            operator = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}[type(node.op)]
            return f"({show(node.left)} {operator} {show(node.right)})"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sqrt":
            return f"sqrt({show(node.args[0])})"
        raise ValueError("Unsupported calculation display")
    return show(ast.parse(expression, mode="eval").body)


def finish(prompt, reasoning, parameters, specifications):
    claims = []
    for quantity, expression, unit in specifications:
        value = evaluate_expression(expression, parameters)
        calculation = numeric_expression(expression, parameters)
        shown = f"{value.numerator} : {value.denominator}" if unit == "ratio" else str(value)
        suffix = "" if unit == "ratio" else f" {unit}" if unit else ""
        substitution = f"{calculation} = " if isinstance(ast.parse(expression, mode="eval").body, (ast.BinOp, ast.Call)) else ""
        text = f"{quantity} = {substitution}{shown}{suffix}."
        claims.append({"quantity": quantity, "expression": expression, "calculation": calculation,
                       "value": str(value), "unit": unit, "text": text})
    completion = reasoning + (" " + " ".join(claim["text"] for claim in claims) if claims else "")
    return {"prompt": prompt, "completion": completion, "parameters": parameters, "numeric_claims": claims}


def render(kind, rng):
    A, B, C, D, E, F, M, N, Q = rng.sample(list(LABELS), 9)
    x, y = rng.sample(range(3, 41), 2)
    k, h, n, r = rng.randint(2, 7), rng.randint(3, 31), rng.randint(3, 6), rng.choice((2, 3, 5))
    L = lambda pair: f"Length {pair}"
    S = lambda triangle: f"Area of triangle {triangle}"
    ratio = lambda text: f"Ratio {text}"

    if kind == "segment_join":
        return finish(f"Points {A}, {M}, {B} occur in this order on a line. If {A}{M} = {x} and {M}{B} = {y}, find {A}{B}.",
                      "The two parts share only an endpoint and together cover the whole segment. Add their lengths.",
                      {"x": x, "y": y}, [(L(A+B), "x+y", "units")])
    if kind == "midpoint_total":
        return finish(f"Point {M} is the midpoint of segment {A}{B}, and {A}{M} = {x}. Find the length of the entire segment.",
                      "The midpoint divides the segment into two equal parts. The whole length is twice either part.",
                      {"x": x}, [(L(A+B), "2*x", "units")])
    if kind == "height_identify":
        return finish(f"In triangle {A}{B}{C}, {C}{M} is perpendicular to line {A}{B} at {M}. Which segment is the height from {C} for base {A}{B}?",
                      f"The height is segment {C}{M}. It joins the opposite vertex {C} to the line containing the base at a right angle. It is not the vertex alone or a sloping side.", {}, [])
    if kind == "rectangle_measures":
        return finish(f"The side lengths of a rectangle are {x} and {y} units. Find its perimeter and its area, and distinguish the units.",
                      "The boundary consists of two sides of each length, so add all four lengths for the perimeter. The interior contains as many unit squares as the product of the side lengths. Length and area are different types of measure.",
                      {"x": x, "y": y}, [("Perimeter", "2*(x+y)", "units"), ("Area of the rectangle", "x*y", "square units")])
    if kind == "ratio_order":
        return finish(f"Segments {A}{B} and {C}{D} have lengths {x} and {y}. Write both ordered ratios, {A}{B} to {C}{D} and {C}{D} to {A}{B}, in lowest terms.",
                      "An ordered ratio compares the first length with the second. Reversing the order inverts the ratio; divide each pair by its common divisor.",
                      {"x": x, "y": y}, [(ratio(A+B+" to "+C+D), "x/y", "ratio"), (ratio(C+D+" to "+A+B), "y/x", "ratio")])
    if kind == "square_double":
        x = rng.randint(2, 200)
        return finish(f"One side of a square is {x} units long. Find twice that side length and the area of the square. Are these the same kind of measure?",
                      "No. Doubling a side gives a length, while multiplying the side length by itself gives an area. Numerical values alone do not make a length and an area the same geometric quantity.",
                      {"x": x}, [("Twice the side length", "2*x", "units"), ("Area of the square", "x**2", "square units")])
    if kind == "area_union":
        return finish(f"Two floor regions have areas {x} and {y} square units. Their interiors are disjoint and they share only an edge. Find the area of their union.",
                      "A shared boundary has no area and no interior portion is counted twice. Add the two areas.",
                      {"x": x, "y": y}, [("Area of the union", "x+y", "square units")])
    if kind == "area_inclusion":
        return finish(f"A region is contained entirely in a rectangle of area {x}. Could its area be {x+y}? Explain the comparison, not a length calculation.",
                      "No. Inclusion cannot increase area beyond the containing rectangle. The proposed area exceeds the containing area.",
                      {"x": x, "y": y}, [("Excess of the proposed area over the rectangle", "y", "square units")])
    if kind == "typed_ratio":
        return finish(f"One region has area {x} and another has area {y} square units. Also, {M} is a point and {A}{B} is a segment. Compute the first area divided by the second. Could twice the point {M} be a length?",
                      f"No. Point {M} is a geometric location, not a numerical length. A ratio of two areas compares their numerical measures and is dimensionless; do not divide a segment by a point.",
                      {"x": x, "y": y}, [("Ratio of first area to second area", "x/y", "ratio")])
    if kind == "chord_arc":
        return finish(f"Distinct points {A} and {B} lie on a circle. One path goes straight from {A} to {B}; another follows the circle through a point {C} between them on an arc. Name both paths. Is either name itself an enclosed area?",
                      f"Segment {A}{B} is a chord. The curved path from {A} through {C} to {B} is an arc. Neither the chord nor the arc alone names the two-dimensional region bounded by both paths; an enclosed region is a different object.", {}, [])
    if kind == "missing_part":
        return finish(f"Point {M} lies between {A} and {B}. The whole length {A}{B} is {x+y}, and {A}{M} is {x}. Find {M}{B}.",
                      "The two component lengths add to the whole. Subtract the known component from the whole length.",
                      {"total": x+y, "part": x}, [(L(M+B), "total-part", "units")])
    if kind == "midpoint_extension":
        return finish(f"Segment {A}{B} has midpoint {M}. Point {N} lies beyond {B} on its line. Given {A}{M} = {x} and {B}{N} = {y}, find {A}{N} and say whether {N} is the midpoint of {A}{B}.",
                      f"The midpoint makes {A}{B} twice {A}{M}. Add the extension beyond {B}. Point {N} is not the midpoint because it lies outside the segment; {M} is the midpoint.",
                      {"x": x, "y": y}, [(L(A+N), "2*x+y", "units")])
    if kind == "external_height":
        return finish(f"Triangle {A}{B}{C} is obtuse. The perpendicular from {C} to line {A}{B} meets the extension beyond {B} at {M}. Is {C}{M} still the height for base {A}{B}?",
                      f"Yes. Height is the perpendicular distance from {C} to the whole line containing {A}{B}, not just to points inside the base segment. Its foot {M} may lie on the extension.", {}, [])
    if kind == "squares_ratio":
        return finish(f"Two squares have side lengths {x} and {y}. Find the ordered ratio of the first square's area to the second square's area.",
                      "Each area is the square of its side length. Square both side lengths before forming and reducing the area ratio.",
                      {"x": x, "y": y}, [("Ratio of first square area to second square area", "x**2/y**2", "ratio")])
    if kind == "interior_endpoint":
        return finish(f"Points {A}, {M}, {B}, {N} lie in that order on a straight line. The consecutive lengths are {A}{M} = {x}, {M}{B} = {y}, {B}{N} = {h}. Identify the endpoints of segment {A}{B}, an interior point and an exterior point. Also find {M}{N}.",
                      f"The endpoints are {A} and {B}; {M} is an interior point and {N} is outside the segment. To measure from {M} to {N}, add the two consecutive lengths along that part of the line.",
                      {"y": y, "h": h}, [(L(M+N), "y+h", "units")])
    if kind == "area_after_cut":
        return finish(f"A rectangle of area {x+y} square units is partitioned into two nonoverlapping pieces. One has area {x}. Find the other area and state its units.",
                      "The pieces fill the rectangle without overlapping interiors. Subtract the known area from the total; the result is an area, not a boundary length.",
                      {"total": x+y, "part": x}, [("Area of the other piece", "total-part", "square units")])
    if kind == "ratio_scale":
        return finish(f"The lengths of segments {A}{B} and {C}{D} are in the ordered ratio {x} to {y}. The first length is {x*k}. Find the second length.",
                      "Divide the first length by the first part of the ratio to find a common scale. Multiply the second part by that same scale.",
                      {"x": x, "y": y, "first": x*k}, [(L(C+D), "first*y/x", "units")])
    if kind == "base_swap":
        return finish(f"Triangle {A}{B}{C} has perpendiculars {C}{M} to line {A}{B} and {B}{N} to line {A}{C}, with lengths {x} and {y}. If the base is changed to {A}{C}, identify the opposite vertex and the correct height.",
                      f"The opposite vertex is {B}. The correct altitude for base {A}{C} is {B}{N}, not {C}{M}, because the height must run from the opposite vertex perpendicular to the chosen base line.",
                      {"y": y}, [(L(B+N), "y", "units")])

    if kind == "bisect_construct":
        return finish(f"Given a segment {A}{B} of length {2*x}, use the segment-bisection construction to obtain its midpoint {M}. Determine both resulting lengths.",
                      f"The construction of Euclid I.10 gives {M} inside the segment with {A}{M} equal to {M}{B}. The two equal lengths add to the original length, so each is half of it.",
                      {"total": 2*x}, [(L(A+M), "total/2", "units"), (L(M+B), "total/2", "units")])
    if kind == "parallel_construct":
        return finish(f"Line {A}{B} and a point {M} off it are given. Construct a line through {M}, naming another point on it {N}, that does not meet {A}{B}. Explain why it works.",
                      f"Use the parallel construction of Euclid I.31 through {M}, and call the resulting line {M}{N}. It passes through {M} and is parallel to {A}{B}. Since {M} is off the given line, the lines are distinct and never meet.", {}, [])
    if kind == "opposite_sides":
        theta = rng.randint(10, 170)
        return finish(f"Parallelogram {A}{B}{C}{D} has vertices in order, {A}{B} = {x}, {B}{C} = {y}, and angle {B} = {theta} degrees. Find {C}{D}, {D}{A} and angle {D}.",
                      "Opposite sides and opposite angles of a parallelogram are equal. Match each requested side or angle to its opposite, not to an adjacent one.",
                      {"x": x, "y": y, "theta": theta}, [(L(C+D), "x", "units"), (L(D+A), "y", "units"), (f"Angle {D}", "theta", "degrees")])
    if kind == "same_base":
        return finish(f"Points {C} and {D} lie on one line parallel to {A}{B}. Triangle {A}{B}{C} has area {x}. Find the area of triangle {A}{B}{D}.",
                      "The triangles stand on the same base and between the same parallels, so their perpendicular heights agree. Euclid I.37 gives equal areas.",
                      {"x": x}, [(S(A+B+D), "x", "square units")])
    if kind == "equal_bases":
        return finish(f"Equal segments {A}{B} and {C}{D} lie on one straight line. Points {M} and {N} lie on another line parallel to it. If triangle {A}{B}{M} has area {x}, find the area of triangle {C}{D}{N}.",
                      "The bases are equal and the two parallel lines give a common height. Euclid I.38 makes the two triangular areas equal.",
                      {"x": x}, [(S(C+D+N), "x", "square units")])
    if kind == "half_parallelogram":
        return finish(f"Parallelogram {A}{B}{C}{D} has area {2*x}. Point {M} lies on line {C}{D}. Find the area of triangle {A}{B}{M}.",
                      "The triangle shares the base and height of the parallelogram, because the third vertex lies on the opposite parallel. By Euclid I.41 its area is half the parallelogram area.",
                      {"total": 2*x}, [(S(A+B+M), "total/2", "square units")])
    if kind == "equal_height_ratio":
        return finish(f"Two triangles have equal perpendicular heights and respective bases {x} and {y}. The first area is {x*k}. Find the second area.",
                      "Euclid VI.1 compares equal-height triangles by their bases. Multiply the first area by the second base divided by the first base.",
                      {"x": x, "y": y, "first": x*k}, [("Area of the second triangle", "first*y/x", "square units")])
    if kind == "cut_direct":
        return finish(f"In triangle {A}{B}{C}, points {D} and {E} lie inside {A}{B} and {A}{C}, with {D}{E} parallel to {B}{C}. Given {A}{D} = {x}, {D}{B} = {y} and {A}{E} = {x*k}, find {E}{C}.",
                      f"Euclid VI.2 gives {A}{D} : {D}{B} = {A}{E} : {E}{C}. The scale from the first side's near part to the second side's near part must also scale their far parts.",
                      {"ad": x, "db": y, "ae": x*k}, [(L(E+C), "db*ae/ad", "units")])
    if kind == "similar_side":
        return finish(f"Triangles {A}{B}{C} and {D}{E}{F} are equiangular with vertices corresponding in the written order. Given {A}{B} = {x}, {D}{E} = {k*x} and {B}{C} = {y}, find {E}{F}.",
                      f"Euclid VI.4 gives one common ratio of corresponding sides. Use {D}{E} divided by {A}{B} as the scale and apply it to {B}{C}.",
                      {"small": x, "large": k*x, "other": y}, [(L(E+F), "other*large/small", "units")])
    if kind == "finite_sum":
        n = rng.randint(3, 5)
        terms = [x*r**i for i in range(n)]
        return finish(f"Find the sum of the finite list {', '.join(map(str, terms))}. Justify it by multiplying by the common ratio and subtracting, not just by adding directly.",
                      "Multiply the sum by the common ratio and subtract the original sum. The internal terms cancel. The difference is the new last term minus the original first term; divide by the common ratio minus one.",
                      {"a": x, "r": r, "n": n}, [("Sum of the finite list", "a*(r**n-1)/(r-1)", "")])
    if kind == "exhaust_strip":
        start = x*3**n
        sequence = ", ".join(str(start // 3**i) for i in range(1, n+1))
        return finish(f"A strip has length {start}. Each operation removes two thirds of the length that remains. At which operation does the remainder first become less than {x+1}?",
                      f"Each operation retains one third of the previous length. The successive remainders are {sequence}. The remainder at step {n} is below the target, while the preceding remainder is not. Thus this is the first qualifying step. These removals also satisfy the hypothesis of Euclid X.1.",
                      {"start": start, "threshold": x+1, "n": n}, [("First qualifying step", "n", ""), ("Remaining length at that step", "start/3**n", "units")])
    if kind == "cut_converse":
        return finish(f"Points {D} and {E} lie inside sides {A}{B} and {A}{C} of triangle {A}{B}{C}. Given {A}{D} = {x}, {D}{B} = {y}, {A}{E} = {k*x} and {E}{C} = {k*y}, prove {D}{E} is parallel to {B}{C}.",
                      f"The ratio {A}{D} : {D}{B} equals {A}{E} : {E}{C}, since both corresponding parts have the same scale. The converse in Euclid VI.2 therefore gives {D}{E} parallel to {B}{C}.",
                      {"x": x, "y": y, "ae": k*x, "ec": k*y}, [(ratio(A+D+" to "+D+B), "x/y", "ratio"), (ratio(A+E+" to "+E+C), "ae/ec", "ratio")])
    if kind == "diagonal_areas":
        return finish(f"Draw diagonal {A}{C} of parallelogram {A}{B}{C}{D}, whose area is {2*x}. Find the areas of triangles {A}{B}{C} and {C}{D}{A}.",
                      "By Euclid I.34, a diagonal divides a parallelogram into two equal triangular areas. They cover the original region without overlapping interiors.",
                      {"total": 2*x}, [(S(A+B+C), "total/2", "square units"), (S(C+D+A), "total/2", "square units")])
    if kind == "three_vertices":
        return finish(f"Three distinct points {C}, {D}, {E} lie on a line parallel to {A}{B}. Triangle {A}{B}{D} has area {x}. Determine the areas of triangles {A}{B}{C} and {A}{B}{E}.",
                      "Moving the opposite vertex along the same parallel keeps the base and perpendicular height fixed. Apply Euclid I.37 to each of the two new vertices.",
                      {"x": x}, [(S(A+B+C), "x", "square units"), (S(A+B+E), "x", "square units")])
    if kind == "base_from_areas":
        return finish(f"Two triangles have equal heights and areas {x*k} and {y*k}. The base of the first is {x}. Find the base of the second.",
                      "By Euclid VI.1 the base ratio equals the area ratio. Multiply the known base by the second area divided by the first area.",
                      {"first": x*k, "second": y*k, "base": x}, [("Second base length", "base*second/first", "units")])
    if kind == "similar_perimeter":
        u, v, w = rng.randint(2, 12), rng.randint(2, 12), rng.randint(2, 12)
        side, perimeter = u+v, 2*(u+v+w)
        return finish(f"Two equiangular triangles have corresponding sides {side} and {k*side}. The first triangle has perimeter {perimeter}. Find the second perimeter.",
                      "Euclid VI.4 scales every corresponding side by the same factor. Adding the three scaled sides therefore scales the perimeter by that factor as well.",
                      {"side": side, "match": k*side, "perimeter": perimeter}, [("Second perimeter", "perimeter*match/side", "units")])
    if kind == "midpoint_location":
        delta = rng.randint(1, x-1)
        return finish(f"Point {D} lies on segment {A}{B}, with {A}{D} = {x+delta} and {D}{B} = {x-delta}. Construct its midpoint {M}. Does {M} lie between {A} and {D}, or between {D} and {B}? Find {A}{M}.",
                      f"Bisect the whole segment by Euclid I.10. Its half-length is smaller than {A}{D}, since the near part is longer than the far part. Therefore {M} lies between {A} and {D}.",
                      {"near": x+delta, "far": x-delta}, [(L(A+M), "(near+far)/2", "units")])
    if kind == "opposite_angle_sum":
        theta = rng.randint(10, 170)
        return finish(f"In parallelogram {A}{B}{C}{D}, the sum of opposite angles {B} and {D} is {2*theta} degrees. Find each angle.",
                      "Euclid I.34 makes opposite angles equal. Two equal angles have the given sum, so each is half that sum.",
                      {"total": 2*theta}, [(f"Angle {B}", "total/2", "degrees"), (f"Angle {D}", "total/2", "degrees")])
    if kind == "parallelogram_from_triangle":
        return finish(f"Triangle {A}{B}{M} has area {x}. Parallelogram {A}{B}{C}{D} shares its base, and {M} lies on line {C}{D}. Find the parallelogram's area.",
                      "The common base and opposite parallel give equal heights. Euclid I.41 makes the parallelogram area double that of the triangle.",
                      {"x": x}, [("Area of the parallelogram", "2*x", "square units")])
    if kind == "cut_total":
        return finish(f"In triangle {A}{B}{C}, line {D}{E} is parallel to {B}{C}, with {D} on {A}{B} and {E} on {A}{C}. Given {A}{D} : {D}{B} = {x} : {y} and {A}{C} = {(x+y)*k}, find both {A}{E} and {E}{C}.",
                      "Euclid VI.2 gives the same ordered ratio on the other side. Divide its whole length into the total number of ratio parts and allocate the two portions.",
                      {"x": x, "y": y, "total": (x+y)*k}, [(L(A+E), "total*x/(x+y)", "units"), (L(E+C), "total*y/(x+y)", "units")])

    return render_advanced(kind, rng, (A, B, C, D, E, F, M, N, Q), (x, y, k, h, n, r))


def render_advanced(kind, rng, points, numbers):
    A, B, C, D, E, F, M, N, Q = points
    x, y, k, h, n, r = numbers
    L = lambda pair: f"Length {pair}"
    S = lambda triangle: f"Area of triangle {triangle}"

    if kind == "construct_median_area":
        return finish(f"Triangle {A}{B}{C} has area {2*x}. Construct the midpoint {M} of {B}{C}. Determine the areas of triangles {A}{B}{M} and {A}{M}{C}.",
                      f"Euclid I.10 constructs {M} with equal parts {B}{M} and {M}{C}. The two smaller triangles have these equal bases and the same perpendicular height from {A}. By Euclid I.38 their areas are equal and add to the original area.",
                      {"total": 2*x}, [(S(A+B+M), "total/2", "square units"), (S(A+M+C), "total/2", "square units")])
    if kind == "diagonal_then_median":
        return finish(f"Parallelogram {A}{B}{C}{D} has area {4*x}. Draw diagonal {A}{C}, and let {M} be the midpoint of {B}{C}. Find the areas of triangle {A}{B}{C} and then triangle {A}{B}{M}.",
                      "The diagonal halves the parallelogram by Euclid I.34. Within that half, the midpoint divides the base into two equal parts. Euclid I.38 gives equal areas for the two triangles with these parts as bases and the same opposite vertex.",
                      {"total": 4*x}, [(S(A+B+C), "total/2", "square units"), (S(A+B+M), "total/2/2", "square units")])
    if kind == "similar_right_area":
        return finish(f"Right triangles {A}{B}{C} and {D}{E}{F} are equiangular, with corresponding vertices in the written order and right angles at {B} and {E}. Given {A}{B} = {x}, {B}{C} = {h} and {D}{E} = {k*x}, find {E}{F} and the area of {D}{E}{F}.",
                      f"Euclid VI.4 gives the same scale on corresponding legs, so scale {B}{C} by {D}{E} divided by {A}{B}. A right triangle is half the rectangle on its two legs: the rectangle has their product as area and its diagonal divides it into equal triangles by Euclid I.34.",
                      {"small": x, "height": h, "large": k*x},
                      [(L(E+F), "height*large/small", "units"), (S(D+E+F), "large*(height*large/small)/2", "square units")])
    if kind == "cut_then_area":
        t = rng.randint(1, min(20, k*(x+y)//3))
        return finish(f"In triangle {A}{B}{C}, points {D} and {E} lie inside {A}{B} and {A}{C}, and {D}{E} is parallel to {B}{C}. Given {A}{D} = {x}, {D}{B} = {y}, {A}{E} = {x*k}, and the area of triangle {B}{A}{E} = {x*t}, find {E}{C} and the area of triangle {B}{E}{C}.",
                      f"Euclid VI.2 gives {A}{D} : {D}{B} = {A}{E} : {E}{C}, which determines the missing side part. Triangles {B}{A}{E} and {B}{E}{C} have bases on the same line {A}{C} and the same height from {B}. By Euclid VI.1 their areas follow the ordered base ratio.",
                      {"ad": x, "db": y, "ae": x*k, "area1": x*t},
                      [(L(E+C), "db*ae/ad", "units"), (S(B+E+C), "area1*(db*ae/ad)/ae", "square units")])
    if kind == "partition_parallelogram":
        return finish(f"Parallelogram {A}{B}{C}{D} has area {2*(x+y)*k}. Point {E} is inside {A}{B}, with {A}{E} = {x} and {E}{B} = {y}. Find the area of triangle {D}{E}{B}.",
                      f"Triangle {D}{A}{B} is half the parallelogram by Euclid I.41. It has the same height as triangle {D}{E}{B}. By Euclid VI.1, scale its area by {E}{B} divided by the whole base {A}{B}.",
                      {"near": x, "far": y, "total": 2*(x+y)*k},
                      [(S(D+A+B), "total/2", "square units"), (S(D+E+B), "(total/2)*far/(near+far)", "square units")])
    if kind == "shift_then_median":
        return finish(f"Triangle {A}{B}{C} has area {2*x}. Move {C} to a distinct point {D} on the line through {C} parallel to {A}{B}. Let {M} be the midpoint of {A}{B}. Find the areas of triangles {A}{B}{D}, {A}{M}{D} and {M}{B}{D}.",
                      "Euclid I.37 preserves the area when the third vertex moves on this parallel. The midpoint then gives equal bases on the original base line. Euclid I.38 divides the relocated triangle into two equal areas.",
                      {"total": 2*x}, [(S(A+B+D), "total", "square units"), (S(A+M+D), "total/2", "square units"), (S(M+B+D), "total/2", "square units")])
    if kind == "opposite_side_area":
        return finish(f"Parallelogram {A}{B}{C}{D} has {A}{B} = {x}. Triangle {C}{D}{E} is right-angled at {D}, with {D}{E} = {h}. Find {C}{D} and the triangular area.",
                      f"Euclid I.34 makes {C}{D} equal to the opposite side {A}{B}. Use it as one leg of the right triangle. The rectangle on the two legs has their product as area. Euclid I.41 makes the triangle with that base and height half of the rectangle.",
                      {"base": x, "height": h}, [(L(C+D), "base", "units"), (S(C+D+E), "base*height/2", "square units")])
    if kind == "similar_then_midline":
        return finish(f"Triangles {A}{B}{C} and {D}{E}{F} are equiangular in the written correspondence. Given {A}{B} = {x}, {A}{C} = {y}, {D}{E} = {k*x}, let {N} be the midpoint of {D}{F}. The parallel to {E}{F} through {N} meets {D}{E} at {M}. Find {D}{F}, {D}{N}, {N}{F}, {D}{M} and {M}{E}.",
                      f"First scale the corresponding side {A}{C} using Euclid VI.4. The midpoint halves the resulting side {D}{F}. The parallel cut in triangle {D}{E}{F} gives {D}{M} : {M}{E} = {D}{N} : {N}{F} by Euclid VI.2. The latter parts are equal, so the former parts are equal too.",
                      {"small": x, "other": y, "large": k*x},
                      [(L(D+F), "other*large/small", "units"), (L(D+N), "other*large/small/2", "units"),
                       (L(N+F), "other*large/small/2", "units"), (L(D+M), "large/2", "units"), (L(M+E), "large/2", "units")])
    if kind == "progression_perimeters":
        n = rng.randint(3, 5)
        return finish(f"There are {n} equiangular triangle copies. The first perimeter is {x}; each next copy has every corresponding side {r} times the preceding side. Find the last perimeter and the sum of all the perimeters, not the boundary length of a union.",
                      "Corresponding sides of equiangular triangles have one scale, so Euclid VI.4 scales the perimeter by the same factor. The perimeters form a finite geometric progression. Multiply its sum by the common ratio and subtract the original sum; cancel the middle terms as in Euclid IX.35.",
                      {"a": x, "r": r, "n": n}, [("Last perimeter", "a*r**(n-1)", "units"), ("Sum of perimeters", "a*(r**n-1)/(r-1)", "units")])
    if kind == "progression_rectangles":
        n = rng.randint(3, 5)
        return finish(f"There are {n} rectangles with disjoint interiors. Every width is {x}; the first height is {y}, and each next height is {r} times the preceding height. Find the first rectangle's area and the area of their union.",
                      "Width times height gives each rectangular area. Fixed width makes the areas grow in the same ratio as the heights. Sum the resulting finite geometric progression by multiplication and subtraction. Since the interiors are disjoint, this sum is the union's area.",
                      {"width": x, "height": y, "r": r, "n": n},
                      [("Area of the first rectangle", "width*height", "square units"), ("Area of the union", "width*height*(r**n-1)/(r-1)", "square units")])
    if kind == "exhaust_then_square":
        sequence = ", ".join(str(x*3**(n-i)) for i in range(1, n+1))
        return finish(f"A strip initially has length {x*3**n}. Each cut removes two thirds of what remains. Find the first step leaving less than {x+1}; then find the side and area of a square whose side equals that remaining length.",
                      f"Each removal retains one third of the old length. The successive remainders are {sequence}. Compare them with the strict threshold; the first qualifying remainder is a length. Use that length as the square's side, then multiply it by itself to obtain an area.",
                      {"start": x*3**n, "threshold": x+1, "n": n},
                      [("First qualifying step", "n", ""), ("Square side length", "start/3**n", "units"), ("Area of the square", "(start/3**n)**2", "square units")])
    if kind == "opposite_bases_area":
        return finish(f"Parallelogram {A}{B}{C}{D} has {A}{B} = {x}. Triangles {A}{B}{M} and {C}{D}{N} have equal perpendicular heights above their respective base lines. If the first triangle has area {y}, find {C}{D} and the second area.",
                      "Opposite sides of the parallelogram are equal by Euclid I.34. For triangles of equal height, Euclid VI.1 makes the area ratio equal to the base ratio. Here the recovered base equals the first base, so the areas agree.",
                      {"base": x, "area1": y}, [(L(C+D), "base", "units"), (S(C+D+N), "area1", "square units")])
    if kind == "converse_then_area":
        t = rng.randint(1, min(20, k*(x+y)//3))
        return finish(f"In triangle {A}{B}{C}, points {D},{E} lie inside {A}{B},{A}{C}. The lengths are {A}{D} = {x}, {D}{B} = {y}, {A}{E} = {k*x}, {E}{C} = {k*y}. Triangle {B}{C}{D} has area {y*t}. Prove the direction of {D}{E}, then find the area of triangle {B}{C}{E}.",
                      f"The near-to-far ratios on the two sides agree, so the converse of Euclid VI.2 gives {D}{E} parallel to {B}{C}. The two triangles on base {B}{C} have third vertices on that same parallel. Euclid I.37 therefore makes their areas equal.",
                      {"ad": x, "db": y, "ae": k*x, "ec": k*y, "area1": y*t},
                      [(S(B+C+E), "area1", "square units")])
    if kind == "parallelogram_then_exhaust":
        n = rng.randint(3, 5)
        first = x*3**n
        return finish(f"Triangle {A}{B}{M} has area {first} and shares its base and height with parallelogram {A}{B}{C}{D}. Find the parallelogram area. From this parallelogram region, each of {n} successive removals takes two thirds of the area still present. Find the final remainder.",
                      "Euclid I.41 makes the original parallelogram double the given triangular area. Each subsequent removal retains one third, satisfying the removal condition in Euclid X.1. Apply that factor repeatedly to the parallelogram area, not to the starting triangle alone.",
                      {"triangle": first, "n": n}, [("Area of the parallelogram", "2*triangle", "square units"), ("Final remaining area", "2*triangle/3**n", "square units")])
    if kind == "opposite_then_similarity":
        return finish(f"Parallelogram {A}{B}{C}{D} has {A}{B} = {x} and {B}{C} = {y}. Triangle {E}{F}{M} is equiangular to triangle {A}{B}{D}, with {A} matching {E}, {B} matching {F}, and {D} matching {M}. Given {E}{F} = {k*x}, find {A}{D} and {E}{M}.",
                      f"First use Euclid I.34 to recover {A}{D} from its opposite side. Then Euclid VI.4 gives the common scale {E}{F} divided by {A}{B}. Apply it to the recovered side {A}{D}, which corresponds to {E}{M}.",
                      {"base": x, "opposite": y, "match": k*x}, [(L(A+D), "opposite", "units"), (L(E+M), "opposite*match/base", "units")])
    if kind == "construct_parallel_area":
        return finish(f"Point {M} is off line {A}{B}, and triangle {A}{B}{M} has area {x}. Construct through {M} a parallel to {A}{B} and choose a distinct point {N} on it. Find the area of triangle {A}{B}{N}.",
                      f"Euclid I.31 constructs the required parallel through {M}. Vertices {M} and {N} then lie on the same parallel to the shared base. Euclid I.37 preserves the triangular area.",
                      {"area1": x}, [(S(A+B+N), "area1", "square units")])
    if kind == "opposite_progression":
        n = rng.randint(3, 5)
        terms = [x*r**i for i in range(n)]
        return finish(f"There are {n} parallelograms. One designated side in each has the respective lengths {', '.join(map(str, terms))}. Find the sum of the sides opposite these designated sides, using the constant ratio.",
                      "Euclid I.34 makes each opposite side equal to its designated partner. The requested lengths therefore form the same finite geometric progression. Use the cancellation argument of Euclid IX.35: multiply the sum by the common ratio, subtract and divide by that ratio minus one.",
                      {"a": x, "r": r, "n": n}, [("Sum of the opposite-side lengths", "a*(r**n-1)/(r-1)", "units")])
    if kind == "bisect_parallel_cut":
        return finish(f"In triangle {A}{B}{C}, {A}{B} = {2*x} and {A}{C} = {2*y}. Construct midpoint {D} of {A}{B}, then a parallel to {B}{C} through {D}, meeting {A}{C} at {E}. Find {A}{D}, {D}{B}, {A}{E} and {E}{C}.",
                      f"Euclid I.10 halves {A}{B}; Euclid I.31 constructs {D}{E} parallel to {B}{C}. Euclid VI.2 transfers the equal near and far parts to the other side. Thus {E} also divides its side into two equal lengths.",
                      {"ab": 2*x, "ac": 2*y}, [(L(A+D), "ab/2", "units"), (L(D+B), "ab/2", "units"), (L(A+E), "ac/2", "units"), (L(E+C), "ac/2", "units")])

    P, V, W, T, U = M, E, F, N, Q
    single = f"Chord {A}{B} of a parabola is parallel to the tangent at {P}. The line through {P} parallel to the axis meets the chord at {V}"
    pair = f"Chords {A}{B} and {C}{D} of a parabola are parallel to the tangent at {P}. The axis-parallel line through {P} meets them at {V} and {W}, respectively."
    if kind == "chord_half":
        return finish(single + f". If {A}{B} = {2*x}, find {A}{V} and {V}{B}.",
                      "The chord-bisection rule makes the intersection the midpoint because the chord and tangent have the same direction. Divide the total length equally between the two parts.",
                      {"total": 2*x}, [(L(A+V), "total/2", "units"), (L(V+B), "total/2", "units")])
    if kind == "chord_converse":
        return finish(f"Point {P} lies on a parabola. The line through it parallel to the axis meets chord {A}{B} at {V}, with {A}{V} = {x} and {V}{B} = {x}. Determine the direction of the tangent at {P}.",
                      f"The equal parts make {V} the midpoint of {A}{B}. The converse of the chord-bisection rule therefore makes the tangent at {P} parallel to {A}{B}. This identifies a direction, not an equality between a point and a length.",
                      {"half": x}, [])
    if kind == "intercept_forward":
        return finish(single + f" and the tangent at endpoint {A} at {T}. If {P}{V} = {x}, find {P}{T}.",
                      "The tangent-intercept rule equates the two distances measured from the curve point on this axis-parallel line: one to the chord and the other to the endpoint tangent.",
                      {"distance": x}, [(L(P+T), "distance", "units")])
    if kind == "intercept_reverse":
        return finish(single + f" and the tangent at endpoint {B} at {T}. Given {P}{T} = {x}, find {P}{V}.",
                      "The tangent-intercept rule gives equality of the chord distance and the endpoint-tangent distance, both measured from the same point along the axis-parallel line. Use the given length for the other distance.",
                      {"distance": x}, [(L(P+V), "distance", "units")])
    if kind == "squared_ratio":
        return finish(pair + f" The half-chord lengths {A}{V} and {C}{W} are {x} and {y}. Find {P}{V} : {P}{W}, showing the two squared lengths.",
                      "Chord bisection identifies these as half-chords. The squared half-chord rule compares the two axis distances in the order of the squares of the corresponding half-chord lengths, not in their unsquared ratio.",
                      {"x": x, "y": y}, [(f"Square of length {A}{V}", "x**2", "square units"), (f"Square of length {C}{W}", "y**2", "square units"), (f"Ratio {P}{V} to {P}{W}", "x**2/y**2", "ratio")])
    if kind == "squared_distance":
        return finish(pair + f" Given {A}{V} = {x}, {C}{W} = {y} and {P}{V} = {k*x*x}, find {P}{W}.",
                      f"The squared half-chord rule gives {P}{V} : {P}{W} as the ordered ratio of the two squared half-chords. Multiply the first distance by the square of the second half-chord divided by the square of the first.",
                      {"x": x, "y": y, "pv": k*x*x}, [(L(P+W), "pv*y**2/x**2", "units")])
    if kind == "two_chord_bisections":
        return finish(pair + f" Given {A}{V} = {x} and {C}{W} = {y}, find {V}{B}, {W}{D} and the full lengths of both chords.",
                      "Apply chord bisection separately to each chord. The two halves of each chord agree; each full chord is the sum of its own two halves. Do not equate halves belonging to different chords.",
                      {"x": x, "y": y}, [(L(V+B), "x", "units"), (L(W+D), "y", "units"), (L(A+B), "2*x", "units"), (L(C+D), "2*y", "units")])
    if kind == "intercept_midpoint":
        return finish(single + f" and the tangent at {A} at {T}. Suppose {P} lies between {V} and {T} and {P}{V} = {x}. Prove {P} is the midpoint of {V}{T} and find {P}{T} and {V}{T}.",
                      f"The tangent-intercept rule gives equal lengths {P}{V} and {P}{T}. The specified order places {P} inside segment {V}{T}, so equality of those parts makes it the midpoint. Add the equal parts for the whole length.",
                      {"distance": x}, [(L(P+T), "distance", "units"), (L(V+T), "2*distance", "units")])
    if kind == "unequal_chord_halves":
        return finish(f"Point {P} lies on a parabola. Its axis-parallel line meets chord {A}{B} at {V}, with {A}{V} = {x} and {V}{B} = {y}. Can the tangent at {P} be parallel to {A}{B}?",
                      f"No. Such parallelism would force {A}{V} equal to {V}{B} by chord bisection. The given unequal positive lengths contradict that necessary condition.",
                      {"x": x, "y": y}, [])
    if kind == "two_chord_converses":
        return finish(f"For one parabola, the line through curve point {P} parallel to the axis meets chords {A}{B} and {C}{D} at their midpoints {V} and {W}. Their half-lengths are {x} and {y}. Prove that the two chords are parallel.",
                      f"The converse of chord bisection makes each chord parallel to the tangent at {P}, because the same axis-parallel line through {P} bisects each. Two lines with that common direction are parallel to each other.",
                      {"first_half": x, "second_half": y}, [])
    if kind == "intercept_comparison":
        return finish(pair + f" The same line meets the tangent at {A} at {T} and the tangent at {C} at {U}. Given {P}{V} = {x+y} and {P}{W} = {x}, find {P}{T}, {P}{U} and their difference, identifying the longer distance.",
                      f"Apply the tangent-intercept rule once to each chord. It gives {P}{T} equal to {P}{V}, and {P}{U} equal to {P}{W}. The first given distance is larger, so {P}{T} is longer. Subtract their numerical lengths, not the tangent lines themselves.",
                      {"pv": x+y, "pw": x}, [(L(P+T), "pv", "units"), (L(P+U), "pw", "units"), ("Difference of the two distances", "pv-pw", "units")])
    if kind == "inverse_half_chord":
        return finish(pair + f" Given {A}{V} = {x}, {P}{V} = {k*x*x} and {P}{W} = {k*y*y}, determine the positive half-chord length {C}{W}.",
                      f"By the squared half-chord rule, square {A}{V} and multiply it by {P}{W} divided by {P}{V}. This gives the square of {C}{W}. Take the positive square root because a length is positive.",
                      {"half": x, "pv": k*x*x, "pw": k*y*y}, [(L(C+W), "sqrt(half**2*pw/pv)", "units")])
    raise ValueError(f"Unknown family: {kind}")


def independent_oracle(kind, p):
    """Direct rational calculations, separate from the emitted expression AST."""
    f = Fraction
    qualitative = {"height_identify", "chord_arc", "external_height", "parallel_construct",
                   "chord_converse", "unequal_chord_halves", "two_chord_converses"}
    if kind in qualitative:
        return []
    if kind in {"segment_join", "area_union"}:
        return [f(p["x"] + p["y"])]
    if kind == "midpoint_total":
        return [f(2*p["x"])]
    if kind == "rectangle_measures":
        return [f(2*(p["x"]+p["y"])), f(p["x"]*p["y"])]
    if kind == "ratio_order":
        return [f(p["x"], p["y"]), f(p["y"], p["x"])]
    if kind == "square_double":
        return [f(2*p["x"]), f(p["x"]*p["x"])]
    if kind == "area_inclusion":
        return [f(p["y"])]
    if kind == "typed_ratio":
        return [f(p["x"], p["y"])]
    if kind in {"missing_part", "area_after_cut"}:
        return [f(p["total"]-p["part"])]
    if kind == "midpoint_extension":
        return [f(2*p["x"]+p["y"])]
    if kind == "squares_ratio":
        return [f(p["x"]*p["x"], p["y"]*p["y"])]
    if kind == "interior_endpoint":
        return [f(p["y"]+p["h"])]
    if kind == "ratio_scale":
        return [f(p["first"]*p["y"], p["x"])]
    if kind == "base_swap":
        return [f(p["y"])]
    if kind in {"bisect_construct", "chord_half", "diagonal_areas", "construct_median_area"}:
        return [f(p["total"], 2), f(p["total"], 2)]
    if kind in {"same_base", "equal_bases"}:
        return [f(p["x"])]
    if kind == "opposite_sides":
        if not 0 < p["theta"] < 180:
            raise ValueError("Degenerate parallelogram angle")
        return [f(p["x"]), f(p["y"]), f(p["theta"])]
    if kind == "half_parallelogram":
        return [f(p["total"], 2)]
    if kind == "equal_height_ratio":
        return [f(p["first"]*p["y"], p["x"])]
    if kind == "cut_direct":
        return [f(p["db"]*p["ae"], p["ad"])]
    if kind == "similar_side":
        return [f(p["other"]*p["large"], p["small"])]
    if kind in {"finite_sum", "opposite_progression"}:
        return [sum((f(p["a"])*p["r"]**i for i in range(p["n"])), f(0))]
    if kind in {"exhaust_strip", "exhaust_then_square"}:
        remaining, steps = f(p["start"]), 0
        while remaining >= p["threshold"]:
            remaining /= 3
            steps += 1
        if steps != p["n"]:
            raise ValueError("Incorrect first exhaustion step")
        return [f(steps), remaining] + ([remaining*remaining] if kind == "exhaust_then_square" else [])
    if kind == "cut_converse":
        ratios = [f(p["x"], p["y"]), f(p["ae"], p["ec"])]
        if ratios[0] != ratios[1]:
            raise ValueError("Invalid converse condition")
        return ratios
    if kind == "three_vertices":
        return [f(p["x"]), f(p["x"])]
    if kind == "base_from_areas":
        return [f(p["base"]*p["second"], p["first"])]
    if kind == "similar_perimeter":
        if p["perimeter"] <= 2*p["side"]:
            raise ValueError("Impossible triangle perimeter")
        return [f(p["perimeter"]*p["match"], p["side"])]
    if kind == "midpoint_location":
        if p["near"] <= p["far"] or p["far"] <= 0:
            raise ValueError("Wrong order for midpoint comparison")
        return [f(p["near"]+p["far"], 2)]
    if kind == "opposite_angle_sum":
        if not 0 < p["total"] < 360:
            raise ValueError("Impossible angle sum")
        return [f(p["total"], 2), f(p["total"], 2)]
    if kind == "parallelogram_from_triangle":
        return [f(2*p["x"])]
    if kind == "cut_total":
        scale = f(p["total"], p["x"]+p["y"])
        return [scale*p["x"], scale*p["y"]]
    if kind == "diagonal_then_median":
        return [f(p["total"], 2), f(p["total"], 4)]
    if kind == "similar_right_area":
        other = f(p["height"]*p["large"], p["small"])
        return [other, other*p["large"]/2]
    if kind == "cut_then_area":
        if not 0 < f(2*p["area1"], p["ae"]) < p["ad"]+p["db"]:
            raise ValueError("Inconsistent side lengths and triangular height")
        return [f(p["db"]*p["ae"], p["ad"]), f(p["area1"]*p["db"], p["ad"])]
    if kind == "partition_parallelogram":
        return [f(p["total"], 2), f(p["total"]*p["far"], 2*(p["near"]+p["far"]))]
    if kind == "shift_then_median":
        return [f(p["total"]), f(p["total"], 2), f(p["total"], 2)]
    if kind == "opposite_side_area":
        return [f(p["base"]), f(p["base"]*p["height"], 2)]
    if kind == "similar_then_midline":
        other = f(p["other"]*p["large"], p["small"])
        return [other, other/2, other/2, f(p["large"], 2), f(p["large"], 2)]
    if kind == "progression_perimeters":
        perimeters = [f(p["a"])*p["r"]**i for i in range(p["n"])]
        return [perimeters[-1], sum(perimeters, f(0))]
    if kind == "progression_rectangles":
        areas = [f(p["width"]*p["height"])*p["r"]**i for i in range(p["n"])]
        return [areas[0], sum(areas, f(0))]
    if kind == "opposite_bases_area":
        return [f(p["base"]), f(p["area1"])]
    if kind == "converse_then_area":
        if f(p["ad"], p["db"]) != f(p["ae"], p["ec"]):
            raise ValueError("Converse parallel-cut ratios do not agree")
        if not 0 < f(2*p["area1"], p["db"]) < p["ae"]+p["ec"]:
            raise ValueError("Impossible height for the stated side")
        return [f(p["area1"])]
    if kind == "parallelogram_then_exhaust":
        initial = f(2*p["triangle"])
        remaining = initial
        for _ in range(p["n"]):
            remaining /= 3
        return [initial, remaining]
    if kind == "opposite_then_similarity":
        return [f(p["opposite"]), f(p["opposite"]*p["match"], p["base"])]
    if kind == "construct_parallel_area":
        return [f(p["area1"])]
    if kind == "bisect_parallel_cut":
        return [f(p["ab"], 2), f(p["ab"], 2), f(p["ac"], 2), f(p["ac"], 2)]
    if kind in {"intercept_forward", "intercept_reverse"}:
        return [f(p["distance"])]
    if kind == "squared_ratio":
        return [f(p["x"]**2), f(p["y"]**2), f(p["x"]**2, p["y"]**2)]
    if kind == "squared_distance":
        return [f(p["pv"]*p["y"]**2, p["x"]**2)]
    if kind == "two_chord_bisections":
        return [f(p["x"]), f(p["y"]), f(2*p["x"]), f(2*p["y"])]
    if kind == "intercept_midpoint":
        return [f(p["distance"]), f(2*p["distance"])]
    if kind == "intercept_comparison":
        if not p["pv"] > p["pw"] > 0:
            raise ValueError("Incorrect ordering of intercept lengths")
        return [f(p["pv"]), f(p["pw"]), f(p["pv"]-p["pw"])]
    if kind == "inverse_half_chord":
        square = f(p["half"]**2*p["pw"], p["pv"])
        result = math.isqrt(square.numerator)
        if square.denominator != 1 or result*result != square:
            raise ValueError("Nonintegral generated inverse half-chord")
        return [f(result)]
    raise ValueError(f"No independent oracle for {kind}")


def normalize(text):
    return " ".join(text.casefold().split())


def alpha_key(text):
    """Conservative surface check; this is not semantic equivalence detection."""
    seen = {}
    def replace(match):
        token = match.group()
        return "".join(seen.setdefault(letter, "v"+chr(97+len(seen))) for letter in token)
    return normalize(re.sub(r"\b[A-Z]{1,3}\b", replace, text))


def structure_key(text):
    return re.sub(r"\d+", "#", alpha_key(text))


def leak_issues(text, category):
    issues = []
    checks = {
        "target_fraction": r"(?<!\d)4\s*[/\:]\s*3(?!\d)|\bfour[\s-]+thirds\b|1[.,]333",
        "quarter_literal": r"(?<!\d)1\s*[/\:]\s*4(?!\d)|\bone[\s-]+quarter\b",
        "recursive_construction": r"\brecursive\b|\brecursively\b",
        "infinite_series": r"\binfinite (?:sum|series|geometric)\b",
    }
    for name, pattern in checks.items():
        if re.search(pattern, text, re.I):
            issues.append(name)
    if re.search(r"\bparabol", text, re.I) and re.search(r"\barea\b|\binscrib", text, re.I):
        issues.append("parabola_area_or_inscription")
    if category == "conics" and re.search(r"\barea\b", text, re.I):
        issues.append("conic_area_word")
    return issues


def apply_wording(data, style):
    data = dict(data)
    prompt = data["prompt"]
    if style == 0:
        prompt += " Explain the reasoning."
    elif style == 1:
        prompt = prompt.replace("Find ", "Determine ").replace("find ", "determine ")
        prompt += " Use the given labels consistently in your justification."
    elif style == 2:
        prompt = prompt.replace("In triangle ", "Within triangle ").replace("Given ", "With ")
        prompt += " Give a clear geometric justification."
    else:
        raise ValueError("Unknown wording style")
    data["prompt"] = prompt
    return data


def make_row(family, seed, source_rows):
    rng = random.Random(seed)
    data = render(family.kind, rng)
    style = rng.randrange(3)
    data = apply_wording(data, style)
    references = [source_rows[source] for source in family.source_ids]
    return {
        "id": f"v2-{family.split}-{family.kind}-{seed:08x}",
        "split": family.split, "category": family.category,
        "family_id": family.kind, "wording_style": style, "generation_seed": seed,
        "source_ids": list(family.source_ids),
        "theorems": sorted({theorem for row in references for theorem in row["theorems"]}),
        **data,
    }


def protected_inputs():
    if digest(ORIGINAL) != ORIGINAL_SHA:
        raise ValueError("Original approved corpus changed")
    files = [ORIGINAL, ROOT / "geometry-prerequisites.eval.jsonl", ROOT / "geometry-transfer.eval.jsonl"]
    prompts = set()
    hashes = {}
    for path in files:
        hashes[path.name] = digest(path)
        prompts.update(normalize(row["prompt"]) for row in read_rows(path))
    tree = ast.parse((ROOT / "finetune_tinystories.py").read_text())
    target = next(ast.literal_eval(node.value) for node in tree.body
                  if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "TEST_QUESTION" for t in node.targets))
    prompts.add(normalize(target))
    return prompts, hashes


def audit_row(row, sources):
    family = next((f for f in FAMILIES if f.kind == row["family_id"]), None)
    if family is None or row["split"] != family.split or row["category"] != family.category:
        raise ValueError("Unknown family or changed split")
    expected = make_row(family, row["generation_seed"], sources)
    if row != expected:
        raise ValueError(f"Row differs from its declared deterministic construction: {row['id']}")
    issues = leak_issues(row["prompt"] + "\n" + row["completion"], family.category)
    if issues:
        raise ValueError(f"Scope leak in {row['id']}: {issues}")
    if len(row["completion"].split()) < 15:
        raise ValueError("Reference explanation is too short")
    values = []
    for claim in row["numeric_claims"]:
        actual = evaluate_expression(claim["expression"], row["parameters"])
        displayed = evaluate_expression(claim["calculation"].replace("^", "**"), {})
        if actual != displayed or actual != Fraction(claim["value"]) or claim["text"] not in row["completion"]:
            raise ValueError(f"Arithmetic or rendered-claim mismatch: {row['id']}")
        if actual <= 0:
            raise ValueError("Generated measures must be positive")
        values.append(actual)
    if values != independent_oracle(family.kind, row["parameters"]):
        raise ValueError(f"Independent arithmetic check failed: {row['id']}")
    return len(values)


def build(seed=42):
    protected, hashes = protected_inputs()
    sources = {row["id"]: row for row in read_rows(ORIGINAL)}
    if len({f.kind for f in FAMILIES}) != len(FAMILIES):
        raise ValueError("A structural family appears in multiple splits")
    for family in FAMILIES:
        if not set(family.source_ids) <= sources.keys():
            raise ValueError(f"Unknown source ID: {family}")
    rng = random.Random(seed)
    rows = {split: [] for split in COUNTS}
    seen_prompts = set()
    alphas, structures = {}, {}
    rejected = Counter()
    for split, categories in COUNTS.items():
        for category, target in categories.items():
            families = [f for f in FAMILIES if f.split == split and f.category == category]
            for index, family in enumerate(families):
                quota = target // len(families) + (index < target % len(families))
                accepted = attempts = 0
                while accepted < quota:
                    attempts += 1
                    if attempts > quota * 500:
                        raise RuntimeError(f"Cannot fill distinct, scope-safe family: {family.kind}")
                    row = make_row(family, rng.randrange(2**32), sources)
                    key = normalize(row["prompt"])
                    alpha, structure = alpha_key(row["prompt"]), structure_key(row["prompt"])
                    issues = leak_issues(row["prompt"] + "\n" + row["completion"], category)
                    if issues:
                        rejected.update(issues)
                        continue
                    if key in seen_prompts or any(old in key or key in old for old in protected):
                        rejected["duplicate_or_existing_question"] += 1
                        continue
                    if alpha in alphas and alphas[alpha] != split or structure in structures and structures[structure] != split:
                        rejected["cross_split_surface_structure"] += 1
                        continue
                    # The whole original instance plus all paraphrase styles of
                    # a construction belongs to one fixed split, never a row split.
                    audit_row(row, sources)
                    rows[split].append(row)
                    seen_prompts.add(key)
                    alphas[alpha], structures[structure] = split, split
                    accepted += 1
    for split in rows:
        rng.shuffle(rows[split])
    return rows, {"rejected_candidates": dict(rejected), "protected_hashes": hashes}


def audit_dataset(rows):
    protected, hashes = protected_inputs()
    sources = {row["id"]: row for row in read_rows(ORIGINAL)}
    ids, prompts, families = set(), set(), {}
    alpha_splits, structure_splits = {}, {}
    checked, numeric_rows = 0, 0
    report = {}
    for split, items in rows.items():
        counts = Counter(row["category"] for row in items)
        if dict(counts) != COUNTS[split]:
            raise ValueError(f"Unexpected split/category counts: {split} {counts}")
        for row in items:
            if row["split"] != split or row["id"] in ids:
                raise ValueError("Duplicated ID or misplaced split")
            key = normalize(row["prompt"])
            if key in prompts or any(old in key or key in old for old in protected):
                raise ValueError("Duplicated/protected question")
            family = row["family_id"]
            if family in families and families[family] != split:
                raise ValueError("Structural family crosses splits")
            families[family] = split
            for key2, mapping in ((alpha_key(row["prompt"]), alpha_splits),
                                  (structure_key(row["prompt"]), structure_splits)):
                if key2 in mapping and mapping[key2] != split:
                    raise ValueError("Surface-equivalent construction crosses splits")
                mapping[key2] = split
            count = audit_row(row, sources)
            checked += count
            numeric_rows += count > 0
            ids.add(row["id"])
            prompts.add(key)
        report[split] = {
            "records": len(items), "categories": dict(counts),
            "families": sorted({row["family_id"] for row in items}),
            "wording_styles": sorted({row["wording_style"] for row in items}),
        }
    if len(ids) != 6000:
        raise ValueError("Expected 6000 unique records")
    return {
        "status": "automated_checks_passed", "splits": report,
        "numeric_claims_checked": checked, "records_with_numeric_claims": numeric_rows,
        "qualitative_records": 6000-numeric_rows,
        "duplicate_questions": 0, "family_overlap_between_splits": 0,
        "alpha_numeric_surface_overlap_between_splits": 0,
        "delexicalized_surface_overlap_between_splits": 0,
        "protected_question_matches": 0, "scope_scanner_flags_in_released_rows": 0,
        "protected_hashes": hashes,
        "proof_verification": "Exact arithmetic and stated construction checks; not formal verification of natural-language proofs.",
        "scope_review": "Assistant-reviewed finite template constructions; no independent human review of all generated rows.",
        "holdout_interpretation": "Families are defined by configuration, givens and requested quantities. Governing theorems and generic explanatory phrases are intentionally shared. This is not a theorem-disjoint or semantically independent holdout.",
        "scanner_limitations": "Lexical checks are conservative and do not prove absence of all paraphrased leakage. Parabola templates contain no area or inscription tasks.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "corpus-v2")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    if args.audit_only:
        rows = {split: read_rows(args.out_dir / f"{split}.jsonl") for split in COUNTS}
        report = audit_dataset(rows)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    rows, generation = build(args.seed)
    report = audit_dataset(rows)
    args.out_dir.mkdir(parents=True, exist_ok=False)
    files = {}
    for split, items in rows.items():
        path = args.out_dir / f"{split}.jsonl"
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in items), encoding="utf-8")
        files[path.name] = {"records": len(items), "sha256": digest(path), "bytes": path.stat().st_size}
    (args.out_dir / "audit.json").write_text(json.dumps({**report, **generation}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "version": "2.0", "seed": args.seed, "generator": Path(__file__).name,
        "generator_sha256": digest(Path(__file__)), "files": files,
        "audit_sha256": digest(args.out_dir / "audit.json"),
        "original_dataset_sha256": ORIGINAL_SHA, "original_included_verbatim": False,
        "model_input_fields": ["prompt", "completion"],
        "metadata_not_for_model_prompt": ["parameters", "numeric_claims", "source_ids", "theorems", "family_id", "split", "generation_seed"],
        "source_catalog": {source: {"theorems": row["theorems"], "original_id": row["id"]}
                           for source, row in {row["id"]: row for row in read_rows(ORIGINAL)}.items()
                           if any(source in f.source_ids for f in FAMILIES)},
        "intended_training_split": "train.jsonl",
        "forbidden_training_splits": ["validation.jsonl", "test.jsonl"],
        "do_not_automatically_concatenate_original_100": "Some held-out task families refer to original examples; the original corpus is provenance, not extra v2 training data.",
    }
    (args.out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(args.out_dir), "records": {s: len(v) for s, v in rows.items()},
                      "numeric_claims_checked": report["numeric_claims_checked"], "families": len(FAMILIES)}, indent=2))


if __name__ == "__main__":
    main()

"""The complete list of geometric rules. Nothing else can create a geometric fact.

Each rule gets the state and point names, demands its premises with `s.need`,
and returns new facts. Linear facts are ("=", {atom: c}) or (">=", {atom: c}).
CONSTRUCTIONS name a new point first; the others only derive.
"""
from fractions import Fraction
from geometry import quantity, zero

CONSTRUCTIONS, DEDUCTIONS = {}, {}
F = Fraction


def rule(table, args, source):
    def wrap(fn):
        fn.args, fn.source = args.split(), source
        table[fn.__name__] = fn
        return fn
    return wrap


def lin(op, *terms):
    form = {}
    for c, kind, *p in terms:
        atom, sign = quantity(kind, *p)
        if not zero(atom):
            form[atom] = form.get(atom, F(0)) + F(c) * sign
    return op, form


def eq(*terms):
    return lin("=", *terms)


# ---------------------------------------------------------------- constructions
@rule(CONSTRUCTIONS, "M A B", "Elements I.10")
def midpoint(s, M, A, B):
    """Midpoint M of AB."""
    def place(d):
        return tuple((d.xy[A][i] + d.xy[B][i]) / 2 for i in (0, 1))
    facts = [("mid", M, A, B), ("coll", A, M, B),
             eq((1, "len", A, M), (-F(1, 2), "len", A, B)),
             eq((1, "len", M, B), (-F(1, 2), "len", A, B))]
    if s.has("neq", A, B):
        facts += [("neq", A, M), ("neq", M, B)]
    return facts, place


@rule(CONSTRUCTIONS, "C A B", "parabola, definition of the vertex of a segment")
def vertex(s, C, A, B):
    """Point C of the arc AB where the tangent is parallel to chord AB."""
    s.need("chord", A, B)

    def place(d):
        x = (d.xy[A][0] + d.xy[B][0]) / 2
        return x, x * x
    return [("vertex", A, B, C)], place


@rule(CONSTRUCTIONS, "K D A B", "Elements I.31; parabola, definition of diameter")
def diameter_meet(s, K, D, A, B):
    """K on line AB such that DK is parallel to the axis."""
    s.need("chord", A, B)

    def place(d):
        (a, p), (b, q), x = d.xy[A], d.xy[B], d.xy[D][0]
        return x, p + (q - p) * (x - a) / (b - a)
    return [("coll", A, B, K), ("axis", D, K)], place


@rule(CONSTRUCTIONS, "L D A B C M", "Elements I.31")
def parallel_meet(s, L, D, A, B, C, M):
    """L on diameter CM such that DL is parallel to chord AB."""
    s.need("chord", A, B), s.need("axis", C, M), s.need("neq", C, M)

    def place(d):
        (a, p), (b, q), (u, v), x = d.xy[A], d.xy[B], d.xy[D], d.xy[C][0]
        return x, v + (q - p) * (x - u) / (b - a)
    return [("para", D, L, A, B), ("axis", C, L), ("axis", L, M)], place


@rule(CONSTRUCTIONS, "E C A", "Elements I.31; parabola, tangent")
def tangent_meet(s, E, C, A):
    """E on the tangent at C such that AE is parallel to the axis."""
    s.need("on", C)

    def place(d):
        c, x = d.xy[C][0], d.xy[A][0]
        return x, c * c + 2 * c * (x - c)
    return [("tang", C, E), ("axis", A, E)], place


@rule(CONSTRUCTIONS, "G A B C M N", "medians (from Elements VI.2)")
def centroid(s, G, A, B, C, M, N):
    """G where the medians AM and BN of triangle ABC meet: AG = 2 GM, BG = 2 GN."""
    s.need("mid", M, B, C), s.need("mid", N, A, C)

    def place(d):
        return tuple((d.xy[A][i] + d.xy[B][i] + d.xy[C][i]) / 3 for i in (0, 1))
    return [("coll", A, G, M), ("coll", B, G, N),
            eq((1, "len", A, G), (-2, "len", G, M)), eq((1, "len", B, G), (-2, "len", G, N))], place


# --------------------------------------------------------------- plane geometry
@rule(DEDUCTIONS, "A B C D", "Elements I, lines")
def join_lines(s, A, B, C, D):
    """C, D both on line AB (A, B distinct): CD is parallel to AB, and A, C, D are collinear."""
    s.need("neq", A, B), s.need("coll", A, B, C), s.need("coll", A, B, D)
    return [("para", C, D, A, B), ("coll", A, C, D), ("coll", B, C, D)]


@rule(DEDUCTIONS, "N K A C M", "Elements VI.2")
def midline(s, N, K, A, C, M):
    """N, K midpoints of AC, AM: NK is parallel to CM and half of it."""
    s.need("mid", N, A, C), s.need("mid", K, A, M)
    out = [("para", N, K, C, M), eq((1, "len", N, K), (-F(1, 2), "len", C, M))]
    if s.has("axis", C, M):
        out += [("axis", N, K), eq((1, "ax", N, K), (-F(1, 2), "ax", C, M))]
    return out


@rule(DEDUCTIONS, "D K L M A B", "Elements I.34")
def parallelogram_sides(s, D, K, L, M, A, B):
    """DK, LM parallel to the axis and DL, KM parallel to chord AB: opposite sides are equal."""
    s.need("axis", D, K), s.need("axis", L, M), s.need("chord", A, B)
    s.need("para", D, L, A, B), s.need("para", K, M, A, B)
    return [eq((1, "ax", D, K), (-1, "ax", L, M)), eq((1, "len", D, L), (-1, "len", K, M))]


@rule(DEDUCTIONS, "X P Q R", "Elements VI.1")
def same_height(s, X, P, Q, R):
    """P, Q, R on a line: triangles XPQ and XQR are as their bases PQ and QR."""
    s.need("coll", P, Q, R)
    q = s.ratio(("len", P, Q), ("len", Q, R))
    return [eq((1, "tri", X, P, Q), (-q, "tri", X, Q, R))]


@rule(DEDUCTIONS, "X P Q R", "Elements I, common notions (whole and parts)")
def split_triangle(s, X, P, Q, R):
    """Q the midpoint of PR: triangle XPR is the sum of XPQ and XQR."""
    s.need("mid", Q, P, R)
    return [eq((1, "tri", X, P, R), (-1, "tri", X, P, Q), (-1, "tri", X, Q, R))]


@rule(DEDUCTIONS, "A B G E C", "Elements I.41")
def parallelogram_triangle(s, A, B, G, E, C):
    """Parallelogram ABGE with C on line EG is double triangle ABC."""
    s.need("chord", A, B), s.need("axis", A, E), s.need("axis", B, G)
    s.need("para", E, G, A, B), s.need("coll", E, C, G)
    return [eq((1, "par", A, B, G, E), (-2, "tri", A, B, C))]


@rule(DEDUCTIONS, "A B C D", "Elements I.37")
def same_base(s, A, B, C, D):
    """CD parallel to AB (A, B distinct): triangles ABC and ABD are equal."""
    s.need("neq", A, B), s.need("para", A, B, C, D)
    return [eq((1, "tri", A, B, C), (-1, "tri", A, B, D))]


# ---------------------------------------------------------- directed diameters
@rule(DEDUCTIONS, "X Y Z", "directed segments on one diameter")
def axis_add(s, X, Y, Z):
    """XY + YZ = XZ for directed segments on one diameter."""
    s.need("axis", X, Y), s.need("axis", Y, Z)
    return [("axis", X, Z), ("coll", X, Y, Z),
            eq((1, "ax", X, Y), (1, "ax", Y, Z), (-1, "ax", X, Z))]


@rule(DEDUCTIONS, "P Q R S", "directed segments on diameters")
def axis_length(s, P, Q, R, S):
    """Transfer a ratio of directed segments on diameters to plain lengths."""
    s.need("axis", P, Q), s.need("axis", R, S)
    q = s.ratio(("ax", P, Q), ("ax", R, S))
    return [eq((1, "len", P, Q), (-abs(q), "len", R, S))]


# -------------------------------------------------------------------- parabola
@rule(DEDUCTIONS, "A B C M", "Quadrature of the Parabola, Prop. 1")
def prop1(s, A, B, C, M):
    """C the vertex over AB, M the midpoint of AB: CM is a diameter."""
    s.need("vertex", A, B, C), s.need("mid", M, A, B)
    return [("axis", C, M), ("neq", C, M)]


@rule(DEDUCTIONS, "A B C M", "Quadrature of the Parabola, Prop. 1 (converse)")
def prop1_converse(s, A, B, C, M):
    """C the vertex over AB, CM a diameter, M on AB: M is the midpoint of AB."""
    s.need("vertex", A, B, C), s.need("axis", C, M), s.need("coll", A, B, M)
    return [("mid", M, A, B), ("neq", C, M),
            eq((1, "len", A, M), (-F(1, 2), "len", A, B)),
            eq((1, "len", M, B), (-F(1, 2), "len", A, B))]


@rule(DEDUCTIONS, "A B C M T", "Quadrature of the Parabola, Prop. 2")
def prop2(s, A, B, C, M, T):
    """The tangent at A meets the diameter CM of chord AB at T: TC = CM."""
    s.need("vertex", A, B, C), s.need("mid", M, A, B)
    s.need("tang", A, T), s.need("axis", C, T)
    return [eq((1, "ax", T, C), (-1, "ax", C, M))]


@rule(DEDUCTIONS, "A B C M D L", "Quadrature of the Parabola, Prop. 3")
def prop3(s, A, B, C, M, D, L):
    """Ordinates AM, DL to the diameter at C: CL is to CM as the square on DL to that on AM."""
    s.need("vertex", A, B, C), s.need("axis", C, M), s.need("coll", A, B, M)
    s.need("on", D), s.need("para", D, L, A, B), s.need("axis", C, L)
    q = s.ratio(("len", D, L), ("len", A, M))
    return [eq((1, "ax", C, L), (-q * q, "ax", C, M))]


@rule(DEDUCTIONS, "A B C E G", "parallelism through the definition of the vertex")
def tangent_parallel(s, A, B, C, E, G):
    """E, G on the tangent at the vertex C over AB: EG is parallel to AB and passes through C."""
    s.need("vertex", A, B, C), s.need("tang", C, E), s.need("tang", C, G)
    return [("para", E, G, A, B), ("coll", E, C, G)]


# --------------------------------------------------------------------- regions
@rule(DEDUCTIONS, "A B C", "common notions; convexity of the arc")
def cut_segment(s, A, B, C):
    """C on arc AB: the segment is triangle ABC plus the segments on AC and CB."""
    s.need("vertex", A, B, C)
    return [eq((1, "seg", A, B), (-1, "tri", A, B, C), (-1, "seg", A, C), (-1, "seg", C, B))]


@rule(DEDUCTIONS, "A B C E G", "common notions; the arc lies inside tangent and diameters")
def segment_inside(s, A, B, C, E, G):
    """The segment AB is contained in parallelogram ABGE under the tangent at C."""
    s.need("vertex", A, B, C), s.need("tang", C, E), s.need("tang", C, G)
    s.need("axis", A, E), s.need("axis", B, G)
    return [lin(">=", (1, "par", A, B, G, E), (-1, "seg", A, B))]

#!/usr/bin/env python3
"""Builds tasks.jsonl: 4 levels x 20 tasks. Every answer is recomputed by a separate check.

These tasks are for measurement only and must never enter training data.
Task: level, facts, question, answer, reference solution, check.
"""
import json
import math
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

FACTS = {
    "H": "Triangles with equal heights are to each other as their bases, and triangles with equal bases are as their heights.",
    "M": "A line joining the midpoints of two sides of a triangle is parallel to the third side and half of it.",
    "P": "Opposite sides of a parallelogram are equal, its diagonals bisect each other, and each diagonal bisects its area.",
    "S": "Similar triangles are to each other as the squares on corresponding sides.",
    "C": "The medians of a triangle meet at a point two thirds of the way from each vertex.",
    "T": "A line parallel to one side of a triangle cuts the other two sides in the same ratio and cuts off a similar triangle.",
    "E": "Triangles on the same base and between the same parallels have equal areas.",
    "A": "Areas can be added and subtracted, and a part is smaller than the whole.",
    "D": "If the tangent at a point Q of a parabola is parallel to a chord, the line through Q parallel to the axis bisects that chord.",
    "G": "If the line through Q parallel to the axis meets that chord at V, and the tangent at an end of the chord at T, then TQ = QV.",
    "O": "If V and W lie on the line through Q parallel to the axis, and half-chords VA and WD are parallel to the tangent at Q, then QV : QW = VA^2 : WD^2.",
    "F": "The sum of finitely many terms of a geometric progression is given by the usual formula.",
    "X": "If at least half of a magnitude is removed, then at least half of what remains, and so on, what is left eventually becomes smaller than any given magnitude.",
    "B": "Pyramids with equal heights are to each other as their bases, and pyramids with equal bases are as their heights.",
    "R": "A pyramid is one third of the prism with the same base and height.",
    "U": "Similar solids are to each other as the cubes on corresponding sides.",
    "K": "Similar polygons inscribed in circles are to each other as the squares on the diameters, and so are the circles.",
}
CHORD = "The tangent at point Q of a parabola is parallel to chord AB. The line through Q parallel to the axis meets AB at V. "
HALF = CHORD + "Point D lies on the parabola on the same side of line QV as A, W lies on QV, and WD is parallel to VA. "
TANG = "The tangent at A meets line QV at T. "


def area(*p):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / F(2)


def mix(a, b, t):
    """Point at fraction t of the way from a to b."""
    return tuple(x + (y - x) * F(t) for x, y in zip(a, b))


def meet(a, b, c, d):
    r, s = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
    t = F((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / (r[0] * s[1] - r[1] * s[0])
    return mix(a, b, t)


A, B, C = (F(1), F(7)), (F(-2), F(0)), (F(6), F(1))        # a scalene triangle
PG = [(F(0), F(0)), (F(5), F(1)), (F(7), F(5)), (F(2), F(4))]  # parallelogram ABCD
O = (F(0), F(0))


def part(total, whole, *pts):
    return total * area(*pts) / area(*whole)


class Par:
    """Parabola y = x^2, Q at x = 1, half-chord a. Ratios do not depend on this choice."""

    def __init__(s, r=F(1, 3), a=F(3)):
        s.a, s.Q = a, (F(1), F(1))
        s.A, s.B = s.at(-a), s.at(a)
        s.D, s.E = s.at(-a * r), s.at(a * r)
        s.V, s.W = mix(s.A, s.B, F(1, 2)), mix(s.D, s.E, F(1, 2))
        s.T, s.S = s.tangent(s.A), s.tangent(s.D)

    def at(s, d):
        return 1 + d, (1 + d) ** 2

    def tangent(s, p):
        return F(1), p[1] + 2 * p[0] * (1 - p[0])


def up(p, q):
    return abs(p[1] - q[1])


def series(a, r, n):
    return sum(F(a) * F(r) ** i for i in range(n))


def steps(start, keep, below):
    n, x = 0, F(start)
    while x >= below:
        x, n = x * F(keep), n + 1
    return n


p3, p23, p25 = Par(), Par(F(2, 3)), Par(F(2, 5))
M, N = mix(B, C, F(1, 2)), mix(A, C, F(1, 2))
Gc = tuple((a + b + c) / 3 for a, b, c in zip(A, B, C))
TRAP = lambda k: [(F(0), F(0)), (F(2), F(0)), (F(1) + 2 * F(k), F(3)), (F(1), F(3))]   # AB=2, CD=2k, ABCD in order
HEX = [(math.cos(math.pi * i / 3), math.sin(math.pi * i / 3)) for i in range(6)]


def farea(*p):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


def trap_o(k):
    a, b, c, d = TRAP(k)
    return a, b, c, d, meet(a, c, b, d)


def carpet(n):
    """Shaded area of a 729 square, counted on a 27 x 27 grid of unit-27 cells (n <= 3)."""
    cells = 0
    for x in range(27):
        for y in range(27):
            cells += any((x // 3 ** k) % 3 == 1 == (y // 3 ** k) % 3 for k in range(3 - n, 3))
    return F(729 * cells, 27 * 27)


def routh():
    d, e, f = mix(B, C, F(1, 3)), mix(C, A, F(1, 3)), mix(A, B, F(1, 3))
    return meet(A, d, B, e), meet(B, e, C, f), meet(C, f, A, d)


def medians_triangle():
    m = [tuple((q + r) / 2 - p for p, q, r in zip(*t)) for t in ((A, B, C), (B, C, A))]
    return area(O, m[0], tuple(x + y for x, y in zip(*m)))


T = []


def task(level, facts, question, answer, solution, check):
    T.append((level, facts, question, F(answer), solution, check))


# ---------------------------------------------------------------- level 1: one fact
task(1, "HM", "In triangle ABC, point D lies on BC with BD = 3 and DC = 5. Triangle ABD has area 12. Find the area of triangle ADC.", 20,
     "Same height from A, so ADC = 12 * 5/3.", lambda: part(12, (A, B, mix(B, C, F(3, 8))), A, mix(B, C, F(3, 8)), C))
task(1, "MS", "M and N are the midpoints of sides AB and AC of triangle ABC, and BC = 26. Find MN.", 13,
     "MN is half of BC.", lambda: 26 * abs(mix(A, B, F(1, 2))[0] - N[0]) / abs(B[0] - C[0]))
task(1, "PM", "Parallelogram ABCD has area 46. Find the area of triangle ABC.", 23,
     "The diagonal AC halves the parallelogram.", lambda: part(46, PG, *PG[:3]))
task(1, "SH", "Two similar triangles have corresponding sides 2 and 5. The smaller has area 12. Find the area of the larger.", 75,
     "12 * 25/4.", lambda: part(12, (A, B, C), O, *[tuple(F(5, 2) * (x - y) for x, y in zip(p, A)) for p in (B, C)]))
task(1, "CM", "AM is a median of triangle ABC and G is the point where the medians meet. If AM = 24, find AG.", 16,
     "AG is two thirds of AM.", lambda: 24 * (A[0] - Gc[0]) / (A[0] - M[0]))
task(1, "TS", "In triangle ABC, D lies on AB and E on AC, with DE parallel to BC. AD = 4, DB = 6 and AE = 6. Find EC.", 9,
     "AE : EC = AD : DB = 4 : 6.", lambda: F(6) / F(4, 10) - 6)
task(1, "EH", "Lines AB and CD are parallel. Triangle ABC has area 17. Find the area of triangle ABD.", 17,
     "Same base AB, same parallels.", lambda: part(17, TRAP(F(5, 2))[:3], *[TRAP(F(5, 2))[i] for i in (0, 1, 3)]))
task(1, "AH", "Diagonal AC divides the convex quadrilateral ABCD into triangles of areas 14 and 19. Find the area of ABCD.", 33,
     "The two parts add up.", lambda: 14 + 19)
task(1, "DG", CHORD + "If AB = 22, find AV.", 11,
     "V is the midpoint of AB.", lambda: 22 * (p3.V[0] - p3.A[0]) / (p3.B[0] - p3.A[0]))
task(1, "GD", CHORD + TANG + "If QV = 7, find TV.", 14,
     "TQ = QV, so TV = 14.", lambda: 7 * up(p3.T, p3.V) / up(p3.Q, p3.V))
task(1, "OD", HALF + "VA is three times WD, and QW = 2. Find QV.", 18,
     "QV = 9 QW.", lambda: 2 * up(p3.Q, p3.V) / up(p3.Q, p3.W))
task(1, "OG", HALF + "QV : QW = 25 : 9 and VA = 10. Find WD.", 6,
     "WD : VA = 3 : 5.", lambda: next(10 * F(k, 10) for k in range(1, 10)
                                    if up(Par(F(k, 10)).Q, Par(F(k, 10)).V) / up(Par(F(k, 10)).Q, Par(F(k, 10)).W) == F(25, 9)))
task(1, "FA", "Find the sum 1/3 + 1/9 + 1/27 as a fraction.", F(13, 27),
     "9/27 + 3/27 + 1/27.", lambda: series(F(1, 3), F(1, 3), 3))
task(1, "FA", "A geometric progression has first term 2 and ratio 3. Find the sum of its first five terms.", 242,
     "2 (3^5 - 1) / 2.", lambda: series(2, 3, 5))
task(1, "XF", "A magnitude of 100 loses exactly half of what is left at each step. After how many steps is the remainder first smaller than 5?", 5,
     "100/16 = 6.25 and 100/32 = 3.125.", lambda: steps(100, F(1, 2), 5))
task(1, "BR", "Two pyramids have equal heights and bases of areas 6 and 15. The first has volume 8. Find the volume of the second.", 20,
     "8 * 15/6.", lambda: F(15) * (F(8) * 3 / 6) / 3)
task(1, "KS", "Similar polygons are inscribed in circles of diameters 3 and 7. The first polygon has area 18. Find the area of the second.", 98,
     "18 * 49/9.", lambda: F(18) / 3 ** 2 * 7 ** 2)
task(1, "HE", "Triangles ABC and DBC share the base BC. Their heights to BC are 4 and 10. Triangle ABC has area 14. Find the area of triangle DBC.", 35,
     "14 * 10/4.", lambda: F(14) * 2 / 4 * 10 / 2)
task(1, "PE", "Point E lies on side CD of parallelogram ABCD. Triangle ABE has area 21. Find the area of the parallelogram.", 42,
     "The triangle is half of the parallelogram.", lambda: part(21, (PG[0], PG[1], mix(PG[2], PG[3], F(2, 7))), *PG))
task(1, "ST", "Two similar triangles have areas 16 and 49. A side of the larger is 21. Find the corresponding side of the smaller.", 12,
     "Sides are as 4 : 7.", lambda: next(F(k) for k in range(1, 21) if F(k * k, 441) == F(16, 49)))

# ---------------------------------------------------------------- level 2: two steps
task(2, "HAM", "In triangle ABC, D lies on BC with BD : DC = 2 : 3, and E is the midpoint of AD. Triangle ABC has area 60. Find the area of triangle BDE.", 12,
     "ABD = 24, and BE halves it.", lambda: part(60, (A, B, C), B, mix(B, C, F(2, 5)), mix(A, mix(B, C, F(2, 5)), F(1, 2))))
task(2, "MSA", "M and N are the midpoints of sides AB and AC of triangle ABC. Triangle AMN has area 7. Find the area of quadrilateral BMNC.", 21,
     "ABC = 4 * 7 = 28; subtract 7.", lambda: part(7, (A, mix(A, B, F(1, 2)), N), B, mix(A, B, F(1, 2)), N, C))
task(2, "CHS", "The medians of triangle ABC meet at G. Triangle ABC has area 54. Find the area of triangle GBC.", 18,
     "The height of G over BC is one third of that of A.", lambda: part(54, (A, B, C), Gc, B, C))
task(2, "TSH", "In triangle ABC, D lies on AB and E on AC, with DE parallel to BC and AD : DB = 2 : 3. Triangle ABC has area 50. Find the area of triangle ADE.", 8,
     "AD : AB = 2 : 5, so the areas are as 4 : 25.", lambda: part(50, (A, B, C), A, mix(A, B, F(2, 5)), mix(A, C, F(2, 5))))
task(2, "TSE", "In trapezoid ABCD, AB is parallel to CD, AB = 6 and CD = 9. The diagonals meet at O. Triangle AOB has area 16. Find the area of triangle COD.", 36,
     "The triangles are similar with sides 2 : 3.", lambda: (lambda a, b, c, d, o: part(16, (a, o, b), c, o, d))(*trap_o(F(3, 2))))
task(2, "PHM", "ABCD is a parallelogram of area 40 and M is the midpoint of BC. Find the area of triangle ABM.", 10,
     "ABC = 20, and AM halves it.", lambda: part(40, PG, PG[0], PG[1], mix(PG[1], PG[2], F(1, 2))))
task(2, "PHE", "ABCD is a parallelogram of area 48. Point E lies on AB with AE : EB = 1 : 3. Find the area of triangle AED.", 6,
     "ABD = 24, and AE is a quarter of AB.", lambda: part(48, PG, PG[0], mix(PG[0], PG[1], F(1, 4)), PG[3]))
task(2, "HAS", "In triangle ABC, D lies on BC with BD = 4 and DC = 6. Triangle ABD has area 10. Find the area of triangle ABC.", 25,
     "ADC = 15; add 10.", lambda: part(10, (A, B, mix(B, C, F(2, 5))), A, B, C))
task(2, "ODG", HALF + "VA : WD = 3 : 1 and QV = 18. Find WV.", 16,
     "QW = 2, so WV = 16.", lambda: 18 * up(p3.W, p3.V) / up(p3.Q, p3.V))
task(2, "OGD", HALF + TANG + "WD : VA = 2 : 5 and QV = 25. Find TW.", 29,
     "QW = 4 and TQ = 25.", lambda: 25 * up(p25.T, p25.W) / up(p25.Q, p25.V))
task(2, "DOG", CHORD + "Chord DE is parallel to AB and meets line QV at W. AB = 24, DE = 18 and QW = 9. Find QV.", 16,
     "The half-chords are 12 and 9, so QV = 9 * 16/9.", lambda: 9 * up(Par(F(3, 4)).Q, Par().V) / up(Par().Q, Par(F(3, 4)).W))
task(2, "DOG", CHORD + "Chord DE is parallel to AB and meets line QV at W. QW = 8, QV = 50 and DE = 12. Find AB.", 30,
     "The chords are as 2 : 5.", lambda: next(F(12) / F(k, 20) for k in range(1, 20)
                                             if up(p3.Q, Par(F(k, 20)).W) / up(p3.Q, p3.V) == F(8, 50)))
task(2, "OHS", HALF + "VA is three times WD. Triangle QVD has area 36. Find the area of triangle QWD.", 4,
     "QW is one ninth of QV and both triangles have apex D.", lambda: part(36, (p3.Q, p3.V, p3.D), p3.Q, p3.W, p3.D))
task(2, "HOE", HALF + "WD : VA = 2 : 5. Triangle QVA has area 50. Find the area of triangle QVD.", 20,
     "Same base QV; the heights are as WD : VA.", lambda: part(50, (p25.Q, p25.V, p25.A), p25.Q, p25.V, p25.D))
task(2, "GHD", CHORD + TANG + "Triangle QVA has area 13. Find the area of triangle TVA.", 26,
     "TV = 2 QV and both triangles have apex A.", lambda: part(13, (p3.Q, p3.V, p3.A), p3.T, p3.V, p3.A))
task(2, "SFA", "The first square has area 81. Each next square has sides two thirds as long as the one before. Find the total area of the first three squares.", 133,
     "81 + 36 + 16.", lambda: F(9 ** 2 + 6 ** 2 + 4 ** 2))
task(2, "XFA", "From a magnitude of 81, two thirds is removed, then two thirds of what is left, and then two thirds again. How much has been removed in total?", 78,
     "81/27 = 3 is left.", lambda: series(54, F(1, 3), 3))
task(2, "RBU", "A prism has volume 30. A pyramid has the same base as the prism and twice its height. Find the volume of the pyramid.", 20,
     "A pyramid of equal height has volume 10; double it.", lambda: F(30) * 2 / 3)
task(2, "KSA", "A square is inscribed in a circle of diameter 10, and another square in a circle of diameter 6. Find the area of the smaller square.", 18,
     "The larger is 10 * 10 / 2 = 50; multiply by 36/100.", lambda: F(6 * 6, 2))
task(2, "KSH", "Similar polygons of areas 20 and 45 are inscribed in two circles. The first circle has diameter 8. Find the diameter of the second.", 12,
     "Diameters are as 2 : 3.", lambda: next(F(k) for k in range(1, 50) if F(64, k * k) == F(20, 45)))

# ---------------------------------------------------------------- level 3: three or four steps
task(3, "OHSD", HALF + "VA is three times WD. Find the ratio of the area of triangle QVA to the area of triangle QWD.", 27,
     "QWD = 1/9 QVD and QVD = 1/3 QVA.", lambda: area(p3.Q, p3.V, p3.A) / area(p3.Q, p3.W, p3.D))
task(3, "OHSG", HALF + "WD : VA = 2 : 3. Triangle QVA has area 81. Find the area of triangle QWD.", 24,
     "QWD = 4/9 * 2/3 of QVA.", lambda: part(81, (p23.Q, p23.V, p23.A), p23.Q, p23.W, p23.D))
task(3, "HAM", "In triangle ABC, D lies on BC with BD : DC = 1 : 2, E lies on AD with AE : ED = 3 : 1, and F is the midpoint of CE. Triangle ABC has area 72. Find the area of triangle DEF.", 6,
     "ADC = 48, DEC = 12, DEF = 6.", lambda: (lambda d: (lambda e: part(72, (A, B, C), d, e, mix(C, e, F(1, 2))))(mix(A, d, F(3, 4))))(mix(B, C, F(1, 3))))
task(3, "CMHS", "The medians of triangle ABC meet at G. M is the midpoint of BC and N is the midpoint of AC. Triangle ABC has area 48. Find the area of triangle GMN.", 4,
     "AMC = 24, AMN = 12, and GM is one third of AM.", lambda: part(48, (A, B, C), Gc, M, N))
task(3, "PTSH", "ABCD is a parallelogram of area 60 and M is the midpoint of BC. Lines AM and BD meet at O. Find the area of triangle BOM.", 5,
     "ABM = 15; triangles AOD and MOB are similar 2 : 1, so OM is one third of AM.", lambda: (lambda m: part(60, PG, PG[1], meet(PG[0], m, PG[1], PG[3]), m))(mix(PG[1], PG[2], F(1, 2))))
task(3, "TSHA", "In trapezoid ABCD, AB is parallel to CD, AB = 4 and CD = 10. The diagonals meet at O. Triangle AOB has area 8. Find the area of the trapezoid.", 98,
     "COD = 50, and AOD = BOC = 20.", lambda: (lambda a, b, c, d, o: part(8, (a, o, b), a, b, c, d))(*trap_o(F(5, 2))))
task(3, "THSA", "In triangle ABC, D lies on AB and E on AC, with DE parallel to BC and AD : DB = 3 : 2. F is the midpoint of BC. Triangle ABC has area 100. Find the area of triangle DEF.", 24,
     "DE is 3/5 of BC and the height is 2/5 of the full height.", lambda: part(100, (A, B, C), mix(A, B, F(3, 5)), mix(A, C, F(3, 5)), M))
task(3, "ODG", CHORD + "Points D and E lie on the parabola on the same side of QV as A. W and U lie on QV, with WD and UE parallel to VA. WD : VA = 1 : 3, UE : VA = 2 : 3 and QV = 36. Find WU.", 12,
     "QW = 4 and QU = 16.", lambda: 36 * up(p3.W, p23.W) / up(p3.Q, p3.V))
task(3, "OGHS", HALF + TANG + "VA is three times WD. Triangle TVA has area 54. Find the area of triangle TWD.", 10,
     "TW : TV = 10 : 18 and WD : VA = 1 : 3.", lambda: part(54, (p3.T, p3.V, p3.A), p3.T, p3.W, p3.D))
task(3, "OHAE", HALF + "VA is three times WD. Triangle QVA has area 54. Find the area of triangle VWD.", 16,
     "QVD = 18, and VW is 8/9 of QV.", lambda: part(54, (p3.Q, p3.V, p3.A), p3.V, p3.W, p3.D))
task(3, "DOHS", CHORD + "Chord DE is parallel to AB and meets line QV at W. QW = 4 and QV = 9. Triangle QDE has area 16. Find the area of triangle QAB.", 54,
     "The chords are as 2 : 3 and the heights as 4 : 9, so multiply by 27/8.", lambda: part(16, (p23.Q, p23.D, p23.E), p23.Q, p23.A, p23.B))
task(3, "HATM", "In triangle ABC, D lies on AB with AD : DB = 1 : 2, E is the midpoint of AC, and P is the midpoint of DE. Triangle ABC has area 36. Find the area of triangle PBC.", 21,
     "DBC = 24, EBC = 18, and the height of P is the mean of the two.", lambda: part(36, (A, B, C), mix(mix(A, B, F(1, 3)), N, F(1, 2)), B, C))
task(3, "SFA", "A triangle has area 729. Each next triangle is similar to the one before, with sides one third as long. Find the total area of the first four triangles.", 820,
     "729 + 81 + 9 + 1.", lambda: sum(F(27 // 3 ** i) ** 2 for i in range(4)))
task(3, "RUB", "A prism has volume 162. A pyramid has the same base and height. A plane parallel to the base cuts the pyramid at one third of its height measured from the apex. Find the volume of the small pyramid cut off at the apex.", 2,
     "The pyramid is 54; divide by 27.", lambda: F(162, 3) * F(1, 3) ** 2 * F(1, 3))
task(3, "KSAH", "Regular hexagon ABCDEF has area 24 and is inscribed in a circle of diameter 6. Another regular hexagon is inscribed in a circle of diameter 9. Find the area of the triangle formed by joining alternate vertices of the second hexagon.", 27,
     "The second hexagon is 54, and the triangle is half of it.", lambda: 24 * F(9, 6) ** 2 * F(round(farea(*HEX[::2]) / farea(*HEX) * 1000), 1000))
task(3, "XFA", "A magnitude of 243 loses two thirds of what is left at each step. How much has been removed in total when the remainder first becomes smaller than 2?", 242,
     "243/81 = 3 is not enough; 243/243 = 1 is left after 5 steps.", lambda: series(162, F(1, 3), steps(243, F(1, 3), 2)))
task(3, "PHAM", "ABCD is a square of area 36. E is the midpoint of AB, and F lies on BC with BF : FC = 1 : 2. Find the area of triangle DEF.", 12,
     "36 - 9 - 3 - 12.", lambda: area((0, 6), (3, 0), (6, 2)))
task(3, "CHA", "In triangle ABC the medians AM and BN are perpendicular and meet at G. AM = 18 and BN = 24. Find the area of triangle ABC.", 288,
     "GA = 12, GB = 16, AGB = 96, and ABC is three times that.", lambda: area((12, 0), (0, 16), (-12, -16)))
task(3, "DOGA", CHORD + "Chord DE is parallel to AB. AB = 20, DE = 8 and QV = 25. The tangent at A meets line QV at T, and the tangent at D meets it at S. Find ST.", 21,
     "TQ = 25; the half-chords give SQ = 4.", lambda: 25 * up(p25.S, p25.T) / up(p25.Q, p25.V))
task(3, "PTHS", "ABCD is a parallelogram of area 75. E lies on AB with AE : EB = 2 : 1. Lines DE and AC meet at O. Find the area of triangle AEO.", 10,
     "ADE = 25, and OE : OD = AE : CD = 2 : 3.", lambda: (lambda e: part(75, PG, PG[0], e, meet(PG[3], e, PG[0], PG[2])))(mix(PG[0], PG[1], F(2, 3))))

# ---------------------------------------------------------------- level 4: five or more steps, or a limit argument
task(4, "DOGHS", CHORD + TANG + "Chord DE is parallel to AB and one third as long. Triangle QDE has area 5. Find the area of triangle TDE.", 50,
     "QW = 1/9 QV and TQ = QV, so TW = 10 QW; same base DE.", lambda: part(5, (p3.Q, p3.D, p3.E), p3.T, p3.D, p3.E))
task(4, "DOHSA", CHORD + "Chord DE is parallel to AB, and DE : AB = 2 : 5. Triangle QAB has area 125. Find the area of triangle VDE.", 42,
     "QW : WV = 4 : 21, and QDE = 125 * 8/125 = 8.", lambda: part(125, (p25.Q, p25.A, p25.B), p25.V, p25.D, p25.E))
task(4, "FAX", "A square of area 729 is divided into 9 equal squares and the middle one is shaded. Each unshaded square is then treated in the same way, and once more after that. Find the total shaded area after these three stages.", 217,
     "81 + 8 * 9 + 64 * 1.", lambda: carpet(3))
task(4, "HFXA", "Triangle ABC has area 60. Points D and E divide BC into three equal parts, with D nearer B. Triangle ABD is painted red and triangle AEC blue. The same is done with triangle ADE, and so on without end. Find the exact total red area.", 30,
     "Red and blue are equal at each stage, and the rest shrinks to nothing.", lambda: F(20) / (1 - F(1, 3)))
task(4, "FXA", "A square of area 64 is cut into 5 equal strips. Three are painted red and one blue, and the last strip is cut into 5 equal strips and treated in the same way, and so on without end. Find the exact total red area.", 48,
     "Red is three times blue at each stage, and the rest shrinks to nothing.", lambda: F(64 * 3, 5) / (1 - F(1, 5)))
task(4, "KAX", "Two circles have diameters 6 and 10. The difference of their areas equals the area of a square of side 4 multiplied by 3. Find the area of the smaller circle.", 27,
     "The areas are 9k and 25k with 16k = 48.", lambda: F(48) * 36 / (100 - 36))
task(4, "KAS", "Three circles with the same centre have diameters 2, 5 and 7. The smallest has area 8. Find the area of the ring between the other two.", 48,
     "8/4 * (49 - 25).", lambda: F(8) * 49 / 4 - F(8) * 25 / 4)
task(4, "UBA", "A pyramid has volume 125. Two planes parallel to its base cut its height at two fifths and three fifths of the way from the apex to the base. Find the volume between the two planes.", 19,
     "27 - 8.", lambda: 125 * (F(3, 5) ** 3 - F(2, 5) ** 3))
task(4, "BHRA", "Pyramid SABC has apex S and base ABC. D lies on BC with BD : DC = 1 : 2, and M lies on SA with SM : MA = 2 : 1. Pyramid SABC has volume 54. Find the volume of the pyramid with vertices S, M, D and C.", 24,
     "SADC = 36, and SM is two thirds of SA.", lambda: 54 * (1 - F(1, 3)) * F(2, 3))
task(4, "HATS", "In triangle ABC, D lies on BC with BD : DC = 1 : 2, and E is the midpoint of AC. Lines AD and BE meet at O. Triangle ABC has area 120. Find the area of quadrilateral ODCE.", 50,
     "BO = OE, so AOE = 30; ADC = 80.", lambda: (lambda d: part(120, (A, B, C), meet(A, d, B, N), d, C, N))(mix(B, C, F(1, 3))))
task(4, "HATS", "In triangle ABC, points D, E and F lie on BC, CA and AB with BD : DC = CE : EA = AF : FB = 1 : 2. Triangle ABC has area 84. Find the area of the triangle enclosed by lines AD, BE and CF.", 12,
     "Each of the three corner triangles cut by two of the lines is 2/7 of ABC.", lambda: part(84, (A, B, C), *routh()))
task(4, "PTHA", "ABCD is a parallelogram of area 72. E is the midpoint of AB and F is the midpoint of BC. Lines DE and DF meet AC at P and R. Find the area of quadrilateral EPRF.", 15,
     "P and R trisect AC, so DPR = 12; DEF = 72 - 18 - 18 - 9 = 27.", lambda: (lambda e, f: part(72, PG, e, meet(PG[3], e, PG[0], PG[2]), meet(PG[3], f, PG[0], PG[2]), f))(mix(PG[0], PG[1], F(1, 2)), mix(PG[1], PG[2], F(1, 2))))
task(4, "TSHA", "In trapezoid ABCD, AB is parallel to CD and AB : CD = 2 : 3. The diagonals meet at O. The line through O parallel to AB meets AD at X. The trapezoid has area 75. Find the area of triangle AXO.", F(36, 5),
     "The parts are 12, 18, 18 and 27; AX is 2/5 of AD.", lambda: (lambda a, b, c, d, o: part(75, (a, b, c, d), a, mix(a, d, F(2, 5)), o))(*trap_o(F(3, 2))))
task(4, "CMSH", "The medians of triangle ABC meet at G. Triangle ABC has area 243. Find the area of the triangle whose vertices are the points where the medians meet in triangles GBC, GCA and GAB.", 27,
     "Its sides are one third of those of ABC.", lambda: part(243, (A, B, C), *[tuple((g + x + y) / 3 for g, x, y in zip(Gc, p, q)) for p, q in ((B, C), (C, A), (A, B))]))
task(4, "CMPHS", "Triangle ABC has area 40. Another triangle has sides equal to the three medians of ABC. Find its area.", 30,
     "It is three quarters of ABC.", lambda: 40 * medians_triangle() / area(A, B, C))
task(4, "OGHA", HALF + TANG + "VA is three times WD, and the tangent at D meets line QV at S. Triangle TVA has area 54. Find the area of triangle SDA.", 4,
     "With QW = WD = 1: SQ = 1, QV = TQ = 9, VA = 3. SWD = 1, WVAD = 16, SVA = 15, so SDA = 1 + 16 - 15 = 2, while TVA = 27. Scale by 2.", lambda: part(54, (p3.T, p3.V, p3.A), p3.S, p3.D, p3.A))
task(4, "SFXA", "A triangle has area 45. Each next triangle is similar to the one before, with sides two thirds as long, and the sequence goes on without end. Find the number that the total area approaches.", 81,
     "45 / (1 - 4/9).", lambda: F(45) / (1 - F(2, 3) ** 2))
task(4, "XFA", "At each step more than half of what is left of a figure is removed. What is the smallest number of steps after which the remainder is certain to be less than one hundredth of the figure?", 7,
     "2^6 = 64 is too small and 2^7 = 128 is enough.", lambda: steps(1, F(1, 2), F(1, 100)))
task(4, "KAS", "A polygon inscribed in the first circle fills three fifths of it. A similar polygon is inscribed in the second circle. The diameters are as 3 : 4, and the first circle has area 45. Find the area of the part of the second circle that lies outside its polygon.", 32,
     "The second circle is 80; two fifths of it lie outside.", lambda: F(45) * 16 / 9 - F(45) * F(3, 5) * 16 / 9)
task(4, "HAPM", "ABCDEF is a regular hexagon of area 54, and M is the midpoint of CD. Find the area of quadrilateral ABCM.", 18,
     "ABC = 9, ACD = 18 and AM halves it.", lambda: F(round(54 * farea(*HEX[:3], tuple((a + b) / 2 for a, b in zip(HEX[2], HEX[3]))) / farea(*HEX) * 1000), 1000))


def build():
    rows, n = [], Counter()
    for level, facts, question, answer, solution, check in T:
        got = F(check())
        assert got == answer, (level, question, answer, got)
        n[level] += 1
        listed = "\n".join(f"{i}. {FACTS[f]}" for i, f in enumerate(sorted(facts, key=list(FACTS).index), 1))
        rows.append({"id": f"L{level}-{n[level]:02d}", "level": level, "answer": str(answer), "solution": solution,
                     "question": f"{question}\n\nYou may use these facts:\n\n{listed}\n\nGive a short justification in your final answer. "
                                 "End your answer with a line of the form\nANSWER: <number>"})
    assert n == {1: 20, 2: 20, 3: 20, 4: 20}, n
    assert len({r["question"] for r in rows}) == 80
    for r in rows:      # nothing from the quadrature test may appear
        low = r["question"].lower() + r["solution"].lower()
        assert not any(w in low for w in ("4/3", "four third", "archimedes", "quadrature", "parabolic segment", "arc", "1/8")), r["id"]
        assert r["answer"] != "4/3"
    return rows


if __name__ == "__main__":
    out = Path(__file__).parent / "tasks.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in build()))
    print(f"80 tasks, all answers confirmed: {out}")

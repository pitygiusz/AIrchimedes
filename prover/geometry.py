"""Facts, quantities, and the numerical diagram used as an independent oracle.

Predicates are read weakly: coinciding points are allowed unless `neq` or
`chord` says otherwise. In the diagram the axis direction is (0, 1) and the
parabola is y = x^2; a random affine map then makes it an arbitrary parabola.
"""
import math
import random
from fractions import Fraction

ARITY = {"tri": 3, "seg": 2, "len": 2, "ax": 2, "par": 4}


def quantity(kind, *p):
    """Canonical atom and sign. Only `ax` is directed."""
    if kind in ("tri", "seg", "len"):
        return (kind, *sorted(p)), 1
    if kind == "ax":
        return (kind, *sorted(p)), 1 if p[0] <= p[1] else -1
    turns = [p[i:] + p[:i] for i in range(4)]
    return (kind, *min(turns + [t[::-1] for t in turns])), 1


def zero(atom):
    return atom[0] in ("tri", "seg", "len", "ax") and len(set(atom[1:])) < len(atom) - 1


def fact(kind, *p):
    if kind in ("neq", "chord", "axis"):
        p = sorted(p)
    elif kind == "coll":
        p = sorted(p)
    elif kind == "mid":                       # mid M A B
        p = [p[0], *sorted(p[1:])]
    elif kind == "vertex":                    # vertex A B C: apex C
        p = [*sorted(p[:2]), p[2]]
    elif kind == "para":
        a, b = sorted(p[:2]), sorted(p[2:])
        p = [*min(a, b), *max(a, b)]
    return (kind, *p)


class Diagram:
    def __init__(self, seed):
        r = self.rng = random.Random(seed)
        self.xy = {}
        while True:
            self.m = [r.uniform(-2, 2) for _ in range(4)]
            self.det = abs(self.m[0] * self.m[3] - self.m[1] * self.m[2])
            if self.det > 0.5:
                break

    def rand(self):
        return Fraction(self.rng.randint(-60, 60), self.rng.randint(1, 9))

    def give_vertex(self, a, b, c):
        for p in (a, b):
            while p not in self.xy:
                x = self.rand()
                if all(x != q[0] for q in self.xy.values()):
                    self.xy[p] = (x, x * x)
        x = (self.xy[a][0] + self.xy[b][0]) / 2
        self.xy.setdefault(c, (x, x * x))

    def length(self, p, q):
        dx, dy = (float(self.xy[q][i] - self.xy[p][i]) for i in (0, 1))
        a, b, c, d = self.m
        return math.hypot(a * dx + b * dy, c * dx + d * dy)

    def value(self, atom):
        kind, pts = atom[0], [self.xy[p] for p in atom[1:]]
        if kind == "len":
            return self.length(*atom[1:])
        if kind == "ax":
            return float(pts[1][1] - pts[0][1])
        if kind == "seg":
            return float(abs(pts[0][0] - pts[1][0]) ** 3 / 6) * self.det
        s = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1]))
        return float(abs(s) / 2) * self.det

    def holds(self, f):
        kind, p = f[0], [self.xy[x] for x in f[1:]]
        on = lambda q: q[1] == q[0] ** 2
        cross = lambda a, b, c, d: (b[0]-a[0])*(d[1]-c[1]) == (b[1]-a[1])*(d[0]-c[0])
        return {
            "on": lambda: on(p[0]),
            "neq": lambda: p[0] != p[1],
            "chord": lambda: on(p[0]) and on(p[1]) and p[0] != p[1],
            "axis": lambda: p[0][0] == p[1][0],
            "coll": lambda: cross(p[0], p[1], p[0], p[2]),
            "para": lambda: cross(*p),
            "mid": lambda: all(2 * p[0][i] == p[1][i] + p[2][i] for i in (0, 1)),
            "vertex": lambda: all(map(on, p)) and 2*p[2][0] == p[0][0]+p[1][0] and p[0] != p[1],
            "tang": lambda: p[1][1] - p[0][1] == 2*p[0][0]*(p[1][0]-p[0][0]) and on(p[0]),
        }[kind]()

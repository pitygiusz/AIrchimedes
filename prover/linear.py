"""Exact linear arithmetic over named quantities. A form is {atom: Fraction}."""
from fractions import Fraction


def clean(form):
    return {a: Fraction(c) for a, c in form.items() if c}


def add(x, y, k=1):
    out = dict(x)
    for a, c in y.items():
        out[a] = out.get(a, Fraction(0)) + k * c
    return clean(out)


class System:
    """Equalities (form = 0) in reduced form, plus inequalities (form >= 0)."""

    def __init__(self):
        self.rows = {}   # pivot -> form with coefficient 1 at pivot
        self.ineqs = []

    def copy(self):
        new = System()
        new.rows, new.ineqs = dict(self.rows), list(self.ineqs)
        return new

    def reduce(self, form):
        out = clean(form)
        for pivot in [a for a in out if a in self.rows]:
            out = add(out, self.rows[pivot], -out[pivot])
        return out

    def add_eq(self, form):
        form = self.reduce(form)
        if not form:
            return
        pivot = max(form)
        row = {a: c / form[pivot] for a, c in form.items()}
        for p, r in self.rows.items():
            if pivot in r:
                self.rows[p] = add(r, row, -r[pivot])
        self.rows[pivot] = row

    def ratio(self, x, y):
        """The q with x = q*y, or None if it is not determined."""
        x, y = self.reduce({x: 1}), self.reduce({y: 1})
        if not y:
            return None
        a = next(iter(y))
        q = x.get(a, Fraction(0)) / y[a]
        return q if not add(x, y, -q) else None

    def entails(self, form, op, nonneg):
        goal = self.reduce(form)
        if op == "=":                # equal, or neither greater nor less
            return not goal or (self.entails(goal, ">=", nonneg)
                                and self.entails({a: -c for a, c in goal.items()}, ">=", nonneg))
        # Farkas: the system together with goal < 0 must be infeasible.
        atoms = set(goal) | {a for f in self.ineqs for a in f}
        atoms |= {a for r in self.rows.values() for a in r} | set(self.rows)
        known = [self.reduce(f) for f in self.ineqs]
        known += [self.reduce({a: 1}) for a in atoms if nonneg(a)]
        rows = [(f, False) for f in known if f] + [({a: -c for a, c in goal.items()}, True)]
        return _infeasible(rows)


def _infeasible(rows):
    """Fourier-Motzkin. rows: (form, strict), meaning form >= 0 or form > 0."""
    while True:
        if any(strict and not f for f, strict in rows):
            return True
        atoms = {a for f, _ in rows for a in f}
        if not atoms:
            return False

        def cost(a):
            p = sum(f.get(a, 0) > 0 for f, _ in rows)
            return p * sum(f.get(a, 0) < 0 for f, _ in rows), a
        a = min(atoms, key=cost)
        pos = [r for r in rows if r[0].get(a, 0) > 0]
        neg = [r for r in rows if r[0].get(a, 0) < 0]
        new = [r for r in rows if a not in r[0]]
        for f, s in pos:
            for g, t in neg:
                new.append((add({k: c / f[a] for k, c in f.items()}, g, -1 / g[a]), s or t))
        seen = {}
        for f, s in new:
            if not f and not s:
                continue
            lead = abs(f[min(f)]) if f else 1
            seen[(tuple(sorted((k, c / lead) for k, c in f.items())), s)] = None
        rows = [(dict(f), s) for f, s in seen]
        if len(rows) > 4000:
            raise RuntimeError("linear problem too large")

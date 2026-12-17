"""Proof checker. Usage: python3 prover/kernel.py prover/proofs/quadrature.prf

Grammar (one command per line, # starts a comment):
  theorem NAME P1 P2 ...      given FACT           exists Q1 Q2 ...
  NEW = construction ARGS     rule ARGS            apply NAME POINTS [: NEW POINTS]
  have LINEAR                 conclude FACT|LINEAR qed
  stages S NAME POINTS | remainder Q | part Q | CHILD ; CHILD
  induct S LINEAR             vanish S X q         dominate S Y X c
  squeeze S LHS <= RHS by c X
  answer q                    (fills ?k in a `goal` line)
"""
import re
import sys
from fractions import Fraction
from geometry import ARITY, Diagram, fact, quantity, zero
from linear import System, add, clean
from rules import CONSTRUCTIONS, DEDUCTIONS


class ProofError(Exception):
    pass


NUMBER = re.compile(r"-?\d+(/\d+)?$")


def nonneg(atom):
    return atom[0] != "ax"


class State:
    def __init__(self, diagram=None):
        self.points, self.facts, self.lin = set(), set(), System()
        self.diagram = diagram
        self.stages = {}

    def has(self, kind, *p):
        return len(set(p)) < len(p) and kind in ("coll", "axis") or fact(kind, *p) in self.facts

    def need(self, kind, *p):
        if not self.has(kind, *p):
            raise ProofError(f"missing premise: {kind} {' '.join(p)}")

    def ratio(self, x, y):
        (a, s), (b, t) = quantity(*x), quantity(*y)
        q = None if zero(a) or zero(b) else self.lin.ratio(a, b)
        if q is None:
            raise ProofError(f"ratio not known: {' '.join(x)} : {' '.join(y)}")
        return q * s * t

    def learn(self, item):
        if item[0] in ("=", ">="):
            op, form = item
            if self.diagram:
                vals = [float(c) * self.diagram.value(a) for a, c in form.items()]
                tol = 1e-8 * (1 + sum(map(abs, vals)))
                if (abs(sum(vals)) > tol) if op == "=" else (sum(vals) < -tol):
                    raise AssertionError(f"UNSOUND: {show(item)} is false in the diagram")
            self.lin.add_eq(form) if op == "=" else self.lin.ineqs.append(clean(form))
            return
        f = fact(*item)
        if self.diagram and not self.diagram.holds(f):
            raise AssertionError(f"UNSOUND: {f} is false in the diagram")
        if f in self.facts:
            return
        self.facts.add(f)
        # Unfolding of definitions only.
        if f[0] == "vertex":
            a, b, c = f[1:]
            for p, q in ((a, b), (a, c), (b, c)):
                self.learn(("chord", p, q))
        elif f[0] == "chord":
            for g in (("on", f[1]), ("on", f[2]), ("neq", f[1], f[2])):
                self.learn(g)

    def proves(self, item):
        if item[0] in ("=", ">="):
            return self.lin.entails(item[1], item[0], nonneg)
        return self.has(*item)


def show(item):
    if item[0] in ("=", ">="):
        return " + ".join(f"{c} {' '.join(a)}" for a, c in item[1].items()) + f" {item[0]} 0"
    return " ".join(item)


def parse_form(tokens, points, seqs=()):
    """Sum of [coefficient] quantity; seqs allows I@n, G@n, R@n."""
    form, i, sign, coef = {}, 0, 1, Fraction(1)
    expect = True
    while i < len(tokens):
        t = tokens[i]
        if t in "+-" and not expect:
            sign, coef, expect, i = (1 if t == "+" else -1), Fraction(1), True, i + 1
        elif expect and NUMBER.match(t):
            coef, i = Fraction(t), i + 1
            if coef == 0 and i == len(tokens):
                return clean(form)
        elif expect and t in ARITY:
            args = tokens[i + 1:i + 1 + ARITY[t]]
            if len(args) < ARITY[t] or not set(args) <= points:
                raise ProofError(f"bad quantity near {t}")
            atom, s = quantity(t, *args)
            if not zero(atom):
                form = add(form, {atom: Fraction(1)}, sign * coef * s)
            i, expect = i + 1 + ARITY[t], False
        elif expect and t in seqs:
            form = add(form, {("seq", t): Fraction(1)}, sign * coef)
            i, expect = i + 1, False
        else:
            raise ProofError(f"cannot parse: {' '.join(tokens)}")
    if expect:
        raise ProofError("incomplete expression")
    return form


def parse_item(tokens, points, seqs=()):
    for op in ("=", "<=", ">="):
        if op in tokens:
            k = tokens.index(op)
            l, r = (parse_form(x, points, seqs) for x in (tokens[:k], tokens[k + 1:]))
            return (">=", add(r, l, -1)) if op == "<=" else (op, add(l, r, -1))
    sizes = {"on": 1, "neq": 2, "chord": 2, "axis": 2, "tang": 2, "coll": 3, "mid": 3, "vertex": 3, "para": 4}
    if not tokens or len(tokens) - 1 != sizes.get(tokens[0]) or not set(tokens[1:]) <= points:
        raise ProofError(f"cannot parse: {' '.join(tokens)}")
    return tuple(tokens)


def rename(item, m):
    if item[0] not in ("=", ">="):
        return (item[0], *(m[p] for p in item[1:]))
    form = {}
    for a, c in item[1].items():
        b, s = quantity(a[0], *(m[p] for p in a[1:]))
        if not zero(b):
            form = add(form, {b: c}, s)
    return item[0], form


class Stages:
    """R = total remainder, G = total of the parts inscribed at stage n, I = sum of G before n.

    Atoms ("seq", X) and ("seq", X') stand for stage n and n+1, for every n.
    """

    def __init__(self):
        self.lin = System()
        self.vanishing = set()
        self.start = {}

    def learn(self, item):
        op, form = item
        self.lin.add_eq(form) if op == "=" else self.lin.ineqs.append(form)

    def proves(self, item):
        return self.lin.entails(item[1], item[0], nonneg)


def seq(x):
    return ("seq", x)


def shift(form):
    return clean({(("seq", a[1] + "'") if a[0] == "seq" else a): c for a, c in form.items()})


class Theorem:
    def __init__(self, name, params):
        self.name, self.params = name, params
        self.given, self.exists, self.concl, self.body = [], [], [], []
        self.answer = None


class Checker:
    def __init__(self, seed=None):
        self.theorems, self.seed = {}, seed
        self.steps = 0

    def run(self, text):
        th = None
        for no, line in enumerate(text.splitlines(), 1):
            tok = line.split("#")[0].split()
            if not tok:
                continue
            try:
                if tok[0] == "theorem":
                    if th or len(set(tok[2:])) != len(tok[2:]) or tok[1] in self.theorems:
                        raise ProofError("bad theorem header")
                    th, st = Theorem(tok[1], tok[2:]), State(None if self.seed is None else Diagram(self.seed))
                    st.points |= set(th.params)
                    goal = None
                elif th is None:
                    raise ProofError("command outside a theorem")
                elif tok[0] == "given":
                    if th.body:
                        raise ProofError("given must come first")
                    item = parse_item(tok[1:], st.points)
                    if item[0] != "vertex":
                        raise ProofError("only vertex hypotheses are supported")
                    if st.diagram:
                        st.diagram.give_vertex(*item[1:])
                    st.learn(item), th.given.append(item)
                elif tok[0] == "goal":
                    goal = tok[1:]
                    if goal.count("?k") != 1:
                        raise ProofError("goal needs exactly one ?k")
                elif tok[0] == "exists":
                    if not set(tok[1:]) <= st.points - set(th.params):
                        raise ProofError("exists must list constructed points")
                    th.exists = tok[1:]
                elif tok[0] in ("conclude", "answer"):
                    if tok[0] == "answer":
                        if goal is None or len(tok) != 2 or not NUMBER.match(tok[1]):
                            raise ProofError("bad answer")
                        words, th.answer = [tok[1] if t == "?k" else t for t in goal], Fraction(tok[1])
                    else:
                        words = tok[1:]
                    item = parse_item(words, set(th.params) | set(th.exists))
                    if not st.proves(item):
                        raise ProofError(f"not established: {' '.join(words)}")
                    th.concl.append(item)
                elif tok[0] == "qed":
                    if not th.concl or (goal and th.answer is None):
                        raise ProofError("nothing proved")
                    self.theorems[th.name], th = th, None
                else:
                    self.steps += 1
                    th.body.append(tok)
                    self.command(st, tok)
            except ProofError as e:
                raise ProofError(f"line {no}: {line.strip()}\n  {e}") from None
        if th:
            raise ProofError(f"theorem {th.name} is not finished")
        return self.theorems

    def new_point(self, st, name):
        if name in st.points or not re.match(r"[A-Z]\w*$", name):
            raise ProofError(f"point name not available: {name}")

    def command(self, st, tok):
        if len(tok) > 2 and tok[1] == "=" and tok[2] in CONSTRUCTIONS:
            self.new_point(st, tok[0])
            fn, args = CONSTRUCTIONS[tok[2]], tok[3:]
            if len(args) != len(fn.args) - 1 or not set(args) <= st.points:
                raise ProofError("bad arguments")
            facts, place = fn(st, tok[0], *args)
            st.points.add(tok[0])
            if st.diagram:
                st.diagram.xy[tok[0]] = place(st.diagram)
        elif tok[0] in DEDUCTIONS:
            fn, args = DEDUCTIONS[tok[0]], tok[1:]
            if len(args) != len(fn.args) or not set(args) <= st.points:
                raise ProofError("bad arguments")
            facts = fn(st, *args)
        elif tok[0] == "have":
            item = parse_item(tok[1:], st.points)
            if not st.proves(item):
                raise ProofError("does not follow")
            facts = [item]
        elif tok[0] == "apply":
            facts = self.apply(st, tok[1:])
        elif tok[0] in ("stages", "induct", "vanish", "dominate", "squeeze"):
            facts = getattr(self, tok[0])(st, tok[1:])
        else:
            raise ProofError(f"unknown command: {tok[0]}")
        for f in facts or []:
            st.learn(f)

    def lemma(self, st, name, pts):
        th = self.theorems.get(name)
        if not th or len(pts) != len(th.params) or not set(pts) <= st.points:
            raise ProofError("unknown theorem or wrong points")
        m = dict(zip(th.params, pts))
        for g in th.given:
            if not st.has(*rename(g, m)):
                raise ProofError(f"hypothesis not met: {show(rename(g, m))}")
        return th, m

    def apply(self, st, tok):
        k = tok.index(":") if ":" in tok else len(tok)
        th, m = self.lemma(st, tok[0], tok[1:k])
        new = tok[k + 1:]
        if len(new) != len(th.exists) or len(set(new)) != len(new):
            raise ProofError("wrong number of new points")
        for n in new:
            self.new_point(st, n)
        if st.diagram and new:
            # Replay the construction to locate the new points in the diagram.
            inner = State(Diagram(0))
            inner.diagram.m, inner.diagram.det = st.diagram.m, st.diagram.det
            inner.points |= set(th.params)
            inner.diagram.xy = {p: st.diagram.xy[m[p]] for p in th.params}
            for g in th.given:
                inner.learn(g)
            for c in th.body:
                self.command(inner, c)
            for e, n in zip(th.exists, new):
                st.diagram.xy[n] = inner.diagram.xy[e]
        st.points |= set(new)
        m.update(zip(th.exists, new))
        return [rename(c, m) for c in th.concl]

    # ------------------------------------------------------- repeated dissection
    def stages(self, st, tok):
        parts = " ".join(tok).split("|")
        if len(parts) != 4:
            raise ProofError("bad stages command")
        (S, name, *pts), rem, part, kids = parts[0].split(), parts[1].split(), parts[2].split(), parts[3]
        if S in st.stages or rem[:1] != ["remainder"] or part[:1] != ["part"]:
            raise ProofError("bad stages command")
        th, m = self.lemma(st, name, pts)
        own = set(th.params)
        (F, f), = parse_form(rem[1:], own).items()
        (P, g), = parse_form(part[1:], own).items()
        if f != 1 or g != 1 or F == P or not nonneg(F) or not nonneg(P):
            raise ProofError("remainder and part must be single magnitudes")
        groups = {F: "R", P: "G"}
        children = [k.split() for k in kids.split(";")]
        count = {"R'": 0, "G'": 0}
        for child in children:
            if len(child) != len(th.params) or not set(child) <= own | set(th.exists):
                raise ProofError("bad child")
            cm = dict(zip(th.params, child))
            for h in th.given:
                if fact(*rename(h, cm)) not in {fact(*c) for c in th.concl if c[0] not in ("=", ">=")}:
                    raise ProofError(f"the theorem does not give its hypothesis for child {' '.join(child)}")
            for atom, to in ((F, "R'"), (P, "G'")):
                (b, _), = rename(("=", {atom: Fraction(1)}), cm)[1].items()
                if b in groups:
                    raise ProofError("children must have distinct magnitudes")
                groups[b] = to
                count[to] += 1
        seqn = Stages()
        for op, form in (c for c in th.concl if c[0] in ("=", ">=")):
            by = {}
            for a, c in form.items():
                by.setdefault(groups.get(a), []).append(c)
            # Summing over all pieces of a stage needs equal weights on the children.
            if None in by or any(len(set(v)) > 1 for v in by.values()) or \
                    any(x in by and len(by[x]) != count[x] for x in count):
                continue
            seqn.learn((op, {seq(x): v[0] for x, v in by.items()}))
        one = Fraction(1)
        seqn.learn(("=", {seq("I'"): one, seq("I"): -one, seq("G"): -one}))
        for x, a in (("R", F), ("G", P)):
            seqn.start[x] = rename(("=", {a: one}), m)[1]
        seqn.start["I"] = {}
        st.stages[S] = seqn

    def get(self, st, tok):
        if not tok or tok[0] not in st.stages:
            raise ProofError("unknown stages")
        return st.stages[tok[0]]

    def induct(self, st, tok):
        s = self.get(st, tok)
        op, form = parse_item(tok[1:], st.points, ("I", "G", "R"))
        base = {}
        for a, c in form.items():
            base = add(base, s.start[a[1]] if a[0] == "seq" else {a: Fraction(1)}, c)
        if not st.proves((op, base)):
            raise ProofError("base case fails")
        step = Stages()
        step.lin = s.lin.copy()
        step.learn((op, form))
        if not step.proves((op, shift(form))):
            raise ProofError("induction step fails")
        s.learn((op, form)), s.learn((op, shift(form)))

    def vanish(self, st, tok):
        """Elements X.1: what loses a fixed proportion at each stage becomes arbitrarily small."""
        s = self.get(st, tok)
        if len(tok) != 3 or tok[1] not in ("G", "R") or not NUMBER.match(tok[2]):
            raise ProofError("bad vanish command")
        x, q = tok[1], Fraction(tok[2])
        if not 0 <= q < 1 or not s.proves((">=", clean({seq(x): q, seq(x + "'"): Fraction(-1)}))):
            raise ProofError("no fixed proportional decrease")
        s.vanishing.add(x)

    def dominate(self, st, tok):
        s = self.get(st, tok)
        if len(tok) != 4 or tok[1] not in ("G", "R") or tok[2] not in s.vanishing or not NUMBER.match(tok[3]):
            raise ProofError("bad dominate command")
        if not s.proves((">=", add({seq(tok[2]): Fraction(tok[3])}, {seq(tok[1]): Fraction(1)}, -1))):
            raise ProofError("not dominated")
        s.vanishing.add(tok[1])

    def squeeze(self, st, tok):
        """Exhaustion: if X - Y <= c*Z(n) for all n and Z becomes arbitrarily small, X <= Y."""
        s = self.get(st, tok)
        if len(tok) < 6 or tok[-3] != "by" or tok[-1] not in s.vanishing or not NUMBER.match(tok[-2]):
            raise ProofError("bad squeeze command")
        if "<=" not in tok:
            raise ProofError("squeeze proves <=")
        item = parse_item(tok[1:-3], st.points)
        c = Fraction(tok[-2])
        if c < 0 or not s.proves((">=", add(item[1], {seq(tok[-1]): c}))):
            raise ProofError("the difference is not bounded")
        return [item]


if __name__ == "__main__":
    text = open(sys.argv[1]).read()
    try:
        checker = Checker()
        for th in checker.run(text).values():
            print(f"OK  {th.name}" + (f"   ?k = {th.answer}" if th.answer is not None else ""))
        print(f"{checker.steps} proof commands checked")
        for seed in range(50):
            Checker(seed).run(text)
        print("every derived geometric fact also holds in 50 random diagrams")
    except ProofError as e:
        sys.exit(f"REJECTED  {e}")

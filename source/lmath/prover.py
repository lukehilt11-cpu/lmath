"""
prover.py — synthetic (no trig, no law of sines) forward-chaining prover for the figure solver.

Three exact linear systems, each remembering which facts it used:
  A  angle measures (degrees; letters like x allowed)     S  segment lengths (additive)     M  log lengths (ratios, products, radicals)
Every theorem is a rule that reads proven facts and adds new ones under its own name; a proof is the dependency slice of the goal.
"""
import itertools as it
import math
import re
from fractions import Fraction as Q

import sympy as sp

from . import prover_figure as F
from . import parse as P
from .errors import MathError

K = "#"                                   # constant columns start with this
CV = "Converse of the "


def _vec(*terms):
    v = {}
    for key, c in terms:
        v[key] = v.get(key, 0) + Q(c)
    return {k: c for k, c in v.items() if c}


class Space:
    """Reduced row echelon form; each row knows the combination of facts that made it."""

    def __init__(self):
        self.rows, self.cache = {}, {}

    def reduce(self, vec):
        r, used = dict(vec), {}
        for p in [k for k in vec if k in self.rows]:
            f = r.get(p, 0)
            if not f:
                continue
            row, comb = self.rows[p]
            for k, c in row.items():
                r[k] = r.get(k, 0) - f * c
                if not r[k]:
                    del r[k]
            for n, c in comb.items():
                used[n] = used.get(n, 0) + f * c
                if not used[n]:
                    del used[n]
        return r, used

    def add(self, vec, nid):
        r, used = self.reduce(vec)
        free = [k for k in r if not k.startswith(K)]
        if not free:
            return False
        p = free[0]
        f = r[p]
        row = {k: c / f for k, c in r.items()}
        comb = {n: -c / f for n, c in used.items()}
        comb[nid] = comb.get(nid, 0) + 1 / f
        for q, (other, oc) in self.rows.items():
            g = other.get(p, 0)
            if g:
                for src, dst in ((row, other), (comb, oc)):
                    for k, c in src.items():
                        dst[k] = dst.get(k, 0) - g * c
                        if not dst[k]:
                            del dst[k]
        self.rows[p] = (row, comb)
        self.cache.clear()
        return True

    def nf(self, key):
        v = self.cache.get(key)
        if v is None:
            row = self.rows.get(key)
            if row:
                v = frozenset((k, c) for k, c in ((k, (k == key) - c) for k, c in row[0].items()) if c)
            else:
                v = frozenset(((key, 1),))
            self.cache[key] = v
        return v


def _num(q):
    return str(q.numerator) if q.denominator == 1 else f"{q.numerator}/{q.denominator}"


def _log_const(q):
    """log of a positive rational as constant columns (one per prime)."""
    out = {}
    for n, s in ((q.numerator, 1), (q.denominator, -1)):
        for p, e in sp.factorint(n).items():
            out[f"{K}{p}"] = out.get(f"{K}{p}", 0) + Q(s * e)
    return out


class Prover:
    def __init__(self, fig):
        self.fig = fig
        self.an = F.Analysis(fig)
        self.P = fig.points
        self.tol = self.an.tol
        self.nodes = []                       # (statement, reason, premise ids)
        self.sp = {"A": Space(), "S": Space(), "M": Space()}
        self.vec = {}                         # node id -> (space, vec)
        self.rel = {}                         # relation key -> node id
        self.done = set()
        self.stated = {}
        self.angcache, self.pairs = {}, None
        self.nkey = {}                        # fact node -> its relation key (alternatives share one)
        self.uniform = False                  # True: every theorem costs the same (used by the theorem-name tests)
        self.extra_rounds = 1                 # keep going this many rounds after the goal appears, to find cheaper routes
        self.changed = True
        self.names = sorted(self.P)
        self.segs = [frozenset(p) for p in it.combinations(self.names, 2) if self.an._covered(*p)]
        self.tris = self.an.triangles()
        self.quads = self._quads()
        self.circles = [(g["center"], [n for n in self.names if n != g["center"] and abs(self.dist(n, g["center"]) - self.dist(g["point"], g["center"])) <= 2 * self.tol])
                        for g in fig.givens if g["type"] == "circle"]
        self._setup()

    # ── drawing helpers (the drawing only says what is where) ─────────
    def dist(self, a, b):
        return math.dist(self.P[a], self.P[b])

    def between(self, a, b, c):
        """b strictly between a and c."""
        return len({a, b, c}) == 3 and abs(self.dist(a, b) + self.dist(b, c) - self.dist(a, c)) <= self.tol / 2

    def cross(self, a, b, c):
        (ax, ay), (bx, by), (cx, cy) = self.P[a], self.P[b], self.P[c]
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)

    def has(self, a, b):
        return frozenset((a, b)) in self.segs

    def _quads(self):
        out = []
        for four in it.combinations(self.names, 4):
            a, b, c, d = four
            for q in ((a, b, c, d), (a, b, d, c), (a, c, b, d)):
                if all(self.has(q[i], q[(i + 1) % 4]) for i in range(4)):
                    turns = [self.cross(q[i], q[(i + 1) % 4], q[(i + 2) % 4]) for i in range(4)]
                    lim = self.tol * max(self.dist(a, b), 1)
                    if all(t > lim for t in turns) or all(t < -lim for t in turns):
                        out.append(q)
        return out

    def ang(self, a, v, c):
        """Angle variable ∠avc, or None (remembered: the figure doesn't change)."""
        key = (a, v, c)
        if key not in self.angcache:
            self.angcache[key] = self._ang(a, v, c)
        return self.angcache[key]

    def _ang(self, a, v, c):
        i, j = self.an.ray_index(v, a), self.an.ray_index(v, c)
        if i is None or j is None:
            return None
        s = self.an.var(v, i, j)
        return None if s is None else str(s)

    def aname(self, key):
        s = sp.Symbol(key)
        return "m" + self.an.name(s) if s in self.an.var_info else key

    @staticmethod
    def sname(seg):
        return "".join(sorted(seg))

    def line(self, a, b):
        try:
            return self.an.line_of_pair(a, b)
        except MathError:
            return None

    def lname(self, k):
        pts = self.an.lines[k]["pts"]
        a, b = max(it.combinations(sorted(pts), 2), key=lambda p: self.dist(*p))
        return a + b

    # ── facts ─────────────────────────────────────────────────────────
    def node(self, text, reason, prem=()):
        self.nodes.append((text, reason, tuple(dict.fromkeys(prem))))
        return len(self.nodes) - 1

    def eq(self, space, vec, text, reason, prem=()):
        S = self.sp[space]
        r, _ = S.reduce(vec)
        fk = self._fk(space, vec)
        if not r and fk in self.stated:
            return
        if not r:                             # already follows: keep it anyway, it may make a shorter proof
            if (space, text, reason, tuple(prem)) not in self.done:
                self.done.add((space, text, reason, tuple(prem)))
                n = self.node(text, reason, prem)
                self.vec[n] = (space, vec)
                self.stated[fk] = n
            return
        if all(k.startswith(K) for k in r):
            raise MathError(f"The givens and the drawing disagree at: {text} ({reason}). Check the givens.")
        n = self.node(text, reason, prem)
        self.vec[n] = (space, vec)
        self.stated[fk] = n
        S.add(vec, n)
        self.changed = True

    def fact(self, key, text, reason, prem=()):
        if key not in self.rel:
            self.rel[key] = self.node(text, reason, prem)
            self.nkey[self.rel[key]] = key
            self.changed = True
        elif (key, reason, tuple(prem)) not in self.done:          # another route to the same fact
            self.done.add((key, reason, tuple(prem)))
            self.nkey[self.node(text, reason, prem)] = key
        return self.rel[key]

    def is0(self, space, vec):
        return not self.sp[space].reduce(vec)[0]

    def value(self, space, key):
        r, _ = self.sp[space].reduce({key: Q(1)})
        return r if all(k.startswith(K) for k in r) else None

    def deg(self, a):
        r = self.value("A", a)
        return None if r is None else r.get(K, Q(0))

    def length(self, s):
        r = self.value("S", "s" + self.sname(s))
        return None if r is None else r.get(K, Q(0))

    def need(self, space, vec, text, reason=None):
        """Node id stating an equation that is already provable."""
        r, used = self.sp[space].reduce(vec)
        assert not r
        n = self.said(space, vec)                             # a theorem already said exactly this
        if n is not None and self.vec[n][1] in (vec, {k: -c for k, c in vec.items()}):
            return n
        if not used:
            return self.fact(("refl", text), text, "Reflexive Property of Congruence" if space != "A" else "Reflexive Property of Equality")
        if len(used) == 1:
            n = next(iter(used))
            if self.vec[n][1] == vec:
                return n
        n = self.fact(("eq", text), text, reason or self.why(space, vec, used), used)
        self.vec.setdefault(n, (space, vec))
        return n

    def why(self, space, vec, used):
        """Name the algebra that turns the used facts into the claim."""
        facts = [(self.vec[n][1], c) for n, c in used.items()]
        cs = [c for _, c in facts]
        names = [sorted(k for k in v if not k.startswith(K)) for v, _ in facts]
        claim = sorted(k for k in vec if not k.startswith(K))
        const = vec.get(K, 0)
        equal = lambda v: len(v) == 2 and sorted(v.values()) == [-1, 1]
        if space == "A":
            if len(claim) == 2 and equal(vec) and all(v.get(K) == -90 for v, _ in facts) and len(facts) == 2 and all(len(n) == 1 for n in names):
                return "Right Angles Are Congruent Theorem"
            for total, word in ((90, "Complementary"), (180, "Supplementary")):
                pairs = [v for v, _ in facts if v.get(K) == -total and len(v) == 3]
                eqs = [v for v, _ in facts if equal(v)]
                if equal(vec) and len(pairs) == 2 and len(pairs) + len(eqs) == len(facts) and len(eqs) <= 1:
                    return f"{word} Angles Theorem ({'Congruent Angles' if eqs else 'Same Angle'})"
                if const == -total and len(claim) == 2 and len(pairs) == 1 and len(eqs) == 1 and len(facts) == 2:
                    return f"{CV}{word} Angles Theorem"
        sums = [v for v, _ in facts if len(v) == 3 and K not in v]
        if sums and equal(vec) and len(facts) > len(sums) and all(equal(v) for v, _ in facts if v not in sums):
            wholes = {next(k for k, c in v.items() if c != sorted(v.values())[1]) for v in sums}
            return ("Addition" if set(claim) <= wholes else "Subtraction") + " Property of Equality"
        if len(facts) == 2 and len(claim) == 1:
            one = next((v for v, _ in facts if len([k for k in v if k != K]) == 1), None)
            two = next((v for v, _ in facts if K not in v and len(v) == 2 and abs(sum(v.values())) != 0), None)
            if one and two and claim[0] in two:
                other = next(k for k in two if k != claim[0])
                return ("Division" if abs(two[other] / two[claim[0]]) < 1 else "Multiplication") + " Property of Equality"
        if len(facts) == 1:
            if abs(cs[0]) == 1:
                return "Symmetric Property of " + ("Equality" if space == "A" else "Congruence")
            return ("Division" if abs(cs[0]) < 1 else "Multiplication") + " Property of Equality"
        if all(equal(v) for v, _ in facts) and equal(vec):
            return "Transitive Property of " + ("Equality" if space == "A" else "Congruence")
        if all(c == 1 for c in cs):
            return "Addition Property of Equality"
        if sorted(cs) == [-1, 1]:
            return "Subtraction Property of Equality"
        return "Substitution Property of Equality"

    # equality shorthands ------------------------------------------------
    def same_ang(self, a, b):
        return self.sp["A"].nf(a) == self.sp["A"].nf(b)

    def need_ang(self, a, b):
        return self.need("A", _vec((a, 1), (b, -1)), f"{self.aname(a)} = {self.aname(b)}")

    def need_deg(self, a, v):
        return self.need("A", _vec((a, 1), (K, -v)), f"{self.aname(a)} = {_num(Q(v))}°")

    def same(self, a, b, k=1):
        """a = k·b for segments."""
        a, b = self.sname(a), self.sname(b)
        if k == 1:
            return self.sp["M"].nf("l" + a) == self.sp["M"].nf("l" + b)
        lv = _vec(("l" + a, 1), ("l" + b, -1))
        lv.update({c: -x for c, x in _log_const(Q(k)).items()})
        return self.is0("M", lv)

    def need_seg(self, a, b, k=1):
        a, b = self.sname(a), self.sname(b)
        lv = _vec(("l" + a, 1), ("l" + b, -1))
        lv.update({c: -x for c, x in _log_const(Q(k)).items()})
        text = f"{a} ≅ {b}" if k == 1 else f"{a} = {_num(Q(k))}·{b}"
        return self.need("M", lv, text)

    def set_seg(self, a, b, reason, prem, k=1):
        a, b = self.sname(a), self.sname(b)
        text = f"{a} ≅ {b}" if k == 1 else f"{a} = {_num(Q(k))}·{b}"
        lv = _vec(("l" + a, 1), ("l" + b, -1))
        lv.update({c: -x for c, x in _log_const(Q(k)).items()})
        self.eq("M", lv, text, reason, prem)
        self.eq("S", _vec(("s" + a, 1), ("s" + b, -k)), text, reason, prem)

    def prod(self, top, bottom, reason, prem, text=None):
        """product of the `top` segments = product of the `bottom` segments."""
        t, b = [self.sname(s) for s in top], [self.sname(s) for s in bottom]
        self.eq("M", _vec(*[("l" + s, 1) for s in t], *[("l" + s, -1) for s in b]), text or f"{'·'.join(t)} = {'·'.join(b)}", reason, prem)

    def set_ang(self, a, b, reason, prem):
        if a and b:
            self.eq("A", _vec((a, 1), (b, -1)), f"{self.aname(a)} = {self.aname(b)}", reason, prem)

    def set_deg(self, a, v, reason, prem):
        if a:
            self.eq("A", _vec((a, 1), (K, -v)), f"{self.aname(a)} = {_num(Q(v))}°", reason, prem)

    def set_par(self, l1, l2, reason, prem):
        if l1 is None or l2 is None or l1 == l2:
            return
        u, v = self.an.lines[l1]["ref"], self.an.lines[l2]["ref"]
        if abs(u[0] * v[1] - u[1] * v[0]) < 2 * F.TOL_ANGLE:
            self.fact(("par", frozenset((l1, l2))), f"{self.lname(l1)} ∥ {self.lname(l2)}", reason, prem)

    def set_perp(self, l1, l2, reason, prem):
        if l1 is None or l2 is None or l1 == l2:
            return
        u, v = self.an.lines[l1]["ref"], self.an.lines[l2]["ref"]
        if abs(u[0] * v[0] + u[1] * v[1]) < 2 * F.TOL_ANGLE:
            self.fact(("perp", frozenset((l1, l2))), f"{self.lname(l1)} ⊥ {self.lname(l2)}", reason, prem)

    def par(self, a, b, c, d):
        return self.rel.get(("par", frozenset((self.line(a, b), self.line(c, d)))))

    def perp(self, a, b, c, d):
        return self.rel.get(("perp", frozenset((self.line(a, b), self.line(c, d)))))

    # ── setup: drawing postulates and givens ──────────────────────────
    def _setup(self):
        order = lambda e: (e["kind"] != "equal", e["reason"] == "Exterior Angle Theorem", not e["reason"].startswith("Triangle"))
        for e in sorted((e for e in self.an.eqs if not e["reason"].startswith("Given") and "parallel" not in e["reason"]
                         and "perpendicular" not in e["reason"] and "bisector" not in e["reason"] and "Isosceles" not in e["reason"]), key=order):
            t = [str(s) for s in e["terms"]]
            reason = re.sub(r" \(.*\)$", "", e["reason"])
            if e["kind"] == "equal":
                self.set_ang(t[0], t[1], reason, ())
            elif e["reason"] in ("Angle Addition Postulate", "Exterior Angle Theorem"):
                self.eq("A", _vec((t[0], 1), *[(x, -1) for x in t[1:]]), f"{self.aname(t[0])} = " + " + ".join(map(self.aname, t[1:])), reason)
            else:
                self.eq("A", _vec(*[(x, 1) for x in t], (K, -e["total"])), " + ".join(map(self.aname, t)) + f" = {e['total']}°", reason)
        for a, b, c in it.permutations(self.names, 3):
            if a < c and self.between(a, b, c) and self.has(a, c):
                self.eq("S", _vec(("s" + self.sname(a + c), 1), ("s" + self.sname(a + b), -1), ("s" + self.sname(b + c), -1)),
                        f"{self.sname(a + c)} = {self.sname(a + b)} + {self.sname(b + c)}", "Segment Addition Postulate")
        for g in self.fig.givens:
            self._given(g)
        for center, on in self.circles:
            for p in on[1:]:
                self.set_seg(center + on[0], center + p, "Definition of a circle (all radii are congruent)", ())

    def _given(self, g):
        t = g["type"]
        if t == "circle":
            return
        label = F.given_text(g)
        src = g.get("why", "Given")
        if t == "pair":
            x, y = str(self.an.angle_var(g["a"])), str(self.an.angle_var(g["b"]))
            self.eq("A", _vec((x, 1), (y, 1), (K, -g["total"])), label, src)
            return
        if t == "polygon":
            return self._polygon(g["points"])
        n = None if t in ("measure", "length") else self.node(label, src)
        pre = () if n is None else (n,)
        if t in ("measure", "length"):
            val = sp.expand(P.parse(str(g["value"]), {}))
            if t == "measure":
                key = str(self.an.angle_var(g["angle"]))
                terms = [(key, 1)]
                for sym, c in val.as_coefficients_dict().items():
                    if not c.is_Rational or not (sym == 1 or sym.is_Symbol):
                        raise MathError(f"Angle givens must be a number or linear, like 3x+10 (got {g['value']}).")
                    terms.append((K if sym == 1 else str(sym), -Q(int(c.p), int(c.q))))
                self.eq("A", _vec(*terms), label, "Given")
            else:
                if not val.is_positive:
                    raise MathError("A length has to be a positive number.")
                name = self.sname(g["seg"])
                v2 = val ** 2
                if not v2.is_Rational:
                    raise MathError("Give lengths as whole numbers, fractions or square roots.")
                n = self.node(label, "Given")
                lv = _vec(("l" + name, 1))
                lv.update({c: -x / 2 for c, x in _log_const(Q(int(v2.p), int(v2.q))).items()})
                self.vec[n] = ("M", lv)
                self.sp["M"].add(lv, n)
                if val.is_Rational:
                    sv = _vec(("s" + name, 1), (K, -Q(int(val.p), int(val.q))))
                    m = self.node(label, "Given")
                    self.vec[m] = ("S", sv)
                    self.sp["S"].add(sv, m)
        elif t == "congruent_angles":
            self.set_ang(str(self.an.angle_var(g["a"])), str(self.an.angle_var(g["b"])), "Given", ())
        elif t == "congruent_segments":
            self.set_seg(g["a"], g["b"], src, ())
        elif t == "bisects":
            R, (A, V, C) = g["ray"], g["angle"]
            self.set_ang(self.ang(A, V, R[1]), self.ang(R[1], V, C), "Definition of an angle bisector", pre)
        elif t in ("parallel", "perpendicular"):
            l1, l2 = self.an.line_of_pair(*g["a"]), self.an.line_of_pair(*g["b"])
            (self.set_par if t == "parallel" else self.set_perp)(l1, l2, src, ())
        elif t == "tangent":
            self.fact(("tan", self.line(*g["line"]), g["at"]), label, "Given")
        elif t == "shape":
            q, kind = g["points"], g["shape"]
            side = [self.line(q[i], q[(i + 1) % 4]) for i in range(4)]
            if kind in ("parallelogram", "rectangle", "rhombus", "square"):
                self.set_par(side[0], side[2], "Definition of a parallelogram", pre)
                self.set_par(side[1], side[3], "Definition of a parallelogram", pre)
            if kind in ("rhombus", "square"):
                for i in (1, 2, 3):
                    self.set_seg(q[0] + q[1], q[i] + q[(i + 1) % 4], "Square Corollary / Properties Theorem" if kind == "square" else "Rhombus Four Congruent Sides Theorem", pre)
            if kind in ("rectangle", "square"):
                for i in range(4):
                    self.set_deg(self.ang(q[i - 1], q[i], q[(i + 1) % 4]), 90,
                                 "Square Corollary / Properties Theorem" if kind == "square" else "Rectangle Four Right Angles Theorem", pre)
            if kind in ("trapezoid", "isosceles trapezoid"):
                self.set_par(side[0], side[2], "Definition of a trapezoid", pre)
            if kind == "isosceles trapezoid":
                self.set_seg(q[1] + q[2], q[3] + q[0], "Definition of an isosceles trapezoid", pre)
            if kind == "kite":
                self.set_seg(q[0] + q[1], q[0] + q[3], "Definition of a kite", pre)
                self.set_seg(q[2] + q[1], q[2] + q[3], "Definition of a kite", pre)
            self.fact(("shape", kind, frozenset(q)), label, "Given")

    def _polygon(self, q):
        n = len(q)
        outer = []
        inner = [self.ang(q[i - 1], q[i], q[(i + 1) % n]) for i in range(n)]
        outer = []
        for i, v in enumerate(q):
            ext = next((p for p in self.names if self.between(q[i - 1], v, p)), None)
            outer.append(ext and self.ang(ext, v, q[(i + 1) % n]))
        if all(outer):
            self.eq("A", _vec(*[(x, 1) for x in outer], (K, -360)), " + ".join(map(self.aname, outer)) + " = 360°", "Polygon Exterior Angle Sum Theorem")
        if all(inner):
            self.eq("A", _vec(*[(x, 1) for x in inner], (K, -180 * (n - 2))), " + ".join(map(self.aname, inner)) + f" = {180 * (n - 2)}°",
                    "Polygon Interior Angle Sum Theorem")

    # ══ rules ═════════════════════════════════════════════════════════
    def run(self, goal=None, rounds=12):
        for _ in range(rounds):
            self.changed = False
            for rule in (self.r_sync, self.r_quads, self.r_angle_lines, self.r_points, self.r_circles, self.r_pairs, self.r_tri, self.r_congruent):
                rule()
            if not self.changed:
                self.r_similar()
            if goal and goal():
                if self.extra_rounds <= 0 or not self.changed:
                    return True
                self.extra_rounds -= 1
                for _ in range(self.extra_rounds + 1):        # cheaper routes sometimes need one more round
                    self.changed = False
                    for rule in (self.r_sync, self.r_quads, self.r_angle_lines, self.r_points, self.r_circles, self.r_pairs, self.r_tri, self.r_congruent):
                        rule()
                    if not self.changed:
                        break
                return True
            if not self.changed:
                break
        return False

    def said(self, space, vec):
        """The node of a theorem or given that states exactly this equation (any scaling), or None."""
        return self.stated.get(self._fk(space, vec))

    @staticmethod
    def _fk(space, vec):
        first = vec[min((k for k in vec if not k.startswith(K)), default=min(vec, default=K))] if vec else 1
        return (space, frozenset((k, c / first) for k, c in vec.items()))

    def r_pairs(self):
        """Name complementary and supplementary pairs that the figure shows."""
        for tri in self.tris:
            angs = self.angles(tri)
            right = angs and next((a for a in angs if self.deg(a) == 90), None)
            if right:
                x, y = [a for a in angs if a != right]
                self.eq("A", _vec((x, 1), (y, 1), (K, -90)), f"{self.aname(x)} + {self.aname(y)} = 90°",
                        "Definition of complementary angles", (self.need_deg(right, 90),))
        for space, vec in list(self.vec.values()):
            if space == "A" and len(vec) == 3 and K not in vec and sorted(vec.values()) in ([-1, -1, 1], [-1, 1, 1]):
                whole = next((k for k, c in vec.items() if c != sorted(vec.values())[1]), None)
                total = self.deg(whole)
                if total in (90, 180):
                    x, y = [k for k in vec if k != whole]
                    self.eq("A", _vec((x, 1), (y, 1), (K, -total)), f"{self.aname(x)} + {self.aname(y)} = {total}°",
                            f"Definition of {'complementary' if total == 90 else 'supplementary'} angles",
                            (self.need_deg(whole, total), self.said(space, vec)) if self.said(space, vec) is not None else (self.need_deg(whole, total),))

    def r_sync(self):
        """Keep lengths (S) and ratios (M) telling the same story."""
        keys = [self.sname(s) for s in self.segs]
        for src, dst, a_, b_ in (("S", "M", "s", "l"), ("M", "S", "l", "s")):
            groups = {}
            for k in keys:
                groups.setdefault(self.sp[src].nf(a_ + k), []).append(k)
            for g in groups.values():
                for other in g[1:]:
                    v = _vec((b_ + g[0], 1), (b_ + other, -1))
                    if not self.is0(dst, v):
                        n = self.need(src, _vec((a_ + g[0], 1), (a_ + other, -1)), f"{g[0]} ≅ {other}")
                        self.vec.setdefault(n, (src, _vec((a_ + g[0], 1), (a_ + other, -1))))
                        m = self.node(f"{g[0]} ≅ {other}", "Definition of congruent segments", (n,)) if False else n
                        self.vec_alias(dst, v, m)
        for k in keys:
            x = self.value("S", "s" + k)
            if x is not None and x.get(K, 0) > 0:
                lv = _vec(("l" + k, 1))
                lv.update({c: -y for c, y in _log_const(x[K]).items()})
                if not self.is0("M", lv):
                    self.vec_alias("M", lv, self.need("S", _vec(("s" + k, 1), (K, -x[K])), f"{k} = {_num(x[K])}"))
            y = self.value("M", "l" + k)
            if y is not None and x is None and all(c.denominator == 1 for c in y.values()):
                v = Q(1)
                for c, e in y.items():
                    v *= Q(int(c[1:])) ** int(e)
                lv = _vec(("l" + k, 1))
                lv.update({c: -e for c, e in y.items()})
                self.vec_alias("S", _vec(("s" + k, 1), (K, -v)), self.need("M", lv, f"{k} = {_num(v)}"))

    def vec_alias(self, space, vec, nid):
        """Use an existing statement as a fact in another system too."""
        if not self.is0(space, vec):
            m = self.node(self.nodes[nid][0], "=", (nid,))     # "=" rows are hidden in proofs
            self.vec[m] = (space, vec)
            self.sp[space].add(vec, m)
            self.changed = True

    def r_angle_lines(self):
        """Parallel / perpendicular lines ⇄ angle facts."""
        backwards = []
        for V1, V2 in it.permutations(self.an.rays, 2):
            l = self.line(V1, V2)
            if l is None or V1 > V2:
                continue
            ends = lambda V, W: [r["rep"] for i, r in enumerate(self.an.rays[V]) if self.an.line_of_ray(V, i) not in (l, None)]
            for x, y in it.product(ends(V1, V2), ends(V2, V1)):
                a1, a2 = self.ang(x, V1, V2), self.ang(y, V2, V1)
                e1, e2 = self.line(V1, x), self.line(V2, y)
                if not a1 or not a2 or e1 == e2:
                    continue
                same_side = self.cross(V1, V2, x) * self.cross(V1, V2, y) > 0
                # the four cases, using the ray along the transversal or its extension
                ext1 = [r["rep"] for r in self.an.rays[V1] if self.between(r["rep"], V1, V2)]
                ext2 = [r["rep"] for r in self.an.rays[V2] if self.between(r["rep"], V2, V1)]
                cases = []
                if not same_side:
                    cases.append((a1, a2, "eq", "Alternate Interior Angles"))
                    if ext1 and ext2:
                        cases.append((self.ang(x, V1, ext1[0]), self.ang(y, V2, ext2[0]), "eq", "Alternate Exterior Angles"))
                else:
                    cases.append((a1, a2, "sup", "Consecutive Interior Angles"))
                    if ext1 and ext2:
                        cases.append((self.ang(x, V1, ext1[0]), self.ang(y, V2, ext2[0]), "sup", "Consecutive Exterior Angles"))
                    for e, b1, b2 in ((ext1, "p", "q"), (ext2, "q", "p")):
                        if e:
                            c = (self.ang(x, V1, e[0]), a2) if b1 == "p" else (a1, self.ang(y, V2, e[0]))
                            cases.append((c[0], c[1], "eq", "Corresponding Angles"))
                par = self.rel.get(("par", frozenset((e1, e2))))
                for p, q, how, nm in cases:
                    if not p or not q:
                        continue
                    end = "Postulate" if nm == "Corresponding Angles" else "Theorem"
                    vec = _vec((p, 1), (q, -1)) if how == "eq" else _vec((p, 1), (q, 1), (K, -180))
                    text = f"{self.aname(p)} = {self.aname(q)}" if how == "eq" else f"{self.aname(p)} + {self.aname(q)} = 180°"
                    if par is not None:
                        self.eq("A", vec, text, f"{nm} {end}", (par,))
                    elif self.is0("A", vec):
                        rank = 0 if self.said("A", vec) is not None else 1 if all(
                            any(len(v) == 2 and K in v and x in v and self.nodes[n][1] == "Given" for n, (s_, v) in self.vec.items()) for x in (p, q)) else 2
                        backwards.append((rank, len(backwards), e1, e2, f"{CV}{nm} {end}", vec, text))
        for _, _, e1, e2, name, vec, text in sorted(backwards, key=lambda b: b[:2]):
            if ("par", frozenset((e1, e2))) not in self.rel:
                self.set_par(e1, e2, name, (self.need("A", vec, text),))
        # perpendicular ⇄ right angles
        for V, rs in self.an.rays.items():
            for i, j in it.combinations(range(len(rs)), 2):
                a = self.ang(rs[i]["rep"], V, rs[j]["rep"])
                l1, l2 = self.an.line_of_ray(V, i), self.an.line_of_ray(V, j)
                if not a or None in (l1, l2):
                    continue
                pp = self.rel.get(("perp", frozenset((l1, l2))))
                if pp is not None:
                    self.set_deg(a, 90, "Perpendicular Lines Form Right Angles Theorem", (pp,))
                elif self.deg(a) == 90:
                    self.set_perp(l1, l2, "Definition of perpendicular lines", (self.need_deg(a, 90),))
        # transitivity and perpendicular transversal
        rels = [(k[0], tuple(k[1]), n) for k, n in self.rel.items() if k[0] in ("par", "perp")]
        for (k1, p1, n1), (k2, p2, n2) in it.combinations(rels, 2):
            common = set(p1) & set(p2)
            if len(common) != 1:
                continue
            c = common.pop()
            a, b = (set(p1) - {c}).pop(), (set(p2) - {c}).pop()
            if k1 == k2 == "par":
                self.set_par(a, b, "Transitive Property of Parallel Lines", (n1, n2))
            elif k1 == k2 == "perp":
                u, v = self.lname(c)[0], self.lname(c)[1]
                crosses = all(min(self.cross(u, v, p) for p in self.an.lines[x]["pts"]) <= 0 <= max(self.cross(u, v, p) for p in self.an.lines[x]["pts"])
                              for x in (a, b))
                self.set_par(a, b, CV + "Perpendicular Transversal Theorem" if crosses else "Transitive Property of Perpendicular Lines", (n1, n2))
                if crosses:
                    self.fact(("tperp", frozenset((a, b))), f"{self.lname(a)} ∥ {self.lname(b)}", "Transitive Property of Perpendicular Lines", (n1, n2))
            else:
                (pl, pn), (ql, qn) = ((a, n1), (b, n2)) if k1 == "par" else ((b, n2), (a, n1))
                self.set_perp(pl, ql, "Perpendicular Transversal Theorem", (pn, qn))

    def angles(self, tri):
        a, b, c = tri
        x = (self.ang(b, a, c), self.ang(a, b, c), self.ang(a, c, b))
        return x if all(x) else None

    def r_tri(self):
        for tri in self.tris:
            angs = self.angles(tri)
            if not angs:
                continue
            opp = [frozenset(set(tri) - {v}) for v in tri]          # side opposite each corner
            tn = "△" + "".join(tri)
            if all(self.same(opp[0], o) for o in opp[1:]):
                pre = [self.need_seg(opp[0], o) for o in opp[1:]]
                for a in angs:
                    self.set_deg(a, 60, "Equilateral Triangle Theorem", pre)
            if all(self.same_ang(angs[0], a) for a in angs[1:]):
                pre = [self.need_ang(angs[0], a) for a in angs[1:]]
                for o in opp[1:]:
                    self.set_seg(opp[0], o, "Equiangular Triangle Theorem", pre)
            for i, j in it.combinations(range(3), 2):
                if self.same(opp[i], opp[j]):
                    self.set_ang(angs[i], angs[j], "Isosceles Triangle Theorem", (self.need_seg(opp[i], opp[j]),))
                if self.same_ang(angs[i], angs[j]):
                    self.set_seg(opp[i], opp[j], CV + "Isosceles Triangle Theorem", (self.need_ang(angs[i], angs[j]),))
            for i, v in enumerate(tri):
                others = [j for j in range(3) if j != i]
                hyp, legs = opp[i], [opp[j] for j in others]
                L = [self.length(s) for s in (hyp, *legs)]
                if self.deg(angs[i]) == 90:
                    r = self.need_deg(angs[i], 90)
                    self._right(tri, i, others, angs, opp, L, r)
                elif all(L) and L[0] ** 2 == L[1] ** 2 + L[2] ** 2:
                    pre = [self.need("S", _vec(("s" + self.sname(s), 1), (K, -x)), f"{self.sname(s)} = {_num(x)}") for s, x in zip((hyp, *legs), L)]
                    self.set_deg(angs[i], 90, CV + "Pythagorean Theorem", pre)

    def _right(self, tri, i, others, angs, opp, L, r):
        hyp, legs = opp[i], [opp[j] for j in others]
        for k, j in enumerate(others):
            d = self.deg(angs[j])
            if d == 45:
                pre = (r, self.need_deg(angs[j], 45))
                self.set_seg(legs[0], legs[1], "45-45-90 Triangle Theorem", pre)
                for leg in legs:                                    # hypotenuse = leg·√2
                    self.eq("M", _vec(("l" + self.sname(hyp), 1), ("l" + self.sname(leg), -1), (K + "2", Q(-1, 2))),
                            f"{self.sname(hyp)} = √2·{self.sname(leg)}", "45-45-90 Triangle Theorem", pre)
            if d == 30:
                pre = (r, self.need_deg(angs[j], 30))
                short, long_ = opp[j], opp[others[1 - k]]
                self.set_seg(hyp, short, "30-60-90 Triangle Theorem", pre, 2)
                self.eq("M", _vec(("l" + self.sname(long_), 1), ("l" + self.sname(short), -1), (K + "3", Q(-1, 2))),
                        f"{self.sname(long_)} = √3·{self.sname(short)}", "30-60-90 Triangle Theorem", pre)
        known = [(s, x) for s, x in zip((hyp, *legs), L) if x]
        if len(known) == 2:
            missing = next(s for s, x in zip((hyp, *legs), L) if not x)
            a, b = known[0][1], known[1][1]
            sq = a * a + b * b if missing == hyp else abs(a * a - b * b)
            if sq and ("pyth", tri, missing) not in self.done:
                self.done.add(("pyth", tri, missing))
                pre = [r] + [self.need("S", _vec(("s" + self.sname(s), 1), (K, -x)), f"{self.sname(s)} = {_num(x)}") for s, x in known]
                lv = _vec(("l" + self.sname(missing), 1))
                lv.update({c: -y / 2 for c, y in _log_const(sq).items()})
                root = sp.sqrt(sp.Rational(sq.numerator, sq.denominator))
                self.eq("M", lv, f"{self.sname(missing)} = {root}".replace("sqrt", "√"), "Pythagorean Theorem", pre)
        # altitude to the hypotenuse: geometric means
        v, (p, q) = tri[i], [tri[j] for j in others]
        for d in self.names:
            if self.between(p, d, q) and self.has(v, d) and self.perp(v, d, p, q) is not None:
                pre = (r, self.perp(v, d, p, q))
                self.prod([v + d, v + d], [p + d, d + q], "Geometric Mean Altitude Theorem", pre, f"{v}{d}² = {p}{d}·{d}{q}")
                for end in (p, q):
                    self.prod([v + end, v + end], [p + q, end + d], "Geometric Mean Leg Theorem", pre, f"{v}{end}² = {p}{q}·{end}{d}")

    # correspondence helpers ---------------------------------------------
    def _pairs(self):
        if self.pairs is None:
            self.pairs = []
            for i, t1 in enumerate(self.tris):
                a1 = self.angles(t1)
                if not a1:
                    continue
                for t2 in self.tris[i + 1:]:
                    for p in it.permutations(t2):
                        if p != t1 and self.angles(p):
                            self.pairs.append((t1, p, a1, self.angles(p)))
        return self.pairs

    @staticmethod
    def _sides(t):
        return [frozenset((t[1], t[2])), frozenset((t[0], t[2])), frozenset((t[0], t[1]))]

    def _key(self, kind, t1, t2):
        return (kind, frozenset(zip(t1, t2)))

    def r_congruent(self):
        anf = {}
        nf = lambda a: anf.setdefault(a, self.sp["A"].nf(a))
        for t1, t2, A1, A2 in list(self._pairs()):
            key = self._key("cong", t1, t2)
            if key in self.rel or ("cong", frozenset(zip(t2, t1))) in self.rel:
                continue
            s1, s2 = self._sides(t1), self._sides(t2)
            sid = [self.same(x, y) for x, y in zip(s1, s2)]
            if sum(sid) == 0:
                continue
            ang = [nf(x) == nf(y) for x, y in zip(A1, A2)]
            how = None
            if all(sid):
                how, ss, aa = "SSS Congruence Postulate", (0, 1, 2), ()
            given_ang = [self.said("A", _vec((x, 1), (y, -1))) is not None for x, y in zip(A1, A2)]
            if not how and sum(given_ang) == 2:
                k = next((k for k in range(3) if given_ang[k] and sid[k]), None)
                if k is not None:
                    how, ss, aa = "AAS Congruence Theorem", (k,), tuple(x for x in range(3) if given_ang[x])
            if not how:
                for k in range(3):
                    i, j = [x for x in range(3) if x != k]
                    if sid[i] and sid[j] and ang[k]:
                        how, ss, aa = "SAS Congruence Postulate", (i, j), (k,)
                    elif sid[k] and ang[i] and ang[j]:
                        how, ss, aa = "ASA Congruence Postulate", (k,), (i, j)
                    if how:
                        break
            if not how and sum(ang) >= 2:
                i, j = [x for x in range(3) if ang[x]][:2]
                for k in (i, j):
                    if sid[k]:
                        how, ss, aa = "AAS Congruence Theorem", (k,), (i, j)
            if not how:
                for k in range(3):
                    if ang[k] and self.deg(A1[k]) == 90 and sid[k]:
                        for i in range(3):
                            if i != k and sid[i]:
                                how, ss, aa = "HL Congruence Theorem", (k, i), (k,)
            if not how:
                continue
            pre = [self.need_seg(s1[i], s2[i]) for i in ss]
            pre += [self.need_deg(A1[k], 90) if how.startswith("HL") else self.need_ang(A1[k], A2[k]) for k in aa]
            n = self.fact(key, f"△{''.join(t1)} ≅ △{''.join(t2)}", how, pre)
            for x, y in zip(s1, s2):
                self.set_seg(x, y, "CPCTC", (n,))
            for x, y in zip(A1, A2):
                self.set_ang(x, y, "CPCTC", (n,))
                anf.clear()

    def r_similar(self):
        for t1, t2, A1, A2 in list(self._pairs()):
            if set(t1) == set(t2):
                continue
            key = self._key("sim", t1, t2)
            if key in self.rel or ("sim", frozenset(zip(t2, t1))) in self.rel or self._key("cong", t1, t2) in self.rel:
                continue
            s1, s2 = self._sides(t1), self._sides(t2)
            ang = [self.same_ang(x, y) for x, y in zip(A1, A2)]
            prop = lambda i, j: self.is0("M", _vec(("l" + self.sname(s1[i]), 1), ("l" + self.sname(s2[i]), -1),
                                                   ("l" + self.sname(s1[j]), -1), ("l" + self.sname(s2[j]), 1)))
            how, pre = None, []
            if sum(ang) >= 2:
                how = "AA Similarity Postulate"
                pre = [self.need_ang(A1[i], A2[i]) for i in range(3) if ang[i]][:2]
            else:
                for k in range(3):
                    i, j = [x for x in range(3) if x != k]
                    if ang[k] and prop(i, j):
                        how, ps = "SAS Similarity Theorem", [(i, j)]
                        pre = [self.need_ang(A1[k], A2[k])]
                        break
                if not how and prop(0, 1) and prop(0, 2):
                    how, ps = "SSS Similarity Theorem", [(0, 1), (0, 2)]
                if how:
                    for i, j in ps:
                        x, y, z, w = (self.sname(s) for s in (s1[i], s2[i], s1[j], s2[j]))
                        pre.append(self.need("M", _vec(("l" + x, 1), ("l" + y, -1), ("l" + z, -1), ("l" + w, 1)), f"{x}/{y} = {z}/{w}"))
            if not how:
                continue
            n = self.fact(key, f"△{''.join(t1)} ~ △{''.join(t2)}", how, pre)
            for x, y in zip(A1, A2):
                if not self.same_ang(x, y):
                    self.set_ang(x, y, "Definition of similar triangles", (n,))
            for i, j in ((0, 1), (0, 2), (1, 2)):
                self.prod([s1[i], s2[j]], [s2[i], s1[j]], "Definition of similar triangles", (n,),
                          f"{self.sname(s1[i])}/{self.sname(s2[i])} = {self.sname(s1[j])}/{self.sname(s2[j])}")

    def r_points(self):
        """Midpoints, midsegments, perpendicular and angle bisectors, side splitters."""
        mids = {}
        for a, b in (tuple(sorted(s)) for s in self.segs):
            for m in self.names:
                if not self.between(a, m, b):
                    continue
                halves = self.said("S", _vec(("s" + self.sname(a + m), 1), ("s" + self.sname(m + b), -1))) is not None
                if not halves and any(self.said("S", _vec(("s" + self.sname(x + m), 2), ("s" + self.sname(a + b), -1))) is not None for x in (a, b)):
                    pass
                if self.same(a + m, m + b) and (halves or not (self.same(a + m, a + b, Q(1, 2)) and self.length(a + b))):
                    n = self.fact(("mid", m, frozenset((a, b))), f"{m} is the midpoint of {a}{b}", "Definition of a midpoint", (self.need_seg(a + m, m + b),))
                    mids.setdefault(m, []).append((a, b, n))
                    for end in (a, b):
                        self.set_seg(end + m, a + b, "Midpoint Theorem", (n,), Q(1, 2))
                elif self.same(a + m, a + b, Q(1, 2)) or self.same(m + b, a + b, Q(1, 2)):
                    end = a if self.same(a + m, a + b, Q(1, 2)) else b
                    n = self.fact(("mid", m, frozenset((a, b))), f"{m} is the midpoint of {a}{b}", CV + "Midpoint Theorem", (self.need_seg(end + m, a + b, Q(1, 2)),))
                    self.set_seg(a + m, m + b, "Definition of a midpoint", (n,))
        flat = [(m, a, b, n) for m, l in mids.items() for a, b, n in l]
        for (m, a, b, n1), (k, c, d, n2) in it.permutations(flat, 2):
            sh = {a, b} & {c, d}
            if len(sh) != 1 or not self.has(m, k):
                continue
            x, y = ({a, b} - sh).pop(), ({c, d} - sh).pop()
            if self.has(x, y) and self.cross(x, y, sh.copy().pop()):
                self.set_par(self.line(m, k), self.line(x, y), "Triangle Midsegment Theorem", (n1, n2))
                self.set_seg(m + k, x + y, "Triangle Midsegment Theorem", (n1, n2), Q(1, 2))
        for m, a, b, n in flat:
            for p in self.names:
                if p in (a, b, m) or not self.cross(a, b, p):
                    continue
                pp = self.perp(p, m, a, b)
                if pp is not None and self.has(p, a) and self.has(p, b):
                    self.set_seg(p + a, p + b, "Perpendicular Bisector Theorem", (n, pp))
                elif self.has(p, m) and self.has(p, a) and self.same(p + a, p + b):
                    self.set_perp(self.line(p, m), self.line(a, b), CV + "Perpendicular Bisector Theorem", (n, self.need_seg(p + a, p + b)))
        for a, b, c in self.tris:
            for v, x, y in ((a, b, c), (b, a, c), (c, a, b)):
                for d in self.names:
                    if not (self.between(x, d, y) and self.has(v, d)):
                        continue
                    a1, a2 = self.ang(x, v, d), self.ang(d, v, y)
                    if not a1 or not a2:
                        continue
                    vec = _vec(("l" + self.sname(x + d), 1), ("l" + self.sname(d + y), -1), ("l" + self.sname(v + x), -1), ("l" + self.sname(v + y), 1))
                    text = f"{x}{d}/{d}{y} = {self.sname(v + x)}/{self.sname(v + y)}"
                    if self.same_ang(a1, a2):
                        self.eq("M", vec, text, "Triangle Angle Bisector Proportionality Theorem", (self.need_ang(a1, a2),))
                    elif self.is0("M", vec):
                        self.set_ang(a1, a2, CV + "Triangle Angle Bisector Proportionality Theorem", (self.need("M", vec, text),))
                for d, e in it.permutations(self.names, 2):
                    if not (self.between(v, d, x) and self.between(v, e, y) and self.has(d, e)):
                        continue
                    s = [self.sname(q) for q in (v + d, d + x, v + e, e + y)]
                    vec = _vec(("l" + s[0], 1), ("l" + s[1], -1), ("l" + s[2], -1), ("l" + s[3], 1))
                    text = f"{s[0]}/{s[1]} = {s[2]}/{s[3]}"
                    pn = self.par(d, e, x, y)
                    if pn is not None:
                        self.eq("M", vec, text, "Side-Splitter Theorem", (pn,))
                    elif self.is0("M", vec):
                        self.set_par(self.line(d, e), self.line(x, y), CV + "Side-Splitter Theorem", (self.need("M", vec, text),))
        # angle bisector theorem: equal distances to the two sides
        rights = []
        for p, f in it.permutations(self.names, 2):
            if self.has(p, f):
                for k, ln in enumerate(self.an.lines):
                    if f in ln["pts"] and p not in ln["pts"]:
                        n = self.rel.get(("perp", frozenset((self.line(p, f), k))))
                        if n is not None:
                            rights.append((p, f, k, n))
        for (p, e, l1, n1), (p2, f, l2, n2) in it.combinations(rights, 2):
            if p != p2 or l1 == l2:
                continue
            for v in self.an.lines[l1]["pts"] & self.an.lines[l2]["pts"]:
                a1, a2 = self.ang(e, v, p), self.ang(p, v, f)
                if not a1 or not a2 or v == p:
                    continue
                if self.same_ang(a1, a2):
                    self.set_seg(p + e, p + f, "Angle Bisector Theorem", (self.need_ang(a1, a2), n1, n2))
                elif self.same(p + e, p + f):
                    self.set_ang(a1, a2, CV + "Angle Bisector Theorem", (self.need_seg(p + e, p + f), n1, n2))

    def r_quads(self):
        for q in self.quads:
            a, b, c, d = q
            sides = [a + b, b + c, c + d, d + a]
            angs = [self.ang(q[i - 1], q[i], q[(i + 1) % 4]) for i in range(4)]
            if not all(angs):
                continue
            nm = a + b + c + d
            fs = frozenset(q)
            diag = self.has(a, c) and self.has(b, d)
            mid = next((o for o in self.names if self.between(a, o, c) and self.between(b, o, d)), None)
            self.eq("A", _vec(*[(x, 1) for x in angs], (K, -360)), " + ".join(map(self.aname, angs)) + " = 360°", "Polygon Interior Angle Sum Theorem")
            P1, P2 = self.par(a, b, c, d), self.par(b, c, d, a)
            key = ("shape", "parallelogram", fs)
            pg = self.rel.get(key)
            if pg is None:
                why = None
                stated_sup = None                              # consecutive angles the givens literally add to 180
                for i in range(4):
                    v = [_vec((angs[i], 1), (angs[(i + k) % 4], 1), (K, -180)) for k in (1, 3)]
                    if all((n := self.said("A", x)) is not None and self.nodes[n][1] == "Given" for x in v):
                        stated_sup = (CV + "Parallelogram Consecutive Angles Supplementary Theorem", [self.said("A", x) for x in v])
                if stated_sup:
                    why = stated_sup
                elif P1 is not None and P2 is not None:
                    why = ("Definition of a parallelogram", [P1, P2])
                elif self.same(sides[0], sides[2]) and self.same(sides[1], sides[3]):
                    why = (CV + "Parallelogram Opposite Sides Congruent Theorem", [self.need_seg(sides[0], sides[2]), self.need_seg(sides[1], sides[3])])
                elif self.same_ang(angs[0], angs[2]) and self.same_ang(angs[1], angs[3]):
                    why = (CV + "Parallelogram Opposite Angles Congruent Theorem", [self.need_ang(angs[0], angs[2]), self.need_ang(angs[1], angs[3])])
                elif mid and self.same(a + mid, mid + c) and self.same(b + mid, mid + d):
                    why = (CV + "Parallelogram Diagonals Bisect Theorem", [self.need_seg(a + mid, mid + c), self.need_seg(b + mid, mid + d)])
                else:
                    for i in range(4):
                        v = [_vec((angs[i], 1), (angs[(i + k) % 4], 1), (K, -180)) for k in (1, 3)]
                        if self.is0("A", v[0]) and self.is0("A", v[1]):
                            why = (CV + "Parallelogram Consecutive Angles Supplementary Theorem",
                                   [self.need("A", v[k], f"{self.aname(angs[i])} + {self.aname(angs[(i + j) % 4])} = 180°") for k, j in ((0, 1), (1, 3))])
                            break
                if why:
                    pg = self.fact(key, f"{nm} is a parallelogram", *why)
            if pg is not None:
                self.set_par(self.line(a, b), self.line(c, d), "Definition of a parallelogram", (pg,))
                self.set_par(self.line(b, c), self.line(d, a), "Definition of a parallelogram", (pg,))
                for i in (0, 1):
                    self.set_seg(sides[i], sides[i + 2], "Parallelogram Opposite Sides Congruent Theorem", (pg,))
                    self.set_ang(angs[i], angs[i + 2], "Parallelogram Opposite Angles Congruent Theorem", (pg,))
                for i in range(4):
                    x, y = angs[i], angs[(i + 1) % 4]
                    self.eq("A", _vec((x, 1), (y, 1), (K, -180)), f"{self.aname(x)} + {self.aname(y)} = 180°", "Parallelogram Consecutive Angles Supplementary Theorem", (pg,))
                if mid:
                    self.set_seg(a + mid, mid + c, "Parallelogram Diagonals Bisect Theorem", (pg,))
                    self.set_seg(b + mid, mid + d, "Parallelogram Diagonals Bisect Theorem", (pg,))
                self._special(q, sides, angs, pg, mid, diag)
            else:
                self._trapezoid(q, sides, angs, diag)
            for i in (0, 1):                                              # kite: two pairs of adjacent sides
                w, x, y, z = q[i], q[i + 1], q[(i + 2) % 4], q[(i + 3) % 4]
                if self.same(w + x, w + z) and self.same(y + x, y + z) and not self.same(w + x, y + x):
                    k = self.fact(("shape", "kite", fs), f"{nm} is a kite", "Definition of a kite",
                                  (self.need_seg(w + x, w + z), self.need_seg(y + x, y + z)))
                    self.set_ang(angs[i + 1], angs[(i + 3) % 4], "Kite Opposite Angles Theorem", (k,))
                    if diag:
                        self.set_perp(self.line(a, c), self.line(b, d), "Kite Perpendicular Diagonals Theorem", (k,))

    def _special(self, q, sides, angs, pg, mid, diag):
        a, b, c, d = q
        nm, fs = a + b + c + d, frozenset(q)
        rh = self.rel.get(("shape", "rhombus", fs))
        rc = self.rel.get(("shape", "rectangle", fs))
        if rh is None:
            why = None
            if self.same(sides[0], sides[1]):
                why = ("Definition of a rhombus", [pg, self.need_seg(sides[0], sides[1])])
            elif diag and self.perp(a, c, b, d) is not None:
                why = (CV + "Rhombus Perpendicular Diagonals Theorem", [pg, self.perp(a, c, b, d)])
            elif diag:
                for v, o, x, y in ((a, c, b, d), (b, d, a, c)):
                    p, r = self.ang(x, v, o), self.ang(o, v, y)
                    if p and r and self.same_ang(p, r):
                        why = (CV + "Rhombus Angle Bisector Diagonals Theorem", [pg, self.need_ang(p, r)])
                        break
            if why:
                rh = self.fact(("shape", "rhombus", fs), f"{nm} is a rhombus", *why)
        if rh is not None:
            for i in (1, 2, 3):
                self.set_seg(sides[0], sides[i], "Rhombus Four Congruent Sides Theorem", (rh,))
            if diag:
                self.set_perp(self.line(a, c), self.line(b, d), "Rhombus Perpendicular Diagonals Theorem", (rh,))
                for v, o, x, y in ((a, c, b, d), (c, a, b, d), (b, d, a, c), (d, b, a, c)):
                    self.set_ang(self.ang(x, v, o), self.ang(o, v, y), "Rhombus Angle Bisector Diagonals Theorem", (rh,))
        if rc is None:
            why = None
            r = next((x for x in angs if self.deg(x) == 90), None)
            if r:
                why = ("Definition of a rectangle", [pg, self.need_deg(r, 90)])
            elif diag and self.same(a + c, b + d):
                why = (CV + "Rectangle Congruent Diagonals Theorem", [pg, self.need_seg(a + c, b + d)])
            if why:
                rc = self.fact(("shape", "rectangle", fs), f"{nm} is a rectangle", *why)
        if rc is not None:
            for x in angs:
                self.set_deg(x, 90, "Rectangle Four Right Angles Theorem", (rc,))
            if diag:
                self.set_seg(a + c, b + d, "Rectangle Congruent Diagonals Theorem", (rc,))
        if rh is not None and rc is not None:
            self.fact(("shape", "square", fs), f"{nm} is a square", "Square Corollary / Properties Theorem", (rh, rc))

    def _trapezoid(self, q, sides, angs, diag):
        for i in (0, 1):
            w, x, y, z = q[i], q[i + 1], q[(i + 2) % 4], q[(i + 3) % 4]      # bases wx and yz, legs xy and zw
            base = self.par(w, x, y, z)
            u, v = (self.an.lines[self.line(*s)]["ref"] for s in (x + y, z + w))
            if base is None or abs(u[0] * v[1] - u[1] * v[0]) < F.TOL_ANGLE:
                continue
            A_ = {p: angs[q.index(p)] for p in q}
            iso = None
            # Parallel bases and equal legs (or equal base angles / diagonals) also fit a parallelogram, so these converses only
            # apply once the figure is *given* as a trapezoid, never from how the drawing happens to look.
            told = any(("shape", k, frozenset(q)) in self.rel for k in ("trapezoid", "isosceles trapezoid"))
            if not told:
                pass
            elif self.same(x + y, z + w):
                iso = ("Definition of an isosceles trapezoid", [base, self.need_seg(x + y, z + w)])
            elif self.same_ang(A_[w], A_[x]):
                iso = (CV + "Isosceles Trapezoid Base Angles Theorem", [base, self.need_ang(A_[w], A_[x])])
            elif diag and self.same(w + y, x + z):
                iso = (CV + "Isosceles Trapezoid Congruent Diagonals Theorem", [base, self.need_seg(w + y, x + z)])
            if iso:
                n = self.fact(("shape", "isosceles trapezoid", frozenset(q)), "".join(q) + " is an isosceles trapezoid", *iso)
                self.set_seg(x + y, z + w, "Definition of an isosceles trapezoid", (n,))
                self.set_ang(A_[w], A_[x], "Isosceles Trapezoid Base Angles Theorem", (n,))
                self.set_ang(A_[y], A_[z], "Isosceles Trapezoid Base Angles Theorem", (n,))
                if diag:
                    self.set_seg(w + y, x + z, "Isosceles Trapezoid Congruent Diagonals Theorem", (n,))
            m = next((p for p in self.names if self.between(z, p, w) and self.same(z + p, p + w)), None)
            k = next((p for p in self.names if self.between(x, p, y) and self.same(x + p, p + y)), None)
            if m and k and self.has(m, k):
                pre = (base, self.need_seg(z + m, m + w), self.need_seg(x + k, k + y))
                self.set_par(self.line(m, k), self.line(w, x), "Trapezoid Midsegment Theorem", pre)
                s = [self.sname(p) for p in (m + k, w + x, y + z)]
                self.eq("S", _vec(("s" + s[0], 2), ("s" + s[1], -1), ("s" + s[2], -1)), f"{s[0]} = ½({s[1]} + {s[2]})", "Trapezoid Midsegment Theorem", pre)

    def r_circles(self):
        for O, on in self.circles:
            rad = [p for p in on if self.has(O, p)]
            chords = [tuple(sorted(c)) for c in it.combinations(on, 2) if self.has(*c)]
            side = lambda a, b, p: self.cross(a, b, p) > 0
            for a, b in chords:
                central = self.ang(a, O, b)
                diameter = self.between(a, O, b)
                for p in on:
                    ins = self.ang(a, p, b)
                    if p in (a, b) or not ins:
                        continue
                    if diameter:
                        self.set_deg(ins, 90, "Inscribed Angle Subtending a Diameter Theorem", ())
                    elif central:
                        k = self.fact(("central", O, a, b), f"arc {a}{b} = {self.aname(central)}", "Central Angle Theorem")
                        minor = side(a, b, p) == side(a, b, O)
                        vec = _vec((ins, 2), (central, -1)) if minor else _vec((ins, 2), (central, 1), (K, -360))
                        rhs = f"½·{self.aname(central)}" if minor else f"½(360° − {self.aname(central)})"
                        self.eq("A", vec, f"{self.aname(ins)} = {rhs}", "Inscribed Angle Theorem", (k,))
                for p in on:
                    q = self.ang(a, p, b)
                    for r in on:
                        s = self.ang(a, r, b)
                        if p < r and q and s and len({a, b, p, r}) == 4 and side(a, b, p) == side(a, b, r):
                            self.set_ang(q, s, "Inscribed Angle Theorem", ())
            # tangents
            for (k_, ln), t in it.product(enumerate(self.an.lines), rad):
                if t not in ln["pts"] or O in ln["pts"]:
                    continue
                tn = self.rel.get(("tan", k_, t))
                pp = self.rel.get(("perp", frozenset((k_, self.line(O, t)))))
                if tn is not None:
                    self.set_perp(k_, self.line(O, t), "Tangent-Radius Theorem", (tn,))
                elif pp is not None:
                    self.fact(("tan", k_, t), f"{self.lname(k_)} is tangent at {t}", CV + "Tangent-Radius Theorem", (pp,))
            tans = [(k_, t, n) for (kind, *rest), n in self.rel.items() if kind == "tan" for k_, t in [rest]]
            for (l1, t1, n1), (l2, t2, n2) in it.combinations(tans, 2):
                for p in self.an.lines[l1]["pts"] & self.an.lines[l2]["pts"]:
                    if t1 != t2 and p not in (t1, t2) and t1 in on and t2 in on:
                        self.set_seg(p + t1, p + t2, "Two Tangents from Exterior Point Theorem", (n1, n2))
            # products from a point P
            for p in self.names:
                secs = [(a, b) for a, b in chords if p not in (a, b) and abs(self.cross(a, b, p)) <= self.tol * self.dist(a, b)]
                secs = [(a, b) for a, b in secs if self.has(p, a) and self.has(p, b)]
                for (a, b), (c, d) in it.combinations(secs, 2):
                    if len({a, b, c, d}) == 4:
                        inside = self.between(a, p, b)
                        if inside == self.between(c, p, d):
                            self.prod([p + a, p + b], [p + c, p + d], "Intersecting Chords Theorem" if inside else "Intersecting Secants Theorem", ())
                for l1, t, n in tans:
                    if t in on and p != t and p in self.an.lines[l1]["pts"]:
                        for a, b in secs:
                            if not self.between(a, p, b) and t not in (a, b):
                                self.prod([p + t, p + t], [p + a, p + b], "Secant-Tangent Theorem", (n,), f"{p}{t}² = {p}{a}·{p}{b}")

    # ══ shortest support: drop every fact a step doesn't really need ═══
    def _proof_old(self):
        pass

    def _trim(self, n):
        space, vec = self.vec[n]
        given = self.nodes[n][2]
        facts = lambda ids: [i for i in ids if i in self.vec and self.vec[i][0] == space]

        def support(ids):
            S = Space()
            for i in ids:
                S.add(self.vec[i][1], i)
            r, used = S.reduce(vec)
            return None if r else list(used)
        pool = facts(range(n))
        if len(facts(given)) < 3:
            return
        # simplest facts first, so elimination prefers them; then delete one at a time
        best = support(sorted(pool, key=lambda i: (len(self.vec[i][1]), self.nodes[i][1].startswith("Exterior"), i)))
        if best is None:
            return
        for i in sorted(best, reverse=True):
            if i in best:
                smaller = support([x for x in best if x != i])
                if smaller is not None:
                    best = smaller
        if len(best) < len(given):
            text, why, _ = self.nodes[n]
            if why.endswith(("Property of Equality", "Property of Congruence")) or "Angles Theorem (" in why:
                why = self.why(space, vec, self._comb(space, vec, best))
            self.nodes[n] = (text, why, tuple(best))

    def _chain(self, n):
        """Angle step as a textbook chase, always taking the cheapest fact that can be used next."""
        space, vec = self.vec[n]
        goal = [k for k in vec if not k.startswith(K)]
        if space != "A" or len(goal) > 2:
            return False
        uses = {n: True}                              # does a fact rest on step n? (that would be circular)

        def rests(i):
            if i not in uses:
                uses[i] = False
                uses[i] = any(rests(x) for x in self.nodes[i][2])
            return uses[i]
        cost = getattr(self, "cost", {})
        best = {}
        for i in self.vec:
            if self.vec[i][0] == "A" and not rests(i):
                k, c = self.key(i), cost.get(self.key(i), 10 ** 6)
                if k not in best or (c, i) < best[k]:
                    best[k] = (c, i)
        pool = [i for _, i in best.values()]
        twins = {frozenset(self.vec[i][1]): i for i in pool
                 if len(self.vec[i][1]) == 2 and K not in self.vec[i][1] and sum(self.vec[i][1].values()) == 0}
        known = {}                                    # angle -> (value, node, cost)
        while not all(g in known for g in goal):
            pick = None
            for c0, i in best.values():
                v = self.vec[i][1]
                unk = [x for x in v if not x.startswith(K) and x not in known]
                extra = [twins[frozenset(unk)]] if len(unk) == 2 and frozenset(unk) in twins and v[unk[0]] + v[unk[1]] else []
                if len(unk) != 1 + len(extra):
                    continue
                total = c0 + sum(known[x][2] for x in v if x in known) + sum(cost.get(self.key(e), 1) for e in extra)
                if pick is None or (total, i) < pick[:2]:
                    pick = (total, i, unk, extra)
            if pick is None:
                break
            total, i, unk, extra = pick
            v = self.vec[i][1]
            coef = sum(v[x] for x in unk)
            if not coef:
                break
            k = unk[0]
            val = -(v.get(K, 0) + sum(c * known[x][0] for x, c in v.items() if x in known)) / coef
            used = extra + [known[x][1] for x in v if x in known]
            if used or len(v) > 2:
                m = self.node(f"{self.aname(k)} = {_num(val)}°", "Substitution Property of Equality" if used else "Subtraction Property of Equality", [i] + used)
            else:
                m = i
            known[k] = (val, m, total)
            for x in unk:
                if x != k:
                    known[x] = (val, self.node(f"{self.aname(x)} = {_num(val)}°", "Substitution Property of Equality", [m] + extra), total)
        if not goal or not all(g in known for g in goal) or sum(c * known[k][0] for k, c in vec.items() if k != K) + vec.get(K, 0):
            return False
        text, why, _ = self.nodes[n]
        if len(goal) == 1:
            self.nodes[n] = (text, why, self.nodes[known[goal[0]][1]][2])
        else:
            self.nodes[n] = (text, "Substitution Property of Equality", tuple(known[g][1] for g in goal))
        return True

    def _chain_eq(self, n):
        """x = y as the cheapest chain of recorded equalities (shortest path, cheap theorems preferred)."""
        space, vec = self.vec[n]
        if len(vec) != 2 or K in vec or sorted(vec.values()) != [-1, 1]:
            return False
        src = next(k for k, c in vec.items() if c == 1)
        dst = next(k for k, c in vec.items() if c == -1)
        uses = {n: True}

        def rests(i):
            if i not in uses:
                uses[i] = False
                uses[i] = any(rests(x) for x in self.nodes[i][2])
            return uses[i]
        cost = getattr(self, "cost", {})
        edges, best = {}, {}
        for i, (s, v) in self.vec.items():
            if s == space and len(v) == 2 and K not in v and sorted(v.values()) == [-1, 1] and not rests(i):
                k = self.key(i)
                c = cost.get(k, 10 ** 6)
                if k not in best or (c, i) < best[k]:
                    best[k] = (c, i)
        for c, i in best.values():
            a, b = list(self.vec[i][1])
            edges.setdefault(a, []).append((b, c, i))
            edges.setdefault(b, []).append((a, c, i))
        dist, via, todo = {src: 0}, {}, [src]
        while todo:
            u = min(todo, key=lambda x: dist[x])
            todo.remove(u)
            for w, c, i in edges.get(u, ()):
                if dist[u] + c < dist.get(w, 10 ** 9):
                    dist[w], via[w] = dist[u] + c, (u, i)
                    todo.append(w)
        if dst not in via:
            return False
        path, at = [], dst
        while at != src:
            at, i = via[at][0], via[at][1]
            path.append(i)
        text, why, _ = self.nodes[n]
        word = "Equality" if space == "A" else "Congruence"
        self.nodes[n] = (text, "Transitive Property of " + word if len(path) > 1 else "Symmetric Property of " + word, tuple(reversed(path)))
        return True

    def claim(self, space, vec, text, reason, used):
        """Proof rows for a claim that follows algebraically from `used`; angle claims get the cheapest textbook chase."""
        n = self.node(text, reason, used)
        self.vec[n] = (space, vec)
        self.nkey[n] = ("claim", text)
        return self.proof([n])

    def _comb(self, space, vec, ids):
        S = Space()
        for i in ids:
            S.add(self.vec[i][1], i)
        return S.reduce(vec)[1]

    # ══ cheapest route ═══════════════════════════════════════════════
    CHEAP = ("Given", "Definition", "Construction", "Reflexive", "Symmetric", "Transitive", "Segment Addition", "Angle Addition",
             "Linear Pair", "Vertical", "Triangle Angle Sum", "Right Angles", "Perpendicular Lines", "Isosceles Triangle", "Equilateral",
             "Equiangular", "Corresponding", "Alternate", "Consecutive", "Midpoint Theorem", "Polygon", "Substitution", "Addition Property",
             "Subtraction Property", "Multiplication Property", "Division Property", "Pythagorean", "45-45-90", "30-60-90", "Complementary",
             "Supplementary", "CPCTC", "Exterior Angle")
    DEAR = (("Isosceles Trapezoid", 5), ("Trapezoid", 4), ("AA Similarity", 4), ("SAS Similarity", 4), ("SSS Similarity", 4), ("Hinge", 4),
            ("SSS Cong", 3), ("SAS Cong", 3), ("ASA Cong", 3), ("AAS Cong", 3), ("HL Cong", 3), ("Parallelogram", 3), ("Rhombus", 3),
            ("Rectangle", 3), ("Kite", 3), ("Square", 3), ("Tangent", 3), ("Two Tangents", 3), ("Inscribed", 3), ("Central", 3), ("Intersecting", 3),
            ("Secant", 3), ("Side-Splitter", 3), ("Triangle Angle Bisector", 3), ("Geometric Mean", 3), ("Triangle Midsegment", 3),
            ("Perpendicular Bisector", 3), ("Angle Bisector Theorem", 3), ("Perpendicular Transversal", 2))

    def step_cost(self, why):
        if why == "=":
            return 0
        if self.uniform:
            return 1
        w = why[len("Converse of the "):] if why.startswith("Converse of the ") else why
        for pre, c in self.DEAR:
            if w.startswith(pre):
                return c
        return 1 if w.startswith(self.CHEAP) else 2

    def key(self, n):
        k = self.nkey.get(n)
        if k is not None:
            return k
        if n in self.vec:
            return self._fk(*self.vec[n])
        return self.nodes[n][0]

    def best_nodes(self):
        """key -> cheapest node that states it (cost counts steps with their prices, premises counted once per use)."""
        best, cost = {}, {}
        for _ in range(12):
            moved = False
            for n, (text, why, prem) in enumerate(self.nodes):
                c = self.step_cost(why) + sum(cost.get(self.key(p), 10 ** 6) for p in prem)
                k = self.key(n)
                if c < cost.get(k, 10 ** 9):
                    cost[k], best[k], moved = c, n, True
            if not moved:
                break
        self.cost = cost
        return best

    def proof(self, ids, claim=None, reason=None):
        best = self.best_nodes()
        pick = lambda n: best.get(self.key(n), n)
        ids = [pick(n) for n in ids]
        need, stack = set(), list(ids)
        while stack:
            n = stack.pop()
            if n not in need:
                need.add(n)
                _, why, prem = self.nodes[n]
                if prem and n in self.vec and why.endswith(("Property of Equality", "Property of Congruence", "Angles Theorem")) and not self._chain_eq(n):
                    if self.vec[n][0] == "A" and why.startswith(("Substitution", "Addition", "Subtraction")) and not self._chain(n):
                        self._trim(n)
                stack += [pick(p) for p in self.nodes[n][2]]
        # premises may be newer than the step that uses them, so order by dependency
        order, seen_ids = [], set()

        def visit(n):
            if n not in seen_ids:
                seen_ids.add(n)
                for x in sorted(pick(p) for p in self.nodes[n][2]):
                    visit(x)
                order.append(n)
        for n in ids:
            visit(n)
        rows, seen = [], set()
        for n in order:
            text, why, _ = self.nodes[n]
            if why != "=" and text not in seen:
                seen.add(text)
                rows.append((text, why))
        if claim and (not rows or rows[-1][0] != claim):
            rows.append((claim, reason or "Conclusion"))
        return rows

    # ══ old first-found proof text (kept for reference) ════════════════════════════════════════════════════
    def proof(self, ids, claim=None, reason=None):
        need, stack = set(), list(ids)
        while stack:
            n = stack.pop()
            if n not in need:
                need.add(n)
                _, why, prem = self.nodes[n]
                if prem and n in self.vec and self.vec[n][0] == "A" and why.endswith(("Property of Equality", "Angles Theorem")):
                    if why.startswith(("Substitution", "Addition", "Subtraction")) and not self._chain(n):
                        self._trim(n)
                stack += self.nodes[n][2]
        # premises may be newer than the step that uses them, so order by dependency
        order, seen_ids = [], set()

        def visit(n):
            if n not in seen_ids:
                seen_ids.add(n)
                for x in sorted(self.nodes[n][2]):
                    visit(x)
                order.append(n)
        for n in ids:
            visit(n)
        rows, seen = [], set()
        for n in order:
            text, why, _ = self.nodes[n]
            if why != "=" and text not in seen:
                seen.add(text)
                rows.append((text, why))
        if claim and (not rows or rows[-1][0] != claim):
            rows.append((claim, reason or "Conclusion"))
        return rows

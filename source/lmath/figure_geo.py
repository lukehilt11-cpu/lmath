"""
figure_geo.py — lengths, congruence, similarity, quadrilaterals and circle-length theorems for the figure solver.

Segment lengths are unknowns next to the angles (var_info entries with "seg": True). Static rules come straight from the
drawing and the givens. Rules that depend on what has been *solved* (a right angle that was derived, two angles that turned
out equal, …) run in `deduce`, which the solver calls whenever it stalls: it adds new equations, each carrying the premise
rows that justify it, and the solver carries on. That is how a chain like
    SAS  →  △ABC ≅ △DEF  →  CPCTC  →  Pythagorean  →  a length
ends up as one two-column proof.
"""
import itertools
import math
import re
import time
from fractions import Fraction

import sympy as sp

from .errors import MathError
from .figure import tick

EPS = 0.02


def sk(a, b):
    return "".join(sorted(a + b))


# ══════════════════════════════════════════════════════════════════════
#  equations of every kind
# ══════════════════════════════════════════════════════════════════════

def add_eq(an, eq):
    key = eq["key"]
    if any(e["key"] == key for e in an.eqs):
        return False
    eq.setdefault("premises", [])
    eq.setdefault("terms", [])
    eq.setdefault("total", 0)
    an.eqs.append(eq)
    return True


def add_equal(an, a, b, reason, premises=(), needs=(), key=None):
    if a == b:
        return False
    return add_eq(an, {"kind": "equal", "terms": [a, b], "total": 0, "reason": reason, "premises": list(premises), "needs": list(needs),
                       "key": key or ("equal", frozenset((a, b)), 0)})


def add_poly(an, lhs, rhs, reason, premises=(), needs=(), key=None, text=None, subtext=None, final_reason=None):
    lhs, rhs = sp.sympify(lhs), sp.sympify(rhs)
    expr = sp.expand(lhs - rhs) if not (lhs.has(sp.Pow) or rhs.has(sp.Pow)) else lhs - rhs
    return add_eq(an, {"kind": "poly", "expr": lhs - rhs, "lhs": lhs, "rhs": rhs, "terms": [], "total": 0, "reason": reason,
                       "premises": list(premises), "needs": list(needs), "key": key or ("poly", reason, str(expr)),
                       "text": text, "subtext": subtext, "final_reason": final_reason})


# ══════════════════════════════════════════════════════════════════════
#  lengths
# ══════════════════════════════════════════════════════════════════════

def build_lengths(an):
    pts = an.fig.points
    for a, b in itertools.combinations(sorted(pts), 2):
        if not an._covered(a, b):
            continue
        key = sk(a, b)
        sym = sp.Symbol(f"len_{key}", positive=True)
        an.seglen[key] = sym
        an.var_info[sym] = {"vertex": key[0], "i": -1, "j": -1, "name": key, "geo": math.dist(pts[a], pts[b]), "seg": True}


def L(an, a, b):
    return an.seglen.get(sk(a, b))


def between(an, a, b, c):
    """B strictly between A and C on a line (by the drawing)."""
    p = an.fig.points
    ab, bc, ac = math.dist(p[a], p[b]), math.dist(p[b], p[c]), math.dist(p[a], p[c])
    return ab > an.tol and bc > an.tol and abs(ab + bc - ac) <= max(an.tol, 1e-9 * ac)


def static_rules(an):
    pts = sorted(an.fig.points)
    for a, c in itertools.combinations(pts, 2):
        if L(an, a, c) is None:
            continue
        for b in pts:
            if b in (a, c) or L(an, a, b) is None or L(an, b, c) is None:
                continue
            if between(an, a, b, c):
                add_eq(an, {"kind": "sum", "terms": [L(an, a, c), L(an, a, b), L(an, b, c)], "total": 0, "reason": "Segment Addition Postulate",
                            "key": ("segadd", sk(a, c), b)})


def given_rule(an, g, label, gi):
    """Equations from givens of the lengths / congruence / quadrilateral layer. Returns segment-congruence groups for the isosceles rules."""
    t = g["type"]
    if t == "length":
        a, b = g["seg"]
        add_eq(an, {"kind": "given", "terms": [an.seg_var(a, b)], "total": g["value"], "reason": "Given", "key": ("given", gi)})
    elif t in ("complementary", "supplementary"):
        total = 90 if t == "complementary" else 180
        add_eq(an, {"kind": "sum", "terms": [an.angle_var(g["a"]), an.angle_var(g["b"])], "total": total,
                    "reason": f"Definition of {t} angles", "premises": [label], "key": (t, gi)})
    elif t == "pair":
        add_eq(an, {"kind": "sum", "terms": [an.angle_var(g["a"]), an.angle_var(g["b"])], "total": sp.nsimplify(g["total"]),
                    "reason": "Given", "premises": [label], "key": ("pair", gi)})
    elif t == "greater":
        an.inequalities.append((g["kind"], g["a"], g["b"], label))
    elif t in ("cong_tri", "sim_tri"):
        an.given_tris.append((t, g["a"], g["b"], label))
    elif t == "equilateral":
        A, B, C = g["tri"]
        add_equal(an, an.seg_var(A, B), an.seg_var(B, C), "Definition of an equilateral triangle", [label])
        add_equal(an, an.seg_var(B, C), an.seg_var(C, A), "Definition of an equilateral triangle", [label])
        return [(A + B, B + C, label), (B + C, C + A, label)]
    elif t == "shape":
        an.shapes.append((g["kind"], g["pts"], label))
        shape_rules(an, g["kind"], g["pts"], label, gi)
    elif t == "perp_bisector":
        an.perp_bisectors.append((g["a"], g["b"], label))
    return []


def circle_length_rules(an):
    circle_power_rules(an)
    perp_bisector_rules(an)


# ══════════════════════════════════════════════════════════════════════
#  deduction while solving
# ══════════════════════════════════════════════════════════════════════

def num(sol, sym):
    v = sol.numeric_value(sym)
    return v


def late(an):
    return an.deadline is not None and time.monotonic() > an.deadline


def deduce(an, sol):
    """Add the equations that follow from what is solved so far. True if anything new was added."""
    if late(an):
        return False
    n0 = len(an.eqs)
    right_triangle_rules(an, sol)
    converse_isosceles_rules(an, sol)
    congruence_rules(an, sol)
    isosceles_rules(an, sol)
    if not getattr(an, "fast", False):         # (the construction search screens candidates without the two heaviest rule groups first)
        metric_rules(an, sol)
        similarity_rules(an, sol)
    return len(an.eqs) > n0


def tri_angle(an, tri, V):
    return an._triangle_angles(tri).get(V) if an._triangle_angles(tri) else None


def right_triangle_rules(an, sol):
    for tri in an.triangles():
        angs = an._triangle_angles(tri)
        if not angs:
            continue
        vals = {V: num(sol, s) for V, s in angs.items()}
        sides = {V: L(an, *[x for x in tri if x != V]) for V in tri}     # side opposite V
        if any(v is None for v in sides.values()):
            continue
        right = [V for V, v in vals.items() if v == 90]
        if right:
            C = right[0]
            o = [x for x in tri if x != C]
            hyp, leg1, leg2 = sides[C], sides[o[0]], sides[o[1]]
            name = "△" + "".join(tri)
            needs = [angs[C]]
            # special right triangles first, so they get the credit
            a1, a2 = vals[o[0]], vals[o[1]]
            if a1 == 45 and a2 == 45:
                needs2 = needs + [angs[o[0]], angs[o[1]]]
                add_poly(an, hyp, leg1 * sp.sqrt(2), "45-45-90 Triangle Theorem (the hypotenuse is the leg times √2)", needs=needs2, key=("454590", tri, "h1"))
                add_poly(an, hyp, leg2 * sp.sqrt(2), "45-45-90 Triangle Theorem (the hypotenuse is the leg times √2)", needs=needs2, key=("454590", tri, "h2"))
                add_poly(an, leg1, leg2, "Converse of the Isosceles Triangle Theorem (the base angles are congruent)", needs=needs2, key=("454590", tri, "l"))
            for short, long_ in ((o[0], o[1]), (o[1], o[0])):
                if vals[short] == 30 and vals[long_] == 60:
                    needs2 = needs + [angs[short], angs[long_]]
                    add_poly(an, hyp, 2 * sides[short], "30-60-90 Triangle Theorem (the hypotenuse is twice the short leg)", needs=needs2, key=("306090", tri, "h"))
                    add_poly(an, sides[long_], sides[short] * sp.sqrt(3), "30-60-90 Triangle Theorem (the long leg is the short leg times √3)", needs=needs2, key=("306090", tri, "l"))
            add_poly(an, leg1 ** 2 + leg2 ** 2, hyp ** 2, "Pythagorean Theorem", needs=needs, key=("pyth", tri))
            geometric_mean_rules(an, sol, tri, C)
        else:
            # converse: three known sides that satisfy a² + b² = c²
            ls = {V: num(sol, s) for V, s in sides.items()}
            if all(v is not None for v in ls.values()):
                for V in tri:
                    o = [x for x in tri if x != V]
                    if ls[o[0]] ** 2 + ls[o[1]] ** 2 == ls[V] ** 2 and not isinstance(vals[V], type(None)) or ls[o[0]] ** 2 + ls[o[1]] ** 2 == ls[V] ** 2:
                        add_poly(an, angs[V], 90, "Converse of the Pythagorean Theorem", needs=list(sides.values()), key=("pythconv", tri, V))


def geometric_mean_rules(an, sol, tri, C):
    """Right angle at C and an altitude CH to the hypotenuse AB (CH ⊥ AB known): the geometric-mean theorems."""
    A, B = [x for x in tri if x != C]
    pts = an.fig.points
    for H in pts:
        if H in (A, B, C) or not between(an, A, H, B):
            continue
        if L(an, C, H) is None or L(an, A, H) is None or L(an, B, H) is None:
            continue
        i, j = an.ray_index(H, C), an.ray_index(H, A)
        if i is None or j is None:
            continue
        v = an.var(H, i, j)
        if v is None or num(sol, v) != 90:
            continue
        needs = [an._triangle_angles(tri)[C], v]
        add_poly(an, L(an, C, H) ** 2, L(an, A, H) * L(an, B, H), "Geometric Mean Altitude Theorem (the altitude squared is the product of the two parts of the hypotenuse)",
                 needs=needs, key=("gmalt", tri, H))
        add_poly(an, L(an, A, C) ** 2, L(an, A, H) * L(an, A, B), "Geometric Mean Leg Theorem (a leg squared is its projection times the hypotenuse)", needs=needs, key=("gmleg", tri, H, A))
        add_poly(an, L(an, B, C) ** 2, L(an, B, H) * L(an, A, B), "Geometric Mean Leg Theorem (a leg squared is its projection times the hypotenuse)", needs=needs, key=("gmleg", tri, H, B))


# ══════════════════════════════════════════════════════════════════════
#  what is already equal?  (a small exact linear-algebra index)
# ══════════════════════════════════════════════════════════════════════

class Lin:
    """Exact row-reduced system over the angle/length symbols. `equal(a, b)` answers: does the system force a = b?"""

    def __init__(self):
        self.piv = {}          # pivot symbol -> {sym: Fraction, None: Fraction(const)}   meaning  Σ c·s = const

    def _reduce(self, vec):
        vec = dict(vec)
        changed = True
        while changed:
            changed = False
            for s_, row in self.piv.items():
                c = vec.get(s_)
                if c:
                    for k, v in row.items():
                        vec[k] = vec.get(k, Fraction(0)) - c * v
                    changed = True
        return {k: v for k, v in vec.items() if v}

    def add(self, vec):
        self.__dict__.pop("_canon", None)
        vec = self._reduce(vec)
        keys = [k for k in vec if k is not None]
        if not keys:
            return
        p = min(keys, key=str)
        c = vec[p]
        row = {k: v / c for k, v in vec.items()}
        for s_, r in list(self.piv.items()):
            if r.get(p):
                f = r[p]
                for k, v in row.items():
                    r[k] = r.get(k, Fraction(0)) - f * v
                self.piv[s_] = {k: v for k, v in r.items() if v}
        self.piv[p] = row

    def canon(self, a):
        """The symbol written in terms of the free ones; two symbols are forced equal exactly when their canon is the same."""
        cache = self.__dict__.setdefault("_canon", {})
        if a not in cache:
            cache[a] = tuple(sorted(self._reduce({a: Fraction(1)}).items(), key=lambda kv: str(kv[0])))
        return cache[a]

    def equal(self, a, b):
        return self.canon(a) == self.canon(b)

    def value(self, a):
        r = self._reduce({a: Fraction(1)})
        if list(r) == [None] or not r:
            return -r.get(None, Fraction(0))
        return None


class Track:
    """Row reduction that remembers which input rows each reduced row is made of, so a target's certificate falls out of one pass."""

    def __init__(self):
        self.piv = {}

    def _reduce(self, vec, combo):
        changed = True
        while changed:
            changed = False
            for p, (row, rc) in self.piv.items():
                c = vec.get(p)
                if c:
                    for k, v in row.items():
                        vec[k] = vec.get(k, 0) - c * v
                    for k, v in rc.items():
                        combo[k] = combo.get(k, 0) - c * v
                    changed = True
        return {k: v for k, v in vec.items() if v}, {k: v for k, v in combo.items() if v}

    def add(self, vec, tag):
        vec, combo = self._reduce(dict(vec), {tag: Fraction(1)})
        keys = [k for k in vec if k is not None]
        if not keys:
            return
        p = min(keys, key=str)
        c = vec[p]
        self.piv[p] = ({k: v / c for k, v in vec.items()}, {k: v / c for k, v in combo.items()})

    def support(self, target):
        """Input-row tags whose combination equals `target`, or None if it is not in the span."""
        vec, combo = self._reduce(dict(target), {})
        return None if vec else set(combo)


def _frac(x):
    x = sp.nsimplify(x)
    return Fraction(int(x.p), int(x.q)) if x.is_Rational else None


def eq_row(eq):
    """The equation Σ c·s = const as a dict, or None when it isn't linear with numeric constants."""
    k, t = eq["kind"], eq["terms"]
    vec = {}
    if k == "equal":
        vec = {t[0]: Fraction(1), t[1]: Fraction(-1)}
        const = Fraction(0)
    elif k == "given":
        try:
            v = sp.sympify(eq["total"])
        except Exception:
            return None
        const = _frac(v) if v.is_Rational else None
        if const is None:
            return None
        vec = {t[0]: Fraction(1)}
    elif k == "lin":
        vec = {}
        for c, s_ in zip(eq["coefs"], t):
            vec[s_] = vec.get(s_, Fraction(0)) + Fraction(c)
        const = Fraction(int(eq["total"]))
    elif k == "sum" and eq["reason"] in ("Angle Addition Postulate", "Exterior Angle Theorem", "Arc Addition Postulate", "Segment Addition Postulate"):
        vec = {t[0]: Fraction(1)}
        for s_ in t[1:]:
            vec[s_] = vec.get(s_, Fraction(0)) - 1
        const = Fraction(0)
    elif k == "sum":
        for s_ in t:
            vec[s_] = vec.get(s_, Fraction(0)) + 1
        try:
            const = Fraction(int(eq["total"]))
        except Exception:
            return None
    else:
        return None
    vec = {a: b for a, b in vec.items() if b}
    vec[None] = const
    return vec


def build_index(an, sol):
    lin = Lin()
    for eq in an.eqs:
        r = eq_row(eq)
        if r is not None:
            lin.add(r)
    for sym, (val, _sid) in sol.known.items():
        if sym in an.var_info:
            f = _frac(val) if sp.sympify(val).is_Rational else None
            if f is not None:
                lin.add({sym: Fraction(1), None: f})
    return lin


# ══════════════════════════════════════════════════════════════════════
#  conditions with their justifying rows
# ══════════════════════════════════════════════════════════════════════

class Cond:
    """A fact the solver can justify: `rows` are the statements (with reasons) that are not solver steps, `needs` the quantities whose
    solved steps back it."""

    def __init__(self, rows=(), needs=()):
        self.rows, self.needs = list(rows), list(needs)

    def __add__(self, o):
        return Cond(self.rows + o.rows, self.needs + o.needs)

    def premises(self):
        out, seen = [], set()
        for r in self.rows:
            if r[0] not in seen:
                seen.add(r[0])
                out.append(r)
        return out


class Geo:
    def __init__(self, an, sol):
        self.an, self.sol = an, sol
        self.lin = build_index(an, sol)

    def numeric(self, sym):
        v = self.lin.value(sym)
        return v

    def equal(self, a, b):
        return a is not None and b is not None and (a == b or self.lin.equal(a, b))

    def why(self, a, b):
        """Cond proving sym a equals sym b (assumes self.equal(a, b)). Cached while the facts don't change."""
        an, sol = self.an, self.sol
        cache = getattr(an, "_why_cache", None)
        stamp = (len(an.eqs), len(sol.known))
        if cache is None or cache.get("stamp") != stamp:
            cache = an._why_cache = {"stamp": stamp}
        k = (a, b)
        if k not in cache:
            cache[k] = self._why(a, b)
        return cache[k]

    def _why(self, a, b):
        an, sol = self.an, self.sol
        seg = an.var_info.get(a, {}).get("seg")
        if a == b:
            return Cond([(f"{sol.m(a)} {'≅' if seg else '='} {sol.m(a)}", "Reflexive Property of Congruence" if seg else "Reflexive Property of Equality")])
        from . import figure as F
        rows = F.prove_equal(an, sol, a, b)
        if rows:
            return Cond(rows)
        va, vb = sol.numeric_value(a), sol.numeric_value(b)
        if va is not None and vb is not None and va == vb:
            return Cond([(f"{sol.m(a)} {'≅' if seg else '='} {sol.m(b)}", "Substitution Property of Equality")], needs=[a, b])
        return None

    def segs_eq(self, p, q):
        """Cond for segment p = (a, b) ≅ q = (c, d)."""
        a, b = L(self.an, *p), L(self.an, *q)
        return self.why(a, b) if self.equal(a, b) else None

    def angs_eq(self, a, b):
        return self.why(a, b) if self.equal(a, b) else None


# ══════════════════════════════════════════════════════════════════════
#  triangle congruence, CPCTC
# ══════════════════════════════════════════════════════════════════════

CONG_REASON = {"SSS": "SSS Congruence Postulate", "SAS": "SAS Congruence Postulate", "ASA": "ASA Congruence Postulate",
               "AAS": "AAS Congruence Theorem", "HL": "HL Congruence Theorem"}


def tri_parts(an, tri):
    """sides[(i, j)] segment symbols and angles[i] symbols of a triangle, or None."""
    angs = an._triangle_angles(tri)
    if not angs:
        return None
    sides = {}
    for i, j in ((0, 1), (1, 2), (0, 2)):
        s_ = L(an, tri[i], tri[j])
        if s_ is None:
            return None
        sides[(i, j)] = s_
    return sides, [angs[V] for V in tri]


def try_congruent(G, t1, t2):
    """Which congruence criterion proves △t1 ≅ △t2 (vertex i ↔ vertex i)? Returns (kind, Cond) or None."""
    an = G.an
    p1, p2 = tri_parts(an, t1), tri_parts(an, t2)
    if not p1 or not p2:
        return None
    S1, A1 = p1
    S2, A2 = p2
    se = {k: G.equal(S1[k], S2[k]) for k in S1}
    ae = [G.equal(A1[i], A2[i]) for i in range(3)]
    if not any(se.values()) and not any(ae):
        return None

    def side(i, j):
        k = (min(i, j), max(i, j))
        return k

    def build(kind, sides, angles):
        c = Cond()
        for k in sides:
            sub = G.why(S1[k], S2[k])
            if sub is None:
                return None
            c = c + sub
        for i in angles:
            sub = G.why(A1[i], A2[i])
            if sub is None:
                return None
            c = c + sub
        return kind, c
    if all(se.values()):
        return build("SSS", list(S1), [])
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        if se[side(i, j)] and se[side(i, k)] and ae[i]:
            return build("SAS", [side(i, j), side(i, k)], [i])
    for i, j in ((0, 1), (0, 2), (1, 2)):
        if ae[i] and ae[j] and se[side(i, j)]:
            return build("ASA", [side(i, j)], [i, j])
    for i, j in ((0, 1), (0, 2), (1, 2)):
        k = [x for x in range(3) if x not in (i, j)][0]
        if ae[i] and ae[j] and (se[side(i, k)] or se[side(j, k)]):
            return build("AAS", [side(i, k) if se[side(i, k)] else side(j, k)], [i, j])
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        if G.numeric(A1[i]) == 90 and G.numeric(A2[i]) == 90 and se[side(j, k)] and (se[side(i, j)] or se[side(i, k)]):
            leg = side(i, j) if se[side(i, j)] else side(i, k)
            r = build("HL", [side(j, k), leg], [])
            if r:
                r[1].needs += [A1[i], A2[i]]
                r[1].rows.insert(0, (f"{G.sol.m(A1[i])} = {G.sol.m(A2[i])} = 90°", "Right Angles Are Congruent Theorem"))
            return r
    return None


def cpctc(an, G, t1, t2, kind, cond, label=None, reason=None):
    """Add the equalities that follow from △t1 ≅ △t2. True if any is new."""
    p1, p2 = _parts_by_letters(an, t1), _parts_by_letters(an, t2)
    S1, A1 = p1
    S2, A2 = p2
    new = False
    stmt = f"△{''.join(t1)} ≅ △{''.join(t2)}"
    prem = cond.premises() + [(stmt, label or CONG_REASON[kind])] if cond else [(stmt, label or "Given")]
    needs = cond.needs if cond else []
    why = reason or "CPCTC (corresponding parts of congruent triangles are congruent)"
    for k in S1:
        if not G.equal(S1[k], S2[k]):
            new |= add_equal(an, S1[k], S2[k], why, prem, needs, key=("cpctc", t1, t2, "s", k))
    for i in range(3):
        if not G.equal(A1[i], A2[i]):
            new |= add_equal(an, A1[i], A2[i], why, prem, needs, key=("cpctc", t1, t2, "a", i))
    return new


def congruence_rules(an, sol):
    G = Geo(an, sol)
    tris = an.triangles()
    changed = False
    # triangles the user said are congruent
    for kind, a, b, label in an.given_tris:
        if kind == "cong_tri" and set(a) != set(b) and ("given-cong", a, b) not in an.done_keys:
            if _parts_by_letters(an, a) and _parts_by_letters(an, b):
                an.done_keys.add(("given-cong", a, b))
                changed |= cpctc(an, G, tuple(a), tuple(b), None, None, label="Given")
    for t1, t2 in itertools.combinations(tris, 2):
        if set(t1) == set(t2) or late(an):
            continue
        for perm in itertools.permutations(t2):
            tick()
            key = ("cong", t1, perm)
            if key in an.done_keys:
                continue
            r = _try_perm(G, an, t1, perm)
            if r is None:
                continue
            kind, cond = r
            an.done_keys.add(key)
            changed |= cpctc(an, G, t1, perm, kind, cond)
    return changed


def _try_perm(G, an, t1, t2):
    """Correspondence t1[i] ↔ t2[i]; the triangles are stored sorted, so build the matching parts by letter."""
    p1, p2 = _parts_by_letters(an, t1), _parts_by_letters(an, t2)
    if not p1 or not p2:
        return None
    return try_congruent_letters(G, t1, t2, p1, p2)


def _parts_by_letters(an, tri):
    memo = an.__dict__.get("_memo")
    key = ("parts", tuple(tri))
    if memo is not None and key in memo:
        return memo[key]
    angs = an._triangle_angles(tuple(sorted(tri)))
    if not angs:
        return None
    sides = {}
    for i, j in ((0, 1), (1, 2), (0, 2)):
        s_ = L(an, tri[i], tri[j])
        if s_ is None:
            return None
        sides[(i, j)] = s_
    out = sides, [angs[V] for V in tri]
    if memo is not None:
        memo[key] = out                  # (only a found answer is remembered: lengths can still be added while solving)
    return out


def try_congruent_letters(G, t1, t2, p1, p2):
    """The congruence criterion that proves the correspondence t1[i] ↔ t2[i]; among those that apply, prefer the one
    whose justification does not lean on the triangle angle sum (so a given AAS stays AAS)."""
    an = G.an
    S1, A1 = p1
    S2, A2 = p2
    se = {k: G.equal(S1[k], S2[k]) for k in S1}
    ae = [G.equal(A1[i], A2[i]) for i in range(3)]
    if sum(se.values()) + sum(ae) < 3:
        return None

    def sd(i, j):
        return (min(i, j), max(i, j))

    def build(kind, sides, angles):
        c = Cond()
        for k in sides:
            sub = G.why(S1[k], S2[k])
            if sub is None:
                return None
            c = c + sub
        for i in angles:
            sub = G.why(A1[i], A2[i])
            if sub is None:
                return None
            c = c + sub
        return kind, c
    cands = []
    if all(se.values()):
        cands.append(build("SSS", list(S1), []))
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        if se[sd(i, j)] and se[sd(i, k)] and ae[i]:
            cands.append(build("SAS", [sd(i, j), sd(i, k)], [i]))
    for i, j in ((0, 1), (0, 2), (1, 2)):
        if ae[i] and ae[j] and se[sd(i, j)]:
            cands.append(build("ASA", [sd(i, j)], [i, j]))
    for i, j in ((0, 1), (0, 2), (1, 2)):
        k = [x for x in range(3) if x not in (i, j)][0]
        if ae[i] and ae[j] and (se[sd(i, k)] or se[sd(j, k)]):
            cands.append(build("AAS", [sd(i, k) if se[sd(i, k)] else sd(j, k)], [i, j]))
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        if G.numeric(A1[i]) == 90 and G.numeric(A2[i]) == 90 and se[sd(j, k)] and (se[sd(i, j)] or se[sd(i, k)]):
            leg = sd(i, j) if se[sd(i, j)] else sd(i, k)
            r = build("HL", [sd(j, k), leg], [])
            if r:
                r[1].needs += [A1[i], A2[i]]
                cands.append(r)
    cands = [c for c in cands if c is not None]
    if not cands:
        return None
    order = {"SSS": 0, "SAS": 1, "ASA": 2, "AAS": 3, "HL": 4}

    def cost(c):
        sums = sum(1 for r in c[1].rows if str(r[1]).startswith("Triangle Angle Sum"))
        return (1 if sums else 0, order[c[0]])
    return min(cands, key=cost)


def converse_isosceles_rules(an, sol):
    """Equal angles → equal opposite sides (Converse of the Isosceles Triangle Theorem; Equiangular Triangle Theorem)."""
    G = Geo(an, sol)
    for tri in an.triangles():
        angs = an._triangle_angles(tri)
        if not angs:
            continue
        opp = {V: L(an, *[x for x in tri if x != V]) for V in tri}
        if any(v is None for v in opp.values()):
            continue
        pairs = [(X, Y) for X, Y in itertools.combinations(tri, 2) if G.equal(angs[X], angs[Y])]
        name = "".join(tri)
        if len(pairs) == 3:
            cond = Cond()
            for X, Y in pairs[:2]:
                cond = cond + G.angs_eq(angs[X], angs[Y])
            for X, Y in pairs[:2]:
                add_equal(an, opp[X], opp[Y], "Equiangular Triangle Theorem (an equiangular triangle is equilateral)", cond.premises(), cond.needs, key=("equiang", tri, X, Y))
            add_equal(an, opp[pairs[0][0]], opp[pairs[2][1]], "Equiangular Triangle Theorem (an equiangular triangle is equilateral)", cond.premises(), cond.needs, key=("equiang", tri, "x"))
            continue
        for X, Y in pairs:
            if G.equal(opp[X], opp[Y]):
                continue
            cond = G.angs_eq(angs[X], angs[Y])
            if cond is not None:
                add_equal(an, opp[X], opp[Y], "Converse of the Isosceles Triangle Theorem (sides opposite congruent angles are congruent)",
                          cond.premises(), cond.needs, key=("conviso", tri, X, Y))


# ══════════════════════════════════════════════════════════════════════
#  relations between lines: transitivity, perpendicular transversals
# ══════════════════════════════════════════════════════════════════════

def lname(an, l):
    pts = sorted(an.lines[l]["pts"])
    ends = [p for p in pts if an._is_end_through(p, p)] if False else pts
    return "".join(ends[:2]) if len(ends) >= 2 else "".join(pts)


def _lstmt(an, l1, l2, sym):
    return f"{lname(an, l1)} {sym} {lname(an, l2)}"


def line_relations(an, par_pairs, perp_pairs):
    """Derive parallel/perpendicular facts from the given ones. Returns the (extended) parallel pairs."""
    par = list(par_pairs)

    def has(a, b):
        return any({x, y} == {a, b} for x, y, _ in par)
    # Transitive Property of Parallel Lines
    changed = True
    while changed:
        changed = False
        for (a, b, la), (c, d, lb) in itertools.combinations(list(par), 2):
            for x, y, z, l1, l2 in ((a, b, d, la, lb), (b, a, d, la, lb), (a, b, c, la, lb), (b, a, c, la, lb)):
                pass
            for (x, y1), (y2, z) in itertools.product(((a, b), (b, a)), ((c, d), (d, c))):
                if y1 == y2 and x != z and not has(x, z):
                    prem = [(la, "Given")] if isinstance(la, str) else list(la)
                    prem2 = [(lb, "Given")] if isinstance(lb, str) else list(lb)
                    stmt = _lstmt(an, x, z, "∥")
                    par.append((x, z, [*prem, *prem2, (stmt, "Transitive Property of Parallel Lines")]))
                    changed = True
    # Transitive Property of Perpendicular Lines: two lines perpendicular to the same line are parallel
    for (a, b, la), (c, d, lb) in itertools.combinations(perp_pairs, 2):
        for (x, t1), (z, t2) in itertools.product(((a, b), (b, a)), ((c, d), (d, c))):
            if t1 == t2 and x != z and not has(x, z):
                stmt = _lstmt(an, x, z, "∥")
                par.append((x, z, [(la, "Given"), (lb, "Given"), (stmt, "Transitive Property of Perpendicular Lines")]))
    # Perpendicular Transversal Theorem: t ⊥ l and l ∥ m  ⇒  t ⊥ m
    for (a, b, lp) in perp_pairs:
        for (t, l) in ((a, b), (b, a)):
            for (p, q, lq) in par:
                for (l2, m) in ((p, q), (q, p)):
                    if l2 != l or m == t:
                        continue
                    P = sorted(an.lines[t]["pts"] & an.lines[m]["pts"])
                    if not P:
                        continue
                    V = P[0]
                    for i, j in itertools.combinations(range(len(an.rays.get(V, []))), 2):
                        if {an.line_of_ray(V, i), an.line_of_ray(V, j)} == {t, m}:
                            v = an.var(V, i, j)
                            if v is not None:
                                prem = [(lp, "Given")] if isinstance(lp, str) else list(lp)
                                prem += [(lq, "Given")] if isinstance(lq, str) else list(lq)
                                an._add("given", [v], "90", "Perpendicular Transversal Theorem (a transversal perpendicular to one of two parallel lines is perpendicular to the other)",
                                        prem, key=("ptt", t, m, v))
    return par


# ══════════════════════════════════════════════════════════════════════
#  `prove` goals
# ══════════════════════════════════════════════════════════════════════

def _full(sol, cond, final):
    """needs-steps, then the condition rows, then the conclusion row(s); no repeated statements."""
    rows = []
    if cond.needs:
        rows += sol.proof_rows(sorted(set(cond.needs), key=str))
    rows += cond.premises()
    rows += final
    out, seen = [], set()
    for r in rows:
        if r[0] in seen:
            continue
        seen.add(r[0])
        out.append(r)
    return out


def _seg(a, b):
    return a + b


def angle_pair_relations(an, l1, l2):
    """All (v1, v2, kind, relation) of angle pairs formed by a transversal across lines l1 and l2."""
    out = []
    verts = list(an.rays)
    for V1, V2 in itertools.combinations(verts, 2):
        d12 = (an.fig.points[V2][0] - an.fig.points[V1][0], an.fig.points[V2][1] - an.fig.points[V1][1])
        for a1, c1 in itertools.combinations(range(len(an.rays[V1])), 2):
            for a2, c2 in itertools.combinations(range(len(an.rays[V2])), 2):
                for (ta, tc) in ((a1, c1), (c1, a1)):
                    for (ua, uc) in ((a2, c2), (c2, a2)):
                        la, lb = an.line_of_ray(V1, ta), an.line_of_ray(V2, ua)
                        lc, ld = an.line_of_ray(V1, tc), an.line_of_ray(V2, uc)
                        if None in (la, lb, lc, ld) or la != lb or lc == ld or la == lc:
                            continue
                        if {lc, ld} != {l1, l2}:
                            continue
                        v1, v2 = an.var(V1, a1, c1), an.var(V2, a2, c2)
                        if v1 is None or v2 is None:
                            continue
                        dta, dua = an.rays[V1][ta]["dir"], an.rays[V2][ua]["dir"]
                        dtc, duc = an.rays[V1][tc]["dir"], an.rays[V2][uc]["dir"]
                        sa = dta[0] * dua[0] + dta[1] * dua[1] > 0
                        sc = dtc[0] * duc[0] + dtc[1] * duc[1] > 0
                        i1 = dta[0] * d12[0] + dta[1] * d12[1] > 0
                        i2 = dua[0] * -d12[0] + dua[1] * -d12[1] > 0
                        if sa and sc:
                            out.append((v1, v2, "Corresponding Angles Postulate", "equal"))
                        elif not sa and not sc and i1 and i2:
                            out.append((v1, v2, "Alternate Interior Angles Theorem", "equal"))
                        elif not sa and not sc and not i1 and not i2:
                            out.append((v1, v2, "Alternate Exterior Angles Theorem", "equal"))
                        elif not sa and sc and i1 and i2:
                            out.append((v1, v2, "Consecutive Interior Angles Theorem", "sum"))
                        elif not sa and sc and not i1 and not i2:
                            out.append((v1, v2, "Consecutive Exterior Angles Theorem", "sum"))
    return out


def prove_parallel(G, p1, p2):
    an, sol = G.an, G.sol
    l1, l2 = an.line_of_pair(*p1), an.line_of_pair(*p2)
    if l1 == l2:
        raise MathError("Those are the same line.")
    from . import figure as F
    stmt = f"{p1} ∥ {p2}"
    known = an.par_info.get(frozenset((l1, l2)))
    if known is not None:
        rows = [(known, "Given")] if isinstance(known, str) else list(known)
        return _full(sol, Cond(), rows + ([(stmt, "Given")] if isinstance(known, str) else []))
    rels = angle_pair_relations(an, l1, l2)
    for v1, v2, name, rel in rels:                                   # right angles on a common transversal first
        if G.numeric(v1) == 90 and G.numeric(v2) == 90:
            c = Cond(needs=[v1, v2])
            return _full(sol, c, [(stmt, "Converse of the Perpendicular Transversal Theorem (two lines perpendicular to a transversal are parallel)")])
    best = None
    for v1, v2, name, rel in rels:
        if rel == "equal" and G.equal(v1, v2):
            c = G.why(v1, v2)
            if c is not None:
                rows = _full(sol, c, [(stmt, f"Converse of the {name}")])
                if best is None or len(rows) < len(best):
                    best = rows
        elif rel == "sum" and not G.lin._reduce({v1: Fraction(1), v2: Fraction(1), None: Fraction(180)}):
            rows0 = F.prove_equal(an, sol, v1, v2, sum_total=180)
            if rows0:
                rows = _full(sol, Cond(), rows0 + [(stmt, f"Converse of the {name}")])
                if best is None or len(rows) < len(best):
                    best = rows
    r = prove_parallel_ratio(G, p1, p2)
    if r and (best is None or len(r) <= len(best)):
        return r
    if best:
        return best
    raise MathError(f"I can't prove {stmt}: no pair of angles made by a transversal is forced to be congruent (or supplementary).")


def prove_goal(ctx, fig, an, sol, t, text):
    """New kinds of `prove`. Returns (title, rows) or None when `t` isn't one of them."""
    G = Geo(an, sol)
    m = re.fullmatch(r"tri ((?:[A-Z]\s*){3}) cong tri ((?:[A-Z]\s*){3})", t)
    if m:
        a, b = m.group(1).replace(" ", ""), m.group(2).replace(" ", "")
        p1, p2 = _parts_by_letters(an, a), _parts_by_letters(an, b)
        if not p1 or not p2:
            raise MathError("Both triangles have to be drawn (all three sides, with the angles between them).")
        r = try_congruent_letters(G, a, b, p1, p2)
        if r is None:
            raise MathError(f"I can't prove △{a} ≅ △{b}: none of SSS, SAS, ASA, AAS or HL is satisfied by what is given.")
        kind, cond = r
        stmt = f"△{a} ≅ △{b}"
        return stmt, _full(sol, cond, [(stmt, CONG_REASON[kind])])
    m = re.fullmatch(r"tri ((?:[A-Z]\s*){3}) sim tri ((?:[A-Z]\s*){3})", t)
    if m:
        a, b = m.group(1).replace(" ", ""), m.group(2).replace(" ", "")
        r = try_similar(G, a, b)
        if r is None:
            raise MathError(f"I can't prove △{a} ~ △{b}: neither AA, SAS nor SSS similarity is satisfied by what is given.")
        kind, cond, why = r
        stmt = f"△{a} ~ △{b}"
        return stmt, _full(sol, cond, [(stmt, why)])
    m = re.fullmatch(rf"angle {_ANGP}\s*(?:=|cong)\s*angle {_ANGP}", t)
    if m:
        from . import figure as F
        a, b = m.group(1).replace(" ", ""), m.group(2).replace(" ", "")
        va, vb = an.angle_var(a), an.angle_var(b)
        rows = F.prove_equal(an, sol, va, vb)
        if rows:
            return f"{sol.m(va)} = {sol.m(vb)}", _full(sol, Cond(), rows)
    m = re.fullmatch(r"([A-Z])\s*([A-Z])\s*(?:=|cong)\s*([A-Z])\s*([A-Z])", t)
    if m:
        s1, s2 = (m.group(1), m.group(2)), (m.group(3), m.group(4))
        c = G.segs_eq(s1, s2)
        if c is None:
            raise MathError(f"I can't prove {''.join(s1)} ≅ {''.join(s2)} from the givens.")
        return f"{''.join(s1)} ≅ {''.join(s2)}", _full(sol, c, [])
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) par ([A-Z])\s*([A-Z])", t)
    if m:
        p1, p2 = m.group(1) + m.group(2), m.group(3) + m.group(4)
        return f"{p1} ∥ {p2}", prove_parallel(G, p1, p2)
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) perp ([A-Z])\s*([A-Z])", t)
    if m:
        p1, p2 = m.group(1) + m.group(2), m.group(3) + m.group(4)
        la, lb = an.line_of_pair(*p1), an.line_of_pair(*p2)
        for V, rs in an.rays.items():
            if V in an.lines[la]["pts"] and V in an.lines[lb]["pts"]:
                for i, j in itertools.combinations(range(len(rs)), 2):
                    if {an.line_of_ray(V, i), an.line_of_ray(V, j)} == {la, lb}:
                        v = an.var(V, i, j)
                        if v is not None and G.numeric(v) == 90:
                            return f"{p1} ⊥ {p2}", _full(sol, Cond(needs=[v]), [(f"{p1} ⊥ {p2}", "Definition of perpendicular lines (they form a right angle)")])
        raise MathError(f"I can't prove {p1} ⊥ {p2}: no right angle between them is known.")
    m = re.fullmatch(r"([A-Z]) is (?:the )?midpoint of ([A-Z])\s*([A-Z])", t)
    if m:
        M, A, B = m.groups()
        c = G.segs_eq((A, M), (M, B))
        if c is None or not between(an, A, M, B):
            raise MathError(f"I can't prove {M} is the midpoint of {A}{B}: I need {M} between {A} and {B} and {A}{M} ≅ {M}{B}.")
        stmt = f"{M} is the midpoint of {A}{B}"
        return stmt, _full(sol, c, [(stmt, f"Converse of the Midpoint Theorem ({M} is between {A} and {B} and {A}{M} ≅ {M}{B})")])
    m = re.fullmatch(r"(?:ray )?([A-Z])\s*([A-Z]) bisects angle ((?:[A-Z]\s*){3})", t)
    if m:
        B, D, abc = m.group(1), m.group(2), m.group(3).replace(" ", "")
        A, V, C = abc
        if B != V:
            raise MathError(f"The bisector must start at the vertex {V}.")
        v1, v2 = an.angle_var(A + V + D), an.angle_var(D + V + C)
        c = G.angs_eq(v1, v2)
        if c is None:
            r = prove_more(ctx, fig, an, sol, G, t)
            if r:
                return r
            raise MathError(f"I can't prove {B}{D} bisects ∠{abc}: ∠{A}{V}{D} ≅ ∠{D}{V}{C} isn't forced.")
        stmt = f"{V}{D} bisects ∠{abc}"
        return stmt, _full(sol, c, [(stmt, "Converse of the Angle Bisector Theorem (D is inside the angle and the two angles are congruent)")])
    m = re.fullmatch(r"([A-Z]) is between ([A-Z]) and ([A-Z])", t)
    if m:
        B, A, C = m.groups()
        ls = [L(an, A, B), L(an, B, C), L(an, A, C)]
        vals = [sol.numeric_value(x) if x is not None else None for x in ls]
        if None in vals or vals[0] + vals[1] != vals[2]:
            raise MathError(f"I can't prove {B} is between {A} and {C}: I need the lengths {A}{B} + {B}{C} = {A}{C}.")
        stmt = f"{B} is between {A} and {C}"
        return stmt, _full(sol, Cond(needs=ls), [(f"{A}{B} + {B}{C} = {A}{C}", "Substitution Property of Equality"), (stmt, "Converse of the Segment Addition Postulate")])
    m = re.fullmatch(r"([A-Z]) is in the interior of angle ((?:[A-Z]\s*){3})", t)
    if m:
        D, abc = m.group(1), m.group(2).replace(" ", "")
        A, V, C = abc
        v1, v2, v3 = an.angle_var(A + V + D), an.angle_var(D + V + C), an.angle_var(abc)
        vals = [sol.numeric_value(x) for x in (v1, v2, v3)]
        if None in vals or vals[0] + vals[1] != vals[2]:
            raise MathError(f"I can't prove {D} is inside ∠{abc}: I need m∠{A}{V}{D} + m∠{D}{V}{C} = m∠{abc}.")
        stmt = f"{D} is in the interior of ∠{abc}"
        return stmt, _full(sol, Cond(needs=[v1, v2, v3]), [(f"m∠{A}{V}{D} + m∠{D}{V}{C} = m∠{abc}", "Substitution Property of Equality"),
                                                          (stmt, "Converse of the Angle Addition Postulate")])
    m = re.fullmatch(rf"angle {_ANGP} and angle {_ANGP} are (complementary|supplementary)(?: angles)?", t)
    if m:
        a, b, word = m.group(1).replace(" ", ""), m.group(2).replace(" ", ""), m.group(3)
        total = 90 if word == "complementary" else 180
        from . import figure as F
        rows = F.prove_equal(an, sol, an.angle_var(a), an.angle_var(b), sum_total=total)
        if rows is None:
            raise MathError(f"I can't prove ∠{a} and ∠{b} are {word} from the givens.")
        stmt = f"∠{a} and ∠{b} are {word}"
        return stmt, _full(sol, Cond(), rows + [(stmt, f"Definition of {word} angles")])
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) tan (?:circle )?([A-Z])", t)
    if m:
        a, O = m.group(1) + m.group(2), m.group(3)
        ci = next((k for k, (_, c, _p) in enumerate(an.circles) if c == O), None)
        if ci is None:
            raise MathError(f"There's no circle with centre {O}.")
        on = an._on_circle(ci)
        P_ = a[0] if a[0] in on else (a[1] if a[1] in on else None)
        if P_ is None:
            raise MathError(f"Neither {a[0]} nor {a[1]} is on circle {O}.")
        T = a[1] if P_ == a[0] else a[0]
        i, j = an.ray_index(P_, O), an.ray_index(P_, T)
        v = an.var(P_, i, j) if i is not None and j is not None else None
        if v is None or G.numeric(v) != 90:
            raise MathError(f"I can't prove {a} is tangent to circle {O}: I need ∠{O}{P_}{T} = 90°.")
        stmt = f"{a} is tangent to circle {O}"
        return stmt, _full(sol, Cond(needs=[v]), [(stmt, "Converse of the Tangent-Radius Theorem (a line perpendicular to a radius at its end on the circle is tangent)")])
    r = prove_more(ctx, fig, an, sol, G, t)
    return r


_ANGP = r"((?:[A-Z]\s*){3}|[A-Z](?![A-Z]))"




# ══════════════════════════════════════════════════════════════════════
#  similarity and proportions
# ══════════════════════════════════════════════════════════════════════

def _ratio_cond(G, S1, S2, keys):
    """Cond when the ratios S1[k]/S2[k] are equal for every k in keys, judged by known numeric lengths."""
    sol, an = G.sol, G.an
    vals = []
    inexact = False
    for k in keys:
        a, b = sol.numeric_value(S1[k]), sol.numeric_value(S2[k])
        if a is None or b is None or b == 0:
            return None
        if a.has(sp.Float) or b.has(sp.Float):
            inexact = True
            vals.append(float(a) / float(b))
        else:
            vals.append(sp.Rational(a) / sp.Rational(b) if a.is_Rational and b.is_Rational else a / b)
    if inexact:
        if any(abs(float(v) - float(vals[0])) > 1e-9 * max(1.0, abs(float(vals[0]))) for v in vals):
            return None
        vals[0] = sp.Float(float(vals[0]))
    elif any(v != vals[0] for v in vals):
        return None
    nm = lambda x: an.name(x)
    parts = [f"{nm(S1[k])}/{nm(S2[k])}" for k in keys]
    needs = [S1[k] for k in keys] + [S2[k] for k in keys]
    from .fmt import mstr
    from .figure import _fl_text
    shown = _fl_text(vals[0]) if inexact else mstr(vals[0])
    return Cond([(" = ".join(parts), f"Substitution Property of Equality (each ratio is {'≈ ' if inexact else ''}{shown})")], needs=needs)


def try_similar_letters(G, p1, p2):
    S1, A1 = p1
    S2, A2 = p2
    ae = [G.equal(A1[i], A2[i]) for i in range(3)]

    def sd(i, j):
        return (min(i, j), max(i, j))
    pairs = [(0, 1), (0, 2), (1, 2)]
    for i, j in pairs:
        if ae[i] and ae[j]:
            c = G.why(A1[i], A2[i]) + G.why(A1[j], A2[j])
            return "AA", c, "AA Similarity Postulate"
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        if ae[i]:
            rc = _ratio_cond(G, S1, S2, [sd(i, j), sd(i, k)])
            if rc is not None:
                return "SAS", G.why(A1[i], A2[i]) + rc, "SAS Similarity Theorem"
    rc = _ratio_cond(G, S1, S2, [(0, 1), (0, 2), (1, 2)])
    if rc is not None:
        return "SSS", rc, "SSS Similarity Theorem"
    return None


def try_similar(G, a, b):
    p1, p2 = _parts_by_letters(G.an, a), _parts_by_letters(G.an, b)
    if not p1 or not p2:
        raise MathError("Both triangles have to be drawn (all three sides, with the angles between them).")
    return try_similar_letters(G, p1, p2)


def similarity_rules(an, sol):
    G = Geo(an, sol)
    changed = False
    for kind, a, b, label in an.given_tris:
        if kind == "sim_tri" and ("given-sim", a, b) not in an.done_keys:
            p1, p2 = _parts_by_letters(an, a), _parts_by_letters(an, b)
            if p1 and p2:
                an.done_keys.add(("given-sim", a, b))
                changed |= _apply_similar(an, G, tuple(a), tuple(b), p1, p2, Cond(), "Given")
    for t1, t2 in itertools.combinations(an.triangles(), 2):
        if set(t1) == set(t2) or late(an):
            continue
        for perm in itertools.permutations(t2):
            tick()
            key = ("sim", t1, perm)
            if key in an.done_keys:
                continue
            p1, p2 = _parts_by_letters(an, t1), _parts_by_letters(an, perm)
            if not p1 or not p2:
                continue
            r = try_similar_letters(G, p1, p2)
            if r is None:
                continue
            an.done_keys.add(key)
            _, cond, why = r
            changed |= _apply_similar(an, G, t1, perm, p1, p2, cond, why)
    return changed


def _apply_similar(an, G, t1, t2, p1, p2, cond, why):
    S1, A1 = p1
    S2, A2 = p2
    stmt = f"△{''.join(t1)} ~ △{''.join(t2)}"
    prem = cond.premises() + [(stmt, why)]
    new = False
    for i in range(3):
        if not G.equal(A1[i], A2[i]):
            new |= add_equal(an, A1[i], A2[i], "Corresponding angles of similar triangles are congruent", prem, cond.needs, key=("sim-a", t1, t2, i))
    ks = [(0, 1), (0, 2), (1, 2)]
    for ka, kb in ((ks[0], ks[1]), (ks[0], ks[2])):
        nm = an.name
        new |= add_poly(an, S1[ka] / S2[ka], S1[kb] / S2[kb], "Corresponding sides of similar triangles are proportional", prem, cond.needs,
                        key=("sim-s", t1, t2, ka, kb), text=f"{nm(S1[ka])}/{nm(S2[ka])} = {nm(S1[kb])}/{nm(S2[kb])}")
    return new


def is_mid(G, A, M, B):
    an = G.an
    if L(an, A, M) is None or L(an, M, B) is None:
        return None
    if not between(an, A, M, B):
        return None
    return G.segs_eq((A, M), (M, B))


def metric_rules(an, sol):
    """Midsegment, angle-bisector proportionality, side-splitter (from solved parallel facts)."""
    G = Geo(an, sol)
    trapezoid_midsegment(an, sol, G)
    pts = sorted(an.fig.points)
    for tri in an.triangles():
        tick()
        for A in tri:
            B, C = [x for x in tri if x != A]
            # points on the sides AB and AC
            for D in pts:
                if D in (A, B) or not between(an, A, D, B) or L(an, A, D) is None or L(an, D, B) is None:
                    continue
                for E in pts:
                    if E in (A, C) or not between(an, A, E, C) or L(an, A, E) is None or L(an, E, C) is None or L(an, D, E) is None or L(an, B, C) is None:
                        continue
                    key = ("seg", A, D, E)
                    if key in an.done_keys:
                        continue
                    md, me = is_mid(G, A, D, B), is_mid(G, A, E, C)
                    if md is not None and me is not None:
                        an.done_keys.add(key)
                        prem = md.premises() + me.premises()
                        needs = md.needs + me.needs
                        add_poly(an, L(an, D, E), L(an, B, C) / 2, "Triangle Midsegment Theorem (a midsegment is half the third side)", prem, needs,
                                 key=("midseg-len", A, D, E), text=f"{an.name(L(an, D, E))} = {an.name(L(an, B, C))}/2")
                        for X, Y, Z in ((B, D, A), (C, E, A)):
                            v1 = an.angle_var(f"{A}{D}{E}") if X == B else an.angle_var(f"{A}{E}{D}")
                            v2 = an.angle_var(f"{A}{B}{C}") if X == B else an.angle_var(f"{A}{C}{B}")
                            add_equal(an, v1, v2, "Triangle Midsegment Theorem (the midsegment is parallel to the third side)", prem, needs, key=("midseg-ang", A, D, E, X))
                        continue
                    # side-splitter: DE ∥ BC known
                    lde, lbc = _safe_line(an, D, E), _safe_line(an, B, C)
                    w = an.par_info.get(frozenset((lde, lbc))) if lde is not None and lbc is not None and lde != lbc else None
                    if w is not None:
                        an.done_keys.add(key)
                        prem = list(w) if isinstance(w, list) else [(w, "Given")]
                        nm = an.name
                        add_poly(an, L(an, A, D) / L(an, D, B), L(an, A, E) / L(an, E, C), "Side-Splitter Theorem", prem, [],
                                 key=("splitter", A, D, E), text=f"{nm(L(an, A, D))}/{nm(L(an, D, B))} = {nm(L(an, A, E))}/{nm(L(an, E, C))}")
        # angle bisector proportionality: AD with D on BC and ∠BAD ≅ ∠DAC
        for A in tri:
            B, C = [x for x in tri if x != A]
            for D in pts:
                if D in (B, C) or not between(an, B, D, C) or L(an, A, D) is None or L(an, B, D) is None or L(an, D, C) is None:
                    continue
                key = ("bisprop", A, D)
                if key in an.done_keys:
                    continue
                try:
                    v1, v2 = an.angle_var(f"{B}{A}{D}"), an.angle_var(f"{D}{A}{C}")
                except MathError:
                    continue
                c = G.angs_eq(v1, v2)
                if c is not None:
                    an.done_keys.add(key)
                    prem = c.premises() + [(f"{A}{D} bisects ∠{B}{A}{C}", "Converse of the Angle Bisector Theorem")]
                    nm = an.name
                    add_poly(an, L(an, B, D) / L(an, D, C), L(an, A, B) / L(an, A, C), "Triangle Angle Bisector Proportionality Theorem", prem, c.needs,
                             key=("bisprop-eq", A, D), text=f"{nm(L(an, B, D))}/{nm(L(an, D, C))} = {nm(L(an, A, B))}/{nm(L(an, A, C))}")


def trapezoid_midsegment(an, sol, G):
    pts = sorted(an.fig.points)
    for kind, shape, label in an.shapes:
        if kind not in ("trapezoid", "isosceles trapezoid") or len(shape) != 4:
            continue
        A, B, C, D = shape
        for M in pts:
            if M in (B, C) or not between(an, B, M, C):
                continue
            for N in pts:
                if N in (D, A) or not between(an, D, N, A) or L(an, M, N) is None:
                    continue
                key = ("trapmid", shape, M, N)
                if key in an.done_keys:
                    continue
                cm, cn = is_mid(G, B, M, C), is_mid(G, D, N, A)
                if cm is None or cn is None or L(an, A, B) is None or L(an, C, D) is None:
                    continue
                an.done_keys.add(key)
                nm = an.name
                add_poly(an, L(an, M, N), (L(an, A, B) + L(an, C, D)) / 2, "Trapezoid Midsegment Theorem (the midsegment is the average of the bases)",
                         cm.premises() + cn.premises() + [(label, "Given")], cm.needs + cn.needs, key=key,
                         text=f"{nm(L(an, M, N))} = ({nm(L(an, A, B))} + {nm(L(an, C, D))})/2")


def _safe_line(an, a, b):
    try:
        return an.line_of_pair(a, b)
    except MathError:
        return None


def prove_parallel_ratio(G, p1, p2):
    """Converse of the Side-Splitter Theorem: D on AB, E on AC with AD/DB = AE/EC (known lengths) ⇒ DE ∥ BC."""
    an, sol = G.an, G.sol
    l1, l2 = an.line_of_pair(*p1), an.line_of_pair(*p2)
    pts = sorted(an.fig.points)
    stmt = f"{p1} ∥ {p2}"
    for tri in an.triangles():
        for A in tri:
            B, C = [x for x in tri if x != A]
            for lde, lbc in ((l1, l2), (l2, l1)):
                if not {B, C} <= an.lines[lbc]["pts"]:
                    continue
                for D in pts:
                    for E in pts:
                        if D in (A, B) or E in (A, C) or not (between(an, A, D, B) and between(an, A, E, C)):
                            continue
                        if not {D, E} <= an.lines[lde]["pts"]:
                            continue
                        ls = [L(an, A, D), L(an, D, B), L(an, A, E), L(an, E, C)]
                        if None in ls:
                            continue
                        v = [sol.numeric_value(x) for x in ls]
                        if None in v or v[1] == 0 or v[3] == 0 or v[0] / v[1] != v[2] / v[3]:
                            continue
                        rows = [(f"{an.name(ls[0])}/{an.name(ls[1])} = {an.name(ls[2])}/{an.name(ls[3])}", "Substitution Property of Equality (the ratios are equal)")]
                        return _full(sol, Cond(needs=ls), rows + [(stmt, "Converse of the Side-Splitter Theorem")])
    return None


def prove_more(ctx, fig, an, sol, G, t):
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) bisects angle ((?:[A-Z]\s*){3})", t)
    return None


# ══════════════════════════════════════════════════════════════════════
#  polygons and quadrilaterals
# ══════════════════════════════════════════════════════════════════════

def _ang(an, a, v, c):
    try:
        return an.angle_var(f"{a}{v}{c}")
    except MathError:
        return None


def _diag_point(an, A, C, B, D):
    """Labelled point where diagonals AC and BD cross (strictly inside both), with all four half-lengths drawn."""
    for E in sorted(an.fig.points):
        if E in (A, B, C, D):
            continue
        if between(an, A, E, C) and between(an, B, E, D) and None not in (L(an, A, E), L(an, E, C), L(an, B, E), L(an, E, D)):
            return E
    return None


def shape_rules(an, kind, pts, label, gi):
    n = len(pts)
    P = list(pts)
    for p in P:
        if p not in an.fig.points:
            raise MathError(f"There's no point {p} in the figure.")
    prem = [label]

    def side(i):
        return L(an, P[i % n], P[(i + 1) % n])

    def corner(i):
        return _ang(an, P[(i - 1) % n], P[i % n], P[(i + 1) % n])

    def eq_(a, b, reason, key):
        if a is not None and b is not None:
            add_equal(an, a, b, reason, prem, key=key)

    def sum_(vs, total, reason, key):
        if all(v is not None for v in vs):
            add_eq(an, {"kind": "sum", "terms": list(vs), "total": total, "reason": reason, "premises": prem, "key": ("sum", frozenset(vs), total)})

    def right(v, reason, key):
        if v is not None:
            an._add("given", [v], "90", reason, prem, key=key)
    if n >= 4 and kind != "polygon":
        pass
    cs = [corner(i) for i in range(n)]
    if all(c is not None for c in cs) and n >= 4:
        add_eq(an, {"kind": "sum", "terms": cs, "total": (n - 2) * 180, "reason": "Polygon Interior Angle Sum Theorem", "premises": prem,
                    "key": ("polysum", pts)})
    ext = []
    for i in range(n):
        V, Pv, Nx = P[i], P[(i - 1) % n], P[(i + 1) % n]
        try:
            iN, iP = an.ray_index(V, Nx), an.ray_index(V, Pv)
            io = an.opposite(V, iP) if iP is not None else None
            ext.append(an.var(V, iN, io) if iN is not None and io is not None else None)
        except (MathError, KeyError, TypeError):
            ext.append(None)
    if n >= 3 and all(e is not None for e in ext):
        add_eq(an, {"kind": "sum", "terms": ext, "total": 360, "reason": "Polygon Exterior Angle Sum Theorem", "premises": prem, "key": ("extsum", pts)})
    if n != 4:
        return
    A, B, C, D = P
    ab, bc, cd, da = (side(i) for i in range(4))
    a_, b_, c_, d_ = cs
    para = kind in ("parallelogram", "rhombus", "rectangle", "square")
    if para:
        for x, y in ((ab, cd), (bc, da)):
            eq_(x, y, "Parallelogram Opposite Sides Congruent Theorem", ("pos", pts, x, y))
        eq_(a_, c_, "Parallelogram Opposite Angles Congruent Theorem", ("poa", pts, 0))
        eq_(b_, d_, "Parallelogram Opposite Angles Congruent Theorem", ("poa", pts, 1))
        for i in range(4):
            sum_([cs[i], cs[(i + 1) % 4]], 180, "Parallelogram Consecutive Angles Supplementary Theorem", None)
        E = _diag_point(an, A, C, B, D)
        if E:
            eq_(L(an, A, E), L(an, E, C), "Parallelogram Diagonals Bisect Theorem", ("pdb", pts, 0))
            eq_(L(an, B, E), L(an, E, D), "Parallelogram Diagonals Bisect Theorem", ("pdb", pts, 1))
        for p, q, r, t_ in ((A, B, C, D), (B, C, D, A)):
            try:
                an.extra_parallel.append((an.line_of_pair(p, q), an.line_of_pair(r, t_), label))
            except MathError:
                pass
    if kind in ("rhombus", "square"):
        why = "Square Corollary / Properties Theorem" if kind == "square" else "Rhombus Four Congruent Sides Theorem"
        eq_(ab, bc, why, ("r4", pts, 0))
        eq_(bc, cd, why, ("r4", pts, 1))
        eq_(cd, da, why, ("r4", pts, 2))
        E = _diag_point(an, A, C, B, D)
        if E:
            rp = "Square Corollary / Properties Theorem" if kind == "square" else "Rhombus Perpendicular Diagonals Theorem"
            right(_ang(an, A, E, B), rp, ("rpd", pts, 0))
            ba = "Square Corollary / Properties Theorem" if kind == "square" else "Rhombus Angle Bisector Diagonals Theorem"
            for V, pr, nx, X in ((A, D, B, C), (C, B, D, A), (B, A, C, D), (D, C, A, B)):
                eq_(_ang(an, pr, V, X), _ang(an, X, V, nx), ba, ("rab", pts, V))
    if kind in ("rectangle", "square"):
        why = "Square Corollary / Properties Theorem" if kind == "square" else "Rectangle Four Right Angles Theorem"
        for i, c in enumerate(cs):
            right(c, why, ("r90", pts, i))
        wd = "Square Corollary / Properties Theorem" if kind == "square" else "Rectangle Congruent Diagonals Theorem"
        eq_(L(an, A, C), L(an, B, D), wd, ("rcd", pts))
    if kind in ("trapezoid", "isosceles trapezoid"):
        try:
            an.extra_parallel.append((an.line_of_pair(A, B), an.line_of_pair(C, D), label))
        except MathError:
            pass
    if kind == "isosceles trapezoid":
        eq_(bc, da, "Definition of an isosceles trapezoid (the legs are congruent)", ("itl", pts))
        eq_(a_, b_, "Isosceles Trapezoid Base Angles Theorem", ("itb", pts, 0))
        eq_(d_, c_, "Isosceles Trapezoid Base Angles Theorem", ("itb", pts, 1))
        eq_(L(an, A, C), L(an, B, D), "Isosceles Trapezoid Congruent Diagonals Theorem", ("itd", pts))
    if kind == "kite":
        eq_(ab, da, "Definition of a kite (two pairs of adjacent congruent sides)", ("kd", pts, 0))
        eq_(bc, cd, "Definition of a kite (two pairs of adjacent congruent sides)", ("kd", pts, 1))
        eq_(b_, d_, "Kite Opposite Angles Theorem", ("ko", pts))
        E = _diag_point(an, A, C, B, D)
        if E:
            right(_ang(an, A, E, B), "Kite Perpendicular Diagonals Theorem", ("kpd", pts))


def perp_bisector_rules(an):
    for a, b, label in an.perp_bisectors:
        la, lb = _safe_line(an, *a), _safe_line(an, *b)
        if la is None or lb is None:
            continue
        common = sorted(an.lines[la]["pts"] & an.lines[lb]["pts"])
        if not common:
            continue
        M = common[0]
        A, B = [p for p in b if p != M][:2] if M in b else (b[0], b[1])
        add_equal(an, L(an, A, M) if L(an, A, M) else None, L(an, M, B) if L(an, M, B) else None, "Definition of a perpendicular bisector (it bisects the segment)", [label], key=("pb-mid", a, b)) \
            if L(an, A, M) is not None and L(an, M, B) is not None else None
        for P_ in sorted(an.lines[la]["pts"]):
            if P_ in (M, A, B):
                continue
            if L(an, P_, A) is not None and L(an, P_, B) is not None:
                add_equal(an, L(an, P_, A), L(an, P_, B), "Perpendicular Bisector Theorem (a point on the perpendicular bisector is equidistant from the endpoints)", [label], key=("pbt", a, b, P_))
        for i, j in itertools.combinations(range(len(an.rays.get(M, []))), 2):
            if {an.line_of_ray(M, i), an.line_of_ray(M, j)} == {la, lb}:
                v = an.var(M, i, j)
                if v is not None:
                    an._add("given", [v], "90", "Perpendicular Lines Form Right Angles Theorem", [label], key=("pb-right", a, b, v))


# ══════════════════════════════════════════════════════════════════════
#  circles: lengths
# ══════════════════════════════════════════════════════════════════════

def circle_power_rules(an):
    pts = an.fig.points
    givens = an.fig.all_givens()
    for ci, (_, O, _A) in enumerate(an.circles):
        r = math.dist(pts[O], pts[_A])
        on = an._on_circle(ci)
        # chords crossing inside
        chords = [(a, b) for a, b in itertools.combinations(sorted(on), 2) if L(an, a, b) is not None]
        for (a, b), (c, d) in itertools.combinations(chords, 2):
            if len({a, b, c, d}) < 4:
                continue
            for Pn in sorted(pts):
                if Pn in on or Pn == O or not (between(an, a, Pn, b) and between(an, c, Pn, d)):
                    continue
                ls = [L(an, Pn, x) for x in (a, b, c, d)]
                if None in ls:
                    continue
                nm = an.name
                add_poly(an, ls[0] * ls[1], ls[2] * ls[3], "Intersecting Chords Theorem", key=("chords", ci, a, b, c, d, Pn),
                         text=f"{nm(ls[0])}·{nm(ls[1])} = {nm(ls[2])}·{nm(ls[3])}")
        # secants and tangents from an outside point
        for Pn in sorted(pts):
            if Pn == O or Pn in on or math.dist(pts[O], pts[Pn]) <= r + an.tol:
                continue
            secs = []
            for a, b in itertools.combinations(sorted(on), 2):
                near, far = (a, b) if math.dist(pts[Pn], pts[a]) < math.dist(pts[Pn], pts[b]) else (b, a)
                if between(an, Pn, near, far) and None not in (L(an, Pn, near), L(an, Pn, far)):
                    secs.append((near, far))
            tans = []
            for g in givens:
                if g["type"] == "tangent" and g["circle"] == O and Pn in g["a"]:
                    T = g["a"][0] if g["a"][1] == Pn else g["a"][1]
                    if T in on and L(an, Pn, T) is not None:
                        tans.append((T, g.get("label") or given_text_g(g)))
            nm = an.name
            for (a, b), (c, d) in itertools.combinations(secs, 2):
                if len({a, b, c, d}) < 4:
                    continue
                add_poly(an, L(an, Pn, a) * L(an, Pn, b), L(an, Pn, c) * L(an, Pn, d), "Intersecting Secants Theorem", key=("secants", ci, Pn, a, b, c, d),
                         text=f"{nm(L(an, Pn, a))}·{nm(L(an, Pn, b))} = {nm(L(an, Pn, c))}·{nm(L(an, Pn, d))}")
            for T, lab in tans:
                for a, b in secs:
                    add_poly(an, L(an, Pn, T) ** 2, L(an, Pn, a) * L(an, Pn, b), "Secant-Tangent Theorem", [lab], key=("sectan", ci, Pn, T, a, b),
                             text=f"{nm(L(an, Pn, T))}² = {nm(L(an, Pn, a))}·{nm(L(an, Pn, b))}")
            for (t1, l1), (t2, l2) in itertools.combinations(tans, 2):
                add_equal(an, L(an, Pn, t1), L(an, Pn, t2), "Two Tangents from Exterior Point Theorem", [l1, l2], key=("twotan", ci, Pn, t1, t2))


def given_text_g(g):
    from .figure import given_text
    return given_text(g)


# ══════════════════════════════════════════════════════════════════════
#  more `prove` goals: shapes, inequalities, perpendicular bisectors
# ══════════════════════════════════════════════════════════════════════

def _ns(G, rows):
    out, seen = [], set()
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            out.append(r)
    return out


def _angc(G, a, v, c):
    return _ang(G.an, a, v, c)


def _all(*conds):
    out = Cond()
    for c in conds:
        if c is None:
            return None
        out = out + c
    return out


def _sum180(G, v1, v2):
    from . import figure as F
    if v1 is None or v2 is None:
        return None
    rows = F.prove_equal(G.an, G.sol, v1, v2, sum_total=180)
    return Cond(rows) if rows else None


def shape_proof(G, kind, pts):
    """(Cond, reason) showing ABCD is a `kind`, or None."""
    an, sol = G.an, G.sol
    A, B, C, D = pts
    sd = [(A, B), (B, C), (C, D), (D, A)]
    cs = [_angc(G, D, A, B), _angc(G, A, B, C), _angc(G, B, C, D), _angc(G, C, D, A)]
    E = _diag_point(an, A, C, B, D)

    def parallelogram():
        cands = []
        c = _all(G.segs_eq(sd[0], sd[2]), G.segs_eq(sd[1], sd[3]))
        if c is not None:
            cands.append((c, "Converse of the Parallelogram Opposite Sides Congruent Theorem"))
        if None not in cs:
            c = _all(G.angs_eq(cs[0], cs[2]), G.angs_eq(cs[1], cs[3]))
            if c is not None:
                cands.append((c, "Converse of the Parallelogram Opposite Angles Congruent Theorem"))
            c = _all(_sum180(G, cs[0], cs[1]), _sum180(G, cs[1], cs[2]), _sum180(G, cs[2], cs[3]))
            if c is not None:
                cands.append((c, "Converse of the Parallelogram Consecutive Angles Supplementary Theorem"))
        if E:
            c = _all(G.segs_eq((A, E), (E, C)), G.segs_eq((B, E), (E, D)))
            if c is not None:
                cands.append((c, "Converse of the Parallelogram Diagonals Bisect Theorem"))
        return min(cands, key=lambda x: len(_full(sol, x[0], []))) if cands else None

    def rows_of(r, stmt):
        c, why = r
        return Cond(c.rows + [(stmt, why)], c.needs)
    if kind == "parallelogram":
        return parallelogram()
    if kind == "kite":
        c = _all(G.segs_eq((A, B), (D, A)), G.segs_eq((C, B), (C, D)))
        return (c, "Definition of a kite (two pairs of adjacent congruent sides)") if c is not None else None
    if kind in ("trapezoid", "isosceles trapezoid"):
        try:
            rows = prove_parallel(G, A + B, C + D)
        except MathError:
            return None
        base = Cond(rows)
        if kind == "trapezoid":
            return base, "Definition of a trapezoid (exactly the bases are parallel)"
        if None not in cs:
            c = _all(G.angs_eq(cs[0], cs[1]), G.angs_eq(cs[3], cs[2]))
            if c is not None:
                return base + c, "Converse of the Isosceles Trapezoid Base Angles Theorem"
        c = G.segs_eq((A, C), (B, D))
        if c is not None:
            return base + c, "Converse of the Isosceles Trapezoid Congruent Diagonals Theorem"
        return None
    pg = parallelogram()
    if pg is None:
        # a rhombus or a rectangle can also be shown from its own definition
        if kind in ("rhombus", "square"):
            c = _all(G.segs_eq(sd[0], sd[1]), G.segs_eq(sd[1], sd[2]), G.segs_eq(sd[2], sd[3]))
            if c is not None and kind == "rhombus":
                return c, "Definition of a rhombus (four congruent sides)"
        if kind in ("rectangle", "square") and None not in cs and all(G.numeric(x) == 90 for x in cs):
            return Cond(needs=cs), "Definition of a rectangle (four right angles)"
        return None
    base = Cond(pg[0].rows + [(f"{A}{B}{C}{D} is a parallelogram", pg[1])], pg[0].needs)
    if kind == "rhombus" or kind == "square":
        opts = []
        if E:
            v = _angc(G, A, E, B)
            if v is not None and G.numeric(v) == 90:
                opts.append((Cond(needs=[v]), "Converse of the Rhombus Perpendicular Diagonals Theorem"))
            dv1, dv2 = _angc(G, D, A, C), _angc(G, C, A, B)
            if dv1 is not None and dv2 is not None:
                c = G.angs_eq(dv1, dv2)
                if c is not None:
                    opts.append((c, "Converse of the Rhombus Angle Bisector Diagonals Theorem"))
        c = G.segs_eq(sd[0], sd[1])
        if c is not None:
            opts.append((c, "Definition of a rhombus (a parallelogram with two adjacent congruent sides)"))
        rh = min(opts, key=lambda o: len(_full(sol, o[0], []))) if opts else None
        if rh is None:
            return None
        base = base + Cond(rh[0].rows + [(f"{A}{B}{C}{D} is a rhombus", rh[1])], rh[0].needs)
        if kind == "rhombus":
            return base, "Definition of a rhombus"
        if cs[0] is not None and G.numeric(cs[0]) == 90:
            return base + Cond(needs=[cs[0]]), "Definition of a square (a rhombus with a right angle)"
        return None
    if kind == "rectangle":
        c = G.segs_eq((A, C), (B, D))
        if c is not None:
            return base + c, "Converse of the Rectangle Congruent Diagonals Theorem"
        if cs[0] is not None and G.numeric(cs[0]) == 90:
            return base + Cond(needs=[cs[0]]), "Definition of a rectangle (a parallelogram with a right angle)"
    return None


def _cmp(G, p, q):
    """Cond for p > q (symbols), from known numbers or a given inequality."""
    an, sol = G.an, G.sol
    vp, vq = sol.numeric_value(p), sol.numeric_value(q)
    if vp is not None and vq is not None and float(vp) > float(vq):
        return Cond([(f"{sol.m(p)} > {sol.m(q)}", f"Substitution Property of Equality ({sol.m(p)} = {_dt(vp)}, {sol.m(q)} = {_dt(vq)})")], needs=[p, q])
    for kind, a, b, label in an.inequalities:
        try:
            sa = an.seg_var(a[0], a[1]) if kind == "seg" else an.angle_var(a)
            sb = an.seg_var(b[0], b[1]) if kind == "seg" else an.angle_var(b)
        except MathError:
            continue
        if sa == p and sb == q:
            return Cond([(label, "Given")])
    return None


def _dt(v):
    from .figure import _fl_text
    return _fl_text(v) if sp.sympify(v).has(sp.Float) else str(v)


def hinge_proof(G, kind, x, y):
    """x > y where x, y are the third sides (Hinge) or the included angles (Converse of the Hinge Theorem)."""
    an, sol = G.an, G.sol
    tris = an.triangles()
    for t1, t2 in itertools.permutations(tris, 2):
        for perm in itertools.permutations(t2):
            p1, p2 = _parts_by_letters(an, t1), _parts_by_letters(an, perm)
            if not p1 or not p2:
                continue
            S1, A1 = p1
            S2, A2 = p2
            for i in range(3):
                j, k = [q for q in range(3) if q != i]
                sd = lambda a, b: (min(a, b), max(a, b))
                if not (G.equal(S1[sd(i, j)], S2[sd(i, j)]) and G.equal(S1[sd(i, k)], S2[sd(i, k)])):
                    continue
                third1, third2 = S1[sd(j, k)], S2[sd(j, k)]
                ang1, ang2 = A1[i], A2[i]
                sides = _all(G.why(S1[sd(i, j)], S2[sd(i, j)]), G.why(S1[sd(i, k)], S2[sd(i, k)]))
                if sides is None:
                    continue
                if kind == "seg" and (third1, third2) == (x, y):
                    c = _cmp(G, ang1, ang2)
                    why = "Hinge Theorem (two sides of one triangle are congruent to two sides of another, and the included angles are unequal)"
                    stmt = f"{sol.m(x)} > {sol.m(y)}"
                elif kind == "ang" and (ang1, ang2) == (x, y):
                    c = _cmp(G, third1, third2)
                    why = "Converse of the Hinge Theorem (the longer third side is opposite the larger included angle)"
                    stmt = f"{sol.m(x)} > {sol.m(y)}"
                else:
                    continue
                if c is not None:
                    return Cond(sides.rows + c.rows + [(stmt, why)], sides.needs + c.needs)
    return None


def prove_more(ctx, fig, an, sol, G, t):
    m = re.fullmatch(rf"angle {_ANGP} and angle {_ANGP} are vertical(?: angles)?", t)
    if m:
        x, y = m.group(1).replace(" ", ""), m.group(2).replace(" ", "")
        if len(x) == 3 and len(y) == 3 and x[1] == y[1]:
            V, pts = x[1], an.fig.points

            def th(p_):
                return math.atan2(pts[p_][1] - pts[V][1], pts[p_][0] - pts[V][0])

            def opp(p_, q_):
                d = abs(th(p_) - th(q_)) % (2 * math.pi)
                return abs(min(d, 2 * math.pi - d) - math.pi) < 0.05
            if (opp(x[0], y[0]) and opp(x[2], y[2])) or (opp(x[0], y[2]) and opp(x[2], y[0])):
                va, vb = an.angle_var(x), an.angle_var(y)
                stmt = f"∠{x} and ∠{y} are vertical angles"
                return stmt, [(stmt, "Definition of vertical angles (their sides are opposite rays)"),
                              (f"{sol.m(va)} = {sol.m(vb)}", "Vertical Angles Theorem (vertical angles are congruent)")]
        raise MathError(f"I can't prove ∠{x} and ∠{y} are vertical angles. Being congruent isn't enough: the Converse of the Vertical Angles Theorem "
                        "is false (for example, the two angles of a linear pair can both be 90°). Vertical angles need sides that are opposite rays.")
    m = re.fullmatch(r"([A-Z]),?\s*([A-Z]),?\s*([A-Z]) are collinear", t)
    if m:
        A, B, C = m.groups()
        from . import figure as F
        for D in sorted(an.fig.points):
            if D in (A, B, C):
                continue
            v1, v2 = _ang(an, A, B, D), _ang(an, D, B, C)
            if v1 is None or v2 is None:
                continue
            rows = F.prove_equal(an, sol, v1, v2, sum_total=180)
            if rows:
                stmt = f"{A}, {B}, {C} are collinear"
                return stmt, _full(sol, Cond(), rows + [(stmt, "Converse of the Linear Pair Postulate (adjacent supplementary angles have opposite noncommon rays)")])
        raise MathError(f"I can't prove {A}, {B}, {C} are collinear: no pair of adjacent angles at {B} is forced to add to 180°.")
    m = re.fullmatch(r"(?:ray )?([A-Z])\s*([A-Z]) bisects angle ((?:[A-Z]\s*){3})", t)
    if m and m.group(1) == m.group(3).replace(" ", "")[1]:
        V, D, abc = m.group(1), m.group(2), m.group(3).replace(" ", "")
        A, _, C = abc
        ls = [L(an, A, V), L(an, V, C), L(an, A, D), L(an, D, C)] if False else None
        if between(an, A, D, C) and None not in (L(an, A, D), L(an, D, C), L(an, V, A), L(an, V, C)):
            ls = [L(an, A, D), L(an, D, C), L(an, V, A), L(an, V, C)]
            v = [sol.numeric_value(x) for x in ls]
            if None not in v and v[1] != 0 and v[3] != 0 and sp.nsimplify(v[0] / v[1]) == sp.nsimplify(v[2] / v[3]):
                nm = an.name
                rows = [(f"{nm(ls[0])}/{nm(ls[1])} = {nm(ls[2])}/{nm(ls[3])}", "Substitution Property of Equality (the ratios are equal)")]
                stmt = f"{V}{D} bisects ∠{abc}"
                return stmt, _full(sol, Cond(needs=ls), rows + [(stmt, "Converse of the Triangle Angle Bisector Proportionality Theorem")])
    m = re.fullmatch(r"((?:[A-Z]\s*){4}) is (?:a |an )?(isosceles trapezoid|parallelogram|rhombus|rectangle|square|trapezoid|kite)", t)
    if m:
        pts, kind = m.group(1).replace(" ", ""), m.group(2)
        r = shape_proof(G, kind, pts)
        if r is None:
            raise MathError(f"I can't prove {pts} is a {kind} from what is given (and what the drawing's sides and diagonals show).")
        c, why = r
        stmt = f"{pts} is a {kind}"
        return stmt, _full(sol, c, [(stmt, why)])
    m = re.fullmatch(r"([A-Z]) is on (?:the )?perp bisector of ([A-Z])\s*([A-Z])", t)
    if m:
        Pn, A, B = m.groups()
        c = G.segs_eq((Pn, A), (Pn, B))
        if c is None:
            raise MathError(f"I can't prove {Pn} is on the perpendicular bisector of {A}{B}: {Pn}{A} ≅ {Pn}{B} isn't forced.")
        stmt = f"{Pn} is on the perpendicular bisector of {A}{B}"
        return stmt, _full(sol, c, [(stmt, "Converse of the Perpendicular Bisector Theorem (a point equidistant from the endpoints is on the perpendicular bisector)")])
    m = re.fullmatch(r"([A-Z])\s*([A-Z])\s*\+\s*([A-Z])\s*([A-Z])\s*>\s*([A-Z])\s*([A-Z])", t)
    if m:
        a, b, c3 = m.group(1) + m.group(2), m.group(3) + m.group(4), m.group(5) + m.group(6)
        ls = [an.seg_var(*a), an.seg_var(*b), an.seg_var(*c3)]
        vals = [sol.numeric_value(x) for x in ls]
        if None in vals:
            raise MathError("I need the three side lengths to be known numbers.")
        if not float(vals[0]) + float(vals[1]) > float(vals[2]):
            raise MathError(f"That isn't true here: {_dt(vals[0])} + {_dt(vals[1])} is not greater than {_dt(vals[2])}.")
        stmt = f"{a} + {b} > {c3}"
        return stmt, _full(sol, Cond(needs=ls), [(stmt, "Triangle Inequality Theorem (the sum of two sides of a triangle is greater than the third)"),
                                                 (f"{_dt(vals[0])} + {_dt(vals[1])} = {_dt(float(vals[0]) + float(vals[1]))} > {_dt(vals[2])}", "Substitution Property of Equality")])
    m = re.fullmatch(r"(?:([A-Z])\s*([A-Z])\s*>\s*([A-Z])\s*([A-Z])|angle ((?:[A-Z]\s*){3})\s*>\s*angle ((?:[A-Z]\s*){3}))", t)
    if m:
        if m.group(1):
            kind, x, y = "seg", an.seg_var(m.group(1), m.group(2)), an.seg_var(m.group(3), m.group(4))
        else:
            kind, x, y = "ang", an.angle_var(m.group(5).replace(" ", "")), an.angle_var(m.group(6).replace(" ", ""))
        stmt = f"{sol.m(x)} > {sol.m(y)}"
        c = _cmp(G, x, y)
        if c is not None:
            return stmt, _full(sol, c, [])
        h = hinge_proof(G, kind, x, y)
        if h is None:
            raise MathError(f"I can't prove {stmt}: no numbers decide it, and no two triangles have two congruent sides with unequal included angles (or the reverse).")
        return stmt, _full(sol, h, [])
    return None


def sides_box(nums):
    """Triangle Inequality Theorem and its converse for given side lengths (no figure needed)."""
    a = sorted(nums)
    lines = []
    if len(a) == 2:
        lo, hi = a[1] - a[0], a[0] + a[1]
        lines += [f"Two sides are {a[0]:g} and {a[1]:g}.",
                  f"Triangle Inequality Theorem: the third side x satisfies  {a[1]:g} − {a[0]:g} < x < {a[0]:g} + {a[1]:g}",
                  f"so  {lo:g} < x < {hi:g}."]
        return "Third side of a triangle", lines
    if len(a) != 3:
        raise MathError("Give two or three side lengths, e.g.  figure sides 3 4 8")
    ok = True
    for x, y, z in ((a[0], a[1], a[2]), (a[0], a[2], a[1]), (a[1], a[2], a[0])):
        good = x + y > z
        ok &= good
        lines.append(f"{x:g} + {y:g} = {x + y:g}  {'>' if good else '≯'}  {z:g}   {'✓' if good else '✗'}")
    lines.append("")
    lines.append("Converse of the Triangle Inequality Theorem: segments of these lengths " + ("can form a triangle (each sum is greater than the third side)." if ok else "cannot form a triangle (some two sides don't add up to more than the third)."))
    return "Can these sides form a triangle?", lines


def isosceles_rules(an, sol):
    """Two sides that are provably equal (not only given equal) → the base angles are equal; three → equilateral."""
    G = Geo(an, sol)
    for tri in an.triangles():
        angs = an._triangle_angles(tri)
        if not angs:
            continue
        opp = {V: L(an, *[x for x in tri if x != V]) for V in tri}
        if any(v is None for v in opp.values()):
            continue
        pairs = [(X, Y) for X, Y in itertools.combinations(tri, 2) if G.equal(opp[X], opp[Y])]
        for X, Y in pairs:
            if G.equal(angs[X], angs[Y]):
                continue
            c = G.why(opp[X], opp[Y])
            if c is None:
                continue
            Z = [v for v in tri if v not in (X, Y)][0]
            # the equal sides are the ones meeting at Z; the base angles are at X and Y
            add_equal(an, angs[X], angs[Y],
                      "Equilateral Triangle Theorem (an equilateral triangle is equiangular)" if len(pairs) == 3 else "Isosceles Triangle Theorem (base angles are congruent)",
                      c.premises(), c.needs, key=("isos-dyn", tri, X, Y))

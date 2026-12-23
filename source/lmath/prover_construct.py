"""construct.py — ruler-only constructions (join, parallel, perpendicular, mark a length; never an angle), goals, and the search."""
import itertools as it
import math
import re
import time
import types

from fractions import Fraction as Q

import sympy as sp

from . import prover_figure as F
from .errors import MathError, UsageError
from .fmt import mstr
from .prover import CV, K, Prover, Space, _num, _vec

WHY = "Construction (ruler)"


# ── constructions ────────────────────────────────────────────────────
def _new_name(fig):
    for n in "FGHJKLMNPQRSTUVWXYZABCDEI":
        if n not in fig.points:
            return n
    raise MathError("The figure has run out of point letters.")


def _meet(p, d, q, e):
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9 * math.hypot(*d) * math.hypot(*e):
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + t * d[0], p[1] + t * d[1])


def _sub(a, b):
    return (b[0] - a[0], b[1] - a[1])


def _find(fig, xy):
    return next((n for n, p in fig.points.items() if math.dist(p, xy) < 1e-2), None)


def _point(fig, xy, name=None):
    old = _find(fig, xy)
    if old:
        return old
    name = name or _new_name(fig)
    fig.add_point(name, *xy)
    return name


def _seg(fig, a, b):
    """Draw segment ab and label every place it crosses another segment."""
    others = list(fig.objects)
    fig.add_object("segment", a, b)
    P = fig.points
    for _, c, d in others:
        x = _meet(P[a], _sub(P[a], P[b]), P[c], _sub(P[c], P[d]))
        if x and all(abs(math.dist(P[u], x) + math.dist(x, P[v]) - math.dist(P[u], P[v])) < 1e-3 for u, v in ((a, b), (c, d))):
            _point(fig, x)


def _on_line(fig, x, m, n, name):
    """Put point x on line mn, extending the drawing to reach it."""
    f = _point(fig, x, name)
    P = fig.points
    d = math.dist(P[m], P[n])
    if math.dist(P[m], P[f]) + math.dist(P[f], P[n]) > d + 1e-3:
        _seg(fig, f, m if math.dist(P[f], P[m]) < math.dist(P[f], P[n]) else n)
    return f


def construct(fig, text):
    """Apply one construction sentence; returns the description of what was done."""
    t = text.strip().rstrip(".")
    if re.search(r"∠|°|\bangle\b|\bdeg", t, re.I):
        raise MathError("Ruler, not protractor: I can draw lines (join, parallel, perpendicular, mark a length) but never construct an angle.")
    P = fig.points

    def pts(*names):
        for n in names:
            if n not in P:
                raise MathError(f"There's no point {n} in the figure.")
    X, S = r"([A-Z])", r"([A-Z])([A-Z])"
    if m := re.fullmatch(rf"(?:segment |line )?{S}", t):
        a, b = m.groups()
        pts(a, b)
        _seg(fig, a, b)
        return f"Draw {a}{b}"
    if m := re.fullmatch(rf"(?:line )?through {X} (?:parallel to|∥|par) {S}(?: meeting {S}(?: at {X})?)", t):
        d, a, b, c, e, name = m.groups()
        pts(d, a, b, c, e)
        x = _meet(P[d], _sub(P[a], P[b]), P[c], _sub(P[c], P[e]))
        if not x:
            raise MathError(f"That parallel never meets {c}{e}.")
        f = _on_line(fig, x, c, e, name)
        _seg(fig, d, f)
        fig.givens.append({"type": "parallel", "a": d + f, "b": a + b, "why": "Construction (Parallel Postulate)"})
        return f"Draw {d}{f} through {d} parallel to {a}{b}, meeting {c}{e} at {f}"
    if m := re.fullmatch(rf"(?:perpendicular |line )?(?:from|through) {X} (?:perpendicular to |to |⊥ ?){S}(?: at {X})?", t):
        d, a, b, name = m.groups()
        pts(d, a, b)
        u = _sub(P[a], P[b])
        x = _meet(P[d], (-u[1], u[0]), P[a], u)
        f = _on_line(fig, x, a, b, name)
        _seg(fig, d, f)
        fig.givens.append({"type": "perpendicular", "a": d + f, "b": a + b, "why": WHY})
        return f"Draw {d}{f} from {d} perpendicular to {a}{b}"
    if m := re.fullmatch(rf"midpoint {X} of {S}", t):
        name, a, b = m.groups()
        pts(a, b)
        f = _point(fig, ((P[a][0] + P[b][0]) / 2, (P[a][1] + P[b][1]) / 2), name)
        fig.givens.append({"type": "congruent_segments", "a": a + f, "b": f + b, "why": "Construction (Ruler Postulate)"})
        return f"Mark the midpoint {f} of {a}{b}"
    if m := re.fullmatch(rf"{X} on (?:ray )?{S} with {S} ?(?:=|≅) ?{S}", t):
        name, a, b, c, d, e, g = m.groups()
        pts(a, b, e, g)
        if (c, d) != (a, name):
            raise MathError(f"Write it as:  construct {name} on {a}{b} with {a}{name} = {e}{g}")
        r = math.dist(P[e], P[g]) / math.dist(P[a], P[b])
        f = _on_line(fig, (P[a][0] + r * (P[b][0] - P[a][0]), P[a][1] + r * (P[b][1] - P[a][1])), a, b, name)
        fig.givens.append({"type": "congruent_segments", "a": a + f, "b": e + g, "why": "Construction (Ruler Postulate)"})
        return f"Mark {f} on {a}{b} so that {a}{f} = {e}{g}"
    raise UsageError("Constructions:  construct AB | through D parallel to BC meeting AB at F | from C to AB at F | midpoint M of AB | F on AB with AF = CD")


# ── goals ────────────────────────────────────────────────────────────
_A3 = r"angle ((?:[A-Z]\s*){3}|[A-Z])"


def _ang(pr, name):
    return str(pr.an.angle_var(name.replace(" ", "")))


def _ang_key(pr, name):
    return str(pr.an.angle_var(name))


def _given_space(pr):
    """Only what was given (not what the picture shows) — for the converses about straightness."""
    sps = {"A": Space(), "S": Space()}
    ids = [n for n, (t, why, _) in enumerate(pr.nodes) if why == "Given" and n in pr.vec and pr.vec[n][0] in sps]
    for n in ids:
        sps[pr.vec[n][0]].add(pr.vec[n][1], n)
    return sps


def _equation(pr, space, vec, claim, reason=None):
    def test():
        return pr.is0(space, vec)

    def done():
        r, used = pr.sp[space].reduce(vec)
        word = "Equality" if space == "A" else "Congruence"
        if not used:
            return pr.proof([], claim, "Reflexive Property of " + word)
        n = pr.said(space, vec)
        if n is not None and reason is None:
            rows = pr.proof([n])
            lhs, _, rhs = claim.partition(" ≅ " if " ≅ " in claim else " = ")
            text = pr.nodes[n][0]
            if text in (f"{rhs} ≅ {lhs}", f"{rhs} = {lhs}"):
                rows.append((claim, "Symmetric Property of " + word))
            return rows
        if space == "A" and reason is None:
            rows = _pair_theorem(pr, vec, claim)
            if rows:
                return rows
        why = reason or pr.why(space, vec, used)
        return pr.claim("A", vec, claim, why, list(used)) if space == "A" else pr.proof(used, claim, why)
    return test, done


def _pair_theorem(pr, vec, claim):
    """The complementary / supplementary angle theorems and their converses."""
    pairs = {}
    for n, (s, v) in pr.vec.items():
        if s == "A" and len(v) == 3 and K in v and abs(v[K]) in (90, 180) and len({c for k, c in v.items() if k != K}) == 1:
            pairs.setdefault((frozenset(k for k in v if k != K), abs(int(v[K]))), n)
    keys = [k for k in vec if k != K]
    if len(keys) != 2:
        return None
    a, b = keys
    for (p1, t), n1 in pairs.items():
        word = "Complementary" if t == 90 else "Supplementary"
        if K not in vec and a in p1:
            c = next(iter(p1 - {a}))
            for (p2, t2), n2 in pairs.items():
                if t2 != t or b not in p2 or p2 == p1:
                    continue
                d = next(iter(p2 - {b}))
                if c == d:
                    return pr.proof([n1, n2], claim, f"{word} Angles Theorem (Same Angle)")
                if pr.same_ang(c, d):
                    return pr.proof([n1, n2, pr.need_ang(c, d)], claim, f"{word} Angles Theorem (Congruent Angles)")
        if vec.get(K) == -t:
            for x, y in ((a, b), (b, a)):
                c = next(iter(p1 - {x}), None)
                if x in p1 and c != y and pr.same_ang(c, y):
                    return pr.proof([n1, pr.need_ang(c, y)], claim, f"{CV}{word} Angles Theorem")
    return None


def _rel(pr, keys, claim):
    hit = lambda: next((pr.rel[k] for k in keys if k in pr.rel), None)
    return (lambda: hit() is not None), (lambda: pr.proof([hit()]))


def _static(rows, ok=True):
    return (lambda: ok), (lambda: rows)


def goal(pr, text):
    """(is it proven yet?, make the proof rows) for a statement."""
    t = F._clean(text)
    sn = pr.sname
    S = r"([A-Z])([A-Z])"
    if m := re.fullmatch(r"(?:triangle|△) ?([A-Z]{3}) ?(cong|~) ?(?:triangle|△) ?([A-Z]{3})", t):
        a, how, b = m.groups()
        kinds = ("cong",) if how == "cong" else ("sim", "cong")
        return _rel(pr, [(k, frozenset(zip(x, y))) for k in kinds for x, y in ((a, b), (b, a))], text)
    if m := re.fullmatch(rf"{_A3} ?(?:=|cong) ?{_A3}", t):
        a, b = _ang(pr, m[1]), _ang(pr, m[2])
        return _equation(pr, "A", _vec((a, 1), (b, -1)), f"{pr.aname(a)} = {pr.aname(b)}")
    if m := re.fullmatch(rf"{_A3} ?= ?{_A3} ?\+ ?{_A3}", t):                 # exterior angle
        x, y, z = _ang(pr, m[1]), _ang(pr, m[2]), _ang(pr, m[3])
        vec = _vec((x, 1), (y, -1), (z, -1))
        return _equation(pr, "A", vec, f"{pr.aname(x)} = {pr.aname(y)} + {pr.aname(z)}",
                         "Exterior Angle Theorem" if pr.said("A", vec) is not None and pr.nodes[pr.said("A", vec)][1] == "Exterior Angle Theorem" else None)
    if m := re.fullmatch(rf"{_A3} ?\+ ?{_A3} ?= ?(90|180)", t):
        a, b, v = _ang(pr, m[1]), _ang(pr, m[2]), int(m[3])
        return _equation(pr, "A", _vec((a, 1), (b, 1), (K, -v)), f"{pr.aname(a)} + {pr.aname(b)} = {v}°")
    if m := re.fullmatch(rf"{_A3} ?= ?([\d./]+)", t):
        a, v = _ang(pr, m[1]), sp.Rational(m[2])
        return _equation(pr, "A", _vec((a, 1), (K, -Q(int(v.p), int(v.q)))), f"{pr.aname(a)} = {mstr(v)}°")
    if m := re.fullmatch(rf"{_A3} ?([<>]) ?{_A3}", t):                     # converse hinge
        a, b = _ang(pr, m[1]), _ang(pr, m[3])
        return _hinge_angle(pr, a, b, m[2])
    if m := re.fullmatch(rf"{S} ?(?:=|cong) ?{S}", t):
        x, y = sn(m[1] + m[2]), sn(m[3] + m[4])
        return _equation(pr, "M", _vec(("l" + x, 1), ("l" + y, -1)), f"{x} ≅ {y}")
    if m := re.fullmatch(rf"{S} ?= ?(\d+)/(\d+) ?\*? ?{S}", t):
        x, y = sn(m[1] + m[2]), sn(m[5] + m[6])
        return _equation(pr, "S", _vec(("s" + x, int(m[4])), ("s" + y, -int(m[3]))), f"{x} = {m[3]}/{m[4]}·{y}")
    if m := re.fullmatch(rf"{S} ?([/*]) ?{S} ?= ?{S} ?([/*]) ?{S}", t):
        s = [sn(m[i] + m[i + 1]) for i in (1, 4, 6, 9)]
        sign = (1, -1 if m[3] == "/" else 1, -1, 1 if m[8] == "/" else -1)
        claim = f"{s[0]}{m[3]}{s[1]} = {s[2]}{m[8]}{s[3]}".replace("*", "·")
        return _equation(pr, "M", _vec(*[("l" + x, c) for x, c in zip(s, sign)]), claim)
    if m := re.fullmatch(rf"{S} ?= ?([\d./]+)", t):
        x, v = sn(m[1] + m[2]), sp.Rational(m[3])
        return _equation(pr, "S", _vec(("s" + x, 1), (K, -v)), f"{x} = {mstr(v)}")
    if m := re.fullmatch(rf"{S} ?\+ ?{S} ?> ?{S}", t):
        a, b, c = m[1] + m[2], m[3] + m[4], m[5] + m[6]
        ok = len(set(a + b + c)) == 3 and any(set(tri) == set(a + b + c) for tri in pr.tris)
        return _static([(f"{a}, {b}, {c} are the sides of △{''.join(sorted(set(a + b + c)))}", "Given figure"),
                        (f"{a} + {b} > {c}", "Triangle Inequality Theorem")], ok)
    if m := re.fullmatch(rf"{S} ?([<>]) ?{S}", t):
        return _hinge_side(pr, sn(m[1] + m[2]), sn(m[4] + m[5]), m[3])
    if m := re.fullmatch(rf"(?:triangle|△) ?([A-Z]{{3}})(?: exists)?", t):
        a, b, c = m[1]
        sides = [a + b, b + c, c + a]
        L = [pr.length(s) for s in sides]
        ok = all(L) and 2 * max(L) < sum(L)
        return _static([(f"{s} = {_num(x)}", "Given") for s, x in zip(sides, L) if x] +
                       [(f"Each pair of lengths adds to more than the third, so △{m[1]} exists", CV + "Triangle Inequality Theorem")], ok)
    if m := re.fullmatch(rf"{S} (par|perp) {S}", t):
        l1, l2 = pr.an.line_of_pair(m[1], m[2]), pr.an.line_of_pair(m[4], m[5])
        kinds = ("par", "tperp") if m[3] == "par" else ("perp",)
        return _rel(pr, [(k, frozenset((l1, l2))) for k in kinds], text)
    if m := re.fullmatch(r"([A-Z]) is (?:the |a )?midpoint of ([A-Z])([A-Z])", t):
        return _rel(pr, [("mid", m[1], frozenset((m[2], m[3])))], text)
    if m := re.fullmatch(rf"(?:ray )?{S} bisects angle ([A-Z])([A-Z])([A-Z])", t):
        v, d, a, _, c = m.groups()
        a1, a2 = _ang(pr, a + v + d), _ang(pr, d + v + c)
        return _equation(pr, "A", _vec((a1, 1), (a2, -1)), f"{v}{d} bisects ∠{a}{v}{c}", "Definition of an angle bisector")
    if m := re.fullmatch(r"([A-Z]{4}) is (?:a |an )?(parallelogram|rhombus|rectangle|square|kite|isosceles trapezoid)", t):
        return _rel(pr, [("shape", m[2], frozenset(m[1]))], text)
    if m := re.fullmatch(rf"{S} is tangent at ([A-Z])", t):
        return _rel(pr, [("tan", pr.line(m[1], m[2]), m[3])], text)
    if m := re.fullmatch(r"(?:collinear ([A-Z]) ?([A-Z]) ?([A-Z]))|(?:([A-Z]) ?([A-Z]) ?([A-Z]) (?:are )?collinear)", t):
        a, b, c = [x for x in m.groups() if x]
        return _collinear(pr, a, b, c)
    if m := re.fullmatch(r"([A-Z]) is between ([A-Z]) and ([A-Z])", t):
        b, a, c = m.groups()
        x, y, z = sn(a + b), sn(b + c), sn(a + c)
        vec = _vec(("s" + z, 1), ("s" + x, -1), ("s" + y, -1))
        sp_ = _given_space(pr)["S"]
        r, used = sp_.reduce(vec)
        return _static(pr.proof(used, f"{b} is between {a} and {c}", CV + "Segment Addition Postulate") if not r else [], not r)
    if m := re.fullmatch(rf"(?:ray )?{S} is inside angle ([A-Z])([A-Z])([A-Z])", t):
        v, d, a, _, c = m.groups()
        x, y, z = _ang(pr, a + v + d), _ang(pr, d + v + c), _ang(pr, a + v + c)
        r, used = _given_space(pr)["A"].reduce(_vec((z, 1), (x, -1), (y, -1)))
        return _static(pr.proof(used, f"{v}{d} is inside ∠{a}{v}{c}", CV + "Angle Addition Postulate") if not r else [], not r)
    raise MathError(f"I can't read the goal '{text}'. Examples: ∠A = 30 | AB ≅ CD | △ABC ≅ △DEF | AB ∥ CD | ABCD is a rhombus | AB/CD = EF/GH")


def _collinear(pr, a, b, c):
    """∠abd + ∠dbc = 180 from the givens → a, b, c are in line."""
    for x, y in it.permutations(pr.names, 2):                        # converse of vertical angles
        if not pr.between(x, b, y):
            continue
        p, q, s = pr.ang(x, b, a), pr.ang(y, b, c), pr.ang(a, b, y)
        if not (p and q and s):
            continue
        said = any(g["type"] == "congruent_angles" and {_ang_key(pr, g["a"]), _ang_key(pr, g["b"])} == {p, q} for g in pr.fig.givens)
        if said:
            rows = [(f"{pr.aname(p)} = {pr.aname(q)}", "Given"),(f"{pr.aname(p)} + {pr.aname(s)} = 180°", "Linear Pair Postulate"),
                                    (f"{pr.aname(q)} + {pr.aname(s)} = 180°", "Substitution Property of Equality")]
            return _static(rows + [(f"{a}, {b}, {c} are collinear", CV + "Vertical Angles Theorem")])
    given = _given_space(pr)["A"]
    for d in pr.names:
        if d in (a, b, c):
            continue
        x, y = pr.ang(a, b, d), pr.ang(d, b, c)
        if not x or not y:
            continue
        r, used = given.reduce(_vec((x, 1), (y, 1), (K, -180)))
        if not r:
            vertical = any(len(pr.vec[n][1]) == 2 and K not in pr.vec[n][1] for n in used)
            why = CV + ("Vertical Angles Theorem" if vertical else "Linear Pair Postulate")
            return _static(pr.proof(used, f"{a}, {b}, {c} are collinear", why))
    return _static([], False)


def _tri_pairs(pr):
    for t1, t2 in it.permutations(pr.tris, 2):
        for p in it.permutations(t2):
            a1, a2 = pr.angles(t1), pr.angles(p)
            if a1 and a2:
                yield t1, p, a1, a2


def _hinge_side(pr, x, y, op):
    def find():
        for t1, t2, a1, a2 in _tri_pairs(pr):
            s1, s2 = pr._sides(t1), pr._sides(t2)
            for k in range(3):
                i, j = [n for n in range(3) if n != k]
                if pr.sname(s1[k]) == x and pr.sname(s2[k]) == y and pr.same(s1[i], s2[i]) and pr.same(s1[j], s2[j]):
                    u, v = pr.deg(a1[k]), pr.deg(a2[k])
                    if u is not None and v is not None and (u < v if op == "<" else u > v):
                        pre = [pr.need_seg(s1[i], s2[i]), pr.need_seg(s1[j], s2[j]), pr.need_deg(a1[k], u), pr.need_deg(a2[k], v)]
                        return pre
        return None
    return (lambda: find() is not None), (lambda: pr.proof(find(), f"{x} {op} {y}", "Hinge Theorem"))


def _hinge_angle(pr, a, b, op):
    def find():
        for t1, t2, a1, a2 in _tri_pairs(pr):
            s1, s2 = pr._sides(t1), pr._sides(t2)
            for k in range(3):
                i, j = [n for n in range(3) if n != k]
                if a1[k] == a and a2[k] == b and pr.same(s1[i], s2[i]) and pr.same(s1[j], s2[j]):
                    u, v = pr.length(s1[k]), pr.length(s2[k])
                    if u and v and (u < v if op == "<" else u > v):
                        pre = [pr.need_seg(s1[i], s2[i]), pr.need_seg(s1[j], s2[j])]
                        pre += [pr.need("S", _vec(("s" + pr.sname(s), 1), (K, -n)), f"{pr.sname(s)} = {_num(n)}") for s, n in ((s1[k], u), (s2[k], v))]
                        return pre
        return None
    return (lambda: find() is not None), (lambda: pr.proof(find(), f"{pr.aname(a)} {op} {pr.aname(b)}", CV + "Hinge Theorem"))


def w_of(pr, node, key):
    w = pr.vec[node][1]
    return w[K] / w[key]


def find_goal(pr, text):
    """Like goal(), for "what is ∠ABC / AB?"; the rows end with the value (also stored in pr.answer via done)."""
    t = F._clean(text)
    seg = re.fullmatch(r"[A-Z]{2}", t)
    key = "s" + pr.sname(t) if seg else str(F.resolve_angle(pr.an, text))
    known = lambda: pr.value("S" if seg else "A", key) is not None or bool(seg) and pr.value("M", "l" + key[1:]) is not None

    def done():
        space = "S" if seg else "A"
        k = key
        if pr.value(space, k) is None:                      # irrational length, kept exactly as a logarithm
            space, k = "M", "l" + key[1:]
        r, used = pr.sp[space].reduce({k: Q(1)})
        for n, (s, v) in list(pr.vec.items()):              # "twice / half of a given length" reads best
            if s != "S" or not seg or len(v) != 2 or K in v or key not in v or sum(v.values()) == 0:
                continue
            other = next(x for x in v if x != key)
            m = next((i for i, (s2, w) in pr.vec.items() if s2 == "S" and set(w) == {other, K} and pr.nodes[i][1] == "Given"), None)
            if m is not None:
                factor = -v[other] / v[key]
                val = sp.Rational(*(lambda q: (q.numerator, q.denominator))(factor * -w_of(pr, m, other)))
                word = "Division" if abs(factor) < 1 else "Multiplication"
                return pr.proof([n, m], f"{text.strip()} = {mstr(val)}", word + " Property of Equality") + [("", val)]
        if space == "M":
            val = sp.Integer(1)
            for c, e in r.items():
                val *= sp.Integer(int(c[1:])) ** sp.Rational(e.numerator, e.denominator)
        else:
            c = r.get(K, Q(0))
            val = sp.Rational(c.numerator, c.denominator)
        claim = f"{text.strip()} = {mstr(val)}" + ("" if seg else "°")
        why = pr.why(space, _vec((k, 1), (K, -r.get(K, Q(0)))) if space != "M" else {k: Q(1)}, used)
        rows = pr.claim("A", _vec((k, 1), (K, -r.get(K, Q(0)))), claim, why, list(used)) if space == "A" else pr.proof(used, claim, why)
        return rows + [("", val)]
    return known, done


# ── searching: easiest thing first ───────────────────────────────────
def _candidates(fig):
    """Yield lists of construction sentences: a join, a parallel, a parallel + join, a perpendicular."""
    P = fig.points
    names = sorted(P)
    probe = Prover(F.Figure(P, fig.objects, []))
    lines = [probe.lname(k) for k in range(len(probe.an.lines))]
    joins = [f"{a}{b}" for a, b in it.combinations(names, 2) if not probe.an._covered(a, b)]
    for j in joins:
        yield [j]
    pars = []
    for d in names:
        for m in lines:
            if probe.cross(m[0], m[1], d) == 0 or probe.line(m[0], d) == probe.line(*m):
                continue
            for kind, a, b in fig.objects:
                x = _meet(P[d], _sub(P[m[0]], P[m[1]]), P[a], _sub(P[a], P[b]))
                if x and not _find(fig, x) and math.dist(P[a], x) + math.dist(x, P[b]) < math.dist(P[a], P[b]) + 1e-3:
                    pars.append(f"through {d} parallel to {m} meeting {a}{b}")
    for p in pars:
        yield [p]
    for p in pars:
        trial = F.Figure(dict(P), fig.objects, [])
        construct(trial, p)
        for f in sorted(set(trial.points) - set(P))[:1]:
            pr = Prover(trial)
            for q in names:
                if not pr.an._covered(f, q):
                    yield [p, f + q]
    for d in names:
        for m in lines:
            if probe.line(m[0], d) != probe.line(*m):
                yield [f"from {d} to {m}"]


def _looks_true(fig, text):
    """For angle goals, compare against the drawing; anything else gets the benefit of the doubt."""
    an = F.Analysis(fig)
    parts = re.fullmatch(rf"{_A3} ?(?:=|cong) ?(?:{_A3}|([\d.]+))", F._clean(text))
    if not parts:
        return True
    size = lambda name: an.var_info[an.angle_var(name.replace(" ", ""))]["geo"]
    return abs(size(parts[1]) - (size(parts[2]) if parts[2] else float(parts[3]))) < 0.5


def _check_scale(fig):
    """The prover reads positions from the drawing, so a sketch that contradicts its angle givens can prove nonsense."""
    an = F.Analysis(fig)
    bad = []
    for g in fig.givens:
        if g["type"] == "measure" and re.fullmatch(r"[\d.]+", str(g["value"])):
            drawn = an.var_info[an.angle_var(g["angle"])]["geo"]
            if abs(drawn - float(g["value"])) > 3:
                bad.append(f"∠{g['angle']} is given as {g['value']}° but drawn as {drawn:.0f}°")
    if bad:
        raise MathError("The drawing doesn't match the givens, so I can't trust a proof from it: " + "; ".join(bad) +
                        ". Fix the givens or move the points to scale.")


def _sound(pr):
    """Does everything the prover believes agree with the figure? A false step must never reach a proof."""
    exact = all(abs(pr.an.var_info[pr.an.angle_var(g["angle"])]["geo"] - float(g["value"])) < 0.05
                for g in pr.fig.givens if g["type"] == "measure" and re.fullmatch(r"[\d.]+", str(g["value"])))
    slack = 0.1 if exact else 5.0
    groups = {}
    for sym, info in pr.an.var_info.items():
        d = pr.deg(str(sym))
        if d is not None and abs(float(d) - info["geo"]) > slack:
            return False
        groups.setdefault(pr.sp["A"].nf(str(sym)), []).append(info["geo"])
    if any(max(g) - min(g) > slack for g in groups.values()):
        return False
    if exact:                                    # lengths are only meaningful on a to-scale figure
        lengths = {}
        for seg in pr.segs:
            a, b = tuple(seg)
            lengths.setdefault(pr.sp["M"].nf("l" + pr.sname(seg)), []).append(pr.dist(a, b))
        if any(max(g) - min(g) > 2e-3 * max(g) for g in lengths.values()):
            return False
    return True


def _row_cost(rows, steps):
    """How expensive a proof is: every line costs 1-5 depending on the theorem, each helper line costs 4 more."""
    ns = types.SimpleNamespace(uniform=False, CHEAP=Prover.CHEAP, DEAR=Prover.DEAR)
    return sum(Prover.step_cost(ns, str(why)) for _, why in rows) + 4 * len(steps)


def prove(fig, text, seconds=90, make=goal):
    """(proof rows, construction descriptions, figure used). Raises MathError when nothing works.

    The figure as drawn first. If it needs helper lines, try them easiest first, keep looking for a while after the
    first success, and return the proof with the lowest cost (fewest lines and helper lines, simplest theorems)."""
    _check_scale(fig)
    start = time.monotonic()
    best = []

    def attempt(plan, polish=False):
        trial = F.Figure(dict(fig.points), fig.objects, fig.givens)
        try:
            steps = [construct(trial, c) for c in plan]
            pr = Prover(trial)
            pr.extra_rounds = 2 if polish or not plan else 0       # looking for cheaper routes is for the winner only
            test, done = make(pr, text)
            if pr.run(test) and _sound(pr):
                rows = done()
                if plan:
                    rows = [(s, WHY) for s in steps] + [r for r in rows if not str(r[1]).startswith(WHY)]
                return rows, steps, trial
        except MathError:
            if not plan:
                raise
            return None
        if len(plan) == 2:
            keys = [pr.sname(x) for x in pr.segs]
            score = (len(keys) - len({pr.sp["M"].nf("l" + k) for k in keys})) / len(keys)
            best.append((-score, len(best), plan, trial))

    found = attempt([])
    if found:
        return found
    if make is goal and not _looks_true(fig, text):     # no helper line can prove something the picture contradicts
        raise MathError("I can't prove that — it isn't true in the figure as drawn.")

    def plans():
        yield from _candidates(fig)
        for _, _, plan, trial in sorted(best)[:12]:
            new = sorted(set(trial.points) - set(fig.points))
            pr = Prover(F.Figure(trial.points, trial.objects, []))
            for g, q in it.product(new, sorted(trial.points)):
                if g != q and not pr.an._covered(g, q):
                    yield plan + [g + q]

    results, stop = [], seconds
    for plan in plans():
        now = time.monotonic() - start
        if now > stop:
            break
        found = attempt(plan)
        if found:
            results.append((_row_cost(found[0], found[1]), len(results), found))
            if len(results) == 1:
                stop = min(seconds, now + max(15.0, now))
    if results:
        win = min(results, key=lambda r: r[:2])[2]
        return attempt(win[1], polish=True) or win
    raise MathError("I can't prove that synthetically, even after trying helper lines. Add a given, or suggest a line with  construct …")

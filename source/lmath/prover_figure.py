"""
figure.py — the geometry-figure engine behind the `figure` command and the figure editor.

A figure is points (with coordinates), drawn lines / rays / segments, and givens
(angle measures, parallel, perpendicular, congruent segments or angles, bisectors).

The engine

  1. reads the drawing: at every point where two or more drawn rays meet it names the
     rays, then every angle between them;
  2. turns each geometry fact into an equation with its reason:
        angle addition, linear pair, vertical angles, angles around a point,
        triangle sum, exterior angle, parallel-line angle pairs (corresponding,
        alternate interior/exterior, same-side), isosceles triangles,
        angle bisectors, perpendicular lines;
  3. solves forward from the givens (one equation at a time, so every angle comes
     with a short chain of reasons), and
  4. writes a two-column proof for any angle you ask about, or proves that two
     angles are equal even when no numbers are given.

The drawing is only used to find out which rays and angles exist — the numbers come
from the givens, never from measuring the picture.
"""
import itertools
import math
import re

import sympy as sp

from . import parse as P
from .errors import MathError

TOL_ANGLE = 0.02            # radians: rays closer than this point the same way
EPS_STRAIGHT = 0.02


# ══════════════════════════════════════════════════════════════════════
#  the figure
# ══════════════════════════════════════════════════════════════════════

class Figure:
    def __init__(self, points=None, objects=None, givens=None, goal=None, recipe=None):
        self.recipe = [list(r) for r in (recipe or [])]           # how coordinate-free points were introduced
        self.points = {k: (float(v[0]), float(v[1])) for k, v in (points or {}).items()}
        self.objects = [tuple(o) for o in (objects or [])]       # (kind, P, Q)
        self.givens = [dict(g) for g in (givens or [])]
        self.goal = goal                                          # {"mode": "find"|"prove", "text": "..."}

    def to_dict(self):
        return {"points": {k: [round(v[0], 4), round(v[1], 4)] for k, v in self.points.items()},
                "objects": [list(o) for o in self.objects], "givens": self.givens, "goal": self.goal, "recipe": self.recipe}

    @classmethod
    def from_dict(cls, d):
        return cls(d.get("points"), d.get("objects"), d.get("givens"), d.get("goal"), d.get("recipe"))

    def add_point(self, name, x, y):
        if not re.fullmatch(r"[A-Z][A-Za-z0-9]?", name):
            raise MathError(f"Point names are a capital letter (like A or B). '{name}' won't work.")
        self.points[name] = (float(x), float(y))

    def add_object(self, kind, p, q):
        for n in (p, q):
            if n not in self.points:
                raise MathError(f"There's no point {n} yet. Add it first, e.g.  point {n} (0, 0)")
        if p == q:
            raise MathError("A line needs two different points.")
        if (kind, p, q) not in self.objects and (kind, q, p) not in self.objects or kind == "ray":
            if (kind, p, q) not in self.objects:
                self.objects.append((kind, p, q))

    def add_given(self, text):
        g = parse_given(text)
        self.givens.append(g)
        return g


# ══════════════════════════════════════════════════════════════════════
#  givens: text → dict
# ══════════════════════════════════════════════════════════════════════

_NAME3 = r"([A-Z])\s*([A-Z])\s*([A-Z])"
_ANG = r"((?:[A-Z]\s*){3}|[A-Z](?![A-Z]))"


def _clean(t):
    t = t.strip()
    t = t.replace("∠", " angle ").replace("°", "").replace("≅", " cong ").replace("∥", " par ").replace("||", " par ").replace("⊥", " perp ")
    t = re.sub(r"\bm\s*angle", "angle", t)
    t = re.sub(r"\bparallel to\b|\bparallel\b", " par ", t)
    t = re.sub(r"\bperpendicular to\b|\bperpendicular\b", " perp ", t)
    t = re.sub(r"\bcongruent to\b|\bcongruent\b|~=|≈", " cong ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_given(text):
    raw = text
    t = _clean(text)
    m = re.fullmatch(rf"right angle {_ANG}", t) or re.fullmatch(rf"angle {_ANG} is (?:a )?right(?: angle)?", t)
    if m:
        return {"type": "measure", "angle": m.group(1).replace(" ", ""), "value": "90"}
    m = re.fullmatch(rf"angle {_ANG}\s*(?:=|cong)\s*angle {_ANG}", t)
    if m:
        return {"type": "congruent_angles", "a": m.group(1).replace(" ", ""), "b": m.group(2).replace(" ", "")}
    m = re.fullmatch(rf"angle {_ANG}\s*\+\s*angle {_ANG}\s*=\s*(90|180)", t)
    if m:
        return {"type": "pair", "a": m.group(1).replace(" ", ""), "b": m.group(2).replace(" ", ""), "total": int(m.group(3))}
    m = re.fullmatch(rf"angle {_ANG}\s*=\s*(.+)", t)
    if m and "angle" not in m.group(2):
        return {"type": "measure", "angle": m.group(1).replace(" ", ""), "value": m.group(2).strip()}
    m = re.fullmatch(rf"(?:ray )?([A-Z])\s*([A-Z]) bisects angle {_NAME3}", t)
    if m:
        return {"type": "bisects", "ray": m.group(1) + m.group(2), "angle": "".join(m.groups()[2:])}
    m = re.fullmatch(r"([A-Z]) is the midpoint of ([A-Z])\s*([A-Z])", t) or re.fullmatch(r"([A-Z]) is (?:a )?midpoint of ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "congruent_segments", "a": m.group(2) + m.group(1), "b": m.group(1) + m.group(3)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) par ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "parallel", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) perp ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "perpendicular", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    m = re.fullmatch(r"([A-Z]{2})\s*=\s*((?:sqrt|√|[\d\s./*()])+)", t)
    if m:
        return {"type": "length", "seg": m.group(1), "value": re.sub(r"√\s*(\d+)", r"sqrt(\1)", m.group(2))}
    m = re.fullmatch(r"([A-Z]{2}) (?:is )?tangent at ([A-Z])", t)
    if m:
        return {"type": "tangent", "line": m.group(1), "at": m.group(2)}
    m = re.fullmatch(r"([A-Z]{4}) is (?:a |an )?(parallelogram|rhombus|rectangle|square|kite|trapezoid|isosceles trapezoid)", t)
    if m:
        return {"type": "shape", "points": m.group(1), "shape": m.group(2)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z])\s*(?:=|cong)\s*([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "congruent_segments", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    raise MathError(f"I couldn't read the given '{raw}'. Try:  ∠ABC = 50   |   AB ∥ CD   |   AB ⊥ CD   |   AB ≅ CD   |   ∠ABC ≅ ∠DEF   |   BD bisects ∠ABC   |   right ∠ABC")


def given_text(g):
    t = g["type"]
    if t == "measure":
        return f"m∠{g['angle']} = {g['value']}°" if g["value"] != "90" else f"m∠{g['angle']} = 90° (right angle)"
    if t == "congruent_angles":
        return f"∠{g['a']} ≅ ∠{g['b']}"
    if t == "bisects":
        return f"{g['ray']} bisects ∠{g['angle']}"
    if t == "parallel":
        return f"{g['a']} ∥ {g['b']}"
    if t == "perpendicular":
        return f"{g['a']} ⊥ {g['b']}"
    if t == "pair":
        return f"m∠{g['a']} + m∠{g['b']} = {g['total']}°"
    if t == "length":
        return f"{g['seg']} = {g['value']}"
    if t == "tangent":
        return f"{g['line']} is tangent at {g['at']}"
    if t == "shape":
        return f"{g['points']} is a {g['shape']}"
    if t == "circle":
        return f"circle {g['center']} through {g['point']}"
    if t == "polygon":
        return f"polygon {g['points']}"
    return f"{g['a']} ≅ {g['b']}"


# ══════════════════════════════════════════════════════════════════════
#  geometry helpers
# ══════════════════════════════════════════════════════════════════════

def _vec(a, b):
    return (b[0] - a[0], b[1] - a[1])


def _norm(v):
    d = math.hypot(*v)
    return (v[0] / d, v[1] / d) if d else (0.0, 0.0)


def _theta(v):
    return math.atan2(v[1], v[0]) % (2 * math.pi)


def _adiff(a, b):
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


def _ccw(a, b):
    return (b - a) % (2 * math.pi)


class Analysis:
    """Everything the solver knows about a figure's angles."""

    def __init__(self, fig: Figure):
        self.fig = fig
        pts = list(fig.points.values())
        xs = [p[0] for p in pts] or [0]
        ys = [p[1] for p in pts] or [0]
        self.tol = max(0.004 * math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1e-6)
        self.rays = {}            # vertex -> [{"theta":, "dir":, "rep": name}]
        self.vars = {}            # (vertex, i, j) -> Symbol
        self.var_info = {}        # Symbol -> {"vertex","i","j","name","geo"}
        self.eqs = []             # equations
        self.lines = []           # clusters: {"pts": set(names), "ref": dir}
        self.warnings = []
        self._build_rays()
        self._build_vars()
        self._build_lines()
        self._rules()
        self._given_rules()

    # ── rays and angles ────────────────────────────────────────────────
    def _on(self, kind, P_, Q_, V):
        """Is point V on the drawn object, and where along it?"""
        p, q, v = self.fig.points[P_], self.fig.points[Q_], self.fig.points[V]
        d = _vec(p, q)
        L = math.hypot(*d)
        if not L:
            return None
        u = (d[0] / L, d[1] / L)
        w = _vec(p, v)
        t = w[0] * u[0] + w[1] * u[1]
        dist = abs(w[0] * u[1] - w[1] * u[0])
        if dist > self.tol:
            return None
        if kind == "segment" and not (-self.tol <= t <= L + self.tol):
            return None
        if kind == "ray" and t < -self.tol:
            return None
        return t, L, u

    def _build_rays(self):
        pts = self.fig.points
        for V in pts:
            dirs = []
            for kind, P_, Q_ in self.fig.objects:
                on = self._on(kind, P_, Q_, V)
                if on is None:
                    continue
                t, L, u = on
                at_p, at_q = abs(t) <= self.tol, abs(t - L) <= self.tol
                fwd, back = u, (-u[0], -u[1])
                if kind == "line":
                    dirs += [fwd, back]
                elif kind == "segment":
                    if at_p:
                        dirs.append(fwd)
                    elif at_q:
                        dirs.append(back)
                    else:
                        dirs += [fwd, back]
                else:
                    dirs += [fwd] + ([] if at_p else [back])
            merged = []
            for d in dirs:
                th = _theta(d)
                if not any(_adiff(th, m["theta"]) < TOL_ANGLE for m in merged):
                    merged.append({"theta": th, "dir": d})
            for m in merged:
                best, bd = None, None
                for name, p in pts.items():
                    if name == V:
                        continue
                    w = _vec(pts[V], p)
                    if math.hypot(*w) <= self.tol:
                        continue
                    if _adiff(_theta(w), m["theta"]) < TOL_ANGLE and (bd is None or math.hypot(*w) < bd):
                        best, bd = name, math.hypot(*w)
                m["rep"] = best
            merged = [m for m in merged if m["rep"]]
            merged.sort(key=lambda m: m["theta"])
            if len(merged) >= 2:
                self.rays[V] = merged

    def ray_index(self, V, toward):
        """Index of the ray at V pointing at point `toward` (None if there's no such drawn ray)."""
        if V not in self.rays or toward not in self.fig.points:
            return None
        th = _theta(_vec(self.fig.points[V], self.fig.points[toward]))
        for i, r in enumerate(self.rays[V]):
            if _adiff(th, r["theta"]) < TOL_ANGLE:
                return i
        return None

    def _build_vars(self):
        for V, rs in self.rays.items():
            for i, j in itertools.combinations(range(len(rs)), 2):
                arc = _adiff(rs[i]["theta"], rs[j]["theta"])
                if arc < EPS_STRAIGHT or abs(arc - math.pi) < EPS_STRAIGHT:
                    continue
                ends = sorted([rs[i]["rep"], rs[j]["rep"]])
                name = f"∠{ends[0]}{V}{ends[1]}"
                sym = sp.Symbol(f"ang_{V}_{i}_{j}")
                self.vars[(V, i, j)] = sym
                self.var_info[sym] = {"vertex": V, "i": i, "j": j, "name": name, "geo": math.degrees(arc)}

    def var(self, V, i, j):
        if i == j:
            return None
        return self.vars.get((V, min(i, j), max(i, j)))

    def name(self, sym):
        return self.var_info[sym]["name"] if sym in self.var_info else str(sym)

    def opposite(self, V, i):
        th = (self.rays[V][i]["theta"] + math.pi) % (2 * math.pi)
        for k, r in enumerate(self.rays[V]):
            if _adiff(th, r["theta"]) < TOL_ANGLE:
                return k
        return None

    # ── lines (for parallel / transversal work) ────────────────────────
    def _build_lines(self):
        for kind, P_, Q_ in self.fig.objects:
            d = _norm(_vec(self.fig.points[P_], self.fig.points[Q_]))
            for ln in self.lines:
                if abs(d[0] * ln["ref"][1] - d[1] * ln["ref"][0]) < TOL_ANGLE and self._point_on_line(P_, ln) and self._point_on_line(Q_, ln):
                    ln["pts"] |= {P_, Q_}
                    break
            else:
                self.lines.append({"pts": {P_, Q_}, "ref": d, "origin": self.fig.points[P_]})
        for ln in self.lines:                       # every labelled point that lies on the line
            for name in self.fig.points:
                if self._point_on_line(name, ln):
                    ln["pts"].add(name)

    def _point_on_line(self, name, ln):
        w = _vec(ln["origin"], self.fig.points[name])
        return abs(w[0] * ln["ref"][1] - w[1] * ln["ref"][0]) <= self.tol

    def line_of_ray(self, V, i):
        d = self.rays[V][i]["dir"]
        for k, ln in enumerate(self.lines):
            if V in ln["pts"] and abs(d[0] * ln["ref"][1] - d[1] * ln["ref"][0]) < TOL_ANGLE:
                return k
        return None

    def line_of_pair(self, a, b):
        for k, ln in enumerate(self.lines):
            if a in ln["pts"] and b in ln["pts"]:
                return k
        raise MathError(f"{a}{b} isn't drawn — draw a line or segment through {a} and {b} first.")

    # ── equation helpers ───────────────────────────────────────────────
    def _add(self, kind, terms, total, reason, premises=(), key=None):
        key = key or (kind, frozenset(terms), total)
        if any(e["key"] == key for e in self.eqs):
            return
        self.eqs.append({"kind": kind, "terms": list(terms), "total": total, "reason": reason, "premises": list(premises), "key": key})

    # ── rules that need only the drawing ───────────────────────────────
    def _rules(self):
        for V, rs in self.rays.items():
            n = len(rs)
            th = [r["theta"] for r in rs]
            # angle addition
            for i in range(n):
                for k in range(n):
                    if i == k:
                        continue
                    arc = _ccw(th[i], th[k])
                    if not (EPS_STRAIGHT < arc < math.pi - EPS_STRAIGHT):
                        continue
                    for j in range(n):
                        if j in (i, k):
                            continue
                        a1 = _ccw(th[i], th[j])
                        if EPS_STRAIGHT < a1 < arc - EPS_STRAIGHT:
                            whole, p1, p2 = self.var(V, i, k), self.var(V, i, j), self.var(V, j, k)
                            if whole is not None and p1 is not None and p2 is not None:
                                self._add("sum", [whole, p1, p2], 0, "Angle Addition Postulate")
            # linear pairs and vertical angles
            for a in range(n):
                b = self.opposite(V, a)
                if b is None or b < a:
                    continue
                for c in range(n):
                    if c in (a, b):
                        continue
                    v1, v2 = self.var(V, a, c), self.var(V, c, b)
                    if v1 is not None and v2 is not None:
                        self._add("sum", [v1, v2], 180, "Linear Pair Postulate (the angles are supplementary)")
            for a, c in itertools.combinations(range(n), 2):
                a2, c2 = self.opposite(V, a), self.opposite(V, c)
                if a2 is None or c2 is None or len({a, c, a2, c2}) < 4:
                    continue
                v1, v2 = self.var(V, a, c), self.var(V, a2, c2)
                if v1 is not None and v2 is not None:
                    self._add("equal", [v1, v2], 0, "Vertical Angles Theorem (vertical angles are congruent)")
            # angles around a point
            if n >= 3:
                gaps = [_ccw(th[i], th[(i + 1) % n]) for i in range(n)]
                if all(EPS_STRAIGHT < g < math.pi - EPS_STRAIGHT for g in gaps):
                    vs = [self.var(V, i, (i + 1) % n) for i in range(n)]
                    if all(v is not None for v in vs):
                        self._add("sum", vs, 360, "Angles around a point add up to 360°")
        # triangles
        for tri in self.triangles():
            A, B, C = tri
            angs = self._triangle_angles(tri)
            if angs:
                self._add("sum", list(angs.values()), 180, "Triangle Angle Sum Theorem", key=("tri", tri))
                for V, other in ((A, (B, C)), (B, (A, C)), (C, (A, B))):
                    for far, near in (other, other[::-1]):
                        ext_i = self.ray_index(V, near)
                        if ext_i is None or V not in self.rays:
                            continue
                        opp = self.opposite(V, ext_i)
                        base_i = self.ray_index(V, far)
                        if opp is None or base_i is None:
                            continue
                        ext = self.var(V, base_i, opp)
                        others = [angs[o] for o in tri if o != V]
                        if ext is not None and len(others) == 2:
                            self._add("sum", [ext] + others, 0, "Exterior Angle Theorem")

    def _covered(self, a, b):
        pa, pb = self.fig.points[a], self.fig.points[b]
        for kind, P_, Q_ in self.fig.objects:
            ta, tb = self._on(kind, P_, Q_, a), self._on(kind, P_, Q_, b)
            if ta is not None and tb is not None:
                return True
        return False

    def triangles(self):
        names = sorted(self.fig.points)
        out = []
        for A, B, C in itertools.combinations(names, 3):
            pa, pb, pc = self.fig.points[A], self.fig.points[B], self.fig.points[C]
            cross = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0])
            if abs(cross) < self.tol * self.tol * 50:
                continue
            if self._covered(A, B) and self._covered(B, C) and self._covered(A, C):
                out.append((A, B, C))
        return out

    def _triangle_angles(self, tri):
        A, B, C = tri
        res = {}
        for V, (X, Y) in ((A, (B, C)), (B, (A, C)), (C, (A, B))):
            i, j = self.ray_index(V, X), self.ray_index(V, Y)
            if i is None or j is None:
                return None
            v = self.var(V, i, j)
            if v is None:
                return None
            res[V] = v
        return res

    # ── rules that come from givens ────────────────────────────────────
    def angle_var(self, name):
        if len(name) == 1:
            return self._corner_var(name)
        A, V, C = name
        if V not in self.rays:
            raise MathError(f"∠{name} isn't in the figure — no two drawn lines meet at {V}.")
        i, j = self.ray_index(V, A), self.ray_index(V, C)
        if i is None or j is None:
            raise MathError(f"∠{name} isn't in the figure — there's no drawn line or segment from {V} through "
                            f"{A if i is None else C}.")
        v = self.var(V, i, j)
        if v is None:
            raise MathError(f"∠{name} is a straight angle (180°) or has no width in this drawing.")
        return v

    def _corner_var(self, V):
        """∠A on its own: the angle of the (one) triangle that has a corner at A, or the only angle at A."""
        tris = [t for t in self.triangles() if V in t]
        if len(tris) == 1:
            return self._triangle_angles(tris[0])[V]
        vs = [s for (vx, i, j), s in self.vars.items() if vx == V]
        if len(vs) == 1:
            return vs[0]
        raise MathError(f"∠{V} could mean several angles — name it with three letters, like ∠BAC.")

    def _given_rules(self):
        self.given_steps = []
        parallel_pairs = []
        seg_groups = []
        for gi, g in enumerate(self.fig.givens):
            t = g["type"]
            label = given_text(g)
            g["_label"] = label
            if t == "measure":
                v = self.angle_var(g["angle"])
                self._add("given", [v], g["value"], "Given", key=("given", gi))
            elif t == "congruent_angles":
                self._add("equal", [self.angle_var(g["a"]), self.angle_var(g["b"])], 0, "Given (congruent angles)", key=("cg", gi))
            elif t == "bisects":
                R, (A, V, C) = g["ray"], g["angle"]
                if R[0] != V:
                    raise MathError(f"The bisector must start at the vertex: write {V}{R[1]} bisects ∠{g['angle']}.")
                iD = self.ray_index(V, R[1])
                iA, iC = self.ray_index(V, A), self.ray_index(V, C)
                if None in (iD, iA, iC):
                    raise MathError(f"I can't find ray {R} inside ∠{g['angle']} in the drawing.")
                self._add("equal", [self.var(V, iA, iD), self.var(V, iD, iC)], 0, "Definition of an angle bisector", [label], key=("bis", gi))
            elif t == "parallel":
                parallel_pairs.append((self.line_of_pair(*g["a"]), self.line_of_pair(*g["b"]), label))
            elif t == "perpendicular":
                la, lb = self.line_of_pair(*g["a"]), self.line_of_pair(*g["b"])
                for V, rs in self.rays.items():
                    if V in self.lines[la]["pts"] and V in self.lines[lb]["pts"]:
                        for i, j in itertools.combinations(range(len(rs)), 2):
                            if {self.line_of_ray(V, i), self.line_of_ray(V, j)} == {la, lb}:
                                v = self.var(V, i, j)
                                if v is not None:
                                    self._add("given", [v], "90", "Definition of perpendicular lines (they form 90° angles)", [label], key=("perp", gi, v))
            elif t == "congruent_segments":
                seg_groups.append((g["a"], g["b"], label))
        self._parallel_rules(parallel_pairs)
        self._isosceles_rules(seg_groups)

    def _parallel_rules(self, pairs):
        if not pairs:
            return
        parent = list(range(len(self.lines)))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for a, b, _ in pairs:
            parent[find(a)] = find(b)
        why = {}
        for a, b, label in pairs:
            why[frozenset((a, b))] = label

        def premise(l1, l2):
            return why.get(frozenset((l1, l2))) or pairs[0][2]
        verts = list(self.rays)
        for V1, V2 in itertools.combinations(verts, 2):
            d12 = _vec(self.fig.points[V1], self.fig.points[V2])
            for a1, c1 in itertools.combinations(range(len(self.rays[V1])), 2):
                for a2, c2 in itertools.combinations(range(len(self.rays[V2])), 2):
                    for (ta, tc) in ((a1, c1), (c1, a1)):
                        for (ua, uc) in ((a2, c2), (c2, a2)):
                            la, lb = self.line_of_ray(V1, ta), self.line_of_ray(V2, ua)
                            lc, ld = self.line_of_ray(V1, tc), self.line_of_ray(V2, uc)
                            if None in (la, lb, lc, ld) or la != lb or lc == ld or find(lc) != find(ld) or la == lc:
                                continue
                            v1, v2 = self.var(V1, a1, c1), self.var(V2, a2, c2)
                            if v1 is None or v2 is None:
                                continue
                            dta, dua = self.rays[V1][ta]["dir"], self.rays[V2][ua]["dir"]
                            dtc, duc = self.rays[V1][tc]["dir"], self.rays[V2][uc]["dir"]
                            sa = dta[0] * dua[0] + dta[1] * dua[1] > 0
                            sc = dtc[0] * duc[0] + dtc[1] * duc[1] > 0
                            i1 = dta[0] * d12[0] + dta[1] * d12[1] > 0
                            i2 = dua[0] * -d12[0] + dua[1] * -d12[1] > 0
                            pre = [premise(lc, ld)]
                            if sa and sc:
                                self._add("equal", [v1, v2], 0, "Corresponding Angles Theorem (parallel lines)", pre)
                            elif not sa and not sc:
                                if i1 and i2:
                                    self._add("equal", [v1, v2], 0, "Alternate Interior Angles Theorem (parallel lines)", pre)
                                elif not i1 and not i2:
                                    self._add("equal", [v1, v2], 0, "Alternate Exterior Angles Theorem (parallel lines)", pre)
                            elif not sa and sc:
                                if i1 and i2:
                                    self._add("sum", [v1, v2], 180, "Same-Side Interior Angles are supplementary (parallel lines)", pre)
                                elif not i1 and not i2:
                                    self._add("sum", [v1, v2], 180, "Same-Side Exterior Angles are supplementary (parallel lines)", pre)

    def _isosceles_rules(self, groups):
        if not groups:
            return
        segs = {}
        parent = {}

        def key(s):
            return "".join(sorted(s))

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        why = {}
        for a, b, label in groups:
            parent[find(key(a))] = find(key(b))
            why[key(a)] = label
            why[key(b)] = label
        for tri in self.triangles():
            A, B, C = tri
            angs = self._triangle_angles(tri)
            if not angs:
                continue
            sides = {key(A + B): (A, B), key(B + C): (B, C), key(A + C): (A, C)}
            for (k1, s1), (k2, s2) in itertools.combinations(sides.items(), 2):
                if k1 in parent and k2 in parent and find(k1) == find(k2):
                    common = (set(s1) & set(s2)).pop()
                    others = [p for p in tri if p != common]
                    pres = sorted({why.get(k1), why.get(k2)} - {None})
                    self._add("equal", [angs[others[0]], angs[others[1]]], 0,
                              f"Isosceles Triangle Theorem (base angles are congruent)", pres)


# ══════════════════════════════════════════════════════════════════════
#  solving forward, step by step
# ══════════════════════════════════════════════════════════════════════

def _deg_text(e):
    from .fmt import mstr
    e = sp.sympify(e)
    text = mstr(e)
    return f"({text})°" if (e.is_Add or (e.is_Mul and not e.is_number)) else f"{text}°"


def _eq_expr(eq):
    """The equation as an expression that must be 0."""
    if eq["kind"] == "given":
        return eq["terms"][0] - sp.sympify(eq["total"])        # total is the value text, parsed by the solver
    if eq["kind"] == "equal":
        return eq["terms"][0] - eq["terms"][1]
    if eq["total"] == 0 and eq["reason"] in ("Angle Addition Postulate", "Exterior Angle Theorem"):
        return eq["terms"][0] - sum(eq["terms"][1:])
    return sum(eq["terms"]) - eq["total"]


class Solution:
    def __init__(self, an: Analysis):
        self.an = an
        self.known = {}                 # angle Symbol -> (expr, step id)
        self.uvals = {}                 # user variable -> (value, step id)
        self.steps = []
        self.contradiction = None
        self._run()

    # text helpers -------------------------------------------------------
    def m(self, sym):
        return f"m{self.an.name(sym)}"

    def _expr_text(self, e):
        from .fmt import mstr
        return mstr(e)

    def _eq_text(self, eq):
        t = eq["terms"]
        if eq["kind"] == "equal" or eq["kind"] == "given":
            if eq["kind"] == "given":
                return f"{self.m(t[0])} = {_deg_text(eq['value'])}" if "value" in eq else f"{self.m(t[0])} = {eq['total']}°"
            return f"{self.m(t[0])} = {self.m(t[1])}"
        if eq["reason"] in ("Angle Addition Postulate", "Exterior Angle Theorem"):
            return f"{self.m(t[0])} = " + " + ".join(self.m(x) for x in t[1:])
        return " + ".join(self.m(x) for x in t) + f" = {eq['total']}°"

    def _sub_text(self, eq):
        t = eq["terms"]

        def val(sym):
            if sym in self.known:
                return _deg_text(self.known[sym][0])
            return self.m(sym)
        if eq["kind"] == "equal":
            return f"{val(t[0])} = {val(t[1])}"
        if eq["reason"] in ("Angle Addition Postulate", "Exterior Angle Theorem"):
            return f"{val(t[0])} = " + " + ".join(val(x) for x in t[1:])
        return " + ".join(val(x) for x in t) + f" = {eq['total']}°"

    # solving ------------------------------------------------------------
    def _subs(self, e):
        e = e.subs({s: v[0] for s, v in self.known.items()})
        return e.subs({s: v[0] for s, v in self.uvals.items()})

    def _user_syms(self, e):
        return [s for s in e.free_symbols if s not in self.an.var_info]

    def _ang_syms(self, e):
        return [s for s in e.free_symbols if s in self.an.var_info]

    def _new_step(self, **kw):
        kw["id"] = len(self.steps) + 1
        self.steps.append(kw)
        return kw["id"]

    def _used(self, eq):
        """Step ids whose knowns appear in the equation, plus the given statements it relies on."""
        ids = []
        for s in eq["terms"]:
            if s in self.known:
                ids.append(self.known[s][1])
        return ids

    def _run(self):
        an = self.an
        # givens with measures first (they are the starting facts)
        parsed = {}
        for idx, eq in enumerate(an.eqs):
            if eq["kind"] == "given":
                try:
                    eq["total"] = str(eq["total"])
                    parsed[idx] = P.parse(eq["total"], {})
                    eq["value"] = parsed[idx]
                except MathError:
                    raise MathError(f"I can't read '{eq['total']}' as an angle measure.")
        for idx, eq in enumerate(an.eqs):
            if eq["kind"] != "given":
                continue
            v = eq["terms"][0]
            val = parsed[idx]
            if v in self.known:
                continue
            sid = self._new_step(kind="given", eq=eq, target=v, value=val, premises=[], relation=self._eq_text(eq), reason=eq["reason"],
                                 pre_text=eq.get("premises", []))
            self.known[v] = (val, sid)
        progress = True
        guard = 0
        while progress and guard < 200:
            guard += 1
            progress = False
            for eq in sorted(an.eqs, key=lambda e: 0 if (e["kind"] == "equal" or e["reason"].startswith("Exterior")) else 1):
                if eq["kind"] == "given":
                    continue
                if self._try_eq(eq):
                    progress = True
                    break
            if not progress:
                progress = self._try_system()

    def _try_eq(self, eq):
        E = sp.expand(self._subs(_eq_expr(eq)))
        angs = self._ang_syms(E)
        users = self._user_syms(E)
        if len(angs) == 1:
            u = angs[0]
            sol = sp.solve(E, u)
            if len(sol) != 1:
                return False
            val = sp.simplify(sol[0])
            relation, sub = self._eq_text(eq), self._sub_text(eq)
            sid = self._new_step(kind="rule", eq=eq, target=u, value=val, premises=self._used(eq), relation=relation, sub=sub,
                                 reason=eq["reason"], pre_text=eq["premises"])
            self.known[u] = (val, sid)
            return True
        if not angs and users:
            if len(users) != 1:
                return False
            x = users[0]
            sol = sp.solve(E, x)
            if len(sol) != 1:
                return False
            val = sp.nsimplify(sol[0])
            relation, sub = self._eq_text(eq), self._sub_text(eq)
            sid = self._new_step(kind="solve", eq=eq, target=x, value=val, premises=self._used(eq), relation=relation, sub=sub,
                                 reason=eq["reason"], pre_text=eq["premises"], equation=E)
            self.uvals[x] = (val, sid)
            for s, (ex, ssid) in list(self.known.items()):
                if x in ex.free_symbols:
                    new = sp.simplify(ex.subs(x, val))
                    self.known[s] = (new, self._new_step(kind="evaluate", target=s, value=new, premises=[ssid, sid], before=ex, x=x, xval=val))
            return True
        if not angs and not users:
            if sp.simplify(E) != 0 and not self.contradiction:
                self.contradiction = f"The givens don't agree: {self._eq_text(eq)} ({eq['reason']}) fails."
            return False
        return False

    def _try_system(self):
        pending = []
        for eq in self.an.eqs:
            if eq["kind"] == "given":
                continue
            E = sp.expand(self._subs(_eq_expr(eq)))
            if len(self._ang_syms(E)) >= 2 and not self._user_syms(E):
                pending.append((eq, E))
        if not pending:
            return False
        unknowns = sorted({s for _, E in pending for s in self._ang_syms(E)}, key=str)
        try:
            sols = sp.solve([E for _, E in pending], unknowns, dict=True)
        except Exception:
            return False
        if len(sols) != 1:
            return False
        progress = False
        adj = {}
        for eq, E in pending:
            vs = set(self._ang_syms(E))
            for v in vs:
                adj.setdefault(v, set()).update(vs)

        def component(start):
            seen, todo = set(), [start]
            while todo:
                v = todo.pop()
                if v in seen:
                    continue
                seen.add(v)
                todo += list(adj.get(v, ()))
            return seen
        snapshot = {}
        for u, val in sols[0].items():
            if u in self.known or val.free_symbols:
                continue
            comp = component(u)
            eqs = [eq for eq, E in pending if set(self._ang_syms(E)) & comp]
            rows = [(self._sub_text(eq), eq["reason"], list(eq["premises"])) for eq in eqs]
            prem = sorted({i for eq in eqs for i in self._used(eq)})
            relation = ";  ".join(r[0] for r in rows[:3]) + (" …" if len(rows) > 3 else "")
            snapshot[u] = (sp.nsimplify(val), prem, relation, rows)
        for u, (val, prem, relation, rows) in snapshot.items():
            sid = self._new_step(kind="system", target=u, value=val, premises=prem, relation=relation, eq_rows=rows,
                                 reason="Solve the equations together (substitution, then combine like terms)")
            self.known[u] = (val, sid)
            progress = True
        return progress

    # results -------------------------------------------------------------
    def value_of(self, sym):
        if sym in self.known:
            e = self._subs(self.known[sym][0])
            return e
        return None

    def numeric_value(self, sym):
        e = self.value_of(sym)
        return e if e is not None and not e.free_symbols else None

    def all_angles(self):
        """[(name, value or None, vertex, geo)] for every named angle in the drawing."""
        out = []
        for sym, info in self.an.var_info.items():
            out.append((info["name"], self.value_of(sym), info["vertex"], info["geo"], sym))
        return sorted(out, key=lambda t: (t[2], t[3]))

    def slice_ids(self, sym_or_ids):
        """Steps needed to explain the given targets, in order."""
        todo = [self.known[s][1] for s in sym_or_ids if s in self.known]
        need = set()
        while todo:
            i = todo.pop()
            if i in need:
                continue
            need.add(i)
            todo += self.steps[i - 1]["premises"]
        return sorted(need)

    # proof writing -------------------------------------------------------
    def proof_rows(self, targets, claim=None):
        """[(statement, reason)] — a two-column proof that each target angle has its value."""
        from .fmt import mstr
        ids = self.slice_ids(targets)
        rows = []
        gv_seen = set()

        def givens_for(step):
            for t in step.get("pre_text", []) or []:
                if t not in gv_seen:
                    gv_seen.add(t)
                    rows.append((t, "Given"))
        for i in ids:
            st = self.steps[i - 1]
            k = st["kind"]
            if k == "given":
                givens_for(st)
                rows.append((st["relation"], "Given" if st["reason"] == "Given" else st["reason"]))
            elif k == "rule":
                givens_for(st)
                rows.append((st["relation"], st["reason"]))
                if st["sub"] != st["relation"]:
                    rows.append((st["sub"], "Substitution Property of Equality"))
                rows.append((f"{self.m(st['target'])} = {_deg_text(st['value'])}", self._solve_reason(st)))
            elif k == "solve":
                givens_for(st)
                rows.append((st["relation"], st["reason"]))
                rows.append((st["sub"], "Substitution Property of Equality"))
                rows.append((f"{mstr(st['target'])} = {mstr(st['value'])}", "Algebra (combine like terms, then undo the operations)"))
            elif k == "evaluate":
                shown = st["before"].subs(st["x"], sp.Symbol("(" + mstr(st["xval"]) + ")"))
                rows.append((f"{self.m(st['target'])} = {mstr(shown)} = {_deg_text(st['value'])}",
                             f"Substitution ({mstr(st['x'])} = {mstr(st['xval'])})"))
            else:
                for text, reason, pres in st["eq_rows"]:
                    for t in pres:
                        if t not in gv_seen:
                            gv_seen.add(t)
                            rows.append((t, "Given"))
                    rows.append((text, reason))
                rows.append((f"{self.m(st['target'])} = {_deg_text(st['value'])}", "Algebra: substitute, combine like terms, solve"))
        if claim:
            rows.append((claim, "Conclusion"))
        return rows

    def _solve_reason(self, st):
        eq = st["eq"]
        if eq["kind"] == "equal":
            return "Substitution Property of Equality"
        unknown_coefs = 1
        if eq["total"] in (180, 360) and eq["reason"] != "Angle Addition Postulate":
            return "Subtraction Property of Equality"
        return "Algebra (add or subtract to solve for the angle)"


# ══════════════════════════════════════════════════════════════════════
#  proving a statement with no numbers (certificate search)
# ══════════════════════════════════════════════════════════════════════

def prove_equal(an: Analysis, sol: Solution, lhs_sym, rhs_sym):
    """Rows of a proof that lhs = rhs using only the figure's relationships, or None."""
    pool = [e for e in an.eqs if e["kind"] != "given" or True]
    syms = sorted(an.var_info, key=str)
    idx = {s: i for i, s in enumerate(syms)}

    def row(eq):
        vec = [0] * (len(syms) + 1)
        if eq["kind"] == "given":
            try:
                val = P.parse(str(eq["total"]), {})
            except MathError:
                return None
            if not val.is_number:
                return None
            vec[idx[eq["terms"][0]]] = 1
            vec[-1] = sp.nsimplify(val)
            return vec
        if eq["kind"] == "equal":
            vec[idx[eq["terms"][0]]] += 1
            vec[idx[eq["terms"][1]]] -= 1
            return vec
        if eq["reason"] in ("Angle Addition Postulate", "Exterior Angle Theorem"):
            vec[idx[eq["terms"][0]]] += 1
            for t in eq["terms"][1:]:
                vec[idx[t]] -= 1
            return vec
        for t in eq["terms"]:
            vec[idx[t]] += 1
        vec[-1] = eq["total"]
        return vec
    rows = [(e, row(e)) for e in pool]
    rows = [(e, r) for e, r in rows if r is not None]
    target = [0] * (len(syms) + 1)
    target[idx[lhs_sym]] = 1
    target[idx[rhs_sym]] -= 1

    def in_span(sub):
        if not sub:
            return False
        M = sp.Matrix([r for _, r in sub])
        return sp.Matrix.vstack(M, sp.Matrix([target])).rank() == M.rank()
    if not in_span(rows):
        return None
    chosen = list(rows)
    for item in list(chosen):
        trial = [c for c in chosen if c is not item]
        if in_span(trial):
            chosen = trial
    out = []
    seen = set()
    for eq, _ in chosen:
        for p in eq["premises"] or []:
            if p not in seen:
                seen.add(p)
                out.append((p, "Given"))
        if eq["kind"] == "given" and eq["reason"] == "Given":
            out.append((sol._eq_text(eq), "Given"))
        else:
            out.append((sol._eq_text(eq), eq["reason"]))
    L, R = f"m{an.name(lhs_sym)}", f"m{an.name(rhs_sym)}"
    if len(chosen) == 1 and chosen[0][0]["kind"] == "equal":
        return out[:-1] + [(f"{L} = {R}", chosen[0][0]["reason"])]
    if all(e["kind"] == "equal" for e, _ in chosen) and len(chosen) > 1:
        reason = "Transitive Property of Equality"
    elif len(chosen) == 2 and all(e["kind"] == "sum" and e["total"] == 180 for e, _ in chosen):
        reason = "Substitution and Subtraction Properties of Equality (both sums are 180°)"
    else:
        reason = "Algebra: substitute and combine the statements above"
    out.append((f"{L} = {R}", reason))
    return out


def resolve_angle(an: Analysis, text):
    t = _clean(text)
    m = re.fullmatch(rf"(?:angle )?{_ANG}", t)
    if not m:
        raise MathError(f"'{text}' isn't an angle name. Write three letters like ∠ABC.")
    return an.angle_var(m.group(1).replace(" ", ""))

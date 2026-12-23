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
import time

import sympy as sp

from . import parse as P
from .errors import MathError

TOL_ANGLE = 0.02            # radians: rays closer than this point the same way
EPS_STRAIGHT = 0.02


# ══════════════════════════════════════════════════════════════════════
#  the figure
# ══════════════════════════════════════════════════════════════════════

class Figure:
    """Points, drawn objects, givens, and *definitions*.

    A point is either free (it just has coordinates) or defined by a construction, so it stays exactly
    where it belongs when something moves:

        {"type": "on",    "obj": ["segment", "A", "C"], "t": 0.4}     a point 40% of the way from A to C
        {"type": "mid",   "a": "A", "b": "B"}                          midpoint
        {"type": "inter", "o1": [kind, P, Q], "o2": [kind, P, Q]}      where two lines/segments/rays cross
        {"type": "foot",  "p": "P", "obj": [kind, A, B]}               foot of the perpendicular from P
        {"type": "par",   "p": "P", "a": "A", "b": "B", "k": 1}        P + k·(B − A)  (parallel to AB)
        {"type": "bis",   "v": "B", "a": "A", "c": "C"}                on the bisector of ∠ABC
        {"type": "oncirc","circle": ["circle", "O", "A"], "deg": 60}   a point on a circle
        {"type": "tan",   "circle": ["circle", "O", "A"], "k": 1}      A + k·(perpendicular to OA)  (a tangent)
        {"type": "lc",    "circle": [...], "obj": [kind, P, Q], "which": 0|1}   line–circle crossing
        {"type": "cc",    "c1": [...], "c2": [...], "which": 0|1}                circle–circle crossing

    A circle is the object ("circle", centre, point on it).
    """

    def __init__(self, points=None, objects=None, givens=None, goal=None, defs=None, auto=None, frame=None):
        self.auto = sorted(set(auto or []))                       # points the user never gave coordinates for (the picture may stand them upright)
        self.frame = list(frame or [])                            # the first triangle / side: it goes on the bottom, left to right
        self.points = {k: (float(v[0]), float(v[1])) for k, v in (points or {}).items()}
        self.objects = [tuple(o) for o in (objects or [])]       # (kind, P, Q)
        self.givens = [dict(g) for g in (givens or [])]
        self.goal = goal                                          # {"mode": "find"|"prove", "text": "..."}
        self.defs = {k: dict(v) for k, v in (defs or {}).items()}

    def to_dict(self):
        return {"points": {k: [round(v[0], 6), round(v[1], 6)] for k, v in self.points.items()},
                "objects": [list(o) for o in self.objects],
                "givens": [{k: v for k, v in g.items() if not k.startswith("_")} for g in self.givens],
                "goal": self.goal, "defs": self.defs, "auto": self.auto, "frame": self.frame}

    @classmethod
    def from_dict(cls, d):
        f = cls(d.get("points"), d.get("objects"), d.get("givens"), d.get("goal"), d.get("defs"), d.get("auto"), d.get("frame"))
        f.resolve()
        return f

    # ── names ──────────────────────────────────────────────────────────
    def next_label(self):
        for i in range(26):
            c = chr(65 + i)
            if c not in self.points:
                return c
        for j in range(26):
            for k in range(1, 10):
                c = chr(65 + j) + str(k)
                if c not in self.points:
                    return c
        return "Z9"

    def _need(self, *names):
        for n in names:
            if n not in self.points:
                raise MathError(f"There's no point {n} yet. Add it first, e.g.  point {n} (0, 0)")

    def _check_name(self, name):
        if not re.fullmatch(r"[A-Z][A-Za-z0-9]?", name):
            raise MathError(f"Point names are a capital letter (like A or B). '{name}' won't work.")

    # ── points ─────────────────────────────────────────────────────────
    def _no_twin(self, name, pos):
        for n, q in self.points.items():
            if n != name and math.dist(pos, q) < 1e-6:
                raise MathError(f"{name} would sit exactly on top of {n}. Use {n}, or put {name} somewhere else.")

    def add_point(self, name, x, y):
        self._check_name(name)
        self._no_twin(name, (float(x), float(y)))
        self.points[name] = (float(x), float(y))
        self.defs.pop(name, None)

    def add_def(self, name, d):
        """Add (or replace) a constructed point; raises a friendly error when it can't exist."""
        self._check_name(name)
        pos = eval_def(self, d, strict=True)
        if pos is None:
            raise MathError("That construction doesn't exist in this figure (for example, the bisector of a straight angle).")
        self._no_twin(name, pos)
        self.points[name] = pos
        self.defs[name] = d
        return pos

    def resolve(self):
        """Recompute every constructed point from the free ones (in the order they were made)."""
        for _ in range(2):                       # a constructed point may depend on one defined later in the list
            for name, d in self.defs.items():
                pos = eval_def(self, d, strict=False)
                if pos is not None:
                    self.points[name] = pos

    def depends_on(self, name):
        """Constructed points (transitively) built from `name`."""
        out, todo = set(), {name}
        while todo:
            n = todo.pop()
            for k, d in self.defs.items():
                if k not in out and n in def_inputs(d):
                    out.add(k)
                    todo.add(k)
        return out

    def remove_point(self, name):
        gone = {name} | self.depends_on(name)
        for n in gone:
            self.points.pop(n, None)
            self.defs.pop(n, None)
        self.objects = [o for o in self.objects if o[1] not in gone and o[2] not in gone]
        # a circle that lost its centre or its point takes its dependants with it (handled above); drop givens that name a removed point
        keep = []
        for g in self.givens:
            letters = set("".join(str(v) for k, v in g.items() if k != "type" and not k.startswith("_")))
            if not (letters & gone):
                keep.append(g)
        self.givens = keep
        return gone

    # ── drawn objects ──────────────────────────────────────────────────
    def add_object(self, kind, p, q):
        self._need(p, q)
        if p == q:
            raise MathError("A line needs two different points." if kind != "circle" else "A circle needs its centre and a different point on it.")
        if kind == "circle":
            if ("circle", p, q) not in self.objects:
                self.objects.append(("circle", p, q))
            return
        if (kind, p, q) not in self.objects and (kind, q, p) not in self.objects or kind == "ray":
            if (kind, p, q) not in self.objects:
                self.objects.append((kind, p, q))

    def has_object(self, kind, p, q):
        return (kind, p, q) in self.objects or (kind != "ray" and (kind, q, p) in self.objects)

    def add_given(self, text):
        g = parse_given(text)
        if g["type"] == "tangent_at":
            g = self._resolve_tangent(g)
        self.givens.append(g)
        return g

    def _resolve_tangent(self, g):
        """'PT is tangent at T' → the circle (drawn with a centre and a point on it) that passes through T."""
        t, line = g["at"], g["line"]
        if t not in line:
            raise MathError(f"The point of tangency {t} should be one of the letters of {line}.")
        self._need(t)
        for k, o, q in self.objects:
            if k == "circle" and o in self.points and q in self.points:
                r = math.dist(self.points[o], self.points[q])
                if abs(math.dist(self.points[o], self.points[t]) - r) <= 1e-3 * max(r, 1):
                    return {"type": "tangent", "a": t + line.replace(t, ""), "circle": o}
        raise MathError(f"I don't see a circle through {t}. Draw it first, e.g.  circle O through {t}")

    # ── facts that come from how the figure was built ─────────────────
    def all_givens(self):
        """The givens the user wrote plus the facts a construction guarantees (midpoint, perpendicular foot, …)."""
        out = [dict(g) for g in self.givens]
        for name, d in self.defs.items():
            t = d["type"]
            if t == "mid":
                a, b = d["a"], d["b"]
                out.append({"type": "congruent_segments", "a": a + name, "b": name + b, "label": f"{a}{name} ≅ {name}{b}",
                            "reason": f"Midpoint Theorem ({name} is the midpoint of {a}{b})", "built": True})
            elif t == "foot":
                A, B = d["obj"][1], d["obj"][2]
                out.append({"type": "perpendicular", "a": d["p"] + name, "b": A + B, "label": f"{d['p']}{name} ⊥ {A}{B}",
                            "reason": f"Construction ({d['p']}{name} is drawn perpendicular to {A}{B})", "built": True})
            elif t == "par":
                out.append({"type": "parallel", "a": d["p"] + name, "b": d["a"] + d["b"], "label": f"{d['p']}{name} ∥ {d['a']}{d['b']}",
                            "reason": f"Parallel Postulate (construct the line through {d['p']} parallel to {d['a']}{d['b']})", "built": True})
            elif t == "bis":
                out.append({"type": "bisects", "ray": d["v"] + name, "angle": d["a"] + d["v"] + d["c"],
                            "label": f"{d['v']}{name} bisects ∠{d['a']}{d['v']}{d['c']}",
                            "reason": f"Construction ({d['v']}{name} is drawn bisecting ∠{d['a']}{d['v']}{d['c']})", "built": True})
            elif t == "rot":
                p, q = d["p"], d["q"]
                why = f"Compass construction ({name} is where the circles with centres {p} and {q} and radius {p}{q} meet)"
                out.append({"type": "congruent_segments", "a": p + name, "b": p + q, "label": f"{p}{name} ≅ {p}{q}", "built": True, "reason": why})
                out.append({"type": "congruent_segments", "a": q + name, "b": p + q, "label": f"{q}{name} ≅ {p}{q}", "built": True, "reason": why})
            elif t == "copy":
                out.append({"type": "congruent_segments", "a": d["v"] + name, "b": d["a"] + d["b"], "label": f"{d['v']}{name} ≅ {d['a']}{d['b']}", "built": True,
                            "reason": f"Ruler Postulate (construct {name} on ray {d['v']}{d['w']} so that {d['v']}{name} = {d['a']}{d['b']})"})
            elif t == "tan":
                O, A = d["circle"][1], d["circle"][2]
                out.append({"type": "tangent", "a": A + name, "circle": O, "label": f"{A}{name} is tangent to circle {O} at {A}",
                            "reason": "Given", "built": True})
        return out


def def_inputs(d):
    """Names of the points a definition is built from."""
    t = d["type"]
    names = []
    for key in ("a", "b", "p", "v", "c", "q", "w"):
        if key in d and isinstance(d[key], str):
            names.append(d[key])
    for key in ("obj", "o1", "o2", "circle", "c1", "c2"):
        if key in d:
            names += [x for x in d[key][1:3]]
    return names


def _cross(u, v):
    return u[0] * v[1] - u[1] * v[0]


def _intersect_objs(pts, o1, o2, strict):
    """Crossing of two line-like objects (kind, P, Q)."""
    p1, q1, p2, q2 = pts[o1[1]], pts[o1[2]], pts[o2[1]], pts[o2[2]]
    d1, d2 = _vec(p1, q1), _vec(p2, q2)
    den = _cross(d1, d2)
    if abs(den) < 1e-12:
        return None
    w = _vec(p1, p2)
    t = _cross(w, d2) / den
    u = _cross(w, d1) / den

    def ok(kind, s):
        return kind == "line" or (s >= -1e-9 if kind == "ray" else -1e-9 <= s <= 1 + 1e-9)
    if strict and not (ok(o1[0], t) and ok(o2[0], u)):
        return None
    return (p1[0] + t * d1[0], p1[1] + t * d1[1])


def _line_circle(pts, circle, obj):
    O, A = pts[circle[1]], pts[circle[2]]
    r = math.dist(O, A)
    p, q = pts[obj[1]], pts[obj[2]]
    d = _vec(p, q)
    a = d[0] ** 2 + d[1] ** 2
    if not a:
        return []
    f = (p[0] - O[0], p[1] - O[1])
    b = 2 * (f[0] * d[0] + f[1] * d[1])
    c = f[0] ** 2 + f[1] ** 2 - r * r
    disc = b * b - 4 * a * c
    if disc < 0:
        return []
    sq = math.sqrt(disc)
    out = []
    for u in sorted({(-b - sq) / (2 * a), (-b + sq) / (2 * a)}) if sq > 1e-12 else [(-b) / (2 * a)]:
        k = obj[0]
        if k == "segment" and not (-1e-9 <= u <= 1 + 1e-9):
            continue
        if k == "ray" and u < -1e-9:
            continue
        out.append((p[0] + u * d[0], p[1] + u * d[1]))
    return out


def _circle_circle(pts, c1, c2):
    O1, A1, O2, A2 = pts[c1[1]], pts[c1[2]], pts[c2[1]], pts[c2[2]]
    r1, r2 = math.dist(O1, A1), math.dist(O2, A2)
    d = math.dist(O1, O2)
    if d < 1e-12 or d > r1 + r2 + 1e-9 or d < abs(r1 - r2) - 1e-9:
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0.0))
    ux, uy = (O2[0] - O1[0]) / d, (O2[1] - O1[1]) / d
    mx, my = O1[0] + a * ux, O1[1] + a * uy
    return [(mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)]


def eval_def(fig, d, strict=False):
    """Where a constructed point is. With strict=False a construction that has stopped existing returns None (the point stays put)."""
    pts = fig.points
    try:
        t = d["type"]
        if t == "on":
            k, P_, Q_ = d["obj"]
            p, q = pts[P_], pts[Q_]
            tt = float(d["t"])
            if strict:
                if k == "segment" and not (-1e-9 <= tt <= 1 + 1e-9):
                    raise MathError("A point on a segment has to be between its ends.")
                if k == "ray" and tt < -1e-9:
                    raise MathError("A point on a ray can't be behind its starting point.")
            return (p[0] + tt * (q[0] - p[0]), p[1] + tt * (q[1] - p[1]))
        if t == "mid":
            a, b = pts[d["a"]], pts[d["b"]]
            return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if t == "inter":
            r = _intersect_objs(pts, d["o1"], d["o2"], strict)
            if r is None and strict:
                raise MathError("Those two don't cross (they're parallel, or a segment or ray stops short of the other).")
            return r
        if t == "foot":
            P_ = pts[d["p"]]
            a, b = pts[d["obj"][1]], pts[d["obj"][2]]
            dd = _vec(a, b)
            L2 = dd[0] ** 2 + dd[1] ** 2
            if not L2:
                return None
            u = ((P_[0] - a[0]) * dd[0] + (P_[1] - a[1]) * dd[1]) / L2
            return (a[0] + u * dd[0], a[1] + u * dd[1])
        if t == "par":
            p, a, b = pts[d["p"]], pts[d["a"]], pts[d["b"]]
            k = float(d.get("k", 1))
            return (p[0] + k * (b[0] - a[0]), p[1] + k * (b[1] - a[1]))
        if t == "bis":
            v, a, c = pts[d["v"]], pts[d["a"]], pts[d["c"]]
            ua, uc = _norm(_vec(v, a)), _norm(_vec(v, c))
            s = (ua[0] + uc[0], ua[1] + uc[1])
            if math.hypot(*s) < 1e-9:
                return None
            s = _norm(s)
            L = min(math.dist(v, a), math.dist(v, c))
            return (v[0] + s[0] * L, v[1] + s[1] * L)
        if t == "oncirc":
            O, A = pts[d["circle"][1]], pts[d["circle"][2]]
            r = math.dist(O, A)
            a = math.radians(float(d["deg"]))
            return (O[0] + r * math.cos(a), O[1] + r * math.sin(a))
        if t == "tan":
            O, A = pts[d["circle"][1]], pts[d["circle"][2]]
            k = float(d.get("k", 1))
            return (A[0] + k * -(A[1] - O[1]), A[1] + k * (A[0] - O[0]))
        if t == "rot":
            p, q = pts[d["p"]], pts[d["q"]]
            a = math.radians(float(d["deg"]))
            dx, dy = q[0] - p[0], q[1] - p[1]
            return (p[0] + dx * math.cos(a) - dy * math.sin(a), p[1] + dx * math.sin(a) + dy * math.cos(a))
        if t == "copy":
            v, w, a_, b_ = pts[d["v"]], pts[d["w"]], pts[d["a"]], pts[d["b"]]
            u = _norm(_vec(v, w))
            r = math.dist(a_, b_)
            return (v[0] + u[0] * r, v[1] + u[1] * r)
        if t == "lc":
            hits = _line_circle(pts, d["circle"], d["obj"])
            w = int(d.get("which", 0))
            if w >= len(hits):
                if strict:
                    raise MathError("That line or segment doesn't cross the circle" + (" twice." if w else "."))
                return None
            return hits[w]
        if t == "cc":
            hits = _circle_circle(pts, d["c1"], d["c2"])
            w = int(d.get("which", 0))
            if w >= len(hits):
                if strict:
                    raise MathError("Those two circles don't cross.")
                return None
            return hits[w]
    except KeyError as e:
        if strict:
            raise MathError(f"There's no point {e.args[0]} yet.")
        return None
    raise MathError(f"Unknown construction '{d.get('type')}'.")


# ══════════════════════════════════════════════════════════════════════
#  givens: text → dict
# ══════════════════════════════════════════════════════════════════════

_NAME3 = r"([A-Z])\s*([A-Z])\s*([A-Z])"
_ANG = r"((?:[A-Z]\s*){3}|[A-Z](?![A-Z]))"


def _clean(t):
    t = t.strip()
    t = t.replace("⌒", " arc ").replace("∠", " angle ").replace("°", "").replace("≅", " cong ").replace("∥", " par ").replace("||", " par ").replace("⊥", " perp ")
    t = re.sub(r"\bm\s*angle", "angle", t)
    t = re.sub(r"\bparallel to\b|\bparallel\b", " par ", t)
    t = re.sub(r"\bperpendicular to\b|\bperpendicular\b", " perp ", t)
    t = re.sub(r"\bcongruent to\b|\bcongruent\b|~=|≈", " cong ", t)
    t = re.sub(r"\bis tangent to\b|\btangent to\b|\btangent\b", " tan ", t)
    t = t.replace("△", " tri ").replace("▵", " tri ")
    t = re.sub(r"\btriangle\b", " tri ", t)
    t = re.sub(r"\bis similar to\b|\bsimilar to\b|\bsimilar\b|~", " sim ", t)
    t = re.sub(r"\bperpendicular bisector\b", " perp bisector ", t)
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
    m = re.fullmatch(rf"angle {_ANG}\s*=\s*(.+)", t)
    if m and "angle" not in m.group(2):
        return {"type": "measure", "angle": m.group(1).replace(" ", ""), "value": m.group(2).strip()}
    m = re.fullmatch(rf"(?:ray )?([A-Z])\s*([A-Z]) bisects angle {_NAME3}", t)
    if m:
        return {"type": "bisects", "ray": m.group(1) + m.group(2), "angle": "".join(m.groups()[2:])}
    m = re.fullmatch(r"([A-Z]) is the midpoint of ([A-Z])\s*([A-Z])", t) or re.fullmatch(r"([A-Z]) is (?:a )?midpoint of ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "congruent_segments", "a": m.group(2) + m.group(1), "b": m.group(1) + m.group(3)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) tan (?:circle )?([A-Z])(?: at ([A-Z]))?", t)
    if m:
        a = m.group(1) + m.group(2)
        if m.group(4):                                           # "at T": T is where it touches, and the solver wants that letter first
            if m.group(4) not in a:
                raise MathError(f"The point of tangency {m.group(4)} should be one of the letters of {a}.")
            a = m.group(4) + a.replace(m.group(4), "")
        return {"type": "tangent", "a": a, "circle": m.group(3)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) par ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "parallel", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) perp ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "perpendicular", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z])\s*(?:=|cong)\s*([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "congruent_segments", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    g = _parse_given_more(t)
    if g:
        return g
    raise MathError(f"I couldn't read the given '{raw}'. Try:  ∠ABC = 50   |   AB ∥ CD   |   AB ⊥ CD   |   AB ≅ CD   |   ∠ABC ≅ ∠DEF   |   BD bisects ∠ABC   |   right ∠ABC   |   AT tangent to circle O   |   AB = 5   |   ABCD is a parallelogram   |   △ABC ≅ △DEF   |   ∠1 and ∠2 are supplementary")


_SHAPES = ("isosceles trapezoid", "parallelogram", "rhombus", "rectangle", "square", "trapezoid", "kite", "quadrilateral", "polygon")


def _parse_given_more(t):
    """Givens added with the lengths / congruence / quadrilateral layer. `t` is already cleaned."""
    m = re.fullmatch(rf"angle {_ANG}\s*\+\s*angle {_ANG}\s*=\s*(\d+(?:\.\d+)?)", t)
    if m:
        return {"type": "pair", "a": m.group(1).replace(" ", ""), "b": m.group(2).replace(" ", ""), "total": m.group(3)}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) is tan(?:gent)?(?: to (?:the )?circle)? at ([A-Z])", t)
    if m:
        return {"type": "tangent_at", "line": m.group(1) + m.group(2), "at": m.group(3)}
    m = re.fullmatch(rf"angle {_ANG} and angle {_ANG} are (complementary|supplementary)(?: angles)?", t)
    if m:
        return {"type": m.group(3), "a": m.group(1).replace(" ", ""), "b": m.group(2).replace(" ", "")}
    m = re.fullmatch(r"tri ((?:[A-Z]\s*){3}) cong tri ((?:[A-Z]\s*){3})", t)
    if m:
        return {"type": "cong_tri", "a": m.group(1).replace(" ", ""), "b": m.group(2).replace(" ", "")}
    m = re.fullmatch(r"tri ((?:[A-Z]\s*){3}) sim tri ((?:[A-Z]\s*){3})", t)
    if m:
        return {"type": "sim_tri", "a": m.group(1).replace(" ", ""), "b": m.group(2).replace(" ", "")}
    m = re.fullmatch(r"tri ((?:[A-Z]\s*){3}) is (equilateral)", t)
    if m:
        return {"type": "equilateral", "tri": m.group(1).replace(" ", "")}
    m = re.fullmatch(r"((?:[A-Z]\s*){3,8}) is (?:a |an )?(" + "|".join(_SHAPES) + ")", t)
    if m:
        return {"type": "shape", "kind": m.group(2), "pts": m.group(1).replace(" ", "")}
    m = re.fullmatch(r"([A-Z])\s*([A-Z]) is (?:the )?perp bisector of ([A-Z])\s*([A-Z])", t)
    if m:
        return {"type": "perp_bisector", "a": m.group(1) + m.group(2), "b": m.group(3) + m.group(4)}
    m = re.fullmatch(rf"(angle {_ANG}|[A-Z]\s*[A-Z])\s*([<>])\s*(angle {_ANG}|[A-Z]\s*[A-Z])", t)
    if m:
        def side(x):
            x = x.strip()
            return ("ang", x[6:].replace(" ", "")) if x.startswith("angle ") else ("seg", x.replace(" ", ""))
        (ka, a), (kb, b) = side(m.group(1)), side(m.group(4))
        if ka == kb:
            return {"type": "greater", "kind": ka, "a": a if m.group(3) == ">" else b, "b": b if m.group(3) == ">" else a}
    m = re.fullmatch(r"([A-Z])\s*([A-Z])\s*=\s*(.+)", t)
    if m and not re.fullmatch(r"[A-Z]\s*[A-Z]", m.group(3).strip()) and "angle" not in m.group(3):
        return {"type": "length", "seg": m.group(1) + m.group(2), "value": m.group(3).strip()}
    return None


def given_text(g):
    t = g["type"]
    if t == "pair":
        return f"m∠{g['a']} + m∠{g['b']} = {g['total']}°"
    if t in ("complementary", "supplementary"):
        return f"∠{g['a']} and ∠{g['b']} are {t}"
    if t == "cong_tri":
        return f"△{g['a']} ≅ △{g['b']}"
    if t == "sim_tri":
        return f"△{g['a']} ~ △{g['b']}"
    if t == "equilateral":
        return f"△{g['tri']} is equilateral"
    if t == "shape":
        return f"{g['pts']} is a {g['kind']}"
    if t == "perp_bisector":
        return f"{g['a']} is the perpendicular bisector of {g['b']}"
    if t == "greater":
        return (f"∠{g['a']} > ∠{g['b']}" if g["kind"] == "ang" else f"{g['a']} > {g['b']}")
    if t == "length":
        return f"{g['seg']} = {g['value']}"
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
    if t == "tangent":
        return f"{g['a']} is tangent to circle {g['circle']}"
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
        self.alias = {}
        self.focus = None
        self.deadline = None          # time.monotonic() value after which deduction stops (used by the construction search)
        self.stop_at_focus = False     # stop as soon as the focus quantity is known
        self.extra_parallel, self.par_info = [], {}
        self.done_keys = set()
        self.premise_reason = {}   # premise text -> the reason shown beside it in a proof (default "Given")
        self.lineobjs = [o for o in fig.objects if o[0] != "circle"]
        self.circles = [o for o in fig.objects if o[0] == "circle"]
        self.arcs = {}             # (circle index, X, Y) -> Symbol for the minor arc XY
        self._build_rays()
        self._build_vars()
        self._build_lines()
        self.seglen = {}           # segment key ("AB" sorted) -> length Symbol
        self.inequalities, self.given_tris, self.shapes, self.perp_bisectors = [], [], [], []
        self._build_arcs()
        from . import figure_geo as G
        G.build_lengths(self)
        self._rules()
        G.static_rules(self)
        self._given_rules()
        self._circle_rules()
        G.circle_length_rules(self)
        self._memo = {}            # from here on the rays and angle variables never change, so lookups over them can be remembered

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
            for kind, P_, Q_ in self.lineobjs:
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
                    if _adiff(_theta(w), m["theta"]) < TOL_ANGLE:
                        # name the ray by the end of a drawn line through V when there is one (∠ACB, not ∠DCE)
                        score = (0 if self._is_end_through(name, V) else 1, math.hypot(*w))
                        if bd is None or score < bd:
                            best, bd = name, score
                m["rep"] = best
            merged = [m for m in merged if m["rep"]]
            merged.sort(key=lambda m: m["theta"])
            if len(merged) >= 2:
                self.rays[V] = merged

    def _is_end_through(self, X, V):
        """X is an end of a drawn segment/ray that passes through V."""
        for kind, P_, Q_ in self.lineobjs:
            if X in (P_, Q_) and self._on(kind, P_, Q_, V) is not None:
                return True
        return False

    def ray_index(self, V, toward):
        """Index of the ray at V pointing at point `toward` (None if there's no such drawn ray)."""
        memo = self.__dict__.get("_memo")
        if memo is not None and (V, toward) in memo:
            return memo[(V, toward)]
        found = None
        if V in self.rays and toward in self.fig.points:
            th = _theta(_vec(self.fig.points[V], self.fig.points[toward]))
            for i, r in enumerate(self.rays[V]):
                if _adiff(th, r["theta"]) < TOL_ANGLE:
                    found = i
                    break
        if memo is not None:
            memo[(V, toward)] = found
        return found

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
        if sym in self.alias:
            return self.alias[sym]
        return self.var_info[sym]["name"] if sym in self.var_info else str(sym)

    def prefer_names(self, texts):
        """Show an angle with the letters the person used for it (∠EBD, not whichever point happens to be nearest)."""
        for text in texts:
            for m in re.finditer(r"(?:∠|angle\s+)\s*([A-Z])\s*([A-Z])\s*([A-Z])", str(text)):
                try:
                    sym = self.angle_var("".join(m.groups()))
                except MathError:
                    continue
                if sym not in self.alias and not self.var_info[sym].get("seg"):
                    self.alias[sym] = "∠" + "".join(m.groups())

    def opposite(self, V, i):
        th = (self.rays[V][i]["theta"] + math.pi) % (2 * math.pi)
        for k, r in enumerate(self.rays[V]):
            if _adiff(th, r["theta"]) < TOL_ANGLE:
                return k
        return None

    # ── lines (for parallel / transversal work) ────────────────────────
    def _build_lines(self):
        for kind, P_, Q_ in self.lineobjs:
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
            tick()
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
        for kind, P_, Q_ in self.lineobjs:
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
        memo = self.__dict__.get("_memo")
        if memo is not None and ("tri", tri) in memo:
            return memo[("tri", tri)]
        A, B, C = tri
        res = {}
        for V, (X, Y) in ((A, (B, C)), (B, (A, C)), (C, (A, B))):
            i, j = self.ray_index(V, X), self.ray_index(V, Y)
            v = None if i is None or j is None else self.var(V, i, j)
            if v is None:
                res = None
                break
            res[V] = v
        if memo is not None:
            memo[("tri", tri)] = res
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
        parallel_pairs, perp_pairs = [], []
        seg_groups = []
        radii = self._radii_keys()
        for gi, g in enumerate(self.fig.all_givens()):
            t = g["type"]
            label = g.get("label") or given_text(g)
            if g.get("built") or g.get("reason"):
                self.premise_reason[label] = g.get("reason", "Given")
            if t == "measure":
                v = self.angle_var(g["angle"])
                self._add("given", [v], g["value"], g.get("reason", "Given"), key=("given", gi))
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
                self._add("equal", [self.var(V, iA, iD), self.var(V, iD, iC)], 0, "Angle Bisector Theorem (a bisector makes two congruent angles)", [label], key=("bis", gi))
            elif t == "parallel":
                parallel_pairs.append((self.line_of_pair(*g["a"]), self.line_of_pair(*g["b"]), label))
            elif t == "perpendicular":
                la, lb = self.line_of_pair(*g["a"]), self.line_of_pair(*g["b"])
                perp_pairs.append((la, lb, label))
                for V, rs in self.rays.items():
                    if V in self.lines[la]["pts"] and V in self.lines[lb]["pts"]:
                        for i, j in itertools.combinations(range(len(rs)), 2):
                            if {self.line_of_ray(V, i), self.line_of_ray(V, j)} == {la, lb}:
                                v = self.var(V, i, j)
                                if v is not None:
                                    self._add("given", [v], "90", "Perpendicular Lines Form Right Angles Theorem", [label], key=("perp", gi, v))
            elif t == "congruent_segments":
                seg_groups.append((g["a"], g["b"], label))
                sa, sb = self.seglen.get("".join(sorted(g["a"]))), self.seglen.get("".join(sorted(g["b"])))
                if sa is not None and sb is not None:
                    from . import figure_geo as G
                    G.add_equal(self, sa, sb, g.get("reason", "Given"), key=("cs", gi))
            elif t == "tangent":
                self._tangent_rule(g, label, gi)
            else:
                from . import figure_geo as G
                seg_groups.extend(G.given_rule(self, g, label, gi) or [])
        from . import figure_geo as G
        parallel_pairs = G.line_relations(self, parallel_pairs + self.extra_parallel, perp_pairs)
        self.par_info = {frozenset((a, b)): lab for a, b, lab in parallel_pairs}
        self._parallel_rules(parallel_pairs)
        self._isosceles_rules(seg_groups, radii)

    # ── circles ────────────────────────────────────────────────────────
    def _on_circle(self, ci):
        _, O, A = self.circles[ci]
        pts = self.fig.points
        r = math.dist(pts[O], pts[A])
        return [n for n, p in pts.items() if n != O and abs(math.dist(pts[O], p) - r) <= max(self.tol * 1.5, 1e-9 * r)]

    def _radii_keys(self):
        """segment key ("AB" sorted) -> circle index, for every drawn-or-not radius O–X."""
        out = {}
        for ci, (_, O, _A) in enumerate(self.circles):
            for X in self._on_circle(ci):
                out["".join(sorted(O + X))] = ci
        return out

    def _theta_on(self, ci):
        c = self.fig.points[self.circles[ci][1]]
        return {n: _theta(_vec(c, self.fig.points[n])) for n in self._on_circle(ci)}

    def _build_arcs(self):
        for ci, (_, O, _A) in enumerate(self.circles):
            th = self._theta_on(ci)
            for X, Y in itertools.combinations(sorted(th), 2):
                d = _adiff(th[X], th[Y])
                if d < EPS_STRAIGHT or abs(d - math.pi) < EPS_STRAIGHT:
                    continue
                sym = sp.Symbol(f"arc_{ci}_{X}_{Y}")
                self.arcs[(ci, X, Y)] = sym
                self.var_info[sym] = {"vertex": O, "i": -1, "j": -1, "name": f"⌒{X}{Y}", "geo": math.degrees(d), "arc": True}

    def seg_var(self, a, b):
        sym = self.seglen.get("".join(sorted(a + b)))
        if sym is None:
            raise MathError(f"{a}{b} isn't a drawn segment (both points have to lie on one drawn line, segment or ray).")
        return sym

    def arc_var(self, X, Y):
        for (ci, a, b), sym in self.arcs.items():
            if {a, b} == {X, Y}:
                return sym
        raise MathError(f"⌒{X}{Y} isn't an arc of a circle in the drawing (both points must be on the same circle, and not opposite ends of a diameter).")

    @staticmethod
    def _on_minor_arc(th, X, Y, B):
        s_, e_ = (th[X], th[Y]) if _ccw(th[X], th[Y]) <= math.pi else (th[Y], th[X])
        total = _ccw(s_, e_)
        return EPS_STRAIGHT < _ccw(s_, th[B]) < total - EPS_STRAIGHT

    def _add_lin(self, terms, coefs, total, reason, premises=()):
        key = ("lin", tuple(zip(map(str, terms), coefs)), total)
        if any(e["key"] == key for e in self.eqs):
            return
        self.eqs.append({"kind": "lin", "terms": list(terms), "coefs": list(coefs), "total": total, "reason": reason,
                         "premises": list(premises), "key": key})

    def _tangent_rule(self, g, label, gi):
        a, O = g["a"], g["circle"]
        ci = next((k for k, (_, c, _A) in enumerate(self.circles) if c == O), None)
        if ci is None:
            raise MathError(f"There's no circle with centre {O} in the drawing.")
        on = self._on_circle(ci)
        P_ = a[0] if a[0] in on else (a[1] if a[1] in on else None)
        if P_ is None:
            raise MathError(f"{a} can't be tangent to circle {O}: neither {a[0]} nor {a[1]} is on the circle.")
        T = a[1] if P_ == a[0] else a[0]
        i, j = self.ray_index(P_, O), self.ray_index(P_, T)
        if i is None or j is None:
            raise MathError(f"Draw the radius {O}{P_} and the tangent {a} so the right angle at {P_} is in the drawing.")
        v = self.var(P_, i, j)
        if v is None:
            raise MathError(f"{a} lines up with the radius {O}{P_}; it can't be tangent there.")
        self._add("given", [v], "90", "Tangent-Radius Theorem (a tangent is perpendicular to the radius at the point of tangency)",
                  [label], key=("tan", gi, v))

    def _circle_rules(self):
        pts = self.fig.points
        for ci, (_, O, _A) in enumerate(self.circles):
            th = self._theta_on(ci)
            on = sorted(th)
            mine = {k: v for k, v in self.arcs.items() if k[0] == ci}
            for (_, X, Y), arc in mine.items():
                i, j = self.ray_index(O, X), self.ray_index(O, Y)
                if i is not None and j is not None:
                    v = self.var(O, i, j)
                    if v is not None:
                        self._add("equal", [v, arc], 0, "Central Angle Theorem (a central angle is congruent to its intercepted arc)")
                for B in on:
                    if B in (X, Y) or not self._on_minor_arc(th, X, Y, B):
                        continue
                    a1, a2 = mine.get((ci,) + tuple(sorted((X, B)))), mine.get((ci,) + tuple(sorted((B, Y))))
                    if a1 is not None and a2 is not None:
                        self._add("sum", [arc, a1, a2], 0, "Arc Addition Postulate")
            reason = "Inscribed Angle Theorem (an inscribed angle is half its intercepted arc)"
            for B in on:
                for X, Y in itertools.combinations([n for n in on if n != B], 2):
                    i, j = self.ray_index(B, X), self.ray_index(B, Y)
                    if i is None or j is None:
                        continue
                    v = self.var(B, i, j)
                    if v is None:
                        continue
                    arc = mine.get((ci, X, Y))
                    if arc is None:
                        d = _adiff(th[X], th[Y])
                        if abs(d - math.pi) < EPS_STRAIGHT:
                            prem = f"{X}{Y} is a diameter of circle {O}"
                            self.premise_reason[prem] = "Definition of a diameter (a chord through the center)"
                            self._add("given", [v], "90", "Inscribed Angle Subtending a Diameter Theorem (the angle is 90°)", [prem],
                                      key=("semi", ci, v))
                        continue
                    if self._on_minor_arc(th, X, Y, B):
                        self._add_lin([v, arc], [2, 1], 360, reason)
                    else:
                        self._add_lin([arc, v], [1, -2], 0, reason)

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
            w = why.get(frozenset((l1, l2))) or pairs[0][2]
            return w
        verts = list(self.rays)
        for V1, V2 in itertools.combinations(verts, 2):
            d12 = _vec(self.fig.points[V1], self.fig.points[V2])
            for a1, c1 in itertools.combinations(range(len(self.rays[V1])), 2):
                for a2, c2 in itertools.combinations(range(len(self.rays[V2])), 2):
                    tick()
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
                            w = premise(lc, ld)
                            pre = list(w) if isinstance(w, list) else [w]
                            if sa and sc:
                                self._add("equal", [v1, v2], 0, "Corresponding Angles Postulate (parallel lines)", pre)
                            elif not sa and not sc:
                                if i1 and i2:
                                    self._add("equal", [v1, v2], 0, "Alternate Interior Angles Theorem (parallel lines)", pre)
                                elif not i1 and not i2:
                                    self._add("equal", [v1, v2], 0, "Alternate Exterior Angles Theorem (parallel lines)", pre)
                            elif not sa and sc:
                                if i1 and i2:
                                    self._add("sum", [v1, v2], 180, "Consecutive Interior Angles Theorem (parallel lines: the angles are supplementary)", pre)
                                elif not i1 and not i2:
                                    self._add("sum", [v1, v2], 180, "Consecutive Exterior Angles Theorem (parallel lines: the angles are supplementary)", pre)

    def _isosceles_rules(self, groups, radii=None):
        radii = radii or {}
        if not groups and not radii:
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
            equi = all(k in parent for k in sides) and len({find(k) for k in sides}) == 1
            for (k1, s1), (k2, s2) in itertools.combinations(sides.items(), 2):
                rad = radii.get(k1) is not None and radii.get(k1) == radii.get(k2)
                if rad or (k1 in parent and k2 in parent and find(k1) == find(k2)):
                    common = (set(s1) & set(s2)).pop()
                    others = [p for p in tri if p != common]
                    if rad:
                        lab = f"{common}{others[0]} ≅ {common}{others[1]}"
                        self.premise_reason[lab] = "Definition of a circle (all radii are congruent)"
                        pres = [lab]
                    else:
                        pres = sorted({why.get(k1), why.get(k2)} - {None})
                    self._add("equal", [angs[others[0]], angs[others[1]]], 0,
                              "Equilateral Triangle Theorem (an equilateral triangle is equiangular)" if equi else "Isosceles Triangle Theorem (base angles are congruent)", pres)


# ══════════════════════════════════════════════════════════════════════
#  solving forward, step by step
# ══════════════════════════════════════════════════════════════════════

def _pos(e):
    """e > 0 for numbers; for expressions with variables, 'doesn't start with a minus sign'."""
    e = sp.sympify(e)
    return bool(e > 0) if e.is_number else not e.could_extract_minus_sign()


def _fl_text(f, nd=4):
    v = round(float(f), nd)
    return f"{v:.{nd}f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))


class Timeout(Exception):
    """Raised inside heavy loops when the construction search's time limit for one attempt has passed."""


_DEADLINE = [None]


def set_deadline(t):
    _DEADLINE[0] = t


def tick():
    d = _DEADLINE[0]
    if d is not None and time.monotonic() > d:
        raise Timeout()


def _round_floats(e, nd=4):
    """For display only: decimals become short plain numbers (as symbols, so they print as typed)."""
    e = sp.sympify(e)
    fl = e.atoms(sp.Float)
    return e.xreplace({f: sp.Symbol(_fl_text(f, nd)) for f in fl}) if fl else e


def _deg_text(e, unit="°"):
    from .fmt import mstr
    e = _round_floats(e)
    text = mstr(e)
    return f"({text}){unit}" if (e.is_Add or (e.is_Mul and not e.is_number)) else f"{text}{unit}"


_ADD_STYLE = ("Angle Addition Postulate", "Exterior Angle Theorem", "Arc Addition Postulate", "Segment Addition Postulate")


def _lin_text(eq, name):
    """Text of a 'lin' equation (coefficients), e.g.  2·m∠ABC = m⌒AC   or   2·m∠ABC + m⌒AC = 360°."""
    def term(c, s):
        c = abs(c)
        return name(s) if c == 1 else f"{c}·{name(s)}"
    left = [term(c, s) for c, s in zip(eq["coefs"], eq["terms"]) if c > 0]
    right = [term(c, s) for c, s in zip(eq["coefs"], eq["terms"]) if c < 0]
    total = eq["total"]
    if not right:
        right = [f"{total}°"]
    elif total:
        right.append(f"{total}°")
    if not left:
        left, right = right, ["0°"]
    return " + ".join(left) + " = " + " + ".join(right)


def mstr_(v):
    from .fmt import mstr
    return mstr(v)


def _eq_expr(eq):
    """The equation as an expression that must be 0."""
    if eq["kind"] == "poly":
        return eq["expr"]
    if eq["kind"] == "lin":
        return sum(c * s for c, s in zip(eq["coefs"], eq["terms"])) - eq["total"]
    if eq["kind"] == "given":
        return eq["terms"][0] - sp.sympify(eq["total"])        # total is the value text, parsed by the solver
    if eq["kind"] == "equal":
        return eq["terms"][0] - eq["terms"][1]
    if eq["total"] == 0 and eq["reason"] in _ADD_STYLE:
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
        if sym not in self.an.var_info:
            return str(sym)
        if self.an.var_info[sym].get("seg"):
            return self.an.name(sym)
        return f"m{self.an.name(sym)}"

    def unit(self, sym):
        if sym not in self.an.var_info:
            return ""
        return "" if self.an.var_info[sym].get("seg") else "°"

    def _poly_text(self, eq, values=False):
        """lhs = rhs for a 'poly' equation, with names (or the known values) in place of the symbols."""
        from .fmt import mstr
        mp = {}
        for sym in (eq["lhs"].free_symbols | eq["rhs"].free_symbols):
            if sym not in self.an.var_info:
                continue
            if values and sym in self.known:
                mp[sym] = sp.Symbol(mstr(_round_floats(self._subs(self.known[sym][0]))) + self.unit(sym))
            else:
                mp[sym] = sp.Symbol(self.m(sym))
        lhs, rhs = eq["lhs"].xreplace(mp), eq["rhs"].xreplace(mp)
        l, r = mstr(lhs), mstr(rhs)
        if eq["lhs"].is_Symbol and eq["lhs"] in self.an.var_info and not eq["rhs"].free_symbols:
            r = mstr(eq["rhs"]) + self.unit(eq["lhs"])
        return f"{l} = {r}"

    def _expr_text(self, e):
        from .fmt import mstr
        return mstr(e)

    def _eq_text(self, eq):
        t = eq["terms"]
        if eq["kind"] == "poly":
            return eq["text"] if eq.get("text") else self._poly_text(eq)
        if eq["kind"] == "lin":
            return _lin_text(eq, self.m)
        if eq["kind"] == "equal" or eq["kind"] == "given":
            if eq["kind"] == "given":
                u = self.unit(t[0])
                return f"{self.m(t[0])} = {_deg_text(eq['value'], u)}" if "value" in eq else f"{self.m(t[0])} = {eq['total']}{u}"
            return f"{self.m(t[0])} {'≅' if self.an.var_info.get(t[0], {}).get('seg') else '='} {self.m(t[1])}"
        if eq["reason"] in _ADD_STYLE:
            return f"{self.m(t[0])} = " + " + ".join(self.m(x) for x in t[1:])
        return " + ".join(self.m(x) for x in t) + f" = {eq['total']}{self.unit(t[0])}"

    def _sub_text(self, eq):
        t = eq["terms"]
        if eq["kind"] == "poly":
            return eq["subtext"] if eq.get("subtext") else self._poly_text(eq, values=True)

        def val(sym):
            if sym in self.known:
                return _deg_text(self.known[sym][0], self.unit(sym))
            return self.m(sym)
        if eq["kind"] == "lin":
            return _lin_text(eq, val)
        if eq["kind"] == "equal":
            return f"{val(t[0])} {'≅' if self.unit(t[0]) == '' and t[0] in self.an.var_info else '='} {val(t[1])}"
        if eq["reason"] in _ADD_STYLE:
            return f"{val(t[0])} = " + " + ".join(val(x) for x in t[1:])
        return " + ".join(val(x) for x in t) + f" = {eq['total']}{self.unit(t[0])}"


    # ── algebra rows: the Properties of Equality, one named step at a time ──
    def _sides(self, eq):
        t = eq["terms"]
        k = eq["kind"]
        if k == "equal":
            return t[0], t[1]
        if k == "poly":
            return eq["lhs"], eq["rhs"]
        if k == "lin":
            left = sum(c * s_ for c, s_ in zip(eq["coefs"], t) if c > 0)
            right = sum(-c * s_ for c, s_ in zip(eq["coefs"], t) if c < 0) + eq["total"]
            return (left, right) if left != 0 else (right, sp.Integer(0))
        if k == "sum" and eq["reason"] in _ADD_STYLE:
            return t[0], sum(t[1:])
        if k == "sum":
            return sum(t), sp.sympify(eq["total"])
        return None

    def _step_sides(self, eq):
        sd = self._sides(eq)
        return tuple(self._subs(sp.sympify(x)) for x in sd) if sd is not None else None

    def _side_text(self, e, u, unit):
        """An expression side, e.g.  2·m∠A + 30°   (constants carry the unit)."""
        from .fmt import mstr
        e = sp.expand(e)
        terms = sp.Add.make_args(e)
        us = [x for x in terms if x.has(u)]
        cs = [x for x in terms if not x.has(u)]
        parts = []
        for x in us + cs:
            neg = x.could_extract_minus_sign()
            body = -x if neg else x
            if x.has(u):
                coef = body.coeff(u, 1) if body.is_Mul or body == u else None
                txt = self.m(u) if body == u else ((f"{mstr(coef)}·{self.m(u)}" if u in self.an.var_info else f"{mstr(coef)}{self.m(u)}") if coef is not None and body == coef * u else mstr(body.xreplace({u: sp.Symbol(self.m(u))})))
            else:
                txt = mstr(_round_floats(body)) + unit
            parts.append((neg, txt))
        if not parts:
            return "0" + unit
        out = ("-" if parts[0][0] else "") + parts[0][1]
        for neg, txt in parts[1:]:
            out += (" - " if neg else " + ") + txt
        return out

    def _solve_rows(self, st):
        """[(statement, reason)] from the substituted equation to  target = value."""
        from .fmt import mstr
        eq, u, val = st["eq"], st["target"], st["value"]
        unit = self.unit(u)
        final = f"{self.m(u)} = {_deg_text(val, unit)}"
        if eq.get("final_reason"):
            return [(final, eq["final_reason"])]
        sides = self._sides(eq)
        if sides is None or not isinstance(u, sp.Symbol):
            return [(final, self._solve_reason(st))]
        Lh, Rh = (sp.sympify(x) for x in (st.get("sides") or sides))
        rows = []
        name = self.m(u)

        def show(l, r):
            return f"{self._side_text(l, u, unit)} = {self._side_text(r, u, unit)}"
        cur = (sp.expand(Lh), sp.expand(Rh))
        # fractions: cross-multiply first
        nL, dL = sp.fraction(sp.together(Lh))
        nR, dR = sp.fraction(sp.together(Rh))
        if (dL != 1 or dR != 1) and (Lh.has(u) or Rh.has(u)):
            cur = (sp.expand(nL * dR), sp.expand(nR * dL))
            nm_ = {x: sp.Symbol(self.m(x)) for x in (nL * dR * nR * dL).free_symbols if x in self.an.var_info}
            f_ = lambda e: mstr(sp.sympify(e).xreplace(nm_))
            rows.append((f"{f_(nL)}·{f_(dR)} = {f_(nR)}·{f_(dL)}".replace("1·", "").replace("·1", ""), "Multiplication Property of Equality (cross-multiply)"))
            rows.append((show(*cur), "Simplify"))
        l, r = cur
        P = sp.expand(l - r)
        deg = sp.degree(P, u) if P.has(u) else 0
        if deg == 2 and not P.coeff(u, 1) and P.coeff(u, 2) != 0:           # u² = N
            c2, c0 = P.coeff(u, 2), P.coeff(u, 0)
            base = f"{self.m(u)}²"
            if l.has(u) is False and r.has(u):
                rows.append((show(l, r), "Simplify")) if False else None
                rows.append((f"{base} = {mstr(sp.nsimplify(-c0 / c2))}{'' if unit == '' else ''}".replace(f"{base} =", f"{self._side_text(sp.nsimplify(-c0 / c2), u, unit)} =" if False else f"{base} ="), "Symmetric Property of Equality"))
            else:
                rows.append((f"{base} = {mstr(sp.nsimplify(-c0 / c2))}", "Simplify" if (l != c2 * u ** 2 or r != -c0) else "Simplify"))
            if c2 != 1:
                rows[-1] = (rows[-1][0], rows[-1][1])
            rows.append((final, "Square Root Property (a length is positive)" if unit == "" else "Square Root Property"))
            return self._dedupe_rows(rows, final)
        if deg > 1 or (P.has(u) is False):
            return [(final, self._solve_reason(st))]
        a, b = P.coeff(u, 1), P.coeff(u, 0)                                 # a·u + b = 0
        # tidy form: u terms left, constants right
        l1 = sp.expand(l.coeff(u, 1) * u + l.coeff(u, 0))
        r1 = sp.expand(r.coeff(u, 1) * u + r.coeff(u, 0))
        shown = show(l1, r1)
        before = st.get("sub", "")
        def norm(t):
            t = t.replace(" ", "").replace("°", "").replace("(", "").replace(")", "")
            return sorted(t.replace("=", "+=+").split("+"))
        if u in r1.free_symbols and u not in l1.free_symbols:                # u only on the right: say so, then turn it around
            if norm(show(r1, l1)) != norm(before) and norm(shown) != norm(before):
                rows.append((shown, "Simplify (combine like terms)"))
            l1, r1 = r1, l1
            rows.append((show(l1, r1), "Symmetric Property of Equality"))
        elif norm(shown) != norm(before):
            rows.append((shown, "Simplify (combine like terms)"))
        cu_l, cu_r, k_l, k_r = l1.coeff(u, 1), r1.coeff(u, 1), l1.coeff(u, 0), r1.coeff(u, 0)
        if cu_r != 0:                                                       # u on both sides
            l2, r2 = sp.expand(l1 - cu_r * u), sp.expand(r1 - cu_r * u)
            rows.append((show(l2, r2), "Subtraction Property of Equality" if _pos(cu_r) else "Addition Property of Equality"))
            l1, r1 = l2, r2
            cu_l, k_l, k_r = l1.coeff(u, 1), l1.coeff(u, 0), r1.coeff(u, 0)
        if k_l != 0:
            l2, r2 = sp.expand(l1 - k_l), sp.expand(r1 - k_l)
            rows.append((show(l2, r2), "Subtraction Property of Equality" if _pos(k_l) else "Addition Property of Equality"))
            l1, r1 = l2, r2
            cu_l = l1.coeff(u, 1)
        if cu_l != 1:
            rows.append((final, "Division Property of Equality" if not (sp.Rational(cu_l).p == 1 and sp.Rational(cu_l).q != 1) else "Multiplication Property of Equality"))
        if not rows or rows[-1][0] != final:
            rows.append((final, "Simplify"))
        return self._dedupe_rows(rows, final)

    @staticmethod
    def _dedupe_rows(rows, final):
        out = []
        for r in rows:
            if r and (not out or out[-1][0] != r[0]):
                out.append(r)
        if not out or out[-1][0] != final:
            out.append((final, "Simplify"))
        return out

    # solving ------------------------------------------------------------
    def _subs(self, e):
        e = sp.sympify(e)
        fs = e.free_symbols
        if not fs:
            return e
        mp = {s: self.known[s][0] for s in fs if s in self.known}
        if mp:
            e = e.xreplace(mp)
            fs = e.free_symbols
        mp = {s: self.uvals[s][0] for s in fs if s in self.uvals}
        if mp:
            e = e.xreplace(mp)
        if e.free_symbols != set() and e.has(sp.Pow):
            e = e.doit() if False else e
        return e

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
        for s in list(eq["terms"]) + list(eq.get("needs", [])):
            if s in self.known:
                ids.append(self.known[s][1])
        if eq["kind"] == "poly":
            for s in eq["expr"].free_symbols:
                if s in self.known:
                    ids.append(self.known[s][1])
        return sorted(set(ids))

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
        while progress and guard < 4000:
            guard += 1
            progress = False
            focus = getattr(an, "focus", None)
            if an.stop_at_focus and focus is not None and focus in self.known:
                break
            if an.deadline is not None and time.monotonic() > an.deadline:
                self.timed_out = True
                break

            def prio(e):
                hits = focus is not None and (focus in e["terms"] or (e["kind"] == "poly" and focus in e["expr"].free_symbols))
                return (0 if hits else 1, 0 if (e["kind"] == "equal" or e["reason"].startswith("Exterior")) else 1)
            tick()
            for eq in sorted(an.eqs, key=prio):
                if eq["kind"] == "given":
                    continue
                if self._try_eq(eq):
                    progress = True
                    break
            if not progress:
                progress = self._try_system()
            if not progress:
                from . import figure_geo as G
                progress = G.deduce(self.an, self)

    def _try_eq(self, eq):
        syms = eq.get("_syms")
        if syms is None:
            syms = eq["_syms"] = tuple(_eq_expr(eq).free_symbols)
        vi = self.an.var_info
        unknown = [s_ for s_ in syms if s_ in vi and s_ not in self.known]
        if len(unknown) >= 2:                       # needs the system solver, not this
            return False
        if not unknown:                             # nothing left to find: only a consistency check, and only when facts changed
            stamp = (len(self.known), len(self.uvals))
            if eq.get("_chk") == stamp:
                return False
            eq["_chk"] = stamp
        E = sp.expand(self._subs(_eq_expr(eq)))
        angs = self._ang_syms(E)
        users = self._user_syms(E)
        if len(angs) == 1:
            u = angs[0]
            sol = sp.solve(E, u)
            if len(sol) != 1:
                return False
            val = sp.simplify(sol[0])
            if val.has(sp.Float):
                val = sp.Float(float(val), 15)
            if self.an.var_info[u].get("seg") and val.is_number and val.is_real and val <= 0 and not self.contradiction:
                self.contradiction = f"The givens don't agree: {self._eq_text(eq)} ({eq['reason']}) would make {self.m(u)} = {mstr_(val)}, but a length has to be positive."
                return False
            relation, sub = self._eq_text(eq), self._sub_text(eq)
            sid = self._new_step(kind="rule", eq=eq, target=u, value=val, premises=self._used(eq), relation=relation, sub=sub,
                                 reason=eq["reason"], pre_text=eq["premises"], sides=self._step_sides(eq))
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
                                 reason=eq["reason"], pre_text=eq["premises"], equation=E, sides=self._step_sides(eq))
            self.uvals[x] = (val, sid)
            for s, (ex, ssid) in list(self.known.items()):
                if x in ex.free_symbols:
                    new = sp.simplify(ex.subs(x, val))
                    self.known[s] = (new, self._new_step(kind="evaluate", target=s, value=new, premises=[ssid, sid], before=ex, x=x, xval=val))
            return True
        if not angs and not users:
            Es = sp.simplify(E)
            bad = (abs(float(Es)) > 1e-6) if (Es.is_number and Es.has(sp.Float)) else Es != 0
            if bad and not self.contradiction:
                self.contradiction = f"The givens don't agree: {self._eq_text(eq)} ({eq['reason']}) fails."
            return False
        return False

    def _known_fraction(self, k):
        """The value of a solved symbol as an exact Fraction, or None when it is not a plain rational number. Cached."""
        from fractions import Fraction
        cache = self.__dict__.setdefault("_qc", {})
        key = (k, self.known[k][1], len(self.uvals))
        if key not in cache:
            v = self._subs(self.known[k][0])
            cache[key] = Fraction(int(v.p), int(v.q)) if (not v.free_symbols and v.is_Rational) else None
        return cache[key]

    def _try_linear_system(self):
        """Exact elimination over the linear equations that still have 2+ unknowns; steps for every unknown that gets pinned down."""
        from fractions import Fraction
        from .figure_geo import Lin, eq_row
        lin, rows = Lin(), []
        for eq in self.an.eqs:
            if eq["kind"] == "given":
                continue
            r = eq_row(eq)
            if r is None:
                continue
            const, vec, ok = r[None], {}, True
            for k, c in r.items():
                if k is None:
                    continue
                if k in self.known:
                    q = self._known_fraction(k)
                    if q is None:
                        ok = False
                        break
                    const -= c * q
                else:
                    vec[k] = c
            if not ok or len(vec) < 2:
                continue
            vec[None] = const
            lin.add(vec)
            rows.append((eq, set(k for k in vec if k is not None)))
        if not rows:
            return False
        unknowns = sorted({k for _, ks in rows for k in ks}, key=str)
        det = {}
        for u in unknowns:
            v = lin.value(u)
            if v is not None:
                det[u] = sp.Rational(v.numerator, v.denominator)
        if not det:
            return False
        adj = {}
        for _, ks in rows:
            for v in ks:
                adj.setdefault(v, set()).update(ks)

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
        for u, val in det.items():
            comp = component(u)
            eqs = [eq for eq, ks in rows if ks & comp]
            rr = [(self._sub_text(eq), eq["reason"], list(eq["premises"])) for eq in eqs]
            prem = sorted({i for eq in eqs for i in self._used(eq)})
            relation = ";  ".join(r_[0] for r_ in rr[:3]) + (" …" if len(rr) > 3 else "")
            snapshot[u] = (val, prem, relation, rr)
        for u, (val, prem, relation, rr) in snapshot.items():
            sid = self._new_step(kind="system", target=u, value=val, premises=prem, relation=relation, eq_rows=rr,
                                 reason="Solve the equations together (substitution, then combine like terms)")
            self.known[u] = (val, sid)
        return True

    def _try_system(self):
        if self._try_linear_system():
            return True
        pending = []
        for eq in self.an.eqs:
            if eq["kind"] == "given":
                continue
            E = sp.expand(self._subs(_eq_expr(eq)))
            if len(self._ang_syms(E)) >= 2 and not self._user_syms(E):
                pending.append((eq, E))
        if not pending:
            return False
        # linear equations were already handled exactly above; only a small nonlinear remainder is worth handing to sympy
        pending = [(eq, E) for eq, E in pending if eq["kind"] == "poly"]
        unknowns = sorted({s for _, E in pending for s in self._ang_syms(E)}, key=str)
        if not pending or len(pending) > 6 or len(unknowns) > 6:
            return False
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
            if info.get("seg"):
                continue
            out.append((info["name"], self.value_of(sym), info["vertex"], info["geo"], sym))
        return sorted(out, key=lambda t: (t[2], t[3]))

    def all_lengths(self):
        out = []
        for sym, info in self.an.var_info.items():
            if info.get("seg"):
                out.append((info["name"], self.value_of(sym), sym))
        return sorted(out, key=lambda t: t[0])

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

        pr = self.an.premise_reason

        def givens_for(step):
            for t in step.get("pre_text", []) or []:
                t, why_ = (t if isinstance(t, tuple) else (t, pr.get(t, "Given")))
                if t not in gv_seen:
                    gv_seen.add(t)
                    rows.append((t, why_))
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
                rows.extend(self._solve_rows(st))
            elif k == "solve":
                givens_for(st)
                rows.append((st["relation"], st["reason"]))
                rows.append((st["sub"], "Substitution Property of Equality"))
                rows.extend(self._solve_rows(st))
            elif k == "evaluate":
                shown = st["before"].subs(st["x"], sp.Symbol("(" + mstr(st["xval"]) + ")"))
                rows.append((f"{self.m(st['target'])} = {mstr(shown)} = {_deg_text(st['value'], self.unit(st['target']))}",
                             f"Substitution ({mstr(st['x'])} = {mstr(st['xval'])})"))
            else:
                for text, reason, pres in st["eq_rows"]:
                    for t in pres:
                        t, why_ = (t if isinstance(t, tuple) else (t, pr.get(t, "Given")))
                        if t not in gv_seen:
                            gv_seen.add(t)
                            rows.append((t, why_))
                    rows.append((text, reason))
                rows.append((f"{self.m(st['target'])} = {_deg_text(st['value'], self.unit(st['target']))}", "Algebra: substitute, combine like terms, solve"))
        if claim:
            rows.append((claim, "Conclusion"))
        tidy = []
        for r in rows:                                   # the same statement twice in a row says nothing new
            if tidy and tidy[-1][0] == r[0]:
                continue
            tidy.append(r)
        return tidy

    def _solve_reason(self, st):
        eq = st["eq"]
        if eq["kind"] == "equal":
            return "Substitution Property of Equality"
        unknown_coefs = 1
        if eq["kind"] == "lin":
            return "Algebra (use the Properties of Equality to solve for the unknown)"
        if eq["total"] in (180, 360) and eq["reason"] not in _ADD_STYLE:
            return "Subtraction Property of Equality"
        return "Algebra (add or subtract to solve for the angle)"


# ══════════════════════════════════════════════════════════════════════
#  proving a statement with no numbers (certificate search)
# ══════════════════════════════════════════════════════════════════════

def prove_equal(an: Analysis, sol: Solution, lhs_sym, rhs_sym, sum_total=None, const_value=None):
    """Rows of a proof that lhs = rhs using only the figure's relationships, or None."""
    pool = [e for e in an.eqs if e["kind"] != "given" or True]
    syms = sorted(an.var_info, key=str)
    idx = {s: i for i, s in enumerate(syms)}

    def row(eq):
        vec = [0] * (len(syms) + 1)
        if eq["kind"] == "poly":
            return None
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
        if eq["kind"] == "lin":
            for c, t in zip(eq["coefs"], eq["terms"]):
                vec[idx[t]] += c
            vec[-1] = eq["total"]
            return vec
        if eq["reason"] in _ADD_STYLE:
            vec[idx[eq["terms"][0]]] += 1
            for t in eq["terms"][1:]:
                vec[idx[t]] -= 1
            return vec
        for t in eq["terms"]:
            vec[idx[t]] += 1
        vec[-1] = eq["total"]
        return vec
    from fractions import Fraction
    from .figure_geo import Lin, Track

    def vec_of(r, with_const=True):
        v = {i: Fraction(c) for i, c in enumerate(r[:-1]) if c}
        if with_const:
            v[None] = Fraction(r[-1])
        return v
    cache = getattr(an, "_pe_cache", None)
    if cache is None or cache[0] != len(an.eqs):
        rows_all = [(e, row(e)) for e in pool]
        rows_all = [(e, r) for e, r in rows_all if r is not None]
        tr = Track()
        for i, (_, r) in enumerate(rows_all):
            tr.add(vec_of(r), i)
        cache = an._pe_cache = (len(an.eqs), rows_all, tr)
    _, rows, tr = cache
    target = [0] * (len(syms) + 1)
    target[idx[lhs_sym]] = 1
    if const_value is not None:
        target[-1] = const_value
    else:
        target[idx[rhs_sym]] += 1 if sum_total is not None else -1
        if sum_total is not None:
            target[-1] = sum_total
    tvec = vec_of(target)
    sup = tr.support(tvec)
    if sup is None:
        return None
    # a single equation that already says it (a theorem used directly) beats a combination
    for i, (_, r) in enumerate(rows):
        rv = vec_of(r)
        k0 = next((k for k in tvec if k is not None), None)
        if k0 is not None and rv.get(k0):
            f = tvec[k0] / rv[k0]
            if all(tvec.get(k, 0) == f * rv.get(k, 0) for k in set(tvec) | set(rv)):
                sup = {i}
                break

    def in_span(sub):
        if not sub:
            return False
        lin = Lin()
        for _, r in sub:
            lin.add(vec_of(r))
        return not lin._reduce(tvec)
    chosen = [rows[i] for i in sorted(sup)]
    if len(chosen) <= 60:
        if not in_span(chosen):
            return None
        for item in list(chosen):
            trial = [c for c in chosen if c is not item]
            if in_span(trial):
                chosen = trial
    an._last_chosen = [e for e, _ in chosen]                   # (kept for tests and tuning: which equations the proof was built from)
    out = []
    seen = set()
    for eq, _ in chosen:
        for r_ in sol.proof_rows(list(eq.get("needs") or [])) if eq.get("needs") else []:
            if r_[0] not in seen:
                seen.add(r_[0])
                out.append(r_)
        for p in eq["premises"] or []:
            p, why_ = (p if isinstance(p, tuple) else (p, an.premise_reason.get(p, "Given")))
            if p not in seen:
                seen.add(p)
                out.append((p, why_))
        if eq["kind"] == "given" and eq["reason"] == "Given":
            out.append((sol._eq_text(eq), "Given"))
        else:
            out.append((sol._eq_text(eq), eq["reason"]))
    L, R = sol.m(lhs_sym), sol.m(rhs_sym)
    segs = bool(an.var_info.get(lhs_sym, {}).get("seg"))
    claim = f"{L} ≅ {R}" if segs else f"{L} = {R}"
    if const_value is not None:
        u = "" if segs else "°"
        claim = f"{L} = {const_value}{u}"
        out = _said_once(out)
        at = {t: n for n, (t, _) in reversed(list(enumerate(out, 1)))}
        refs = sorted({at[sol._eq_text(e)] for e, _ in chosen if sol._eq_text(e) in at})
        how = "Substitution and the Properties of Equality" + (f" (solve statements {_ranges(refs)} together)" if len(refs) > 1 else "")
        out.append((claim, how))
        return out
    if sum_total is not None:
        claim = f"{L} + {R} = {sum_total}°"
        out.append((claim, _certificate_reason(chosen, False) if len(chosen) > 1 else chosen[0][0]["reason"]))
        return out
    if len(chosen) == 1 and chosen[0][0]["kind"] == "equal":
        e0 = chosen[0][0]
        if e0["terms"] == [rhs_sym, lhs_sym]:
            return out + [(claim, "Symmetric Property of Congruence" if segs else "Symmetric Property of Equality")]
        return out[:-1] + [(claim, e0["reason"])]
    if all(e["kind"] == "equal" for e, _ in chosen) and len(chosen) > 1:
        reason = "Transitive Property of Congruence" if segs else "Transitive Property of Equality"
    else:
        reason = _certificate_reason(chosen, segs)
    out.append((claim, reason))
    return out


def _said_once(rows):
    """Drop a statement that has already been made (the first one stays)."""
    seen, out = set(), []
    for st, why in rows:
        key = " ".join(str(st).split())
        if key and key not in seen:
            seen.add(key)
            out.append((st, why))
    return out


def _ranges(nums):
    """[1, 2, 3, 7, 9, 10] → '1–3, 7, 9–10'."""
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if j == i else f"{nums[i]}–{nums[j]}" if j > i + 1 else f"{nums[i]}, {nums[j]}")
        i = j + 1
    return ", ".join(out)


def _certificate_reason(chosen, segs):
    """Name the theorem a short certificate is an instance of."""
    eqs = [e for e, _ in chosen]
    sums = [e for e in eqs if e["kind"] == "sum" and e["total"] in (90, 180) and e["reason"] not in _ADD_STYLE]
    eqk = [e for e in eqs if e["kind"] == "equal"]
    givens90 = [e for e in eqs if e["kind"] == "given" and str(e["total"]) == "90"]
    if len(eqs) == 2 and len(givens90) == 2:
        return "Right Angles Are Congruent Theorem"
    gv = [e for e in eqs if e["kind"] == "given"]
    if len(eqs) == 2 and len(gv) == 2 and str(gv[0]["total"]) == str(gv[1]["total"]):
        return f"Substitution Property of Equality (both are {gv[0]['total']}{'' if segs else '°'})"
    if len(eqs) == 2 and len(sums) == 2 and sums[0]["total"] == sums[1]["total"]:
        word = "Complementary" if sums[0]["total"] == 90 else "Supplementary"
        return f"{word} Angles Theorem (Same Angle)"
    if len(eqs) == 3 and len(sums) == 2 and len(eqk) == 1 and sums[0]["total"] == sums[1]["total"]:
        word = "Complementary" if sums[0]["total"] == 90 else "Supplementary"
        return f"{word} Angles Theorem (Congruent Angles)"
    if len(eqs) == 2 and len(sums) == 1 and len(eqk) == 1:
        word = "Complementary" if sums[0]["total"] == 90 else "Supplementary"
        return f"Converse of the {word} Angles Theorem"
    if len(eqs) == 2 and all(e["kind"] == "sum" and e["total"] == 180 for e in eqs):
        return "Substitution and Subtraction Properties of Equality (both sums are 180°)"
    return "Algebra: substitute and combine the statements above"


def resolve_angle(an: Analysis, text):
    t = _clean(text)
    m = re.fullmatch(r"(?:segment |length of )?([A-Z])\s*([A-Z])", t)
    if m:
        return an.seg_var(m.group(1), m.group(2))
    m = re.fullmatch(r"(?:arc )?arc ([A-Z])\s*([A-Z])", t)
    if m:
        return an.arc_var(m.group(1), m.group(2))
    m = re.fullmatch(rf"(?:angle )?{_ANG}", t)
    if not m:
        raise MathError(f"'{text}' isn't an angle name. Write three letters like ∠ABC.")
    return an.angle_var(m.group(1).replace(" ", ""))

"""
prover_bridge.py — the theorem prover, seen from the figure solver.

lmath has two proof engines that work in different ways:

* the figure solver (figure.py / figure_geo.py / figure_construct.py) chases angles and lengths through a figure and shows the
  algebra step by step, and can build helper points (equilateral triangles, copied lengths, circles);
* the theorem prover (prover.py / prover_construct.py) reasons about *claims* (sums of angles, ratios, inequalities, "is between",
  "is inside ∠…", parallel / perpendicular conclusions, similar and congruent triangles, quadrilaterals, circles) and prefers the
  shortest textbook route.

The `figure` command asks both for every question and shows the better proof. This module is the translation layer: it reads the
solver's figure (already fitted to the givens, so it is to scale), hands it to the prover in the prover's own dialect, and
returns the proof in the solver's letters. A proof is only accepted when every letter in it is either a point of the figure or one
the proof itself introduces.
"""
import re

from . import prover_construct as PC
from . import prover_figure as PF
from .errors import MathError

_SAME = {"measure", "length", "congruent_segments", "congruent_angles", "bisects", "parallel", "perpendicular", "pair"}
_SHAPES = {"parallelogram", "rectangle", "rhombus", "square", "trapezoid", "isosceles trapezoid", "kite"}


def to_prover(work):
    """The prover's Figure for a solver Figure (points as they are now, drawn objects, and every given — including the facts a
    construction guarantees, such as a midpoint)."""
    objects, givens = [], []
    for kind, p, q in work.objects:
        if kind == "circle":
            givens.append({"type": "circle", "center": p, "point": q})
        else:
            objects.append((kind, p, q))
    for g in work.all_givens():
        t = g["type"]
        if t in _SAME:
            givens.append({k: v for k, v in g.items() if k in ("type", "angle", "value", "seg", "a", "b", "ray", "total")})
        elif t in ("complementary", "supplementary"):
            givens.append({"type": "pair", "a": g["a"], "b": g["b"], "total": 90 if t == "complementary" else 180})
        elif t == "equilateral":
            a, b, c = g["tri"]
            givens += [{"type": "congruent_segments", "a": a + b, "b": b + c}, {"type": "congruent_segments", "a": b + c, "b": c + a}]
        elif t == "shape" and len(g["pts"]) == 4 and g["kind"] in _SHAPES:
            givens.append({"type": "shape", "points": g["pts"], "shape": g["kind"]})
        elif t == "tangent":
            line = g["a"]
            givens.append({"type": "tangent", "line": line, "at": line[0]})
    return PF.Figure(dict(work.points), objects, givens)


def _letters(text):
    """The point names in a sentence: capitals that stand alone or in a run (AB, △ABC, m∠ABC), not the capital that starts a word."""
    return {c for run in re.findall(r"(?<![A-Za-z])([A-Z]+)(?![a-z])", text) for c in run}


class Proof:
    """What the prover found, in a shape the figure command can show."""

    def __init__(self, rows, construction, claim, value, trial):
        self.rows = rows                  # [(statement, reason)] — the two-column proof, without the helper-line sentences
        self.construction = construction  # ["Draw …", …] sentences describing helper lines (empty when the figure as drawn was enough)
        self.claim = claim                # e.g. "m∠ACB = 20°"
        self.value = value                # the number a `find` came to (or None)
        self.trial = trial                # the prover's figure including helper points


def prove(work, kind, text, seconds=0.0):
    """A `Proof`, or a MathError. `seconds` is how long to search helper lines when the figure as drawn isn't enough (0 = don't)."""
    bfig = to_prover(work)
    make = PC.find_goal if kind == "find" else PC.goal
    rows, steps, trial = PC.prove(bfig, text, seconds=seconds, make=make)
    value = None
    if kind == "find":
        value = rows.pop()[1]
    cons = [s for s, why in rows if why == PC.WHY]
    proof = [(s, why) for s, why in rows if why != PC.WHY]
    if not proof:
        raise MathError("I can't prove that.")
    cons = _introduce_points(bfig, trial, cons)
    known = set(work.points)
    for s in cons:
        known |= _letters(s)
    if any(_letters(s) - known for s, _ in proof):
        raise MathError("The prover's proof uses points it never introduced, so I'm not showing it.")
    claim = proof[-1][0]
    proof = _restore_letters(work, text, kind, bfig, trial, proof)
    claim = proof[-1][0]
    return Proof(proof, cons, claim, value, trial)


def _dist_to(obj, pt, pts):
    """How far `pt` is from the line / ray / segment `obj` = (kind, p, q)."""
    kind, p, q = obj
    (px, py), (qx, qy), (x, y) = pts[p], pts[q], pt
    dx, dy = qx - px, qy - py
    n2 = dx * dx + dy * dy
    if n2 < 1e-18:
        return float("inf")
    t = ((x - px) * dx + (y - py) * dy) / n2
    if kind == "segment":
        t = min(1.0, max(0.0, t))
    elif kind == "ray":
        t = max(0.0, t)
    return ((x - (px + t * dx)) ** 2 + (y - (py + t * dy)) ** 2) ** 0.5


def _introduce_points(bfig, trial, steps):
    """The prover labels every place its helper lines cross and then uses those letters, but only says how it *drew* the lines. Say where
    each new letter is, in the order a reader meets them: right after the line that creates the crossing, e.g. 'Label H, where DG crosses AE.'
    Returns the sentences (the prover's own, with the labels slotted in); a point that can't be placed gives back the original steps."""
    base = [tuple(o) for o in bfig.objects]
    new = [tuple(o) for o in trial.objects if tuple(o) not in base and (o[0], o[2], o[1]) not in base]
    pts = trial.points
    scale = max(max((abs(c) for p in pts.values() for c in p), default=1.0), 1.0)
    tol = 1e-6 * scale
    known = set(bfig.points)
    current = list(base)
    out = []

    def name(o):
        return o[1] + o[2]

    def labels(upto):
        for n, pt in pts.items():
            if n in known:
                continue
            on = [o for o in current if _dist_to(o, pt, pts) < tol]
            fresh = [o for o in on if o in new[:upto]]
            for a in fresh:
                b = next((o for o in on if o is not a and {o[1], o[2]} != {a[1], a[2]}), None)
                if b is not None:
                    first, second = (b, a) if current.index(b) < current.index(a) else (a, b)
                    out.append(f"Label {n}, where {name(first)} crosses {name(second)}.")
                    known.add(n)
                    break

    for i, step in enumerate(steps):
        out.append(step)
        known |= _letters(step)
        if i < len(new):
            current.append(new[i])
        labels(i + 1)
    labels(len(new))
    return out if all(n in known for n in pts) else steps


def _restore_letters(work, text, kind, bfig, trial, rows):
    """The prover names an angle by whichever three letters it met first; the person asked about it with their own. Same angle, their letters."""
    if kind != "find":
        return rows
    try:
        an = PF.Analysis(trial)
        sym = PF.resolve_angle(an, text)
        theirs = "".join(c for c in PF._clean(text) if c.isupper())
        ours = "".join(c for c in an.name(sym) if c.isupper())
    except MathError:
        return rows
    if len(theirs) != 3 or len(ours) != 3 or theirs == ours:
        return rows
    return [(s.replace("∠" + ours, "∠" + theirs), why) for s, why in rows]


def figure_with_helpers(work, trial):
    """A copy of the solver's figure that also has the prover's helper points and lines (so the picture shows them)."""
    import copy
    made = copy.deepcopy(work)
    for n, (x, y) in trial.points.items():
        if n not in made.points:
            made.add_point(n, x, y)
            made.auto = sorted(set(made.auto) | {n})
    for kind, p, q in trial.objects:
        if not made.has_object(kind, p, q) and not made.has_object(kind, q, p):
            made.add_object(kind, p, q)
    return made

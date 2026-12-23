"""prover_items.py — the coordinate-free / coordinate figure-item parser the theorem prover was written against
(`D on AC`, `F = DB meets AE`, `circle O A`, `polygon ABCDE`, `given …`). The `figure` command itself lives in commands/figure.py;
this module lets the prover (and its tests) build the figures it reads, without going through the command layer.
"""
import re

import sympy as sp

from lmath import prover_construct as C
from lmath import prover_figure as F
import prover_place as PL
from lmath.errors import MathError, UsageError

_PRESETS = {
    "triangle": ("A(0,0) B(8,0) C(3,5)", ["segment AB", "segment BC", "segment CA"], []),
    "cross": ("A(-5,-2) B(5,2) C(-3,4) D(3,-4) E(0,0)", ["segment AB", "segment CD"], []),
    "parallel": ("A(-6,2) B(6,2) C(-6,-2) D(6,-2) E(-1,4) F(3,-4) G(0,2) H(2,-2)",
                 ["segment AB", "segment CD", "segment EF"], ["AB ∥ CD"]),
    "langley": ("A(0,28.3564) B(-5,0) C(5,0) D(2.6604,13.2683) E(-3.2635,9.8481)",
                ["segment AB", "segment AC", "segment BC", "segment BD", "segment CE", "segment DE"],
                ["∠DBC = 60", "∠ECB = 50", "∠ABD = 20", "∠ACE = 30", "AB = AC"]),
    "exterior": ("A(0,0) B(6,0) C(2,4) D(10,0)", ["segment AB", "segment BC", "segment CA", "segment BD"], []),
}
_PT = re.compile(r"([A-Z][A-Za-z0-9]?)\s*\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)")


def _fig(ctx, create=True):
    d = getattr(ctx, "figure", None)
    if d is None:
        if not create:
            return None
        ctx.figure = F.Figure().to_dict()
        d = ctx.figure
    return F.Figure.from_dict(d)


def _store(ctx, fig):
    ctx.figure = fig.to_dict()
    ctx.save()


def _split_names(text):
    return re.findall(r"[A-Z]{2}", text.replace(" ", " ").upper() if text.isupper() else text)


def _add_points(fig, text):
    found = _PT.findall(text)
    for n, x, y in found:
        fig.add_point(n, x, y)
    return bool(found)


def _loose(fig):
    """True when points may be invented for this figure (nothing in it was placed by coordinates)."""
    return bool(fig.recipe) or not fig.points


def _need(fig, names):
    """Introduce any of these points that don't exist yet as free points, to be placed to scale later."""
    start = ((0, 0), (10, 0), (3, 6))
    for n in names:
        if n not in fig.points:
            k = len(fig.points)
            fig.add_point(n, *(start[k] if k < 3 else (3 + 2 * k, -4 + k)))
            fig.recipe.append(["free", n])


def _rule_item(fig, it):
    """"D on AC" / "F = BD meets AE" — returns True when the item was one of these."""
    if m := re.fullmatch(r"(?:point )?([A-Z]) (?:is )?on (?:segment |line )?([A-Z])([A-Z])", it):
        p, a, b = m.groups()
        if p not in fig.points:
            _need(fig, (a, b))
            fig.points[p] = ((fig.points[a][0] + fig.points[b][0]) / 2, (fig.points[a][1] + fig.points[b][1]) / 2)
            fig.recipe.append(["on", p, a, b])
        else:                                   # p already exists, so one end lies beyond it
            new, old = (a, b) if a not in fig.points else (b, a)
            if new in fig.points or old not in fig.points:
                raise UsageError(f"{p} is already placed. Introduce it with  {p} on {a}{b}  before using it elsewhere.")
            fig.points[new] = (2 * fig.points[p][0] - fig.points[old][0], 2 * fig.points[p][1] - fig.points[old][1])
            fig.recipe.append(["past", new, old, p])
        fig.add_object("segment", a, b)
        return True
    if m := re.fullmatch(r"([A-Z]) ?= ?([A-Z])([A-Z]) (?:meets|∩) ([A-Z])([A-Z])", it):
        p, a, b, c, d = m.groups()
        _need(fig, (a, b, c, d))
        x = C._meet(fig.points[a], C._sub(fig.points[a], fig.points[b]), fig.points[c], C._sub(fig.points[c], fig.points[d]))
        fig.points[p] = x or (0.0, 0.0)
        fig.recipe.append(["meet", p, a, b, c, d])
        fig.add_object("segment", a, b)
        fig.add_object("segment", c, d)
        return True
    return False


def _preset(fig, name):
    if name not in _PRESETS:
        raise UsageError("Presets: " + ", ".join(_PRESETS) + "   e.g.  figure preset cross")
    pts, objs, givens = _PRESETS[name]
    _add_points(fig, pts)
    for o in objs:
        kind, ab = o.split()
        fig.add_object(kind, ab[0], ab[1])
    for g in givens:
        fig.add_given(g)


def apply_item(ctx, fig, item):
    """Apply one construction item. Returns a goal tuple ('find'|'prove'|'solve'|'edit'|'show', text) or None."""
    it = item.strip()
    if not it:
        return None
    word, _, rest = it.partition(" ")
    w = word.lower()
    rest = rest.strip()
    if _loose(fig) and _rule_item(fig, it):
        return None
    if w in ("new", "clear", "reset"):
        fig.points, fig.objects, fig.givens, fig.goal, fig.recipe = {}, [], [], None, []
        return None
    if w in ("point", "points", "pt"):
        if not _add_points(fig, rest):
            raise UsageError("Give coordinates like  point A (0, 0)")
        return None
    if _PT.match(it):
        _add_points(fig, it)
        return None
    if w in ("line", "ray", "segment", "seg"):
        kind = "segment" if w == "seg" else w
        pairs = re.findall(r"\b([A-Z])\s*([A-Z])\b", rest) or [(t[0], t[1]) for t in re.findall(r"[A-Z]{2}", rest)]
        if not pairs:
            raise UsageError(f"Name two points, e.g.  {kind} AB")
        for a, b in pairs:
            if _loose(fig):
                _need(fig, (a, b))
            fig.add_object(kind, a, b)
        return None
    if w == "triangle":
        letters = re.findall(r"[A-Z]", rest)
        if len(letters) != 3:
            raise UsageError("Name the three corners, e.g.  triangle ABC")
        if _loose(fig):
            _need(fig, letters)
            fig.recipe.append(["tri"] + letters)
        defaults = {letters[0]: (0, 0), letters[1]: (8, 0), letters[2]: (3, 5)}
        for n, (x, y) in defaults.items():
            if n not in fig.points:
                fig.add_point(n, x, y)
        a, b, c = letters
        for p, q in ((a, b), (b, c), (c, a)):
            fig.add_object("segment", p, q)
        return None
    if w == "preset":
        _preset(fig, rest.lower())
        return None
    if w == "construct":
        PL.place(fig)
        fig.recipe = []                      # positions are now fixed
        print("  " + C.construct(fig, rest) + ".")
        return None
    if w in ("circle", "polygon"):
        x = re.sub(r"[^A-Z]", "", rest)
        if len(x) < (2 if w == "circle" else 3) or any(n not in fig.points for n in x):
            raise UsageError("Use  circle O A  (center, point on it)  or  polygon ABCDE  with points that exist.")
        fig.givens.append({"type": w, "center": x[0], "point": x[1]} if w == "circle" else {"type": w, "points": x})
        return None
    if w == "given":
        fig.add_given(rest)
        return None
    if w in ("find", "prove", "solve", "show", "edit", "open"):
        return (w, rest)
    raise UsageError(f"I don't know '{word}' in a figure. Try: point, line, segment, ray, triangle, preset, given, find, prove, solve, new")

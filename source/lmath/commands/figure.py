"""
figure.py — the `figure` command: draw a geometry figure, give what you know, find angles, write proofs.

    figure triangle ABC ; given ∠A = 50 ; given ∠B = 60 ; find ∠C
    figure preset cross ; given ∠AEC = 3x+10 ; given ∠DEB = 5x-20 ; find ∠AEC
    figure preset parallel ; given ∠AGE = 65 ; prove ∠AGH = ∠DHG
    figure edit            (opens the drawing editor in the browser)

Constructions (points that stay exactly where they belong):
    point D on AB at 1/3 | midpoint M of AB | intersect P of AB and CD | foot F from P to AB
    parallel Q through P to AB | bisect ∠ABC as D | circle O through A | circle O radius 5
    point P on circle O at 60 | tangent T at A of circle O | intersect P Q of AB and circle O
    equilateral G on AB [other] | copy R on VW equal XY
    delete D | triangles | theorems

Items are separated by ;   The figure is remembered between commands.
"""
import itertools
import math
import re
import time

import sympy as sp

from .. import figure as F
from .. import figure_construct as C
from .. import figure_ideal as I
from .. import prover_bridge as PB
from ..errors import MathError, UsageError
from ..fmt import box, mstr
from ..registry import command
from ..steps import Steps

_PRESETS = {
    "triangle": ("A(0,0) B(8,0) C(3,5)", ["segment AB", "segment BC", "segment CA"], []),
    "cross": ("A(-5,-2) B(5,2) C(-3,4) D(3,-4) E(0,0)", ["segment AB", "segment CD"], []),
    "parallel": ("A(-6,2) B(6,2) C(-6,-2) D(6,-2) E(-1,4) F(3,-4) G(0,2) H(2,-2)",
                 ["segment AB", "segment CD", "segment EF"], ["AB ∥ CD"]),
    "exterior": ("A(0,0) B(6,0) C(2,4) D(10,0)", ["segment AB", "segment BC", "segment CA", "segment BD"], []),
}
# presets written as figure items, so they stay coordinate-free (the figure is fitted to the givens and drawn upright)
_ITEM_PRESETS = {
    "langley": ["triangle ABC", "D on AC", "E on CB", "segment DB", "segment AE", "segment DE", "F = DB meets AE",
                "given ∠EBD = 20", "given ∠DBA = 60", "given ∠EAB = 70", "given ∠CAE = 10"],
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


def _preset(fig, name):
    if name not in _PRESETS:
        raise UsageError("Presets: " + ", ".join(list(_PRESETS) + list(_ITEM_PRESETS)) + "   e.g.  figure preset cross")
    pts, objs, givens = _PRESETS[name]
    _add_points(fig, pts)
    for o in objs:
        kind, ab = o.split()
        fig.add_object(kind, ab[0], ab[1])
    for g in givens:
        fig.add_given(g)


_NAME = r"[A-Z][A-Za-z0-9]?"
_NUM = r"-?\d+(?:\.\d+)?"


def _frac(text):
    """'1/3', '0.4', '40%', 'ratio 2:3' → a number."""
    t = text.strip().lower()
    m = re.fullmatch(rf"(?:ratio\s+)?({_NUM})\s*:\s*({_NUM})", t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        if a < 0 or b < 0 or a + b == 0:
            raise MathError("A ratio needs positive numbers, like  ratio 2:3")
        return a / (a + b)
    m = re.fullmatch(rf"(?:at\s+)?({_NUM})\s*/\s*({_NUM})", t)
    if m:
        if float(m.group(2)) == 0:
            raise MathError("Can't divide by zero.")
        return float(m.group(1)) / float(m.group(2))
    m = re.fullmatch(rf"(?:at\s+)?({_NUM})\s*%", t)
    if m:
        return float(m.group(1)) / 100
    m = re.fullmatch(rf"(?:at\s+)?({_NUM})", t)
    if m:
        return float(m.group(1))
    raise UsageError("Say where on it: 'at 1/3', 'at 0.4', 'at 40%' or 'ratio 2:3'  (measured from the first letter toward the second).")


def _fresh(fig, name):
    if name in fig.points:
        raise MathError(f"Point {name} already exists. Pick another letter, or  delete {name}  first.")


def _drawn(fig, a, b):
    """The drawn line/segment/ray through points a and b (either order), as (kind, a, b)."""
    fig._need(a, b)
    for k, p, q in fig.objects:
        if k != "circle" and {p, q} == {a, b}:
            return (k, a, b)
    raise MathError(f"{a}{b} isn't drawn yet. Draw it first, e.g.  segment {a}{b}")


def _circle_obj(fig, center):
    for k, p, q in fig.objects:
        if k == "circle" and p == center:
            return ("circle", p, q)
    raise MathError(f"There's no circle with centre {center}. Make one first:  circle {center} through A")


def _operand(fig, text):
    t = text.strip()
    m = re.fullmatch(r"circle\s+([A-Z][A-Za-z0-9]?)", t)
    if m:
        return _circle_obj(fig, m.group(1))
    m = re.fullmatch(r"([A-Z])\s*([A-Z])", t)
    if not m:
        raise UsageError(f"I couldn't read '{text}'. Name a line like AB or a circle like  circle O.")
    return _drawn(fig, m.group(1), m.group(2))


def _construct(fig, it):
    """Constructions that make constrained points. Returns True if `it` was one."""
    m = re.fullmatch(rf"(?:point\s+)?({_NAME})\s+on\s+(.+)", it)
    if m:
        name, target = m.groups()
        _fresh(fig, name)
        mc = re.fullmatch(rf"circle\s+({_NAME})(?:\s+at\s+({_NUM})\s*°?)?", target.strip())
        if mc:
            circ = _circle_obj(fig, mc.group(1))
            deg = float(mc.group(2)) if mc.group(2) else 40.0
            fig.add_def(name, {"type": "oncirc", "circle": list(circ), "deg": deg})
            return True
        mo = re.fullmatch(r"([A-Z])\s*([A-Z])(?:\s+(.*))?", target.strip())
        if not mo:
            raise UsageError("Try:  point D on AB at 1/3     or     point P on circle O at 60")
        kind, _, _ = _drawn(fig, mo.group(1), mo.group(2))
        t = _frac(mo.group(3)) if mo.group(3) else 0.4
        fig.add_def(name, {"type": "on", "obj": [kind, mo.group(1), mo.group(2)], "t": t})
        return True
    m = re.fullmatch(rf"(?:midpoint|mid)\s+({_NAME})\s+of\s+([A-Z])\s*([A-Z])", it)
    if m:
        name, a, b = m.groups()
        _fresh(fig, name)
        fig._need(a, b)
        fig.add_def(name, {"type": "mid", "a": a, "b": b})
        return True
    m = re.fullmatch(r"intersect(?:ion)?\s+(.+?)\s+of\s+(.+?)\s+and\s+(.+?)(?:\s+(first|second))?", it)
    if m:
        names = re.findall(_NAME, m.group(1))
        offset = 1 if m.group(4) == "second" else 0
        if offset and len(names) > 1:
            raise UsageError("'second' goes with one point, e.g.  intersect P of AB and circle O second")
        if not names or len(names) > 2:
            raise UsageError("Name one or two points, e.g.  intersect P of AB and CD   or   intersect P Q of AB and circle O")
        o1, o2 = _operand(fig, m.group(2)), _operand(fig, m.group(3))
        for n in names:
            _fresh(fig, n)
        if o1[0] != "circle" and o2[0] != "circle":
            if len(names) > 1:
                raise UsageError("Two lines cross in one point. Use one name.")
            fig.add_def(names[0], {"type": "inter", "o1": list(o1), "o2": list(o2)})
        elif o1[0] == "circle" and o2[0] == "circle":
            for w, n in enumerate(names):
                fig.add_def(n, {"type": "cc", "c1": list(o1), "c2": list(o2), "which": w + offset})
        else:
            circ, obj = (o1, o2) if o1[0] == "circle" else (o2, o1)
            for w, n in enumerate(names):
                fig.add_def(n, {"type": "lc", "circle": list(circ), "obj": list(obj), "which": w + offset})
        return True
    m = re.fullmatch(rf"foot\s+({_NAME})\s+from\s+([A-Z])\s*to\s+([A-Z])\s*([A-Z])", it)
    if m:
        name, p, a, b = m.groups()
        _fresh(fig, name)
        kind, _, _ = _drawn(fig, a, b)
        fig._need(p)
        fig.add_def(name, {"type": "foot", "p": p, "obj": [kind, a, b]})
        if math.dist(fig.points[p], fig.points[name]) < 1e-9:
            fig.remove_point(name)
            raise MathError(f"{p} is already on {a}{b}, so there's no perpendicular to drop.")
        fig.add_object("segment", p, name)
        return True
    m = re.fullmatch(rf"parallel\s+({_NAME})\s+through\s+([A-Z])\s+to\s+([A-Z])\s*([A-Z])", it)
    if m:
        name, p, a, b = m.groups()
        _fresh(fig, name)
        fig._need(p, a, b)
        fig.add_def(name, {"type": "par", "p": p, "a": a, "b": b, "k": 1})
        fig.add_object("line", p, name)
        return True
    m = re.fullmatch(rf"bisect\s+∠?\s*([A-Z])\s*([A-Z])\s*([A-Z])(?:\s+(?:as|with)\s+({_NAME}))?", it)
    if m:
        a, v, c, name = m.groups()
        name = name or fig.next_label()
        _fresh(fig, name)
        fig._need(a, v, c)
        fig.add_def(name, {"type": "bis", "v": v, "a": a, "c": c})
        fig.add_object("segment", v, name)
        return True
    m = re.fullmatch(rf"equilateral\s+({_NAME})\s+on\s+([A-Z])\s*([A-Z])(?:\s+(other|flip))?", it)
    if m:
        name, p, q, flip = m.groups()
        _fresh(fig, name)
        fig._need(p, q)
        fig.add_def(name, {"type": "rot", "p": p, "q": q, "deg": -60 if flip else 60})
        fig.add_object("segment", p, name)
        fig.add_object("segment", q, name)
        return True
    m = re.fullmatch(rf"copy\s+({_NAME})\s+on\s+([A-Z])\s*([A-Z])\s+equal\s+([A-Z])\s*([A-Z])", it)
    if m:
        name, v, w, a, b = m.groups()
        _fresh(fig, name)
        fig._need(v, w, a, b)
        fig.add_def(name, {"type": "copy", "v": v, "w": w, "a": a, "b": b})
        fig.add_object("segment", v, name)
        return True
    m = re.fullmatch(rf"tangent\s+({_NAME})\s+at\s+([A-Z])\s+(?:of|to)\s+circle\s+({_NAME})", it)
    if m:
        name, a, o = m.groups()
        _fresh(fig, name)
        circ = _circle_obj(fig, o)
        fig._need(a)
        r = math.dist(fig.points[o], fig.points[circ[2]])
        if abs(math.dist(fig.points[o], fig.points[a]) - r) > 1e-4 * max(r, 1):
            raise MathError(f"{a} isn't on circle {o}, so there's no tangent there.")
        fig.add_def(name, {"type": "tan", "circle": ["circle", o, a], "k": 1})
        fig.add_object("segment", a, name)
        if not fig.has_object("segment", o, a):
            fig.add_object("segment", o, a)
        return True
    m = re.fullmatch(rf"circle\s+({_NAME})\s*(?:\(\s*({_NUM})\s*,\s*({_NUM})\s*\))?\s*(.*)", it)
    if m:
        o, x, y, rest = m.groups()
        rest = rest.strip()
        if o not in fig.points:
            if x is None:
                x, y = 0, 0
                fig.auto = sorted(set(fig.auto) | {o})
            fig.add_point(o, x, y)
        elif x is not None:
            raise MathError(f"Point {o} already exists; just write  circle {o} through A  or  circle {o} radius 5")
        mt = re.fullmatch(rf"(?:through\s+)?({_NAME})", rest)
        mr = re.fullmatch(rf"(?:radius|r)\s*=?\s*({_NUM})(?:\s+(?:through|as)\s+({_NAME}))?", rest)
        if mt and mt.group(1) in fig.points:
            fig.add_object("circle", o, mt.group(1))
        elif mr:
            r = float(mr.group(1))
            if r <= 0:
                raise MathError("A radius has to be positive.")
            name = mr.group(2) or fig.next_label()
            _fresh(fig, name)
            cx, cy = fig.points[o]
            fig.add_point(name, cx + r, cy)
            fig.auto = sorted(set(fig.auto) | {name})
            fig.add_object("circle", o, name)
        elif mt:
            raise MathError(f"There's no point {mt.group(1)} yet. Use  circle {o} radius 5  or add the point first.")
        else:
            raise UsageError("Try:  circle O through A     or     circle O radius 5")
        return True
    m = re.fullmatch(rf"(?:delete|remove|del)\s+({_NAME}(?:[\s,]+{_NAME})*)", it)
    if m:
        for n in re.findall(_NAME, m.group(1)):
            fig._need(n)
            fig.remove_point(n)
        return True
    return False


def apply_item(ctx, fig, item):
    """Apply one construction item. Returns a goal tuple ('find'|'prove'|'solve'|'edit'|'show', text) or None."""
    it = item.strip()
    if not it:
        return None
    word, _, rest = it.partition(" ")
    w = word.lower()
    rest = rest.strip()
    if w in ("new", "clear", "reset"):
        fig.points, fig.objects, fig.givens, fig.goal, fig.defs = {}, [], [], None, {}
        fig.auto, fig.frame = [], []
        return None
    mc = re.fullmatch(r"construct(?:ions?)?\s+(off|on|\d+(?:\.\d+)?)", it.strip().lower())
    if mc:
        v = mc.group(1)
        ctx.construct_budget = 0 if v == "off" else (60 if v == "on" else float(v))
        print("  Automatic constructions are " + ("off." if v == "off" else f"on (up to {ctx.construct_budget:g} s per question)."))
        return None
    me = re.fullmatch(r"engines?\s+(figure|prover|both)", it.strip().lower())
    if me:
        ctx.figure_engine = me.group(1)
        print({"both": "  Both engines will answer, and the clearer proof is shown.",
               "figure": "  Only the angle-and-length solver will answer (step-by-step algebra, helper constructions).",
               "prover": "  Only the theorem prover will answer (claims, ratios, inequalities, quadrilaterals, circles)."}[me.group(1)])
        return None
    if _construct(fig, it):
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
            fig.add_object(kind, a, b)
        return None
    if w == "triangle":
        letters = re.findall(r"[A-Z]", rest)
        if len(letters) != 3:
            raise UsageError("Name the three corners, e.g.  triangle ABC")
        defaults = {letters[0]: (0, 0), letters[1]: (8, 0), letters[2]: (3, 5)}
        for n, (x, y) in defaults.items():
            if n not in fig.points:
                fig.add_point(n, x, y)
                fig.auto = sorted(set(fig.auto) | {n})          # no coordinates were typed, so the picture may be stood upright
        if not fig.frame:
            fig.frame = list(letters)
        a, b, c = letters
        for p, q in ((a, b), (b, c), (c, a)):
            fig.add_object("segment", p, q)
        return None
    if w == "preset":
        if rest.lower() in _ITEM_PRESETS:
            for sub in _ITEM_PRESETS[rest.lower()]:
                apply_item(ctx, fig, sub)
            return None
        _preset(fig, rest.lower())
        return None
    m = re.fullmatch(rf"({_NAME})\s*=\s*(.+?)\s*(?:meets|∩|intersects|crosses|and)\s*(.+?)", it)
    if m and _construct(fig, f"intersect {m.group(1)} of {m.group(2)} and {m.group(3)}"):
        return None
    if w == "polygon":
        letters = re.findall(r"[A-Z]", rest)
        if len(letters) < 3:
            raise UsageError("Name the corners in order, e.g.  polygon ABCDE")
        for i, p_ in enumerate(letters):
            fig._need(p_)
            if not fig.has_object("segment", p_, letters[(i + 1) % len(letters)]) and not fig.has_object("segment", letters[(i + 1) % len(letters)], p_):
                fig.add_object("segment", p_, letters[(i + 1) % len(letters)])
        return None
    if w == "given":
        fig.add_given(rest)
        return None
    if w in ("find", "prove", "solve", "show", "edit", "open", "triangles", "theorems", "reasons", "sides"):
        return ("theorems" if w == "reasons" else w, rest)
    raise UsageError(f"I don't know '{word}' in a figure. Try: point, line, segment, ray, triangle, circle, midpoint, intersect, foot, parallel, bisect, tangent, "
                     "given, find, prove, solve, delete, triangles, theorems, new")


def _angle_rows(sol):
    rows = []
    for name, val, vertex, geo, sym in sol.all_angles():
        rows.append({"name": name, "vertex": vertex, "value": (mstr(val) if val is not None else None),
                     "numeric": bool(val is not None and not val.free_symbols), "geo": round(geo, 1)})
    return rows


def _proof_lines(rows):
    w1 = max(len("Statements"), max(len(f"{i + 1}. {s}") for i, (s, _) in enumerate(rows)))
    w2 = max(len("Reasons"), max(len(r) for _, r in rows))
    out = [f"{'Statements'.ljust(w1)} │ Reasons", "─" * w1 + "─┼─" + "─" * w2]
    out += [f"{(str(i + 1) + '. ' + s).ljust(w1)} │ {r}" for i, (s, r) in enumerate(rows)]
    return out


def _step_text(sol, st):
    k = st["kind"]
    tgt = sol.m(st["target"]) if st["target"] in sol.an.var_info else mstr(st["target"])
    if k == "given":
        return f"{st['relation']}   (Given)", ""
    if k == "evaluate":
        return f"Put {mstr(st['x'])} = {mstr(st['xval'])} into {sol.m(st['target'])}", f"{sol.m(st['target'])} = {mstr(st['value'])}°"
    if k == "system":
        return "Several angles depend on each other, so use all these facts together", "\n".join(r[0] + "   (" + r[1] + ")" for r in st["eq_rows"]) + f"\n→ {tgt} = {mstr(st['value'])}°"
    unit = "" if k == "solve" else sol.unit(st["target"])
    return f"{st['reason']}", f"{st['relation']}\n{st['sub']}\n→ {tgt} = {F._deg_text(st['value'], unit)}"


def _payload(ctx, fig, an, sol, goal_rows=None, goal=None):
    return {"kind": "figure", "title": "Figure", "figure": fig.to_dict(), "angles": _angle_rows(sol) if sol else [],
            "proof": [{"statement": s, "reason": r} for s, r in (goal_rows or [])], "goal": goal,
            "warnings": getattr(an, "warnings", []), "construction": getattr(ctx, "last_construction", None) or [], "lengths": _length_rows(sol) if sol else [], "triangles": ["".join(t) for t in an.triangles()] if an else []}


def _send(ctx, payload):
    sink = ctx.graph_sink
    if sink is None:
        return False
    return sink(payload) is not False


class Answer:
    """A finished answer, before anything is printed: which engine made it, the proof rows, and what to show."""

    def __init__(self, kind, shown, rows, vtxt="", steps=None, note=None, name=None, val=None, source="figure", construction=None, helpers=None):
        self.kind, self.shown, self.vtxt = kind, shown, vtxt
        self.rows = compact_rows(rows)
        self.steps, self.note, self.name, self.val = steps, note, name, val
        self.source = source                  # "figure" (the angle / length solver) or "prover" (the theorem prover)
        self.construction = construction      # helper-line sentences the prover wants shown (the figure solver prints its own)
        self.helpers = helpers                # the figure including the helper points, for the picture

    def cost(self):
        """What a reader has to take in: the helper lines to draw plus the rows of the proof."""
        return len(self.rows) + len(self.construction or [])


def compact_rows(rows):
    """A two-column proof says each thing once. Two routes to the same statement are one line (the first)."""
    seen, out = set(), []
    for st, why in rows:
        key = " ".join(str(st).split())
        if not key or key in seen:
            continue
        seen.add(key)
        out.append((st, why))
    return out


def find_answer(ctx, fig, an, sol, text):
    sym = F.resolve_angle(an, text)
    val = sol.value_of(sym)
    name = an.name(sym)
    if sol.contradiction:
        raise MathError(sol.contradiction)
    if val is None:
        extra = " I also looked for helpful constructions and didn't find one in the time allowed." if getattr(ctx, "tried_constructions", False) else ""
        try:
            letters = _letters(an.name(sym))
            if len(letters) == 3:
                m_ = I.measure(fig, letters)
                if abs(m_ - round(m_)) > 1e-3:
                    extra += (f" For what it's worth, in a figure drawn to fit your givens this angle measures about {m_:.4g}°, which is not a whole number, "
                              "so a classroom proof is unlikely — check that the givens are the ones you intended.")
        except (KeyError, ValueError):
            pass
        raise MathError(f"I can't find {sol.m(sym)} from what's given. Add more givens (angle measures, parallel lines, equal sides) and try again.{extra}")
    ids = sol.slice_ids([sym])
    shown = sol.m(sym)
    vtxt = F._deg_text(val, sol.unit(sym)) if not val.free_symbols else mstr(val) + sol.unit(sym)
    rows = sol.proof_rows([sym])
    steps, note = None, None
    if len(rows) > 60 and not val.free_symbols and val.is_Rational:
        # a long chain: show only the equations that actually force the value
        try:
            compact = F.prove_equal(an, sol, sym, sym, const_value=val)
        except (KeyError, ValueError):
            compact = None
        if compact and len(compact) < len(rows):
            rows = compact
            note = f"(The full chain has {len(ids)} steps, so the proof below lists only the facts that are needed.)"
    if note is None:
        steps = [_step_text(sol, sol.steps[i - 1]) for i in ids]
    return Answer("find", shown, rows, vtxt, steps, note, name, val)


def show_find(ctx, ans):
    if ans.steps is not None:
        with Steps(f"Find {ans.shown}", ctx) as s:
            for head, body in ans.steps:
                s.step(head, body)
            s.result(f"{ans.shown} = {ans.vtxt}")
    elif ans.note:
        box(f"Find {ans.shown}", [f"{ans.shown} = {ans.vtxt}", ans.note])
    else:
        box(f"Find {ans.shown}", [f"{ans.shown} = {ans.vtxt}"])
    box(f"Two-column proof: {ans.shown} = {ans.vtxt}", _proof_lines(ans.rows), pre=True)
    ctx.emit(angle=ans.name, value=str(ans.val), proof=[{"statement": a, "reason": b} for a, b in ans.rows])
    if ans.val is not None and not ans.val.free_symbols:
        ctx.set_ans(ans.val)


def do_find(ctx, fig, an, sol, text):
    ans = find_answer(ctx, fig, an, sol, text)
    show_find(ctx, ans)
    return ans.rows


def prove_core(fig, an, sol, text):
    """(title, rows) of a proof of `text`, or a MathError."""
    t = F._clean(text)
    from .. import figure_geo as GEO
    got = GEO.prove_goal(None, fig, an, sol, t, text)
    if got:
        return got
    m = re.fullmatch(r"angle ((?:[A-Z]\s*){3}|[A-Z])\s*(?:=|cong)\s*angle ((?:[A-Z]\s*){3}|[A-Z])", t)
    if not m:
        m2 = re.fullmatch(r"angle ((?:[A-Z]\s*){3}|[A-Z])\s*=\s*(.+)", t)
        if not m2:
            raise UsageError("Say what to prove, e.g.  prove ∠AEC = ∠DEB   or   prove ∠ABC = 65")
        sym = an.angle_var(m2.group(1).replace(" ", ""))
        try:
            want = sp.nsimplify(m2.group(2))
        except (sp.SympifyError, ValueError, TypeError):
            raise UsageError("Say what to prove, e.g.  prove ∠AEC = ∠DEB   or   prove ∠ABC = 65")
        if want.free_symbols or not want.is_number:
            raise UsageError("Say what to prove, e.g.  prove ∠AEC = ∠DEB   or   prove ∠ABC = 65")
        got = sol.value_of(sym)
        if got is None or got != want:
            raise MathError(f"I can't prove that — from the givens, m∠{m2.group(1).replace(' ', '')} " + ("isn't determined." if got is None else f"is {mstr(got)}°, not {mstr(want)}°."))
        rows = sol.proof_rows([sym], f"m∠{m2.group(1).replace(' ', '')} = {mstr(want)}°")
        return f"m∠{m2.group(1).replace(' ', '')} = {mstr(want)}°", rows
    g1, g2 = m.group(1).replace(" ", ""), m.group(2).replace(" ", "")
    a, b = an.angle_var(g1), an.angle_var(g2)
    claim = f"m∠{g1} = m∠{g2}"
    va, vb = sol.numeric_value(a), sol.numeric_value(b)
    if va is not None and vb is not None:
        if va != vb:
            raise MathError(f"Those angles aren't equal here: m∠{g1} = {mstr(va)}° but m∠{g2} = {mstr(vb)}°.")
        rows = sol.proof_rows([a, b])
        rows.append((f"{claim} (both are {mstr(va)}°)", "Substitution Property of Equality"))
    else:
        rows = F.prove_equal(an, sol, a, b)
        if rows is None:
            raise MathError("I can't prove that from this figure and these givens — the angles aren't forced to be equal. "
                            "Check the givens (parallel lines, equal sides, …) or the angle names.")
    return claim, rows




def prove_answer(fig, an, sol, text):
    title, rows = prove_core(fig, an, sol, text)
    return Answer("prove", title, rows)


def show_prove(ctx, ans):
    box(f"Two-column proof: {ans.shown}", _proof_lines(ans.rows), pre=True)
    ctx.emit(proved=True, proof=[{"statement": a, "reason": b} for a, b in ans.rows])


def do_prove(ctx, fig, an, sol, text):
    ans = prove_answer(fig, an, sol, text)
    show_prove(ctx, ans)
    return ans.rows


def do_triangles(ctx, fig, an):
    tris = an.triangles()
    if not tris:
        raise MathError("I don't see any triangles yet. A triangle needs three points that are joined by drawn segments, lines or rays.")
    names = ["△" + "".join(t) for t in tris]
    lines = []
    row = "  "
    for n in names:
        if len(row) + len(n) + 2 > 60:
            lines.append(row.rstrip())
            row = "  "
        row += n + "  "
    lines.append(row.rstrip())
    shared = [(a, b) for a, b in itertools.combinations(tris, 2) if len(set(a) & set(b)) >= 2]
    if shared:
        lines += ["", f"{len(shared)} pair(s) of triangles share a side, so they overlap or touch — name each one with three letters when you give angles."]
    box(f"Triangles in the figure ({len(tris)})", lines)
    ctx.emit(triangles=["".join(t) for t in tris])


def do_theorems(ctx):
    from .. import figure_reasons as R
    box("Reasons the figure solver knows", R.status_lines(), pre=True)


def do_solve(ctx, fig, an, sol):
    if sol.contradiction:
        raise MathError(sol.contradiction)
    rows = [r for r in _angle_rows(sol)]
    known = [r for r in rows if r["value"] is not None]
    if not an.var_info:
        raise MathError("There are no angles yet — draw at least two lines or segments that meet at a point.")
    lines = []
    for r in rows:
        v = r["value"]
        lines.append(f"m{r['name']:<5} = {v + '°' if v is not None else '?  (not enough information yet)'}")
    for u, (val, _) in sol.uvals.items():
        lines.append(f"{mstr(u)} = {mstr(val)}")
    box(f"Angles in the figure ({len(known)} of {len(rows)} found)", lines)
    ctx.emit(angles=rows, variables={mstr(u): str(v[0]) for u, v in sol.uvals.items()})


def describe_def(name, d):
    t = d["type"]
    if t == "on":
        return f"{name} is on {d['obj'][1]}{d['obj'][2]}, {d['t']:.3g} of the way from {d['obj'][1]} to {d['obj'][2]}"
    if t == "mid":
        return f"{name} is the midpoint of {d['a']}{d['b']}"
    if t == "inter":
        return f"{name} is where {d['o1'][1]}{d['o1'][2]} and {d['o2'][1]}{d['o2'][2]} cross"
    if t == "foot":
        return f"{name} is the foot of the perpendicular from {d['p']} to {d['obj'][1]}{d['obj'][2]}"
    if t == "par":
        return f"{d['p']}{name} is parallel to {d['a']}{d['b']}"
    if t == "bis":
        return f"{d['v']}{name} bisects ∠{d['a']}{d['v']}{d['c']}"
    if t == "oncirc":
        return f"{name} is on circle {d['circle'][1]}"
    if t == "tan":
        return f"{d['circle'][2]}{name} is tangent to circle {d['circle'][1]} at {d['circle'][2]}"
    if t == "rot":
        return f"△{d['p']}{d['q']}{name} is equilateral (built on {d['p']}{d['q']})"
    if t == "copy":
        return f"{d['v']}{name} = {d['a']}{d['b']} on ray {d['v']}{d['w']}"
    if t == "lc":
        return f"{name} is where {d['obj'][1]}{d['obj'][2]} meets circle {d['circle'][1]}"
    return f"{name} is where circle {d['c1'][1]} meets circle {d['c2'][1]}"


def _length_rows(sol):
    out = []
    for name, v, sym in sol.all_lengths():
        out.append({"name": name, "value": None if v is None else F._deg_text(v, ""), "numeric": None if v is None or v.free_symbols else float(v)})
    return out


def summary(fig):
    objs = ", ".join((f"circle {a} (through {b})" if k == "circle" else f"{k} {a}{b}") for k, a, b in fig.objects) or "(nothing drawn yet)"
    pts = ", ".join(f"{n}({x:.4g}, {y:.4g})" for n, (x, y) in sorted(fig.points.items())) or "(none)"
    lines = [f"Points:    {pts}", f"Drawn:     {objs}"]
    if fig.defs:
        lines.append("Built:     " + ";  ".join(describe_def(n, d) for n, d in fig.defs.items()))
    if fig.givens:
        lines.append("Givens:    " + ";  ".join(F.given_text(g) for g in fig.givens))
    return lines


def _make_analysis(work, fig, arg, kind):
    an = F.Analysis(work)
    an.prefer_names([F.given_text(g) for g in fig.givens] + [arg or ""])
    if kind == "find":
        try:
            an.focus = F.resolve_angle(an, arg)
        except MathError:
            pass
    return an, F.Solution(an)


def _unresolved(fig, an, sol, kind, arg):
    if kind == "find":
        try:
            return sol.value_of(F.resolve_angle(an, arg)) is None
        except MathError:
            return False
    try:
        prove_core(fig, an, sol, arg)
        return False
    except MathError as e:
        return "can't" in str(e) or "isn't" in str(e) or "aren't" in str(e)


def _letters(text):
    return "".join(c for c in text if c.isupper())


def _proof_length(made, fig, kind, arg):
    """How many rows the proof would have with this construction (the shorter proof is the better construction)."""
    try:
        an2, sol2 = _make_analysis(made, fig, arg, kind)
        class _Quiet:
            tried_constructions = False
        ans = find_answer(_Quiet(), made, an2, sol2, arg) if kind == "find" else prove_answer(made, an2, sol2, arg)
        return len(ans.rows)
    except (MathError, UsageError, TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError):
        return 10 ** 6


def _search_constructions(work, fig, kind, arg, budget):
    goal_pts = set(_letters(arg))
    t_all = time.monotonic()

    def check_with(fast):
        return lambda f, deadline: check(f, deadline, fast)

    def check(f, deadline, fast=False):
        an2 = F.Analysis(f)
        an2.prefer_names([F.given_text(g) for g in fig.givens] + [arg or ""])
        an2.deadline = deadline
        an2.fast = fast
        if kind == "find":
            try:
                sym = F.resolve_angle(an2, arg)
            except MathError:
                return False, None
            an2.focus, an2.stop_at_focus = sym, True
            sol2 = F.Solution(an2)
            v = sol2.value_of(sym)
            if v is None or v.free_symbols or sol2.contradiction:
                return False, None
            letters = _letters(an2.name(sym))
            if len(letters) == 3 or any(g["type"] in ("length", "congruent_segments") for g in f.all_givens()):
                try:
                    if abs(float(v) - I.measure(f, letters)) > 1e-3 * max(1.0, abs(float(v))):
                        return False, None
                except (KeyError, ValueError):
                    pass
            return True, None
        sol2 = F.Solution(an2)
        if sol2.contradiction:
            return False, None
        try:
            prove_core(f, an2, sol2, arg)
        except MathError:
            return False, None
        return True, None
    res, used = None, check_with(False)
    try:
        # cheap rules first (angle chasing, congruence, isosceles): most constructions that work need nothing more, and this pass can look
        # much wider in the same time; then everything (similarity, proportions) with what is left
        for fast, share in ((True, 0.55), (False, 1.0)):
            t0 = time.monotonic()
            res = C.search(work, check_with(fast), goal_pts=goal_pts, budget_s=max(budget * share - (0 if fast else 0), 1.0) if fast else max(budget - (time.monotonic() - t_all), 1.0),
                           per_candidate_s=min(10.0, budget), depth=4, beam=3, per_level=8)
            if res is not None:
                used = check_with(fast)
                break
    except (MathError, TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError):
        res = None                                   # the search is a bonus: it must never break the command
    if res is None:
        return None
    # res is a list of up to three candidate solutions; tidy each (drop what isn't needed) and keep the one with the fewest lines
    t_end = time.monotonic() + min(60.0, max(budget, 20.0))
    best = None
    for k, (cand, _payload) in enumerate(res):
        share = max((t_end - time.monotonic()) / (len(res) - k), 3.0)
        try:
            tidy = C.minimize(cand, work, used, budget_s=share, per_candidate_s=min(10.0, budget))
        except (MathError, TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError):
            tidy = cand
        cost = (_proof_length(tidy, fig, kind, arg), len(C.describe(tidy, work)), len(tidy.defs))
        if best is None or cost < best[0]:
            best = (cost, tidy)
        if time.monotonic() > t_end:
            break
    made = best[1]
    lines = C.describe(made, work)
    return made, lines


def _numeric_check(work, an, sol, arg):
    """Compare the answer with the numeric model of the figure; say so out loud if they ever disagree."""
    try:
        sym = F.resolve_angle(an, arg)
        v = sol.value_of(sym)
        if v is None or v.free_symbols:
            return
        letters = _letters(an.name(sym))
        if len(letters) != 3:
            return
        got = I.measure(work, letters)
        if abs(float(v) - got) > 1e-3 * max(1.0, abs(got)):
            print(f"  ⚠ Numeric check: the figure drawn to fit your givens measures about {got:.4g}°, not {float(v):.4g}°. "
                  "Either the givens don't fit together or this is a bug in the solver; please double-check.")
    except (MathError, KeyError, ValueError):
        pass


def _retryable(err):
    """Is this the 'not enough to go on' kind of failure that a helper line might fix (as opposed to a contradiction or a typo)?"""
    return isinstance(err, UsageError) or (isinstance(err, MathError) and any(w in str(err) for w in ("can't", "isn't", "aren't")))


def _figure_answer(ctx, work, an, sol, kind, arg):
    if sol.contradiction:
        return None, MathError(sol.contradiction)
    try:
        return (find_answer(ctx, work, an, sol, arg) if kind == "find" else prove_answer(work, an, sol, arg)), None
    except (MathError, UsageError) as e:
        return None, e


def _prover_answer(work, an, sol, kind, arg, seconds):
    """The theorem prover's answer (an `Answer`) or (None, why). The prover is a second opinion: it must never break the command."""
    try:
        pf = PB.prove(work, kind, arg, seconds=seconds)
    except MathError as e:
        return None, e
    except (TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError, RecursionError):
        return None, None
    rows, shown, vtxt, name, val = pf.rows, pf.claim, "", None, None
    if kind == "find":
        val = pf.value
        try:
            if an is None:
                raise MathError("no analysis")
            sym = F.resolve_angle(an, arg)
            shown, name, unit = sol.m(sym), an.name(sym), sol.unit(sym)
        except MathError:
            shown, name, unit = re.sub(r"^angle\s+", "m∠", F._clean(arg).strip()), F._clean(arg).strip(), ""
        vtxt = F._deg_text(val, unit)
        target = f"{shown} = {vtxt}"
        first = next((i for i, (st, _) in enumerate(rows) if " ".join(st.split()) == target), None)
        rows = rows[:first + 1] if first is not None else rows[:-1] + [(target, rows[-1][1])]
    helpers = PB.figure_with_helpers(work, pf.trial) if pf.construction else None
    return Answer(kind, shown, rows, vtxt, name=name, val=val, source="prover", construction=pf.construction or None, helpers=helpers), None


def _pick(a, b):
    """Both engines answered: take the clearly easier one (helper lines + proof rows), otherwise the figure solver's (its step-by-step
    algebra is the better teacher)."""
    if a is None or b is None:
        return a or b
    if kind_value_differs(a, b):
        return a
    if a.cost() >= 8 and b.cost() * 5 <= a.cost() * 3:
        return b
    return a


def kind_value_differs(a, b):
    try:
        return a.kind == "find" and a.val is not None and b.val is not None and not a.val.free_symbols and abs(float(a.val) - float(b.val)) > 1e-6
    except (TypeError, ValueError):
        return False


def _answer_both(ctx, fig, work, shown, an, sol, kind, arg, a_fail=None):
    """Ask the figure solver and the theorem prover; if neither can, look for helper lines (the solver's constructions first, then the
    prover's), and ask again. Returns (answer or None, work, shown, an, sol); raises the most useful error when nothing works."""
    engine = getattr(ctx, "figure_engine", "both")
    use_a, use_b = engine in ("both", "figure"), engine in ("both", "prover")
    if a_fail is not None:
        a, a_err = None, a_fail
    else:
        a, a_err = _figure_answer(ctx, work, an, sol, kind, arg) if use_a else (None, UsageError("The angle solver is switched off (engine prover)."))
    b, b_err = _prover_answer(work, an, sol, kind, arg, 0) if use_b else (None, None)
    ans = _pick(a, b)
    budget = float(getattr(ctx, "construct_budget", 60))
    if ans is None and budget > 0 and a_fail is None and not sol.contradiction and _retryable(a_err):
        ctx.tried_constructions = True
        print(f"  The givens alone don't settle that. Looking for a helpful construction (up to {budget:g} s)…")
        res = None
        if use_a and not isinstance(a_err, UsageError):   # a goal the solver can't read has nothing for its search to test
            res = _search_constructions(work, fig, kind, arg, budget * (0.65 if use_b else 1.0))
        if res is not None:
            made, lines = res
            before = work
            work = shown = made
            an, sol = _make_analysis(work, fig, arg, kind)
            a, a_err = _figure_answer(ctx, work, an, sol, kind, arg)
            if a is not None:
                a.construction, a.helpers = lines, made
            b, b_err = _prover_answer(work, an, sol, kind, arg, 0) if use_b else (None, None)
            ans = _pick(a, b)
            if use_b and ans is a and a is not None and a.cost() > 40:
                # a long way round: give the prover's own helper lines a short go at the original figure, and take them if clearly easier
                b2, _ = _prover_answer(before, an, sol, kind, arg, min(8.0, max(4.0, budget * 0.15)))
                if b2 is not None and b2.cost() * 5 <= a.cost() * 3:
                    ans, work, shown = b2, before, (b2.helpers or fig)
        else:
            if use_b:
                b, b_err = _prover_answer(work, an, sol, kind, arg, max(8.0, budget * (0.35 if use_a and not isinstance(a_err, UsageError) else 1.0)))
            ans = b
            if use_a:
                a, a_err = _figure_answer(ctx, work, an, sol, kind, arg)  # (re-ask so the failure message can say what was tried)
                if a is not None:
                    ans = _pick(a, b)
    if ans is None:
        raise (b_err if (isinstance(a_err, UsageError) or not use_a or a_fail is not None) and b_err is not None else a_err)
    return ans, work, shown, an, sol



@command("figure", "Geometry", "figure <points / lines / givens ; find ∠ABC | prove ∠ABC = ∠DEF>   (or: figure edit)",
         "Describe a figure (no coordinates needed: it is drawn to scale and stood upright), give what you know, then find an angle or length, or prove a claim "
         "(angle sums, ratios, parallel, congruent, similar…), and get a two-column proof. Two engines answer — a step-by-step angle/length solver that can build "
         "helper lines, and a theorem prover — and the clearer proof is shown (`engine figure | prover | both`). `figure edit` opens a drawing editor; "
         "`figure theorems` lists the reasons it knows.",
         aliases=("fig",), web=True,
         examples=("figure triangle ABC ; given ∠A = 50 ; given ∠B = 60 ; find ∠C",
                   "figure new ; preset cross ; given ∠AEC = 3x+10 ; given ∠DEB = 5x-20 ; find ∠AEC",
                   "figure new ; preset parallel ; given ∠AGE = 65 ; prove ∠AGH = ∠DHG",
                   "figure new ; preset exterior ; given ∠CAB = 40 ; given ∠ABC = 60 ; find ∠CBD",
                   "figure new ; triangle ABC ; point D on BC at 1/3 ; segment AD ; given ∠B = 50 ; given ∠BAD = 20 ; find ∠ADC",
                   "figure new ; circle O radius 5 through A ; point B on circle O at 140 ; point C on circle O at 250 ; segment OA ; segment OB ; segment AB ; segment AC ; segment BC ; given ∠AOB = 100 ; find ∠ACB",
                   "figure new ; triangle ABC ; D on AB at 1/3 ; E on AC at 1/3 ; segment DE ; given DE ∥ BC ; prove AD/DB = AE/EC",
                   "figure new ; preset parallel ; prove ∠AGH + ∠CHG = 180",
                   "figure new ; triangle ABC ; midpoint M of BC ; segment AM ; given AB ≅ AC ; prove △ABM ≅ △ACM",
                   "figure theorems",
                   "figure edit"))
def figure(ctx, a):
    fig = _fig(ctx)
    text = a.rest.strip()
    goal = None
    if not text:
        text = "show" if fig.points else "edit"
    for item in re.split(r"\s*;\s*", text):
        g = apply_item(ctx, fig, item)
        if g:
            goal = g
    _store(ctx, fig)
    kind, arg = goal if goal else ("built", "")
    if kind == "theorems":
        do_theorems(ctx)
        return
    if kind == "sides":
        from .. import figure_geo as GEO
        title, lines = GEO.sides_box([float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", arg or "")])
        box(title, lines)
        return
    if kind in ("edit", "open"):
        ok = _send(ctx, _payload(ctx, fig, None, None))
        print("  Drawing editor opened. Draw points and lines, add givens, then copy the command it makes back here." if ok
              else "  The drawing editor needs a browser (desktop app or the website). Build the figure with commands instead, e.g.  figure triangle ABC")
        return
    if not fig.objects:
        box("Figure", summary(fig) + ["", "Draw something: a segment, line or ray — or start from a preset:  figure preset cross"])
        return
    shown = fig                                   # what the editor is sent
    work = fig                                    # what the solver reads its structure from
    fitted = None
    if kind in ("find", "prove", "solve"):
        fitted = I.fit(fig)                       # the figure adjusted so that the numeric givens hold exactly
        work = fitted if fitted is not None else I.attached(fig)
    an = sol = a_fail = None
    try:
        an, sol = _make_analysis(work, fig, arg, kind)
    except MathError as e:
        if kind not in ("find", "prove"):
            raise
        a_fail = e                                # the angle solver can't read this figure; the theorem prover may still be able to
    ans = None
    ctx.tried_constructions = False
    if kind in ("find", "prove"):
        ans, work, shown, an, sol = _answer_both(ctx, fig, work, shown, an, sol, kind, arg, a_fail)
    rows = None
    if ans is not None:
        if ans.construction:
            box("Construction", ans.construction)
            ctx.emit(construction=ans.construction)
            ctx.last_construction = ans.construction
            shown = ans.helpers or shown
        (show_find if kind == "find" else show_prove)(ctx, ans)
        ctx.emit(engine=ans.source)
        rows = ans.rows
        if kind == "find" and ans.source == "figure":
            _numeric_check(work, an, sol, arg)
    elif kind == "solve":
        do_solve(ctx, fig, an, sol)
    elif kind == "triangles":
        do_triangles(ctx, fig, an)
    else:
        box("Figure", summary(fig) + [f"Angles found in the drawing: {len(an.var_info)}"])
        if fig.givens and an.var_info:
            do_solve(ctx, fig, an, sol)
    fig.goal = {"mode": kind, "text": arg} if goal and kind in ("find", "prove") else fig.goal
    # A figure whose points were never given coordinates is drawn to scale (fitted to the givens) and stood on its first side.
    base = shown if shown is not fig else (fitted if fitted is not None else fig)
    up = I.upright(base)
    _send(ctx, _payload(ctx, up if up is not base else shown, an, sol, rows, fig.goal))

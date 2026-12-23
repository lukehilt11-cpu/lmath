"""
graph.py — plot functions, equations and inequalities.

The graph is an interactive page (assets/grapher.js): drag to pan, scroll to zoom,
hover to trace, intercepts / vertex / intersections are marked with exact labels.
On the desktop it opens in the browser; on the website it appears next to the console.
If no browser is available, a text graph is printed instead.
"""
import math
import os
import re
import webbrowser

import sympy as sp

from .. import parse as P
from ..errors import MathError, UsageError
from ..fmt import approx, box, mstr, show
from ..paths import asset_path
from ..registry import command
from .algebra import numeric_roots

X, Y = sp.symbols("x y")
_RECIP = {sp.sec: lambda a: 1 / sp.cos(a), sp.csc: lambda a: 1 / sp.sin(a), sp.cot: lambda a: 1 / sp.tan(a)}
_OK_JS = re.compile(r"(?<![\w.])[A-Za-z_][\w.]*")
_ALLOWED_JS = {"x", "y", "Infinity", "NaN", "Math.PI", "Math.E"}


# ══════════════════════════════════════════════════════════════════════
#  SymPy → JavaScript
# ══════════════════════════════════════════════════════════════════════

def to_js(expr, extra=()):
    """JavaScript source for an expression in x (and y, plus slider parameters), or None if it can't be translated safely."""
    e = sp.sympify(expr)
    for f, g in _RECIP.items():
        e = e.replace(f, g)
    try:
        code = sp.jscode(e)
    except Exception:
        return None
    for name in _OK_JS.findall(code):
        if name not in _ALLOWED_JS and name not in extra and not name.startswith("Math."):
            return None
    return code


def _lambdify(expr):
    return sp.lambdify(X, expr, "math")


def _samples(expr, lo, hi, n=3000):
    f = _lambdify(expr)
    out = []
    for i in range(n + 1):
        x = lo + (hi - lo) * i / n
        try:
            y = float(f(x))
            out.append([x, y if math.isfinite(y) else None])
        except Exception:
            out.append([x, None])
    return out


# ══════════════════════════════════════════════════════════════════════
#  key points (intercepts, vertex / extrema, intersections)
# ══════════════════════════════════════════════════════════════════════

def real_roots(expr, lo=-50.0, hi=50.0):
    """[(float, exact-or-None)] real roots: exact when the polynomial factors into degree ≤ 2 pieces."""
    expr = sp.together(sp.simplify(expr))
    num = sp.fraction(expr)[0]
    try:
        if num.is_polynomial(X) and num.has(X):
            facs = sp.factor_list(num)[1]
            if all(sp.degree(f, X) <= 2 for f, _ in facs):
                out = []
                for f, _ in facs:
                    for r in sp.solve(f, X):
                        if r.is_real:
                            out.append((float(sp.N(r)), sp.simplify(r)))
                return sorted(set(out), key=lambda t: t[0])
    except Exception:
        pass
    return [(r, None) for r in numeric_roots(expr, X, lo, hi)]


def _label(x, y, xe=None, ye=None):
    xs = mstr(xe) if xe is not None else approx(x, 5)
    ys = mstr(ye) if ye is not None else approx(y, 5)
    if len(xs) > 22 or len(ys) > 22:
        xs, ys = approx(x, 5), approx(y, 5)
    return f"({xs}, {ys})"


def key_points(fns, lo, hi, limit=12):
    """fns = [(expr, label)] → list of point dicts. Never raises; skips anything it can't compute."""
    pts = []
    seen = set()

    def add(x, y, xe, ye, kind):
        k = (round(x, 6), round(y, 6))
        if k in seen or len(pts) >= limit or not (math.isfinite(x) and math.isfinite(y)):
            return
        seen.add(k)
        pts.append({"x": x, "y": y, "label": _label(x, y, xe, ye), "kind": kind})

    for expr, _ in fns:
        try:
            y0 = expr.subs(X, 0)
            if y0.is_real and y0.is_finite:
                add(0.0, float(sp.N(y0)), sp.Integer(0), sp.simplify(y0), "y-intercept")
        except Exception:
            pass
        try:
            for r, re_ in real_roots(expr, lo, hi):
                add(r, 0.0, re_, sp.Integer(0), "x-intercept")
        except Exception:
            pass
        try:
            d1 = sp.diff(expr, X)
            d2 = sp.diff(d1, X)
            quad = expr.is_polynomial(X) and sp.degree(expr, X) == 2
            for r, re_ in real_roots(d1, lo, hi):
                yv = expr.subs(X, re_ if re_ is not None else r)
                s2 = d2.subs(X, re_ if re_ is not None else r)
                kind = "vertex" if quad else ("local min" if s2 > 0 else "local max" if s2 < 0 else "critical point")
                add(r, float(sp.N(yv)), re_, sp.simplify(yv) if re_ is not None else None, kind)
        except Exception:
            pass
    for i in range(len(fns)):
        for j in range(i + 1, len(fns)):
            try:
                diff = sp.simplify(fns[i][0] - fns[j][0])
                if diff == 0:
                    continue
                for r, re_ in real_roots(diff, lo, hi):
                    yv = fns[i][0].subs(X, re_ if re_ is not None else r)
                    add(r, float(sp.N(yv)), re_, sp.simplify(yv) if re_ is not None else None, "intersection")
            except Exception:
                pass
    return pts


# ══════════════════════════════════════════════════════════════════════
#  turning typed items into series
# ══════════════════════════════════════════════════════════════════════

MAX_PARAMS = 4


def _need_vars(e, allowed, text, params=None):
    extra = e.free_symbols - allowed
    if extra and params is not None:
        for sym in sorted(extra, key=str):
            if sym.name not in params:
                if len(params) >= MAX_PARAMS:
                    raise MathError(f"That has too many letters to make sliders for (max {MAX_PARAMS}). Give some of them values first.")
                params[sym.name] = 1
        return
    if extra:
        names = ", ".join(sorted(s.name for s in extra))
        raise MathError(f"I can only graph in x and y, but '{text}' also has {names}. "
                        f"Give {names} a value first (e.g. {sorted(extra, key=str)[0]} = 2).")


def build_series(ctx, items, lo, hi, params=None):
    series, fns = [], []
    params = {} if params is None else params
    for raw in items:
        t = raw.strip()
        if not t:
            continue
        if t in ctx.fn_src:                       # a bare function name:  plot f
            t = f"{t}(x)"
        rel = P.split_relation(t)
        if rel and len(rel[1]) == 1:
            l, r = (ctx.expr(p) for p in rel[0])
            op = {"<=": "<=", ">=": ">=", "<": "<", ">": ">"}.get(rel[1][0])
            if op is None:
                raise MathError("Graphing ≠ isn't supported — graph the equation instead.")
            F = sp.expand(l - r)
            _need_vars(F, {X, Y}, t, params)
            js = to_js(F, tuple(params))
            if js is None:
                raise MathError(f"I can't draw '{t}' as an inequality.")
            series.append({"type": "rel", "js": js, "op": op, "label": mstr(sp.Rel(l, r, {"<=": "<=", ">=": ">=", "<": "<", ">": ">"}[op]))})
            continue
        eq = P.split_equation(t)
        if eq:
            ltxt, rtxt = eq[0].strip(), eq[1].strip()
            l, r = ctx.expr(ltxt), ctx.expr(rtxt)
            F = sp.expand(l - r)
            _need_vars(F, {X, Y}, t, params)
            if l == Y and not r.has(Y):
                _add_fn(series, fns, r, lo, hi, params)
            elif r == Y and not l.has(Y):
                _add_fn(series, fns, l, lo, hi, params)
            elif F.is_polynomial(Y) and sp.degree(F, Y) == 1 and not sp.Poly(F, Y).LC().has(X, Y):
                _add_fn(series, fns, sp.expand(sp.solve(F, Y)[0]), lo, hi, params)      # a line like 3x + 2y = 6
            elif not F.has(Y):
                roots = [v for v in sp.solve(F, X) if v.is_real]
                if not roots:
                    raise MathError(f"'{t}' has no real x-values to draw.")
                for v in roots:
                    series.append({"type": "vline", "x": float(sp.N(v)), "label": f"x = {mstr(v)}"})
            else:
                js = to_js(F, tuple(params))
                if js is None:
                    raise MathError(f"I can't draw '{t}'.")
                series.append({"type": "implicit", "js": js, "label": mstr(sp.Eq(l, r, evaluate=False))})
            continue
        e = ctx.expr(t)
        _need_vars(e, {X, Y}, t, params)
        if e.has(Y) and not e.has(X) and e.free_symbols == {Y}:
            raise MathError("Graph y in terms of x, e.g.  plot y = 2x+1  (or use an equation like x^2+y^2=25).")
        if e.has(Y):
            raise MathError("That has both x and y — add an equals sign, e.g.  plot x^2+y^2=25")
        _add_fn(series, fns, e, lo, hi, params)
    return series, fns


def _add_fn(series, fns, e, lo, hi, params=None):
    params = params or {}
    js = to_js(e, tuple(params))
    s = {"type": "fn", "label": "y = " + mstr(e)}
    num = e.subs({sp.Symbol(k): v for k, v in params.items()}) if params else e
    if js is not None:
        s["js"] = js
    else:
        span = max(abs(lo), abs(hi)) * 3
        s["samples"] = _samples(num, -span, span)
    series.append(s)
    fns.append((num, s["label"]))


# ══════════════════════════════════════════════════════════════════════
#  output: browser page, website, or text
# ══════════════════════════════════════════════════════════════════════

def render_html(payload) -> str:
    fig = payload.get("kind") == "figure"
    with open(asset_path("graph_template.html"), encoding="utf-8") as f:
        tpl = f.read()
    with open(asset_path("figure.js" if fig else "grapher.js"), encoding="utf-8") as f:
        js = f.read()
    with open(asset_path("figure.css" if fig else "grapher.css"), encoding="utf-8") as f:
        css = f.read()
    import json
    data = json.dumps(payload).replace("</", "<\\/")
    return (tpl.replace("__TITLE__", payload.get("title", "Graph").replace("<", "&lt;")).replace("__CSS__", css)
            .replace("__JS__", js.replace("</script", "<\\/script")).replace("__DATA__", data)
            .replace("__MOUNT__", "LmathFigure.mount" if fig else "LmathGraph.mount"))


def desktop_sink(data_dir):
    """Graph sink for the desktop app: write data/graph.html and open it. Returns False if that failed."""
    def sink(payload):
        folder = data_dir or os.getcwd()
        path = os.path.join(folder, "figure.html" if payload.get("kind") == "figure" else "graph.html")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(render_html(payload))
        except OSError as err:
            raise MathError(f"I couldn't save the graph page ({err}).")
        try:
            opened = webbrowser.open("file://" + path.replace("\\", "/") if os.name == "nt" else "file://" + path)
        except Exception:
            opened = False
        if opened:
            print(f"  {'Figure editor' if payload.get('kind') == 'figure' else 'Graph'} opened in your browser.   (saved as {path})")
        return bool(opened)
    return sink


def ascii_plot(fns, lo, hi, width=76, height=22, ymin=None, ymax=None):
    marks = "*#@+ox&"
    xs = [lo + (hi - lo) * c / (width - 1) for c in range(width)]
    cols = []
    for expr, _ in fns:
        f = _lambdify(expr)
        col = []
        for x in xs:
            try:
                y = float(f(x))
                col.append(y if math.isfinite(y) else None)
            except Exception:
                col.append(None)
        cols.append(col)
    vals = sorted(y for c in cols for y in c if y is not None)
    if not vals:
        return ["(nothing to draw in that range)"]
    if ymin is None or ymax is None:
        a, b = vals[int(len(vals) * 0.03)], vals[int(len(vals) * 0.97)]
        if b - a < 1e-9:
            a, b = a - 1, b + 1
        pad = (b - a) * 0.1
        ymin, ymax = a - pad, b + pad
    grid = [[" "] * width for _ in range(height)]
    ry = lambda y: int(round((ymax - y) / (ymax - ymin) * (height - 1)))
    if ymin <= 0 <= ymax:
        for c in range(width):
            grid[ry(0)][c] = "─"
    if lo <= 0 <= hi:
        cc = int(round((0 - lo) / (hi - lo) * (width - 1)))
        for r in range(height):
            grid[r][cc] = "┼" if grid[r][cc] == "─" else "│"
    for k, col in enumerate(cols):
        prev = None
        for c, y in enumerate(col):
            if y is None or not (ymin <= y <= ymax):
                prev = None
                continue
            r = ry(y)
            grid[r][c] = marks[k % len(marks)]
            if prev is not None and abs(r - prev) > 1 and abs(r - prev) < height // 2:
                for rr in range(min(r, prev) + 1, max(r, prev)):
                    if grid[rr][c] == " ":
                        grid[rr][c] = marks[k % len(marks)]
            prev = r
    out = []
    for r, row in enumerate(grid):
        label = f"{ymax - (ymax - ymin) * r / (height - 1):8.3g} " if r % 4 == 0 else " " * 9
        out.append(label + "".join(row))
    out.append(" " * 9 + f"{lo:<8.3g}" + " " * (width - 16) + f"{hi:>8.3g}")
    for k, (_, lab) in enumerate(fns):
        out.append(f"   {marks[k % len(marks)]}  {lab}")
    return out


# ══════════════════════════════════════════════════════════════════════
#  commands
# ══════════════════════════════════════════════════════════════════════

def _window(rest):
    lo, hi, ylo, yhi = None, None, None, None
    m = re.search(r"\bx\s+from\s+(\S+)\s+to\s+(\S+)", rest)
    if m:
        lo, hi = m.group(1), m.group(2)
        rest = rest[:m.start()] + rest[m.end():]
    m = re.search(r"\by\s+from\s+(\S+)\s+to\s+(\S+)", rest)
    if m:
        ylo, yhi = m.group(1), m.group(2)
        rest = rest[:m.start()] + rest[m.end():]
    return rest.strip(), lo, hi, ylo, yhi


_OVERLAYS = (
    ("tangent", re.compile(r"\btangent\s+at\s+(\S+)")),
    ("normal", re.compile(r"\bnormal\s+at\s+(\S+)")),
    ("area", re.compile(r"\barea\s+from\s+(\S+)\s+to\s+(\S+)")),
    ("riemann", re.compile(r"\briemann\s+from\s+(\S+)\s+to\s+(\S+)")),
)


def _pull_overlays(text):
    found = []
    for name, rx in _OVERLAYS:
        m = rx.search(text)
        if m:
            found.append((name, m.groups()))
            text = (text[:m.start()] + " " + text[m.end():]).strip()
    return text, found


def _pull_flag(text, word):
    rx = re.compile(rf"(^|\s){word}(?=\s|$)")
    return bool(rx.search(text)), rx.sub(" ", text).strip()


def _num(e):
    return float(sp.N(e))


def _table(ctx, fns, lo, hi, step):
    xs = []
    step = sp.nsimplify(step, rational=True)
    x = sp.nsimplify(lo, rational=True)
    while x <= sp.nsimplify(hi, rational=True) and len(xs) < 41:
        xs.append(x)
        x += step
    cols = []
    for e, label in fns:
        vals = []
        for xv in xs:
            try:
                y = sp.simplify(e.subs(X, xv))
                vals.append("undefined" if (y.has(sp.zoo, sp.nan) or not (y.is_real or y.is_real is None)) else
                            (mstr(y) + (f" ≈ {approx(y, 4)}" if is_exact_irr(y) else "")))
            except Exception:
                vals.append("undefined")
        cols.append({"label": label, "vals": vals})
    return {"x": [mstr(xv) for xv in xs], "cols": cols}


def is_exact_irr(y):
    from ..fmt import is_exact_irrational
    try:
        return is_exact_irrational(y)
    except Exception:
        return False


def _apply_overlays(ctx, overlays, series, fns, params, payload, lo, hi):
    notes = []
    if not overlays:
        return notes
    if not fns:
        raise MathError("Tangent lines, area and Riemann sums need a function y = f(x) to work on.")
    e, label = fns[0]
    base = series[[i for i, t in enumerate(series) if t["type"] == "fn"][0]]
    for name, args in overlays:
        if name in ("tangent", "normal"):
            a = ctx.number(args[0], "point")
            y0 = sp.simplify(e.subs(X, a))
            m = sp.simplify(sp.diff(e, X).subs(X, a))
            if m.has(sp.zoo, sp.nan, sp.oo) or y0.has(sp.zoo, sp.nan):
                raise MathError(f"f isn't differentiable at x = {mstr(a)}, so there's no tangent line there.")
            if name == "tangent":
                line = sp.expand(m * (X - a) + y0)
                lab = f"tangent at x = {mstr(a)}:  y = {mstr(line)}"
                notes.append(f"Tangent at x = {mstr(a)}:  slope f'({mstr(a)}) = {mstr(m)},  point ({mstr(a)}, {mstr(y0)}),  y = {mstr(line)}")
                series.append({"type": "fn", "js": to_js(line), "label": lab, "dash": True})
            else:
                if m == 0:
                    series.append({"type": "vline", "x": _num(a), "label": f"normal at x = {mstr(a)}:  x = {mstr(a)}", "dash": True})
                    notes.append(f"Normal at x = {mstr(a)}:  the tangent is horizontal, so the normal is the vertical line x = {mstr(a)}")
                else:
                    line = sp.expand(-1 / m * (X - a) + y0)
                    series.append({"type": "fn", "js": to_js(line), "label": f"normal at x = {mstr(a)}:  y = {mstr(line)}", "dash": True})
                    notes.append(f"Normal at x = {mstr(a)}:  slope −1/f'({mstr(a)}) = {mstr(-1 / m)},  y = {mstr(line)}")
            series.append({"type": "points", "pts": [[_num(a), _num(y0)]], "label": f"({mstr(a)}, {mstr(y0)})"})
            if not any(abs(q["x"] - _num(a)) < 1e-9 and abs(q["y"] - _num(y0)) < 1e-9 for q in payload["points"]):
                payload["points"].append({"x": _num(a), "y": _num(y0), "label": f"({mstr(a)}, {mstr(y0)})", "kind": "point of tangency"})
        elif name == "area":
            a, b = ctx.number(args[0], "start"), ctx.number(args[1], "end")
            if a >= b:
                raise MathError("The area goes from a smaller x to a bigger x.")
            total = sp.integrate(e, (X, a, b))
            txt = show(total) if not total.has(sp.Integral) else "(no exact form)"
            series.append({"type": "area", "js": base.get("js"), "samples": base.get("samples"), "a": _num(a), "b": _num(b),
                           "label": f"area from {mstr(a)} to {mstr(b)} = {txt}"})
            notes.append(f"Signed area under the curve from x = {mstr(a)} to {mstr(b)}:  ∫ = {txt}")
        else:
            a, b = ctx.number(args[0], "start"), ctx.number(args[1], "end")
            if a >= b:
                raise MathError("The sum goes from a smaller x to a bigger x.")
            n, method = payload.pop("_n", 8), payload.pop("_method", "mid")
            h = (b - a) / n
            if method.startswith("t"):
                xs = [a + i * h for i in range(n + 1)]
                total = h / 2 * (e.subs(X, xs[0]) + 2 * sum(e.subs(X, t) for t in xs[1:-1]) + e.subs(X, xs[-1]))
            else:
                off = 0 if method.startswith("l") else 1 if method.startswith("r") else sp.Rational(1, 2)
                total = h * sum(e.subs(X, a + (i + off) * h) for i in range(n))
            total = sp.simplify(total)
            nm = {"l": "Left", "r": "Right", "m": "Midpoint", "t": "Trapezoid"}[method[0]]
            series.append({"type": "riemann", "js": base.get("js"), "samples": base.get("samples"), "a": _num(a), "b": _num(b), "n": n,
                           "method": method[0], "label": f"{nm} sum, n = {n}: {approx(total, 5)}"})
            exact = sp.integrate(e, (X, a, b))
            notes.append(f"{nm} sum with n = {n}:  {show(total)}" + ("" if exact.has(sp.Integral) else f"   (exact integral = {show(exact)})"))
    return notes


@command("plot", "Functions & Graphs", "plot <f, g, …> [x from a to b] [y from c to d] [with a=2] [tangent at 1] [area from 0 to 2] [riemann from 0 to 2 n=8] [table] [ascii]",
         "Graph functions, equations (even circles), and inequalities — interactive, with intercepts, vertex and intersections marked. "
         "Letters you haven't defined become sliders; add tangent lines, shaded area, Riemann rectangles, or a table of values.",
         aliases=("graph", "plotgui", "plot_gui"),
         examples=("plot x^2-4x+3", "plot sin(x), cos(x) x from -2pi to 2pi", "plot x^2+y^2=25", "plot y>2x+1", "plot f, g",
                   "plot 1/x y from -10 to 10", "plot ascii x^3-3x", "plot a*x^2+b*x+c", "plot x^3-3x tangent at 1",
                   "plot x^2 area from 0 to 2", "plot sin(x) riemann from 0 to 3 n=6 method=left", "plot x^2-4 table"))
def plot(ctx, a):
    kw = a.kw("n", "method", "step")
    withm = re.search(r"\bwith\s+(.+)$", a.rest)
    given = {}
    if withm:
        for nm, val in re.findall(r"([A-Za-z_]\w*)\s*=\s*(\S+)", withm.group(1)):
            given[nm] = _num(ctx.number(val, nm))
        a.rest = a.rest[:withm.start()].strip()
    text = a.need("what to graph, e.g. x^2-4x+3")
    ascii_mode, text = _pull_flag(text, "ascii")
    want_table, text = _pull_flag(text, "table")
    text = re.sub(r"(^|\s)(browser|gui)(?=\s|$)", " ", text).strip()
    text, overlays = _pull_overlays(text)
    text, xlo, xhi, ylo, yhi = _window(text)
    lo = float(sp.N(ctx.number(xlo, "x minimum"))) if xlo else -10.0
    hi = float(sp.N(ctx.number(xhi, "x maximum"))) if xhi else 10.0
    if lo >= hi:
        raise MathError("The x-range must go from a smaller number to a bigger one.")
    items = P.split_top(text, ",;")
    if not text or not any(i.strip() for i in items):
        raise UsageError("Tell me what to graph, e.g.  plot x^2-4x+3")
    if len(items) > 8:
        raise MathError("That's a lot of graphs — please plot 8 or fewer at a time.")
    params = {}
    series, fns = build_series(ctx, items, lo, hi, params)
    for nm in given:
        if nm not in params:
            raise MathError(f"'{nm}' isn't a letter in what you're graphing.")
    pvals = {nm: given.get(nm, 1) for nm in params}
    params.update(pvals)
    if params and not ascii_mode:
        # fns hold the expressions at the starting slider values
        fns = [(e.subs({sp.Symbol(k): sp.nsimplify(v) for k, v in pvals.items()}), l) for e, l in fns]
    payload = {"title": ",  ".join(s.get("label", "") for s in series)[:120], "series": series,
               "points": key_points(fns, lo, hi) if len(fns) <= 4 else []}
    if params:
        payload["params"] = [{"name": nm, "value": v, "min": min(-5, -2 * abs(v)), "max": max(5, 2 * abs(v)),
                              "step": 0.1 if max(5, 2 * abs(v)) <= 20 else 1} for nm, v in pvals.items()]
        payload["points_note"] = "Key points are for the starting slider values."
    for nm, ov in overlays:
        if nm == "riemann":
            payload["_n"] = int(ctx.number(kw.get("n", "8"), "n"))
            payload["_method"] = kw.get("method", "mid").lower()
            if not 1 <= payload["_n"] <= 200 or payload["_method"][0] not in "lrmt":
                raise MathError("For Riemann rectangles use n between 1 and 200 and method=left, right, mid or trap.")
    notes = _apply_overlays(ctx, overlays, series, fns, params, payload, lo, hi)
    payload.pop("_n", None), payload.pop("_method", None)
    if want_table:
        if not fns:
            raise MathError("A table of values needs a function y = f(x).")
        t_lo, t_hi = (lo, hi) if (xlo or xhi) else (-5.0, 5.0)
        step = _num(ctx.number(kw.get("step", "1"), "step"))
        if step <= 0:
            raise MathError("The table step must be positive.")
        payload["table"] = _table(ctx, fns, math.ceil(t_lo / step) * step if not (xlo or xhi) else t_lo, t_hi, step)
    if xlo or xhi:
        payload["xmin"], payload["xmax"] = lo, hi
    if ylo and yhi:
        payload["ymin"], payload["ymax"] = (float(sp.N(ctx.number(ylo, "y minimum"))), float(sp.N(ctx.number(yhi, "y maximum"))))
    sink = ctx.graph_sink
    if not ascii_mode and sink is not None:
        if sink(payload) is not False:
            if params:
                print("  Sliders:  " + "   ".join(f"{nm} = {mstr(sp.nsimplify(v))}" for nm, v in pvals.items()) + "   (drag them in the graph)")
            if payload["points"] and not params:
                print("  Marked:  " + "   ".join(p["label"] for p in payload["points"][:6]) + (" …" if len(payload["points"]) > 6 else ""))
            for n_ in notes:
                print("  " + n_)
            return
        print("  (I couldn't open a browser, so here's a text graph instead.)")
    if not fns:
        raise MathError("The text graph only handles y = f(x) curves. Use the browser graph for circles and inequalities.")
    yl, yh = (payload.get("ymin"), payload.get("ymax"))
    for line in ascii_plot(fns, lo, hi, ymin=yl, ymax=yh):
        print(line)
    if payload["points"]:
        print("  Marked:  " + "   ".join(p["label"] for p in payload["points"][:6]))
    for n_ in notes:
        print("  " + n_)


def _round_coeffs(e, digits=4):
    return e.xreplace({n: sp.Float(round(float(n), digits), 6) for n in e.atoms(sp.Float)})


def fit_model(model, xs, ys):
    """(expression in x, name) of the least-squares model through the data. Raises MathError when the data can't suit the model."""
    n = len(xs)
    fx = [float(sp.N(v)) for v in xs]
    fy = [float(sp.N(v)) for v in ys]

    def poly(deg):
        if n <= deg:
            raise MathError(f"A {'quadratic' if deg == 2 else 'cubic'} needs at least {deg + 1} points.")
        V = sp.Matrix([[sp.nsimplify(v) ** k for k in range(deg + 1)] for v in xs])
        coeffs = (V.T * V).LUsolve(V.T * sp.Matrix([sp.nsimplify(v) for v in ys]))
        return sum(_round_coeffs(sp.Float(float(c), 6)) * X ** k for k, c in enumerate(coeffs))

    def linfit(u, v):
        m = len(u)
        mu, mv = sum(u) / m, sum(v) / m
        suu = sum((t - mu) ** 2 for t in u)
        if suu == 0:
            raise MathError("All the x-values are the same, so I can't fit that.")
        b = sum((t - mu) * (w - mv) for t, w in zip(u, v)) / suu
        return mv - b * mu, b
    if model == "line":
        c0, c1 = linfit(fx, fy)
        return sp.Float(round(c1, 6), 6) * X + sp.Float(round(c0, 6), 6), "line"
    if model == "quad":
        return poly(2), "quadratic"
    if model == "cubic":
        return poly(3), "cubic"
    if model == "exp":
        if min(fy) <= 0:
            raise MathError("An exponential fit needs every y-value to be positive.")
        c0, c1 = linfit(fx, [math.log(v) for v in fy])
        return sp.Float(round(math.exp(c0), 5), 6) * sp.Float(round(math.exp(c1), 5), 6) ** X, "exponential"
    if model == "power":
        if min(fx) <= 0 or min(fy) <= 0:
            raise MathError("A power fit needs every x and y to be positive.")
        c0, c1 = linfit([math.log(v) for v in fx], [math.log(v) for v in fy])
        return sp.Float(round(math.exp(c0), 5), 6) * X ** sp.Float(round(c1, 5), 6), "power"
    if min(fx) <= 0:
        raise MathError("A logarithmic fit needs every x-value to be positive.")
    c0, c1 = linfit([math.log(v) for v in fx], fy)
    return sp.Float(round(c0, 5), 6) + sp.Float(round(c1, 5), 6) * sp.log(X), "logarithmic"


def r_squared(expr, xs, ys):
    f = sp.lambdify(X, expr, "math")
    fy = [float(sp.N(v)) for v in ys]
    my = sum(fy) / len(fy)
    tot = sum((v - my) ** 2 for v in fy)
    res = sum((v - f(float(sp.N(x)))) ** 2 for x, v in zip(xs, fy))
    return None if tot == 0 else 1 - res / tot


@command("scatter", "Functions & Graphs", "scatter <x values> | <y values> [line|quad|cubic|exp|power|log]",
         "Scatter plot of data, optionally with a best-fit curve (line, quadratic, cubic, exponential, power or log) and its R².",
         examples=("scatter 1 2 3 4 5 | 2 4 5 4 6 line", "scatter 0 1 2 3 4 | 1 2 4 8 16 exp", "scatter 1 2 3 4 5 | 1 4 9 16 25 quad"))
def scatter(ctx, a):
    from .stats import _pair, _reg
    m = re.search(r"\s*\b(line|quad|cubic|exp|power|log)\s*$", a.rest)
    model = m.group(1) if m else None
    if m:
        a.rest = a.rest[:m.start()]
    x, y = _pair(a, ctx)
    series = [{"type": "points", "pts": [[float(sp.N(p)), float(sp.N(q))] for p, q in zip(x, y)], "label": "data"}]
    fns, notes = [], []
    if model == "line":
        mx, my, sxx, syy, sxy = _reg(x, y)
        if sxx != 0:
            mm = sxy / sxx
            b = my - mm * mx
            e = mm * X + b
            _add_fn(series, fns, e, -10, 10)
            notes.append(f"Best-fit line:  y = {mstr(e)}")
            rr = r_squared(e, x, y)
            if rr is not None:
                notes.append(f"R² = {approx(rr, 4)}")
    elif model:
        e, nm = fit_model(model, x, y)
        _add_fn(series, fns, e, -10, 10)
        notes.append(f"Best-fit {nm}:  y = {mstr(e)}")
        rr = r_squared(e, x, y)
        if rr is not None:
            notes.append(f"R² = {approx(rr, 4)}   (closer to 1 means a better fit)")
    xs = [float(sp.N(p)) for p in x]
    pad = (max(xs) - min(xs)) * 0.15 or 1
    payload = {"title": "Scatter plot", "series": series, "points": [], "xmin": min(xs) - pad, "xmax": max(xs) + pad}
    if ctx.graph_sink is None or ctx.graph_sink(payload) is False:
        raise MathError("I couldn't open a graph window here. Try the desktop app or the website preview.")
    for n in notes:
        print("  " + n)

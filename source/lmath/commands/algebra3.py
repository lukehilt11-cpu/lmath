"""
algebra3.py — more Algebra 2 / Geometry working:

    radical      simplify radicals (show the factoring), combine them, rationalize denominators
    substitute   solve a system by substitution
    ftrans       function transformations:  a·f(b(x − h)) + k  explained piece by piece
    rtri         right triangles: Pythagorean theorem, special triangles, trig ratios

plus the helpers `factor` uses for factoring by grouping and sums/differences of cubes.
"""
import math
import re

import sympy as sp

from .. import parse as P
from ..errors import MathError, UsageError
from ..fmt import approx, box, is_exact_irrational, mstr, show
from ..registry import command
from ..results import value_json
from ..steps import Steps

X = sp.Symbol("x")
SUPER = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


# ══════════════════════════════════════════════════════════════════════
#  factoring helpers (used by `factor`)
# ══════════════════════════════════════════════════════════════════════

def _cube_part(term, v):
    """term = c·vⁿ with c a perfect cube (sign allowed) and 3 | n  →  (cube root piece, sign)."""
    c, rest = term.as_independent(v)
    n = sp.degree(rest, v) if rest.has(v) else 0
    if rest != v ** n or n % 3 != 0 or not c.is_Integer:
        return None
    r, exact = sp.integer_nthroot(abs(int(c)), 3)
    if not exact:
        return None
    return (r * v ** (n // 3)), (1 if c > 0 else -1)


def cubes_steps(s, e, v) -> bool:
    terms = sp.Add.make_args(sp.expand(e))
    if len(terms) != 2:
        return False
    ta, tb = sorted(terms, key=lambda t: -(sp.degree(t, v) if t.has(v) else 0))
    pa, pb = _cube_part(ta, v), _cube_part(tb, v)
    if not pa or not pb or pa[1] != 1:
        return False
    A, B = pa[0], pb[0]
    plus = pb[1] == 1
    A3, B3 = f"({mstr(A)})³", f"({mstr(B)})³"
    sign = "+" if plus else "−"
    s.step(f"Spot the sum/difference of cubes:  A³ {sign} B³", f"{mstr(e)} = {A3} {sign} {B3}")
    s.note(f"A = {mstr(A)},  B = {mstr(B)}")
    form = "(A + B)(A² − AB + B²)" if plus else "(A − B)(A² + AB + B²)"
    s.step(f"Use the formula  A³ {sign} B³ = {form}")
    b_sign = 1 if plus else -1
    first = A + b_sign * B
    second = sp.expand(A ** 2 - b_sign * A * B + B ** 2)
    s.step("Substitute A and B", f"({mstr(first)})({mstr(second)})")
    return True


def _grouping(e, v):
    terms = sorted(sp.Add.make_args(sp.expand(e)), key=lambda t: -(sp.degree(t, v) if t.has(v) else 0))
    if len(terms) != 4:
        return None
    g1, g2 = terms[0] + terms[1], terms[2] + terms[3]
    c1 = sp.gcd(terms[0], terms[1])
    c2 = sp.gcd(terms[2], terms[3])
    if c1 == 0 or c2 == 0:
        return None
    for sgn in (1, -1):
        c2s = sgn * c2
        b1, b2 = sp.expand(g1 / c1), sp.expand(g2 / c2s)
        if sp.expand(b1 - b2) == 0 and b1.has(v):
            return g1, g2, c1, c2s, b1
    return None


def grouping_steps(s, e, v) -> bool:
    found = _grouping(e, v)
    if not found:
        return False
    g1, g2, c1, c2, b = found
    s.step("Four terms — try factoring by grouping.  Group them in pairs",
           f"({mstr(g1)}) + ({mstr(g2)})")
    sign = "+" if c2 > 0 or (c2.is_Mul and c2.args[0] > 0) else "−"
    second = f"{mstr(abs(c2)) if sign == '−' else mstr(c2)}({mstr(b)})"
    s.step("Factor the GCF out of each pair", f"{mstr(c1)}({mstr(b)}) {sign} {second}")
    s.step(f"Both pairs share the binomial ({mstr(b)}), so factor it out",
           f"({mstr(b)})({mstr(sp.expand(c1 + c2))})")
    return True


# ══════════════════════════════════════════════════════════════════════
#  radical — simplify, combine, rationalize
# ══════════════════════════════════════════════════════════════════════

_SQRT = re.compile(r"(?:sqrt\(\s*(\d+)\s*\)|√\(?\s*(\d+)\s*\)?)")


def _sqrt_story(n: int):
    """Lines that show how √n simplifies, or None when it's already simplest."""
    n = int(n)
    fac = sp.factorint(n)
    k = 1
    m = 1
    for p, ex in fac.items():
        k *= p ** (ex // 2)
        m *= p ** (ex % 2)
    if k == 1:
        return None
    sq = k * k
    fac_txt = "·".join(f"{p}{str(ex).translate(SUPER) if ex > 1 else ''}" for p, ex in sorted(fac.items()))
    lines = [f"{n} = {fac_txt}   (largest perfect square factor: {sq})",
             f"√{n} = √({sq}·{m}) = √{sq}·√{m} = {k}√{m}" if m > 1 else f"√{n} = √{sq} = {k}"]
    return lines, k, m


def _split_top_slash(text):
    parts = P.split_top(text, "/")
    return parts


def _rationalize(ctx, num_txt, den_txt, title):
    num, den = ctx.expr(num_txt), ctx.expr(den_txt)
    if not any(p.exp.is_Rational and not p.exp.is_Integer for p in den.atoms(sp.Pow)):
        return False
    with Steps(title, ctx) as s:
        s.step("Start with the fraction", f"({mstr(num)}) / ({mstr(den)})" if num.is_Add else f"{mstr(num)} / ({mstr(den)})")
        terms = sp.Add.make_args(den)
        if len(terms) == 1:
            rad = [p for p in den.atoms(sp.Pow) if p.exp.is_Rational and not p.exp.is_Integer][0]
            mult = rad
            s.step(f"The denominator has a radical, so multiply top and bottom by {mstr(mult)}", f"({mstr(num * mult)}) / ({mstr(sp.expand(den * mult))})" if (num * mult).is_Add else f"{mstr(sp.expand(num * mult))} / {mstr(sp.expand(den * mult))}")
        else:
            conj = sp.Add(*[(-t if any(p.exp.is_Rational and not p.exp.is_Integer for p in t.atoms(sp.Pow)) else t) for t in terms])
            s.step(f"Multiply top and bottom by the conjugate  {mstr(conj)}", f"({mstr(num)})({mstr(conj)}) / (({mstr(den)})({mstr(conj)}))")
            s.step("Bottom: (a + b)(a − b) = a² − b², so the radical disappears",
                   f"{mstr(sp.expand(den * conj))}")
            s.step("Multiply out the top", f"{mstr(sp.expand(num * conj))}")
        result = sp.simplify(num / den)
        result = sp.radsimp(num / den)
        s.step("Simplify", mstr(result))
        s.result(mstr(result) + (f"  ≈ {approx(result)}" if result.is_real and is_exact_irrational(result) else ""))
        ctx.set_ans(result)
        ctx.emit(value=value_json(result))
    return True


@command("radical", "Algebra", "radical <expression with square roots>",
         "Simplify radicals (see the perfect-square factoring), combine like radicals, and rationalize denominators.",
         aliases=("rationalize", "radicals"),
         examples=("radical sqrt(72)", "radical 2sqrt(18)+sqrt(8)", "radical sqrt(18x^3)", "radical 1/sqrt(3)", "radical 3/(2+sqrt(5))"))
def radical(ctx, a):
    text = a.need("radical expression, e.g. sqrt(72)")
    parts = _split_top_slash(text)
    if len(parts) == 2 and _rationalize(ctx, parts[0], parts[1], f"Rationalize: {text}"):
        return
    e = ctx.expr(text)
    if not any(p.exp.is_Rational and not p.exp.is_Integer for p in e.atoms(sp.Pow)) and not e.has(sp.sqrt):
        raise MathError("I don't see a radical in that. Try something like  radical sqrt(72)  or  radical 2sqrt(18)+sqrt(8).")
    from .algebra import tidy_radicals
    result = tidy_radicals(e) if e.free_symbols else e
    with Steps(f"Simplify: {text}", ctx) as s:
        stories = []
        for m in _SQRT.finditer(text):
            n = int(m.group(1) or m.group(2))
            st = _sqrt_story(n)
            if st:
                stories.append((n, st))
        if stories:
            seen = set()
            for n, (lines, k, mm) in stories:
                if n in seen:
                    continue
                seen.add(n)
                s.step(f"Simplify √{n}: pull out the perfect squares", "\n".join(lines))
            if len(sp.Add.make_args(sp.sympify(e))) > 1 or text.count("sqrt") + text.count("√") > 1:
                s.step("Combine like radicals (same number under the root — add the coefficients)", mstr(result))
        elif e.free_symbols:
            inner = [p for p in e.atoms(sp.Pow) if p.exp.is_Rational and not p.exp.is_Integer]
            s.step("Pull out every perfect square (letters are treated as positive)",
                   "factors that come out are squares:  x² → x,  x⁴ → x²")
            s.step("Write the simplified form", mstr(result))
        else:
            s.step("Evaluate", mstr(result))
        s.result(mstr(result) + (f"  ≈ {approx(result)}" if not result.free_symbols and is_exact_irrational(result) else ""))
        ctx.set_ans(result)
        ctx.emit(value=value_json(result))


# ══════════════════════════════════════════════════════════════════════
#  substitute — systems by substitution
# ══════════════════════════════════════════════════════════════════════

def _isolable(l, r, v):
    d = sp.expand(l - r)
    if not d.is_polynomial(v) or sp.degree(d, v) != 1:
        return None
    c = d.coeff(v, 1)
    return c if c in (1, -1) else (c if c.is_number and c != 0 else None)


@command("substitute", "Algebra", "substitute <eq1> ; <eq2>",
         "Solve a system by substitution: isolate a variable, plug it into the other equation, then back-substitute.",
         aliases=("subst",),
         examples=("substitute y=2x+1 ; 3x+y=11", "substitute x+y=10 ; x-y=2", "substitute y=x^2 ; y=x+2"))
def substitute(ctx, a):
    pieces = [p.strip() for p in P.split_top(a.need("two equations separated by ;").replace(" and ", ";"), ";") if p.strip()]
    if len(pieces) != 2:
        raise UsageError("Give two equations separated by a semicolon, e.g.  substitute y=2x+1 ; 3x+y=11")
    eqs = []
    for p in pieces:
        sides = P.split_equation(p)
        if not sides:
            raise MathError(f"'{p}' isn't an equation (it needs an = sign).")
        eqs.append((ctx.expr(sides[0]), ctx.expr(sides[1])))
    vs = P.free_vars(*[q for pair in eqs for q in pair])
    if len(vs) != 2:
        raise MathError("Substitution needs exactly two unknowns (like x and y).")
    x, y = (vs[0], vs[1]) if vs[0].name < vs[1].name else (vs[0], vs[1])
    title = "Substitution: " + ";  ".join(mstr(sp.Eq(l, r, evaluate=False)) for l, r in eqs)
    # choose the equation and variable that are easiest to isolate
    best = None
    for i, (l, r) in enumerate(eqs):
        for v in (y, x):
            c = _isolable(l, r, v)
            if c is None:
                continue
            score = (0 if (l == v or r == v) else 1 if abs(c) == 1 else 2, i, 0 if v == y else 1)
            if best is None or score < best[0]:
                best = (score, i, v)
    if best is None:
        raise MathError("Neither equation can be solved for a variable in one step — try:  system " + ";".join(pieces))
    _, i, v = best
    other = x if v == y else y
    l, r = eqs[i]
    iso = sp.solve(sp.Eq(l, r), v)[0]
    j = 1 - i
    l2, r2 = eqs[j]
    sub_l, sub_r = l2.subs(v, iso), r2.subs(v, iso)
    with Steps(title, ctx) as s:
        s.step("Write both equations", f"(1)  {mstr(sp.Eq(*eqs[0], evaluate=False))}\n(2)  {mstr(sp.Eq(*eqs[1], evaluate=False))}")
        if not (l == v or r == v):
            s.step(f"Solve equation ({i + 1}) for {v.name}", f"{v.name} = {mstr(iso)}")
        else:
            s.step(f"Equation ({i + 1}) already has {v.name} alone", f"{v.name} = {mstr(iso)}")
        s.step(f"Substitute that expression for {v.name} into equation ({j + 1})",
               mstr(sp.Eq(l2.subs(v, sp.Symbol('(' + mstr(iso) + ')')) if iso.is_Add else sub_l, r2.subs(v, sp.Symbol('(' + mstr(iso) + ')')) if iso.is_Add else sub_r, evaluate=False)))
        poly = sp.expand(sub_l - sub_r)
        from .solvers import solve_polynomial
        if poly.has(other) and sp.degree(poly, other) >= 1:
            s.step(f"Simplify to one equation in {other.name}", f"{mstr(sp.expand(sub_l))} = {mstr(sp.expand(sub_r))}")
            from .solvers import _lead_positive
            roots = solve_polynomial(s, _lead_positive(poly, other), other, f"Solve for {other.name}")
        else:
            s.step("The variable cancels out", f"{mstr(poly)} = 0")
            s.result("Infinitely many solutions (same line)" if poly == 0 else "No solution (parallel lines)")
            return
        pts = []
        for rv in roots:
            val = sp.simplify(iso.subs(other, rv))
            pts.append((rv, val))
        s.step(f"Back-substitute into  {v.name} = {mstr(iso)}  to find {v.name}",
               "\n".join(f"{other.name} = {mstr(rv)}  →  {v.name} = {mstr(val)}" for rv, val in pts))
        s.step("Check in the other equation too",
               "\n".join(f"{mstr(sp.simplify(l.subs({other: rv, v: val})))} = {mstr(sp.simplify(r.subs({other: rv, v: val})))} ✓" if sp.simplify((l - r).subs({other: rv, v: val})) == 0 else "✗ check failed" for rv, val in pts))
        order = sorted(pts, key=lambda t: float(sp.N(t[0])))
        for rv, val in order:
            xv, yv = (val, rv) if other == y else (rv, val)
            s.result(f"{x.name} = {mstr(xv)},   {y.name} = {mstr(yv)}")
        ctx.emit(variables=[x.name, y.name], solutions=[{other.name: value_json(rv), v.name: value_json(val)} for rv, val in order])
        if len(order) == 1:
            rv, val = order[0]
            ctx.set_ans([val, rv] if other == y else [rv, val])


# ══════════════════════════════════════════════════════════════════════
#  ftrans — function transformations
# ══════════════════════════════════════════════════════════════════════

_PARENTS = {
    "x^2": (lambda t: t ** 2, "quadratic"), "x^3": (lambda t: t ** 3, "cubic"), "sqrt(x)": (lambda t: sp.Pow(t, sp.Rational(1, 2), evaluate=False), "square root"),
    "|x|": (lambda t: sp.Abs(t), "absolute value"), "1/x": (lambda t: 1 / t, "reciprocal"), "2^x": (lambda t: 2 ** t, "exponential"),
    "ln(x)": (lambda t: sp.log(t), "logarithm"), "sin(x)": (lambda t: sp.sin(t), "sine"), "cos(x)": (lambda t: sp.cos(t), "cosine"),
    "x": (lambda t: t, "linear"),
}
_KEY_POINTS = {
    "x^2": [(0, 0), (1, 1), (2, 4), (-1, 1)], "x^3": [(0, 0), (1, 1), (-1, -1), (2, 8)], "sqrt(x)": [(0, 0), (1, 1), (4, 2), (9, 3)],
    "|x|": [(0, 0), (1, 1), (-1, 1), (2, 2)], "x": [(0, 0), (1, 1), (2, 2)], "2^x": [(0, 1), (1, 2), (2, 4), (-1, sp.Rational(1, 2))],
    "ln(x)": [(1, 0), (2, sp.log(2)), (sp.E, 1)], "1/x": [(1, 1), (2, sp.Rational(1, 2)), (-1, -1)],
    "sin(x)": [(0, 0), (sp.pi / 2, 1), (sp.pi, 0), (3 * sp.pi / 2, -1)], "cos(x)": [(0, 1), (sp.pi / 2, 0), (sp.pi, -1), (3 * sp.pi / 2, 0)],
}
_FSYM = sp.Function("f")


def _norm_parent(text):
    t = text.strip().replace(" ", "").replace("**", "^").replace("abs(x)", "|x|").replace("√x", "sqrt(x)")
    t = t.replace("f(x)=", "")
    return t


@command("ftrans", "Algebra 1/2 & Pre-Calc", "ftrans <parent> | <a·f(b(x−h))+k>",
         "Explain a function transformation (shifts, stretches, reflections) and track key points of the parent function.",
         aliases=("transformfn", "ftransform"),
         examples=("ftrans x^2 | -2f(x-3)+1", "ftrans sqrt(x) | f(2x)+4", "ftrans abs(x) | 0.5f(x+1)-2", "ftrans x^3 | -f(-x)"))
def ftrans(ctx, a):
    parts = a.parts(";") if ";" in a.rest else a.parts("|")
    if len(parts) != 2:
        raise UsageError("Give the parent function and the transformation, e.g.  ftrans x^2 | -2f(x-3)+1   (write abs(x) for the absolute value parent)")
    pname = _norm_parent(parts[0])
    if pname not in _PARENTS:
        raise MathError("Parent functions I know: " + ",  ".join(_PARENTS) + ".")
    parent, kind = _PARENTS[pname]
    text = re.sub(r"(?<![A-Za-z_])f\s*\(", "F(", parts[1])
    ns = dict(ctx.namespace())
    ns["F"] = _FSYM
    g = P.parse(text, ns)
    apps = list(g.atoms(sp.Function) if hasattr(g, "atoms") else [])
    apps = [t for t in g.atoms(sp.core.function.AppliedUndef) if t.func == _FSYM]
    if len(apps) != 1:
        raise MathError("Write the transformation using f once, like  -2f(x-3)+1  (f stands for the parent function).")
    app = apps[0]
    u = app.args[0]
    T = sp.Dummy("T")
    lin = sp.expand(g.subs(app, T))
    A, K = lin.coeff(T, 1), lin.coeff(T, 0)
    if sp.expand(lin - A * T - K) != 0 or A == 0 or A.has(X) or K.has(X):
        raise MathError("I can only handle  a·f(b(x − h)) + k  where a, b, h, k are numbers.")
    if not u.is_polynomial(X) or sp.degree(u, X) != 1:
        raise MathError("The input of f must be a simple expression like  x − 3  or  2x + 1.")
    Bc = u.coeff(X, 1)
    C = u.coeff(X, 0)
    h = sp.simplify(-C / Bc)
    inner = sp.expand(Bc * (X - h))
    result = A * parent(inner) + K
    if pname not in ("sqrt(x)",):
        result = sp.simplify(result) if pname in ("x", "|x|", "1/x") else result
    with Steps(f"Transform the {kind} function f(x) = {mstr(parent(X))}:   g(x) = {mstr(g).replace('F(', 'f(')}", ctx) as s:
        s.step("Match the pattern  g(x) = a·f(b(x − h)) + k", f"a = {mstr(A)},  b = {mstr(Bc)},  h = {mstr(h)},  k = {mstr(K)}")
        if A < 0:
            s.step("a < 0: reflect over the x-axis (flip upside down)")
        if abs(A) != 1:
            s.step(f"|a| = {mstr(abs(A))}: vertical " + ("stretch" if abs(A) > 1 else "compression") + f" by a factor of {mstr(abs(A))}",
                   "every y-value is multiplied by " + mstr(abs(A)))
        if Bc < 0:
            s.step("b < 0: reflect over the y-axis (flip left-right)")
        if abs(Bc) != 1:
            s.step(f"|b| = {mstr(abs(Bc))}: horizontal " + ("compression" if abs(Bc) > 1 else "stretch") + f" by a factor of {mstr(1 / abs(Bc))}",
                   "every x-value is divided by " + mstr(abs(Bc)))
        if h != 0:
            s.step(f"h = {mstr(h)}: shift {'right' if h > 0 else 'left'} {mstr(abs(h))}")
        if K != 0:
            s.step(f"k = {mstr(K)}: shift {'up' if K > 0 else 'down'} {mstr(abs(K))}")
        if A == 1 and Bc == 1 and h == 0 and K == 0:
            s.step("No change — g is the same as f")
        s.step("Write the new function", f"g(x) = {mstr(result)}")
        pts = _KEY_POINTS.get(pname, [])
        if pts:
            rows = []
            for (px, py) in pts:
                nx = sp.simplify(sp.Rational(1) * px / Bc + h) if not isinstance(px, sp.Basic) else sp.simplify(px / Bc + h)
                ny = sp.simplify(A * sp.sympify(py) + K)
                rows.append(f"({mstr(sp.sympify(px))}, {mstr(sp.sympify(py))})  →  ({mstr(nx)}, {mstr(ny)})")
            s.step("Move key points:  (x, y) → (x/b + h,  a·y + k)", "\n".join(rows))
        s.result(f"g(x) = {mstr(result)}")
        ctx.set_ans(result)
        ctx.emit(a=value_json(A), b=value_json(Bc), h=value_json(h), k=value_json(K), value=value_json(result))


# ══════════════════════════════════════════════════════════════════════
#  rtri — right triangles
# ══════════════════════════════════════════════════════════════════════

def _deg(angle_rad):
    d = sp.nsimplify(sp.simplify(angle_rad * 180 / sp.pi))
    return d


def _angle_str(d):
    d = sp.simplify(d)
    if d.is_Rational or d.is_Integer:
        return f"{mstr(d)}°"
    return f"{approx(d, 4)}°"


def _trig_exact(deg):
    deg = sp.nsimplify(deg)
    if deg.is_Rational:
        r = deg * sp.pi / 180
        return sp.sin(r), sp.cos(r), sp.tan(r)
    return None


@command("rtri", "Geometry", "rtri a=<leg> b=<leg> c=<hypotenuse> A=<degrees> B=<degrees>   |   rtri 30-60-90 short=<n>   |   rtri 45-45-90 leg=<n>",
         "Solve a right triangle: Pythagorean theorem, special right triangles, or trig ratios — with working.",
         aliases=("righttri",),
         examples=("rtri a=3 b=4", "rtri a=5 c=13", "rtri a=7 A=35", "rtri c=10 B=40", "rtri 30-60-90 short=4", "rtri 45-45-90 leg=5"))
def rtri(ctx, a):
    rest = a.rest.strip()
    m = re.match(r"^(30-60-90|45-45-90)\b", rest)
    if m:
        return _special_triangle(ctx, m.group(1), a)
    kv = a.kw("a", "b", "c", "A", "B")
    if not kv:
        raise UsageError("Give two things you know, e.g.  rtri a=3 b=4   or   rtri c=10 A=30   (a, b = legs; c = hypotenuse; A is opposite a)")
    vals = {k: ctx.number(v, k) for k, v in kv.items()}
    if len(vals) < 2:
        raise MathError("I need two pieces of information (a right triangle has a 90° angle already).")
    sides = {k: vals[k] for k in "abc" if k in vals}
    angs = {k: vals[k] for k in "AB" if k in vals}
    for k, v in vals.items():
        if v <= 0:
            raise MathError(f"{k} must be positive.")
    for k, v in angs.items():
        if v >= 90:
            raise MathError(f"{k} must be less than 90° in a right triangle.")
    if "c" in sides and any(sides[k] >= sides["c"] for k in "ab" if k in sides):
        raise MathError("The hypotenuse c is the longest side, so it must be bigger than a and b.")
    a_, b_, c_ = sides.get("a"), sides.get("b"), sides.get("c")
    title = "Right triangle: " + ", ".join(f"{k} = {mstr(v)}" + ("°" if k in angs else "") for k, v in vals.items())
    with Steps(title, ctx) as s:
        s.step("Label it: right angle at C, legs a and b, hypotenuse c;  angle A is opposite a, angle B is opposite b")
        if len(sides) == 2:
            if a_ is not None and b_ is not None:
                c_ = sp.sqrt(a_ ** 2 + b_ ** 2)
                s.step("Pythagorean theorem:  a² + b² = c²", f"({mstr(a_)})² + ({mstr(b_)})² = c²   →   c² = {mstr(a_ ** 2 + b_ ** 2)}")
                s.step("Take the square root", f"c = {show(sp.simplify(c_))}")
            elif a_ is not None:
                b_ = sp.sqrt(c_ ** 2 - a_ ** 2)
                s.step("Pythagorean theorem:  a² + b² = c²", f"({mstr(a_)})² + b² = ({mstr(c_)})²   →   b² = {mstr(c_ ** 2 - a_ ** 2)}")
                s.step("Take the square root", f"b = {show(sp.simplify(b_))}")
            else:
                a_ = sp.sqrt(c_ ** 2 - b_ ** 2)
                s.step("Pythagorean theorem:  a² + b² = c²", f"a² + ({mstr(b_)})² = ({mstr(c_)})²   →   a² = {mstr(c_ ** 2 - b_ ** 2)}")
                s.step("Take the square root", f"a = {show(sp.simplify(a_))}")
            a_, b_, c_ = sp.simplify(a_), sp.simplify(b_), sp.simplify(c_)
            nice = True
            Ar = sp.atan(a_ / b_)
            s.step("Find angle A with tan A = opposite/adjacent = a/b", f"tan A = {mstr(sp.simplify(a_ / b_))}   →   A = tan⁻¹({mstr(sp.simplify(a_ / b_))})")
            Ad = _deg(Ar)
            A_deg = Ad if Ad.is_Rational else sp.N(Ar * 180 / sp.pi, 8)
        else:
            known_a = angs.get("A")
            known_b = angs.get("B")
            A_deg = known_a if known_a is not None else 90 - known_b
            B_deg = 90 - A_deg
            if known_a is None:
                s.step("The acute angles add to 90°", f"A = 90° − {mstr(known_b)}° = {mstr(A_deg)}°")
            else:
                s.step("The acute angles add to 90°", f"B = 90° − {mstr(known_a)}° = {mstr(B_deg)}°")
            Ar = A_deg * sp.pi / 180
            nice = A_deg in (30, 45, 60)
            sinA, cosA, tanA = (sp.sin(Ar), sp.cos(Ar), sp.tan(Ar)) if nice else (sp.N(sp.sin(Ar), 12), sp.N(sp.cos(Ar), 12), sp.N(sp.tan(Ar), 12))
            if a_ is not None:
                s.step("opposite = a and the angle is A:  sin A = a/c", f"sin {mstr(A_deg)}° = {mstr(a_)}/c   →   c = {mstr(a_)} / sin {mstr(A_deg)}°")
                c_ = a_ / sinA
                s.step("Solve for c", f"c = {_n(c_)}")
                b_ = a_ / tanA
                s.step("Use tan A = a/b to get b", f"b = {mstr(a_)} / tan {mstr(A_deg)}° = {_n(b_)}")
            elif b_ is not None:
                s.step("adjacent = b and the angle is A:  cos A = b/c", f"cos {mstr(A_deg)}° = {mstr(b_)}/c")
                c_ = b_ / cosA
                a_ = b_ * tanA
                s.step("Solve for c, then use tan A = a/b for a",
                       f"c = {_n(c_)}\n"
                       f"a = {mstr(b_)}·tan {mstr(A_deg)}° = {_n(a_)}")
            else:
                s.step("hypotenuse = c and the angle is A:  sin A = a/c  and  cos A = b/c",
                       f"a = {mstr(c_)}·sin {mstr(A_deg)}°,   b = {mstr(c_)}·cos {mstr(A_deg)}°")
                a_, b_ = c_ * sinA, c_ * cosA
            a_, b_, c_ = ((sp.simplify(t) if nice else sp.sympify(t)) for t in (a_, b_, c_))
        B_deg = 90 - A_deg
        area = sp.simplify(a_ * b_ / 2) if nice else sp.N(a_ * b_ / 2, 8)
        perim = sp.simplify(a_ + b_ + c_) if nice else sp.N(a_ + b_ + c_, 8)
        s.result(f"a = {_n(a_)},   b = {_n(b_)},   c = {_n(c_)}")
        s.result(f"A = {_angle_str(A_deg)},   B = {_angle_str(B_deg)},   C = 90°")
        s.result(f"Area = ½ab = {_n(area)},   Perimeter = {_n(perim)}")
        ctx.emit(a=value_json(a_), b=value_json(b_), c=value_json(c_), A=value_json(sp.sympify(A_deg)), B=value_json(sp.sympify(B_deg)),
                 area=value_json(area), perimeter=value_json(perim))


def _n(e):
    e = sp.sympify(e)
    return show(e) if not (e.is_Float or e.has(sp.Float)) else approx(e, 5)


def _special_triangle(ctx, kind, a):
    a.rest = a.rest[len(kind):].strip()
    kv = a.kw("short", "long", "hyp", "leg")
    if len(kv) != 1:
        raise UsageError(f"Give one side, e.g.  rtri {kind} " + ("short=4" if kind == "30-60-90" else "leg=5"))
    (name, text), = kv.items()
    val = ctx.number(text, name)
    if val <= 0:
        raise MathError("The side must be positive.")
    with Steps(f"{kind} triangle, {name} = {mstr(val)}", ctx) as s:
        if kind == "30-60-90":
            s.step("Special right triangle ratios", "short leg : long leg : hypotenuse  =  x : x√3 : 2x")
            if name == "short":
                x = val
            elif name == "long":
                x = val / sp.sqrt(3)
                s.step("The long leg is x√3, so divide by √3", f"x = {mstr(val)}/√3 = {show(sp.simplify(x))}")
            elif name == "hyp":
                x = val / 2
                s.step("The hypotenuse is 2x, so divide by 2", f"x = {mstr(x)}")
            else:
                raise MathError("For 30-60-90 use short=, long= or hyp=.")
            short, long_, hyp = x, sp.simplify(x * sp.sqrt(3)), 2 * x
            s.step("Fill in all three sides", f"short leg = {_n(short)}\nlong leg = {_n(long_)}\nhypotenuse = {_n(hyp)}")
            s.result(f"short leg = {_n(short)},   long leg = {_n(long_)},   hypotenuse = {_n(hyp)}")
            s.result("Angles: 30° opposite the short leg, 60° opposite the long leg, 90°")
            area = sp.simplify(short * long_ / 2)
        else:
            s.step("Special right triangle ratios", "leg : leg : hypotenuse  =  x : x : x√2")
            if name == "leg":
                x = val
            elif name == "hyp":
                x = val / sp.sqrt(2)
                s.step("The hypotenuse is x√2, so divide by √2", f"x = {mstr(val)}/√2 = {show(sp.simplify(x))}")
            else:
                raise MathError("For 45-45-90 use leg= or hyp=.")
            hyp = sp.simplify(x * sp.sqrt(2))
            s.step("Fill in all three sides", f"leg = {_n(sp.simplify(x))}\nleg = {_n(sp.simplify(x))}\nhypotenuse = {_n(hyp)}")
            s.result(f"legs = {_n(sp.simplify(x))},   hypotenuse = {_n(hyp)}")
            s.result("Angles: 45°, 45°, 90°")
            area = sp.simplify(x * x / 2)
        s.result(f"Area = {_n(area)}")
        ctx.emit(area=value_json(area))

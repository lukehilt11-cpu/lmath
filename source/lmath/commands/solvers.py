"""
solvers.py — step-by-step methods that `solve` hands off to.

    rational equations   LCD → clear fractions → solve → throw out extraneous roots
    radical equations    isolate → raise to a power → solve → check every answer
    exponential / log    same base, or take logs; combine logs; check the domain
    trig equations       isolate → reference angle → quadrants → all solutions in [0, 2π)

Every function returns True when it handled the equation (and printed a box),
or False when the equation isn't of its kind, so `solve` can fall back to the
general method. They never print half an answer.
"""
import math

import sympy as sp

from ..fmt import approx, box, is_exact_irrational, mstr, show
from ..steps import Steps

TWO_PI = 2 * sp.pi


# ══════════════════════════════════════════════════════════════════════
#  shared bits
# ══════════════════════════════════════════════════════════════════════

def pretty_logs(e):
    """Show log(x)/ln(10) as log(x), so base-10 logs read the way students write them."""
    e = sp.sympify(e)
    ten_inv = 1 / sp.log(10)
    LOG = sp.Function("log")

    def cond(x):
        return x.is_Mul and ten_inv in x.args and any(isinstance(a, sp.log) for a in x.args)

    def rep(x):
        return sp.Mul(*[LOG(a.args[0]) if isinstance(a, sp.log) else a for a in x.args if a != ten_inv], evaluate=False)
    try:
        return e.replace(cond, rep)
    except Exception:
        return e


def _eq(l, r):
    return mstr(sp.Eq(pretty_logs(l), pretty_logs(r), evaluate=False))


def _sort(vals):
    def key(a):
        try:
            c = complex(sp.N(a))
            return (abs(c.imag) > 1e-12, c.real, c.imag)
        except Exception:
            return (True, 0, 0)
    return sorted(vals, key=key)


def _lead_positive(poly_expr, v):
    """Multiply by -1 when the leading coefficient is negative (so x² − x − 2 = 0, not −x² + x + 2 = 0)."""
    try:
        if sp.Poly(poly_expr, v).LC() < 0:
            return sp.expand(-poly_expr)
    except Exception:
        pass
    return poly_expr


def solve_polynomial(s, poly_expr, v, what="Solve the resulting equation"):
    """Add steps that solve poly_expr = 0 and return the candidate roots (exact where possible)."""
    p = sp.Poly(poly_expr, v)
    deg = p.degree()
    roots = _sort(sp.solve(poly_expr, v))
    if deg == 0:
        return []
    if deg == 1:
        a, b = p.coeff_monomial(v), p.coeff_monomial(1)
        if a == 1:
            s.step(what + " (linear)", f"{v.name} = {mstr(roots[0])}")
        else:
            s.step(what + " (linear)", f"{mstr(a * v)} = {mstr(-b)}" if b != 0 else f"{mstr(a * v)} = 0")
            s.step(f"Divide both sides by {mstr(a)}", f"{v.name} = {mstr(roots[0])}")
        return roots
    fl = sp.factor(poly_expr)
    if fl.is_Mul or fl.is_Pow:
        from .algebra import ordered_factor_str
        s.step(what + " — factor", f"{ordered_factor_str(poly_expr)} = 0")
        s.step("Set each factor equal to 0 (zero-product property)", "   ".join(f"{v.name} = {mstr(r)}" for r in roots))
    elif deg == 2 and all(c.is_Rational for c in p.all_coeffs()):
        a, b, c = (int(sp.Rational(t) * sp.ilcm(*[sp.Rational(q).q for q in p.all_coeffs()])) for t in p.all_coeffs())
        from .algebra import quad_formula_str
        D = b * b - 4 * a * c
        s.step(what + " — it doesn't factor, so use the quadratic formula",
               f"a = {a}, b = {b}, c = {c}   D = b² − 4ac = {D}")
        s.step("Apply  x = (−b ± √D) / 2a", quad_formula_str(a, b, c, v.name))
    else:
        s.step(what, "   ".join(f"{v.name} = {mstr(r)}" for r in roots))
    return roots


def _value_text(e):
    try:
        return mstr(sp.simplify(e))
    except Exception:
        return mstr(e)


def _fmt_sols(v, sols):
    out = []
    for r in sols:
        t = f"{v.name} = {show(r)}"
        out.append(t)
    return out


def _emit(ctx, v, sols, rejected, note=""):
    from ..results import value_json
    ctx.set_ans(list(sols)) if sols else None
    ctx.emit(variable=v.name, kind="some" if sols else "none", solutions=[value_json(r) for r in sols],
             rejected=[value_json(r) for r in rejected], note=note)


def _finish(ctx, s, v, sols, rejected, note=""):
    if sols:
        joiner = "   or   " if len(sols) <= 3 else ",   "
        s.result(joiner.join(f"{v.name} = {show(r)}" for r in sols))
    else:
        s.result("No solution")
    _emit(ctx, v, sols, rejected, note)


def _check_lines(lhs, rhs, v, cands, ok_fn):
    """[(cand, ok, text)] — substitute each candidate into the ORIGINAL equation."""
    out = []
    for c in cands:
        try:
            l, r = _value_text(lhs.subs(v, c)), _value_text(rhs.subs(v, c))
        except Exception:
            l = r = "?"
        ok = ok_fn(c)
        out.append((c, ok, f"{v.name} = {mstr(c)}:   {l}  vs  {r}   {'✓ works' if ok else '✗ does not work'}"))
    return out


# ══════════════════════════════════════════════════════════════════════
#  rational equations
# ══════════════════════════════════════════════════════════════════════

def _denominators(lhs, rhs, v):
    dens = []
    for side in (lhs, rhs):
        for term in sp.Add.make_args(sp.expand(side)):
            _, d = sp.fraction(sp.together(term))
            if d.has(v):
                dens.append(sp.factor(d))
    return dens


def rational_steps(ctx, lhs, rhs, v, title):
    dens = _denominators(lhs, rhs, v)
    if not dens:
        return False
    for d in dens:
        if not d.is_polynomial(v):
            return False
    bases = {}
    num_lcm = sp.Integer(1)
    for d in dens:
        coeff, facs = sp.factor_list(d)
        num_lcm = sp.ilcm(num_lcm, sp.Rational(coeff).p)
        for base, mult in facs:
            bases[base] = max(bases.get(base, 0), mult)
    for side in (lhs, rhs):
        for term in sp.Add.make_args(sp.expand(side)):
            c, rest = term.as_independent(v)
            num_lcm = sp.ilcm(num_lcm, sp.Rational(c).q) if c.is_Rational else num_lcm
    lcd = num_lcm * sp.Mul(*[b ** m for b, m in bases.items()])
    cleared_l = sp.cancel(sp.together(lhs * lcd))
    cleared_r = sp.cancel(sp.together(rhs * lcd))
    if not (sp.fraction(cleared_l)[1].is_number and sp.fraction(cleared_r)[1].is_number):
        return False
    cleared_l, cleared_r = sp.expand(cleared_l), sp.expand(cleared_r)
    bad = _sort({r for b in bases for r in sp.solve(b, v) if r.is_real})
    with Steps(title, ctx) as s:
        s.step("Start with the equation", _eq(lhs, rhs))
        s.step("Find what v can't be (no denominator may equal 0)".replace("v", v.name),
               ",  ".join(f"{v.name} ≠ {mstr(b)}" for b in bad) if bad else "(no real restrictions)")
        shown = ",  ".join(mstr(d) for d in dens)
        s.step("Find the least common denominator (LCD)", f"denominators: {shown}\nLCD = {mstr(lcd)}")
        s.step("Multiply EVERY term on both sides by the LCD and cancel", _eq(cleared_l, cleared_r))
        poly = sp.expand(cleared_l - cleared_r)
        if poly == 0:
            s.result("All real numbers" + (" except " + ", ".join(f"{v.name} = {mstr(b)}" for b in bad) if bad else ""))
            return True
        if not poly.has(v):
            s.step("The variable cancels, and what's left is false", f"{mstr(poly)} = 0")
            s.result("No solution")
            _emit(ctx, v, [], [])
            return True
        poly = _lead_positive(poly, v)
        if sp.expand(cleared_r) != 0 or poly != sp.expand(cleared_l - cleared_r):
            s.step("Move everything to one side", f"{mstr(poly)} = 0")
        cands = solve_polynomial(s, poly, v)
        good, rejected = [], []
        for c in cands:
            if any(sp.simplify(b.subs(v, c)) == 0 for b in bases):
                rejected.append(c)
            else:
                good.append(c)
        s.step("Check each answer against the restrictions")
        for c in cands:
            if c in rejected:
                s.note(f"{v.name} = {mstr(c)} makes a denominator 0 — extraneous, reject it")
            else:
                s.note(f"{v.name} = {mstr(c)} is allowed ✓")
        _finish(ctx, s, v, good, rejected)
    return True


# ══════════════════════════════════════════════════════════════════════
#  radical equations
# ══════════════════════════════════════════════════════════════════════

def _outer_radicals(expr, v):
    rads = [p for p in expr.atoms(sp.Pow) if p.has(v) and p.exp.is_Rational and not p.exp.is_Integer]
    return [r for r in rads if not any(o is not r and o.has(r) for o in rads)]


def _ordinal(n):
    return {2: "square", 3: "cube", 4: "fourth power", 5: "fifth power"}.get(n, f"{n}th power")


def radical_steps(ctx, lhs, rhs, v, title):
    expr0 = lhs - rhs
    rads = _outer_radicals(expr0, v)
    if not rads or any(r.exp.p != 1 and r.exp.p != -1 for r in rads) or any(r.exp < 0 for r in rads):
        return False
    cur = expr0
    pieces = []                                   # (kind, text) to replay inside the Steps box
    for _ in range(3):
        rads = _outer_radicals(cur, v)
        if not rads:
            break
        R = rads[0]
        t = sp.Dummy("t")
        ct = sp.expand(cur.subs(R, t))
        try:
            P = sp.Poly(ct, t)
        except sp.PolynomialError:
            return False
        if P.degree() != 1 or ct.has(R):
            return False
        A, B = P.coeff_monomial(t), P.coeff_monomial(1)
        iso = sp.expand(-B / A)
        n = int(R.exp.q)
        base = R.base
        pieces.append(("iso", _eq(R, iso), n))
        powered = sp.expand(iso ** n)
        pieces.append(("pow", _eq(base, sp.Pow(iso, n, evaluate=False)) if (iso.is_Add or iso.is_Mul) else _eq(base, powered), n))
        cur = sp.expand(base - powered)
        if _outer_radicals(cur, v):
            pieces.append(("mid", _eq(sp.expand(base), powered), n))
    if _outer_radicals(cur, v):
        return False
    with Steps(title, ctx) as s:
        s.step("Start with the equation", _eq(lhs, rhs))
        for kind, text, n in pieces:
            if kind == "iso":
                if text != _eq(lhs, rhs) and text != _eq(rhs, lhs):
                    s.step("Get the radical alone on one side", text)
            elif kind == "pow":
                s.step(f"Raise both sides to the power {n} (to undo the root) — this can create fake answers",
                       text)
            else:
                s.step("Simplify — a radical is still there, so isolate it again", text)
        poly = _lead_positive(sp.expand(cur), v)
        if not poly.has(v):
            s.step("The variable cancels", f"{mstr(poly)} = 0")
            s.result("No solution" if poly != 0 else "All real numbers in the domain")
            _emit(ctx, v, [], [])
            return True
        if not (sp.degree(poly, v) == 1 and sp.Poly(poly, v).LC() == 1):
            s.step("Move everything to one side", f"{mstr(poly)} = 0")
        cands = solve_polynomial(s, poly, v)
        from .algebra import _holds
        s.step("CHECK every answer in the ORIGINAL equation (squaring can add extraneous ones)")
        good, rejected = [], []
        for c, ok, text in _check_lines(lhs, rhs, v, cands, lambda c: _holds(lhs, rhs, v, c)):
            (good if ok else rejected).append(c)
            s.note(text)
        _finish(ctx, s, v, good, rejected)
    return True


# ══════════════════════════════════════════════════════════════════════
#  exponential and logarithmic equations
# ══════════════════════════════════════════════════════════════════════

def _exp_atoms(expr, v):
    out = []
    for p in expr.atoms(sp.Pow):
        if p.exp.has(v) and not p.base.has(v):
            out.append(p)
    for e in expr.atoms(sp.exp):
        if e.args[0].has(v):
            out.append(e)
    return out


def _base_exp(p):
    if isinstance(p, sp.exp):
        return sp.E, p.args[0]
    return p.base, p.exp


def _common_base(b1, b2):
    """If both are integer powers of one prime (8 and 2), return (prime, m, n) with b1 = c^m, b2 = c^n."""
    try:
        if not (b1.is_Integer and b2.is_Integer and b1 > 1 and b2 > 1):
            return None
        f1, f2 = sp.factorint(int(b1)), sp.factorint(int(b2))
        if len(f1) == 1 and len(f2) == 1 and set(f1) == set(f2):
            p = list(f1)[0]
            return sp.Integer(p), f1[p], f2[p]
    except Exception:
        pass
    return None


def _exp_value_steps(s, base, g, c, v):
    """Solve base**g = c (c > 0) for v, with steps. Returns candidate roots."""
    k = sp.log(c, base) if base != sp.E else sp.log(c)
    k = sp.simplify(k)
    if base != sp.E and k.is_Rational:
        cb = sp.Pow(base, k, evaluate=False) if k.is_Integer else None
        if cb is not None:
            s.step(f"Write {mstr(c)} as a power of {mstr(base)}", f"{mstr(sp.Pow(base, g, evaluate=False))} = {mstr(base)}^{mstr(k)}")
        s.step("Same base on both sides, so the exponents must be equal", _eq(g, k))
        target = k
    else:
        s.step("Can't match the bases, so take the natural log of both sides",
               f"ln({mstr(sp.Pow(base, g, evaluate=False))}) = ln({mstr(c)})")
        if base == sp.E:
            s.step("Use  ln(e^u) = u", _eq(g, sp.log(c)))
            target = sp.log(c)
        else:
            s.step("Use the power rule  ln(bᵘ) = u·ln(b), then divide by ln(" + mstr(base) + ")", _eq(g, sp.log(c) / sp.log(base)))
            target = sp.log(c) / sp.log(base)
    if g == v:
        return [target]
    sol = sp.solve(sp.Eq(g, target), v)
    s.step(f"Solve for {v.name}", "   ".join(f"{v.name} = {mstr(r)}" for r in sol))
    return sol


def _same_exp_sides(lhs, rhs, v):
    """base1^g1 = base2^g2 → (b1, g1, b2, g2) when each side is a single exponential."""
    if not (isinstance(lhs, (sp.Pow, sp.exp)) and isinstance(rhs, (sp.Pow, sp.exp))):
        return None
    if lhs not in _exp_atoms(lhs, v) or rhs not in _exp_atoms(rhs, v):
        return None
    b1, g1 = _base_exp(lhs)
    b2, g2 = _base_exp(rhs)
    return b1, g1, b2, g2


def exp_steps(ctx, lhs, rhs, v, title):
    atoms = _exp_atoms(lhs - rhs, v)
    if not atoms or (lhs - rhs).has(sp.log) or (lhs - rhs).has(sp.sin, sp.cos, sp.tan):
        return False
    both = _same_exp_sides(lhs, rhs, v)
    with Steps(title, ctx) as s:
        s.step("Start with the equation", _eq(lhs, rhs))
        if both:
            b1, g1, b2, g2 = both
            cb = _common_base(b1, b2) if b1 != b2 else (b1, 1, 1)
            if cb is not None:
                c, m, n = cb
                if b1 != b2:
                    s.step(f"Rewrite both sides with the same base {mstr(c)}",
                           f"{mstr(sp.Pow(c, m * g1, evaluate=False))} = {mstr(sp.Pow(c, n * g2, evaluate=False))}")
                s.step("Same base, so set the exponents equal", _eq(sp.expand(m * g1), sp.expand(n * g2)))
                poly = sp.expand(m * g1 - n * g2)
                if not poly.has(v):
                    s.result("All real numbers" if poly == 0 else "No solution")
                    _emit(ctx, v, [], [])
                    return True
                cands = solve_polynomial(s, _lead_positive(poly, v), v)
                _finish(ctx, s, v, cands, [])
                return True
            s.step("Take the log of both sides, then use the power rule",
                   f"({mstr(g1)})·ln({mstr(b1)}) = ({mstr(g2)})·ln({mstr(b2)})")
            sol = sp.solve(sp.Eq(g1 * sp.log(b1), g2 * sp.log(b2)), v)
            s.step(f"Solve for {v.name}", "   ".join(f"{v.name} = {mstr(r)}" for r in sol))
            _finish(ctx, s, v, sol, [])
            return True
        t = sp.Dummy("t")
        P = atoms[0]
        if not all(a == P for a in atoms):
            b0, g0 = _base_exp(P)
            if not all(_base_exp(a)[0] == b0 for a in atoms):
                return False
        expr = sp.expand(lhs - rhs)
        ct = expr.subs({a: t for a in atoms if a == P})
        try:
            Pl = sp.Poly(sp.expand(ct), t)
        except sp.PolynomialError:
            return False
        if Pl.degree() != 1 or ct.has(P):
            return False
        A, B = Pl.coeff_monomial(t), Pl.coeff_monomial(1)
        c = sp.nsimplify(-B / A)
        base, g = _base_exp(P)
        already = (lhs == P and not rhs.has(v)) or (rhs == P and not lhs.has(v))
        if not already:
            s.step("Isolate the exponential part", _eq(P, c))
        if not (c.is_real and c.is_positive):
            s.note("A positive base raised to any power is positive, so this can never equal " + mstr(c) + ".")
            s.result("No solution")
            _emit(ctx, v, [], [])
            return True
        sol = _exp_value_steps(s, base, g, c, v)
        _finish(ctx, s, v, sol, [])
    return True


def _log_atoms(expr, v):
    return [a for a in expr.atoms(sp.log) if a.has(v)]


def log_steps(ctx, lhs, rhs, v, title):
    expr = sp.expand(lhs - rhs)
    atoms = sorted(_log_atoms(expr, v), key=lambda a: str(a.args[0]))
    if not atoms or expr.has(sp.sin, sp.cos, sp.tan) or _exp_atoms(expr, v):
        return False
    ts = {a: sp.Dummy(f"L{i}") for i, a in enumerate(atoms)}
    lin = sp.expand(expr.subs(ts))
    try:
        P = sp.Poly(lin, *ts.values())
    except sp.PolynomialError:
        return False
    if P.total_degree() != 1:
        return False
    coeffs = {a: P.coeff_monomial(ts[a]) for a in atoms}
    const = P.coeff_monomial(1)
    ten = sp.log(10)
    if all(not c.has(sp.log) for c in coeffs.values()):
        base, name, co = sp.E, "ln", coeffs
    else:
        scaled = {a: sp.simplify(c * ten) for a, c in coeffs.items()}
        if any(c.has(sp.log) for c in scaled.values()):
            return False
        base, name, co = sp.Integer(10), "log", scaled
    if not all(c.is_Rational for c in co.values()) or const.has(v):
        return False
    from .algebra import _holds
    with Steps(title, ctx) as s:
        s.step("Start with the equation", _eq(lhs, rhs))
        s.step("Domain: the argument of every log must be positive",
               ",  ".join(f"{mstr(a.args[0])} > 0" for a in atoms))
        def term(a):
            c = co[a]
            lead = "" if c == 1 else ("-" if c == -1 else f"{mstr(c)}·")
            return f"{lead}{name}({mstr(a.args[0])})"
        left = " + ".join(term(a) for a in atoms).replace("+ -", "− ")
        moved = f"{left} = {mstr(pretty_logs(-const))}"
        if const != 0 and moved != _eq(lhs, rhs):
            s.step("Move the constant to the right", moved)
        if len(atoms) > 1 or abs(list(co.values())[0]) != 1:
            combined = sp.Mul(*[a.args[0] ** co[a] for a in atoms])
            rule = "Combine with the product/quotient/power rules" if len(atoms) > 1 else "Use the power rule  n·log(u) = log(uⁿ)"
            s.step(rule, f"{name}({mstr(sp.simplify(combined) if len(atoms) > 1 else combined)}) = {mstr(pretty_logs(-const))}")
        else:
            combined = list(atoms)[0].args[0] ** list(co.values())[0]
        value = -const
        expo = sp.Pow(base, value, evaluate=True) if base != sp.E else sp.exp(value)
        s.step(f"Rewrite in exponential form  ({name} u = c  means  u = {mstr(base)}^c)",
               _eq(sp.simplify(combined), sp.simplify(expo)))
        poly = sp.expand(sp.together(sp.simplify(combined) - expo).as_numer_denom()[0])
        if not poly.has(v):
            return False
        if combined == v:
            cands = _sort(sp.solve(poly, v))
        else:
            cands = solve_polynomial(s, _lead_positive(poly, v), v)
        good, rejected = [], []
        s.step("Check the domain in the ORIGINAL equation")
        for c in cands:
            ok = all(sp.N(a.args[0].subs(v, c)).is_real and sp.N(a.args[0].subs(v, c)) > 0 for a in atoms) and _holds(lhs, rhs, v, c)
            (good if ok else rejected).append(c)
            if ok:
                s.note(f"{v.name} = {mstr(c)}: every log argument is positive ✓")
            else:
                s.note(f"{v.name} = {mstr(c)}: a log argument is ≤ 0 — extraneous, reject it")
        _finish(ctx, s, v, good, rejected)
    return True


# ══════════════════════════════════════════════════════════════════════
#  trig equations
# ══════════════════════════════════════════════════════════════════════

_TRIG = (sp.sin, sp.cos, sp.tan)
_QUADS = {"sin": {(1, 1): "I", (-1, 1): "II"}, }


def _trig_atoms(expr, v):
    return [a for a in expr.atoms(*_TRIG) if a.has(v)]


def _angle_text(a):
    t = mstr(a)
    try:
        d = sp.nsimplify(a * 180 / sp.pi)
        if d.is_Rational and d.q == 1 and d != 0:
            t += f" ({int(d)}°)"
    except Exception:
        pass
    return t


def _ref_angle(fn, c):
    """The reference angle for fn(u) = c  (first-quadrant angle whose |value| matches)."""
    a = abs(c)
    if fn == sp.sin:
        return sp.asin(a)
    if fn == sp.cos:
        return sp.acos(a)
    return sp.atan(a)


def _principal_solutions(fn, c):
    """All u in [0, 2π) with fn(u) = c, as a sorted list with the quadrant story."""
    ref = _ref_angle(fn, c)
    if c == 0:
        pts = {sp.sin: [0, sp.pi], sp.tan: [0, sp.pi], sp.cos: [sp.pi / 2, 3 * sp.pi / 2]}[fn]
        return sp.S.Zero, [sp.sympify(p) for p in pts], "the function is 0 on the axes"
    if fn != sp.tan and abs(c) == 1:
        table = {(sp.sin, 1): sp.pi / 2, (sp.sin, -1): 3 * sp.pi / 2, (sp.cos, 1): sp.S.Zero, (sp.cos, -1): sp.pi}
        return None, [table[(fn, int(c))]], f"{fn.__name__} = {int(c)} happens at exactly one angle on the unit circle (it sits on an axis)"
    pos = c > 0
    if fn == sp.sin:
        quads, pts = ("I", "II") if pos else ("III", "IV"), ([ref, sp.pi - ref] if pos else [sp.pi + ref, TWO_PI - ref])
    elif fn == sp.cos:
        quads, pts = ("I", "IV") if pos else ("II", "III"), ([ref, TWO_PI - ref] if pos else [sp.pi - ref, sp.pi + ref])
    else:
        quads, pts = ("I", "III") if pos else ("II", "IV"), ([ref, sp.pi + ref] if pos else [sp.pi - ref, TWO_PI - ref])
    sign = "positive" if pos else "negative"
    return ref, [sp.nsimplify(sp.simplify(p)) if False else sp.simplify(p) for p in pts], \
        f"{fn.__name__} is {sign} in Quadrants {quads[0]} and {quads[1]}"


def trig_steps(ctx, lhs, rhs, v, title):
    expr = sp.expand(lhs - rhs)
    atoms = _trig_atoms(expr, v)
    if not atoms or expr.has(sp.log, sp.exp) or any(a.func not in _TRIG for a in atoms):
        return False
    inner = {a.args[0] for a in atoms}
    funcs = {a.func for a in atoms}
    if len(inner) != 1 or len(funcs) != 1:
        return False
    u_expr = list(inner)[0]
    fn = list(funcs)[0]
    if not u_expr.is_polynomial(v) or sp.degree(u_expr, v) != 1:
        return False
    T = sp.Dummy("T")
    ct = sp.expand(expr.subs({a: T for a in atoms}))
    try:
        P = sp.Poly(ct, T)
    except sp.PolynomialError:
        return False
    if P.degree() not in (1, 2) or any(c.has(v) for c in P.all_coeffs()):
        return False
    k = u_expr.coeff(v, 1)
    h = u_expr.coeff(v, 0)
    name = fn.__name__
    with Steps(title, ctx) as s:
        s.step("Start with the equation", _eq(lhs, rhs))
        if P.degree() == 2:
            a2, a1, a0 = P.all_coeffs()
            u = sp.Symbol("u")
            s.step(f"This is a quadratic in {name}({mstr(u_expr)}) — let  u = {name}({mstr(u_expr)})",
                   f"{mstr(a2 * u ** 2 + a1 * u + a0)} = 0")
            us = _sort(sp.solve(a2 * u ** 2 + a1 * u + a0, u))
            s.step(f"Solve for u", "   ".join(f"u = {mstr(r)}" for r in us))
            vals = []
            for r in us:
                if r.is_real and (fn == sp.tan or abs(r) <= 1):
                    vals.append(r)
                else:
                    s.note(f"u = {mstr(r)} is impossible ({name} is always between −1 and 1) — reject it")
        else:
            a1, a0 = P.all_coeffs()
            c = sp.nsimplify(-a0 / a1)
            already = (lhs == fn(u_expr) and not rhs.has(v)) or (rhs == fn(u_expr) and not lhs.has(v))
            if not already:
                s.step(f"Isolate {name}({mstr(u_expr)})", _eq(fn(u_expr), c))
            vals = [c]
            if fn != sp.tan and abs(c) > 1:
                s.note(f"{name} is always between −1 and 1, so it can never equal {mstr(c)}.")
                s.result("No solution")
                _emit(ctx, v, [], [])
                return True
        sols = []
        for c in vals:
            ref, pts, story = _principal_solutions(fn, c)
            if c != 0 and ref is not None:
                s.step(f"Reference angle for |{name}| = {mstr(abs(c))}", _angle_text(ref))
            s.step(f"Quadrants: {story}", "angles in [0, 2π):  " + ",  ".join(_angle_text(p) for p in pts))
            sols_u = pts
            for n in range(-2, int(math.ceil(abs(float(k)))) + 2):
                for p in sols_u:
                    x = sp.simplify((p + TWO_PI * n - h) / k)
                    if 0 <= float(sp.N(x)) < float(sp.N(TWO_PI)) - 1e-12:
                        sols.append(x)
        sols = _sort(set(sols))
        if k != 1 or h != 0:
            s.step(f"Solve for {v.name} from  {mstr(u_expr)} = (each angle) + 2πn  and keep {v.name} in [0, 2π)",
                   ",  ".join(f"{v.name} = {_angle_text(x)}" for x in sols))
        s.result(("   or   " if len(sols) <= 3 else ",   ").join(f"{v.name} = {mstr(x)}" for x in sols) if sols else "No solution")
        if sols:
            s.result("These are all the solutions in [0, 2π).  For every solution, add 2πn (n any integer).")
        _emit(ctx, v, sols, [], "solutions in [0, 2π)")
    return True


# ══════════════════════════════════════════════════════════════════════
#  entry point
# ══════════════════════════════════════════════════════════════════════

def try_steps(ctx, lhs, rhs, v, title) -> bool:
    """Called by `solve` after the polynomial and absolute-value cases. True if a step-by-step box was printed."""
    expr = lhs - rhs
    for fn in (trig_steps, log_steps, exp_steps, radical_steps, rational_steps):
        try:
            if fn(ctx, lhs, rhs, v, title):
                return True
        except _Stop:
            return False
        except (sp.PolynomialError, NotImplementedError, TypeError, ValueError, AttributeError, ZeroDivisionError):
            continue
    return False


class _Stop(Exception):
    pass

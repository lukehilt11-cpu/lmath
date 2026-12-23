"""
figure_ideal.py — fit a figure to its givens, and check answers numerically.

The solver reads *structure* (which points are collinear, which ray lies between which) from the drawing. A figure that is not
to scale (angles that don't match the givens) can therefore mislead it, most dangerously when a construction lands almost on an
existing line. `fit` moves the free points, and the slide parameters of points that sit on segments or circles, until the numeric
givens hold exactly (Levenberg–Marquardt, pure Python). `measure` then reads any angle or length off the fitted figure, so
an answer can be checked against it.
"""
import copy
import math
import random

import sympy as sp

from .errors import MathError


def _ang(p, v, q):
    ax, ay, bx, by = p[0] - v[0], p[1] - v[1], q[0] - v[0], q[1] - v[1]
    return math.atan2(abs(ax * by - ay * bx), ax * bx + ay * by)


def _num(text):
    try:
        v = sp.sympify(text)
        return float(v) if v.is_number else None
    except Exception:
        return None


def _vars(fig):
    """(kind, name, index) handles: free point x/y, and the t / deg parameter of constructed points that can slide."""
    out = []
    for n in fig.points:
        d = fig.defs.get(n)
        if d is None:
            out += [("x", n), ("y", n)]
        elif d["type"] == "on":
            out.append(("t", n))
        elif d["type"] == "oncirc":
            out.append(("deg", n))
    return out


def _get(fig, h):
    k, n = h
    if k == "x":
        return fig.points[n][0]
    if k == "y":
        return fig.points[n][1]
    return fig.defs[n]["t"] if k == "t" else fig.defs[n]["deg"]


def _set(fig, h, v):
    k, n = h
    if k == "x":
        fig.points[n] = (v, fig.points[n][1])
    elif k == "y":
        fig.points[n] = (fig.points[n][0], v)
    elif k == "t":
        fig.defs[n]["t"] = v
    else:
        fig.defs[n]["deg"] = v


def _sang(p, v, q):
    """Signed angle from ray v→p to ray v→q (radians, in (−π, π])."""
    ax, ay, bx, by = p[0] - v[0], p[1] - v[1], q[0] - v[0], q[1] - v[1]
    return math.atan2(ax * by - ay * bx, ax * bx + ay * by)


def residuals(fig, ref=None):
    """Residuals (dimensionless; angles in radians, lengths relative to the figure) of every numeric given.
    Angles keep the orientation they have in `ref` (the drawing as typed), so a fit can't swap which ray lies between which."""
    P = fig.points
    R = (ref or fig).points
    xs = [p[0] for p in P.values()]
    ys = [p[1] for p in P.values()]
    size = max(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1e-9)
    out = []

    def seg(s):
        return math.dist(P[s[0]], P[s[1]])

    def ang(s):
        """The angle as a positive number *if its orientation is the one in the drawing* (negative if the fit flips it)."""
        if len(s) == 1:                     # a corner like ∠A: fine when exactly two drawn lines leave that point
            nb = sorted({o[2] if o[1] == s else o[1] for o in fig.objects if o[0] != "circle" and s in (o[1], o[2])})
            if len(nb) != 2 or any(n not in P for n in nb):
                raise KeyError(s)
            s = nb[0] + s + nb[1]
        if len(s) != 3:
            raise KeyError(s)
        sign = 1.0 if _sang(R[s[0]], R[s[1]], R[s[2]]) >= 0 else -1.0
        return sign * _sang(P[s[0]], P[s[1]], P[s[2]])
    for n, p, q in getattr(fig, "collinear", []):
        try:
            a, b, c = P[p], P[q], P[n]
            out.append(((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / (math.dist(a, b) * size + 1e-12))
        except KeyError:
            pass
    for g in fig.all_givens():
        t = g["type"]
        try:
            if t == "measure":
                v = _num(g["value"])
                if v is not None:
                    out.append(ang(g["angle"]) - math.radians(v))
            elif t == "congruent_angles":
                out.append(ang(g["a"]) - ang(g["b"]))
            elif t == "congruent_segments":
                out.append((seg(g["a"]) - seg(g["b"])) / size)
            elif t == "length":
                v = _num(g["value"])
                if v is not None:
                    out.append((seg(g["seg"]) - v) / size) if False else out.append(seg(g["seg"]) - v)
            elif t == "parallel":
                a, b = g["a"], g["b"]
                u = (P[a[1]][0] - P[a[0]][0], P[a[1]][1] - P[a[0]][1])
                w = (P[b[1]][0] - P[b[0]][0], P[b[1]][1] - P[b[0]][1])
                out.append((u[0] * w[1] - u[1] * w[0]) / (math.hypot(*u) * math.hypot(*w) + 1e-12))
            elif t == "perpendicular":
                a, b = g["a"], g["b"]
                u = (P[a[1]][0] - P[a[0]][0], P[a[1]][1] - P[a[0]][1])
                w = (P[b[1]][0] - P[b[0]][0], P[b[1]][1] - P[b[0]][1])
                out.append((u[0] * w[0] + u[1] * w[1]) / (math.hypot(*u) * math.hypot(*w) + 1e-12))
            elif t == "bisects":
                r, a = g["ray"], g["angle"]
                out.append(ang(a[0] + a[1] + r[1]) - ang(r[1] + a[1] + a[2]))
            elif t in ("complementary", "supplementary"):
                out.append(ang(g["a"]) + ang(g["b"]) - math.radians(90 if t == "complementary" else 180))
            elif t == "pair":
                v = _num(g["total"])
                if v is not None:
                    out.append(ang(g["a"]) + ang(g["b"]) - math.radians(v))
            elif t == "equilateral":
                A, B, C = g["tri"]
                out += [(seg(A + B) - seg(B + C)) / size, (seg(B + C) - seg(C + A)) / size]
        except KeyError:
            continue
    return out


def _structure_ok(orig, work):
    """The adjusted figure must keep the drawing's structure: crossings inside their segments, points inside their segments."""
    from .figure import eval_def
    for n, d in work.defs.items():
        if eval_def(work, d, strict=False) is None:
            return False
        o = orig.defs.get(n)
        if d["type"] == "inter" and o is not None:
            if eval_def(orig, o, strict=True) is not None and eval_def(work, d, strict=True) is None:
                return False
        if d["type"] == "on" and o is not None:
            kind = d["obj"][0]
            t0, t1 = o["t"], d["t"]
            if kind == "segment" and (0 <= t0 <= 1) and not (0 <= t1 <= 1):
                return False
    return True


def fit(fig, tol=1e-10, iters=80):
    """A copy of `fig` adjusted so the numeric givens hold, or None when that can't be done (or isn't needed).
    The adjustment is a local search, so when it stalls the figure is restarted from other shapes (only the parts nobody gave
    coordinates for are moved) — the same answer from a better starting point."""
    for mu in (1e-10, 1e-5, 1e-3, 1e-1):
        w = _fit(fig, mu, tol, iters)
        if w is not None and _structure_ok(fig, w):
            return w
    rnd = random.Random(20260101)                       # fixed seed: the same figure gives the same fit every time
    for _ in range(40):
        start = _restart(fig, rnd)
        if start is None:
            return None
        for mu in (1e-10, 1e-6):
            w = _fit(start, mu, tol, iters)
            if w is not None and _structure_ok(fig, w):
                return w
    return None


def _restart(fig, rnd):
    """The figure with its coordinate-free parts (free points nobody typed, positions along lines) shuffled; None if there is nothing to shuffle."""
    start = copy.deepcopy(fig)
    xs = [p[0] for p in fig.points.values()]
    ys = [p[1] for p in fig.points.values()]
    size = max(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1e-9)
    moved = False
    auto = set(getattr(fig, "auto", []) or [])
    for n in list(start.points):
        if n in start.defs or n not in auto:
            continue
        x, y = start.points[n]
        start.points[n] = (x + rnd.uniform(-0.6, 0.6) * size, y + rnd.uniform(-0.6, 0.6) * size)
        moved = True
    for d in start.defs.values():
        if d["type"] == "on" and d["obj"][0] == "segment":
            d["t"] = rnd.uniform(0.15, 0.85)
            moved = True
    if not moved:
        return None
    start.resolve()
    return start


def attached(fig):
    """A copy where free points that sit on a drawn line are tied to it (the part of `fit` that needs no numbers), so a point typed on a
    segment is understood to be on it even when there is nothing to fit."""
    work = copy.deepcopy(fig)
    _attach(work)
    work.resolve()
    return work


def _attach(work):
    """Free points that sit on drawn lines become constructed points (on a segment, or where two lines cross), so adjusting the figure
    keeps them there."""
    from .figure import eval_def
    P = work.points
    xs = [p[0] for p in P.values()]
    ys = [p[1] for p in P.values()]
    size = max(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1e-9)
    tol = 1e-3 * size                           # coordinates typed to a few decimals still count as 'on' the line
    lines = [o for o in work.objects if o[0] != "circle"]
    work.collinear = []                        # collinearities that can't be built in without a circular definition are kept as constraints
    piece = {n: n for n in P}                  # which drawn piece each point belongs to (two figures that merely share a horizontal line don't interact)

    def root(x):
        while piece[x] != x:
            piece[x] = piece[piece[x]]
            x = piece[x]
        return x
    for o in work.objects:
        if o[1] in piece and o[2] in piece:
            piece[root(o[1])] = root(o[2])
    for n in list(P):
        if n in work.defs:
            continue
        hits = []
        for o in lines:
            if n in (o[1], o[2]):
                continue
            a, b = P[o[1]], P[o[2]]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            if not L:
                continue
            u = ((P[n][0] - a[0]) * dx + (P[n][1] - a[1]) * dy) / (L * L)
            d = abs((P[n][0] - a[0]) * dy - (P[n][1] - a[1]) * dx) / L
            if d < tol:
                inside = o[0] == "line" or (o[0] == "ray" and u >= -1e-9) or (o[0] == "segment" and -1e-9 <= u <= 1 + 1e-9)
                if not inside and root(n) != root(o[1]):
                    continue                    # on the extension of a line in some other part of the drawing: coincidence, not structure
                hits.append((o if inside else ["line", o[1], o[2]], u))
        deps = work.depends_on(n)
        blocked = [(o, u) for o, u in hits if o[1] in deps or o[2] in deps]
        hits = [(o, u) for o, u in hits if o[1] not in deps and o[2] not in deps]
        work.collinear += [(n, o[1], o[2]) for o, u in blocked]
        if len(hits) >= 2 and not (hits[0][0][1:] == hits[1][0][1:]):
            (o1, _), (o2, _) = hits[0], hits[1]
            d = {"type": "inter", "o1": list(o1), "o2": list(o2)}
            if eval_def(work, d, strict=False) is not None:
                work.defs[n] = d
        elif hits:
            o, u = hits[0]
            work.defs[n] = {"type": "on", "obj": list(o), "t": u}
            work.collinear += [(n, o2[1], o2[2]) for o2, u2 in hits[1:]]


def _fit(fig, mu_reg, tol=1e-10, iters=80):
    work = copy.deepcopy(fig)
    ref = copy.deepcopy(fig)
    ref.resolve()
    _attach(work)
    work.resolve()
    hs = _vars(work)
    if not hs:
        return None
    x0 = [_get(work, h) for h in hs]
    r = residuals(work, ref)
    if not r:
        return None
    if max(abs(v) for v in r) < 1e-9:
        return work
    xs = [p[0] for p in work.points.values()]
    ys = [p[1] for p in work.points.values()]
    size = max(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1e-9)
    scale = [size if h[0] in ("x", "y") else (1.0 if h[0] == "t" else 360.0) for h in hs]
    lam = 1e-3

    def total(vec):
        for h, v in zip(hs, vec):
            _set(work, h, v)
        work.resolve()
        res = residuals(work, ref)
        reg = [math.sqrt(mu_reg) * (v - v0) / s for v, v0, s in zip(vec, x0, scale)]
        return res + reg

    x = list(x0)
    cur = total(x)
    cost = sum(v * v for v in cur)
    for _ in range(iters):
        m, n = len(cur), len(x)
        J = []
        for j in range(n):
            h = 1e-6 * scale[j]
            xp = list(x)
            xp[j] += h
            rp = total(xp)
            J.append([(a - b) / h for a, b in zip(rp, cur)])
        # normal equations (JᵀJ + λ·diag) δ = −Jᵀ r
        A = [[sum(J[i][k] * J[j][k] for k in range(m)) for j in range(n)] for i in range(n)]
        b = [-sum(J[i][k] * cur[k] for k in range(m)) for i in range(n)]
        improved = False
        for _try in range(12):
            M = [row[:] for row in A]
            for i in range(n):
                M[i][i] += lam * (A[i][i] + 1e-9)
            d = _solve(M, b[:])
            if d is None:
                lam *= 10
                continue
            xn = [xi + di for xi, di in zip(x, d)]
            rn = total(xn)
            cn = sum(v * v for v in rn)
            if cn < cost:
                x, cur, cost = xn, rn, cn
                lam = max(lam / 5, 1e-12)
                improved = True
                break
            lam *= 5
        if not improved or cost < tol:
            break
    total(x)
    res = residuals(work, ref)
    if res and max(abs(v) for v in res) > 1e-6:
        return None
    # no two points may have collapsed together
    names = list(work.points)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if math.dist(work.points[a], work.points[b]) < 1e-6 * size:
                return None
    return work


def _solve(M, b):
    n = len(b)
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        if abs(M[p][i]) < 1e-14:
            return None
        M[i], M[p] = M[p], M[i]
        b[i], b[p] = b[p], b[i]
        for r in range(i + 1, n):
            f = M[r][i] / M[i][i]
            if f:
                for c in range(i, n):
                    M[r][c] -= f * M[i][c]
                b[r] -= f * b[i]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = b[i] - sum(M[i][c] * x[c] for c in range(i + 1, n))
        x[i] = s / M[i][i]
    return x


def measure(fig, what):
    """Degrees of an angle ('ABC') or the length of a segment ('AB') in the figure."""
    P = fig.points
    if len(what) == 3:
        return math.degrees(_ang(P[what[0]], P[what[1]], P[what[2]]))
    return math.dist(P[what[0]], P[what[1]])


def upright(fig):
    """A copy of a coordinate-free figure, turned so its first side lies along the bottom (left to right) with the third corner above.
    It is only ever rotated and moved — mirrored only when that is what it takes to put the third corner on top — so the figure the
    student sees is the one they described. A figure the user gave coordinates for is returned untouched, and so is any figure whose
    constructed points would not come out in the same places after turning (the check below), so this can never distort a figure."""
    free = [n for n in fig.points if n not in fig.defs]
    frame = list(getattr(fig, "frame", []) or [])
    auto = set(getattr(fig, "auto", []) or [])
    if len(frame) < 2 or not free or any(n not in auto for n in free):
        return fig
    P = fig.points
    a, b = frame[0], frame[1]
    if a not in P or b not in P or math.dist(P[a], P[b]) < 1e-9:
        return fig
    ang = math.atan2(P[b][1] - P[a][1], P[b][0] - P[a][0])
    cs, sn = math.cos(-ang), math.sin(-ang)
    ox, oy = P[a]

    def turn(p):
        dx, dy = p[0] - ox, p[1] - oy
        return (dx * cs - dy * sn, dx * sn + dy * cs)
    c = frame[2] if len(frame) > 2 else None
    flip = bool(c in P and turn(P[c])[1] < -1e-9)
    want = {n: (turn(p)[0], -turn(p)[1] if flip else turn(p)[1]) for n, p in P.items()}
    work = copy.deepcopy(fig)
    for n in free:
        work.points[n] = want[n]
    deg = math.degrees(ang)
    for d in work.defs.values():
        t = d["type"]
        if t == "oncirc":
            d["deg"] = -(d["deg"] - deg) if flip else d["deg"] - deg
        elif t == "rot" and flip:
            d["deg"] = -d["deg"]
        elif t == "tan" and flip:
            d["k"] = -float(d.get("k", 1))
    work.resolve()
    size = max(max(math.dist(p, q) for p in want.values() for q in want.values()), 1e-9)
    if any(math.dist(work.points[n], want[n]) > 1e-6 * size for n in want):
        return fig
    return work

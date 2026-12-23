"""place.py — put to-scale coordinates on a figure described without any.

fig.recipe lists how each point was introduced:  ["free", P]  ["on", P, X, Y] (between X and Y)
["past", P, X, Y] (beyond Y, seen from X)  ["meet", P, A, B, C, D]  ["tri", A, B, C].
Points with a rule are exact by construction; the free ones are solved for so every numeric given holds."""
import math
import random
import re

from lmath.errors import MathError

_NUM = re.compile(r"\s*(\d+(?:\.\d+)?)\s*(?:/\s*(\d+(?:\.\d+)?))?\s*$")


def _number(text):
    m = _NUM.match(str(text))
    if m:
        return float(m[1]) / float(m[2] or 1)
    r = re.match(r"\s*(?:(\d+)\s*\*?\s*)?sqrt\((\d+)\)\s*$", str(text))
    return float(r[1] or 1) * math.sqrt(float(r[2])) if r else None


def angle_points(fig, name):
    """'ABC' as is; a lone 'A' means the corner of the first triangle (or the only two segments) there."""
    if len(name) == 3:
        return name
    for rule in fig.recipe:
        if rule[0] == "tri" and name in rule[1:]:
            a, c = [p for p in rule[1:] if p != name]
            return a + name + c
    ends = sorted({q if p == name else p for _, p, q in fig.objects if name in (p, q)})
    if len(ends) == 2:
        return ends[0] + name + ends[1]
    raise MathError(f"∠{name} could mean several angles — name it with three letters, like ∠BAC.")


def measure(P, name):
    a, v, c = (P[n] for n in name)
    u, w = (a[0] - v[0], a[1] - v[1]), (c[0] - v[0], c[1] - v[1])
    return math.degrees(math.atan2(abs(u[0] * w[1] - u[1] * w[0]), u[0] * w[0] + u[1] * w[1]))


def _residuals(fig, P, g):
    t = g["type"]
    ang = lambda n: math.radians(measure(P, angle_points(fig, n)))
    ln = lambda s: math.dist(P[s[0]], P[s[1]])
    vec = lambda s: (P[s[1]][0] - P[s[0]][0], P[s[1]][1] - P[s[0]][1])
    if t == "measure":
        return [ang(g["angle"]) - math.radians(_number(g["value"]))]
    if t == "pair":
        return [ang(g["a"]) + ang(g["b"]) - math.radians(g["total"])]
    if t == "congruent_angles":
        return [ang(g["a"]) - ang(g["b"])]
    if t == "congruent_segments":
        return [(ln(g["a"]) - ln(g["b"])) / 10]
    if t == "length":
        return [(ln(g["seg"]) - _number(g["value"])) / 10]
    if t == "bisects":
        a, v, c = g["angle"]
        return [ang(a + v + g["ray"][1]) - ang(g["ray"][1] + v + c)]
    if t in ("parallel", "perpendicular"):
        (a, b), (c, d) = vec(g["a"]), vec(g["b"])
        top = a * d - b * c if t == "parallel" else a * c + b * d
        return [top / (math.hypot(a, b) * math.hypot(c, d) + 1e-12)]
    return []


def _solve(matrix, rhs):
    n = len(rhs)
    M = [row + [r] for row, r in zip(matrix, rhs)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(M[k][i]))
        M[i], M[p] = M[p], M[i]
        for k in range(i + 1, n):
            f = M[k][i] / M[i][i]
            M[k] = [x - f * y for x, y in zip(M[k], M[i])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def _fit(fig, givens, seed):
    """Coordinates satisfying `givens`, or None. Different seeds give different (equally valid) starting shapes."""
    rules = [r for r in fig.recipe if r[0] != "tri"]
    free = [r[1] for r in rules if r[0] == "free"]
    base, loose = free[:2], free[2:]
    scaled = any(g["type"] == "length" for g in givens)
    size = (1 if scaled else 0) + 2 * len(loose) + sum(r[0] in ("on", "past") for r in rules)

    pen = []                                         # crossings must fall inside both segments

    def build(x):
        it = iter(x)
        pen.clear()
        P = {base[0]: (0.0, 0.0)}
        if len(base) > 1:
            P[base[1]] = (next(it) if scaled else 10.0, 0.0)
        for n in loose:
            P[n] = (next(it), next(it))
        for r in rules:
            kind, name = r[0], r[1]
            if kind in ("on", "past"):
                u = max(-30.0, min(30.0, next(it)))
                a, b = P[r[2]], P[r[3]]
                t = 0.01 + 0.98 / (1 + math.exp(-u)) if kind == "on" else 1.01 + math.exp(u)
                P[name] = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            elif kind == "meet":
                p, q, a, b = (P[n] for n in r[2:])
                d, e = (q[0] - p[0], q[1] - p[1]), (b[0] - a[0], b[1] - a[1])
                den = d[0] * e[1] - d[1] * e[0] or 1e-9
                t = ((a[0] - p[0]) * e[1] - (a[1] - p[1]) * e[0]) / den
                s = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
                pen.extend(max(0.0, 0.02 - v, v - 0.98) for v in (t, s))
                P[name] = (p[0] + t * d[0], p[1] + t * d[1])
        return P

    def res(x):
        P = build(x)
        out = [v for g in givens for v in _residuals(fig, P, g)]
        names = list(P)
        out += pen
        out += [max(0.0, 0.3 - math.dist(P[a], P[b])) for i, a in enumerate(names) for b in names[i + 1:]]
        if loose:                                   # third corner sits above the base, not on it
            out.append(max(0.0, 1.0 - P[loose[0]][1]) / 3)
        return out

    rng = random.Random(seed)
    for attempt in range(40):
        x = [10.0] if scaled else []
        for i, _ in enumerate(loose):
            x += [3.0, 6.0] if (attempt, seed, i) == (0, 0, 0) else [rng.uniform(-3, 13), rng.uniform(1, 14)]
        x += [rng.uniform(-1.5, 1.5) for _ in range(size - len(x))]
        r = res(x)
        err, lam = sum(v * v for v in r), 1e-2
        for _ in range(80):
            if err < 1e-18 or lam > 1e8 or not x:
                break
            J = []
            for i in range(len(x)):
                y = list(x)
                y[i] += 1e-6
                J.append([(b - a) / 1e-6 for a, b in zip(r, res(y))])
            A = [[sum(p * q for p, q in zip(J[i], J[j])) + (lam if i == j else 0) for j in range(len(x))] for i in range(len(x))]
            step = _solve(A, [-sum(p * q for p, q in zip(J[i], r)) for i in range(len(x))])
            y = [a + b for a, b in zip(x, step)]
            s = res(y)
            e = sum(v * v for v in s)
            if e < err:
                x, r, err, lam = y, s, e, lam / 3
            else:
                lam *= 5
        if err < 1e-12:
            return build(x)
    return None


def usable(fig):
    """Letters like 3x+10 can't place points; such figures keep their default shape."""
    return all(g["type"] not in ("measure", "length") or _number(g["value"]) is not None for g in fig.givens)


def place(fig):
    """Move the recipe points to scale. Raises with the conflicting givens if they can't all be true."""
    if not fig.recipe or not usable(fig):
        return
    givens = [g for g in fig.givens if g["type"] not in ("circle", "polygon", "tangent", "shape")]
    P = _fit(fig, givens, 0)
    if P is None:
        from lmath.prover_figure import given_text
        clash = [given_text(g) for i, g in enumerate(givens) if _fit(fig, givens[:i] + givens[i + 1:], 0)]
        raise MathError("Those givens can't all be true in one figure." +
                        (" Check these: " + ";  ".join(clash) + "." if clash else " More than one of them is off."))
    fig.points.update(P)


def fixed_value(fig, name):
    """(value, determined?) of an angle in the placed figure, compared against a second valid shape."""
    name = angle_points(fig, name)
    first = measure(fig.points, name)
    givens = [g for g in fig.givens if g["type"] not in ("circle", "polygon", "tangent", "shape")]
    for seed in (1, 2):
        other = _fit(fig, givens, seed)
        if other and abs(measure(other, name) - first) > 0.01:
            return first, False
    return first, True

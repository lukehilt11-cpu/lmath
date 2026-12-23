"""
figure_construct.py — look for auxiliary constructions.

When the givens are not enough, a teacher adds a point or a segment: join two points, build an equilateral triangle on a side,
mark off a length on a ray, take a midpoint, drop a perpendicular, bisect an angle, draw a parallel. This module tries such
moves automatically. Each candidate is a copy of the (fitted) figure with the construction added; the ordinary synthetic
solver then runs on it, so any proof found is made of the same reasons as any other proof, and the construction is stated
first (with the Ruler/Protractor Postulate where that is what justifies it). An answer is only accepted when it agrees with
the numeric model of the figure.
"""
import copy
import itertools
import math
import time

from . import figure as F
from . import figure_ideal as I
from .errors import MathError


def _covered(fig, a, b, tol):
    pa, pb = fig.points[a], fig.points[b]
    for kind, p, q in fig.objects:
        if kind == "circle":
            continue
        P, Q = fig.points[p], fig.points[q]
        dx, dy = Q[0] - P[0], Q[1] - P[1]
        L = math.hypot(dx, dy)
        if not L:
            continue

        def on(pt):
            wx, wy = pt[0] - P[0], pt[1] - P[1]
            t = (wx * dx + wy * dy) / L
            d = abs(wx * dy - wy * dx) / L
            if d > tol:
                return False
            return True if kind == "line" else (t >= -tol if kind == "ray" else -tol <= t <= L + tol)
        if on(pa) and on(pb):
            return True
    return False


def _size(fig):
    xs = [p[0] for p in fig.points.values()]
    ys = [p[1] for p in fig.points.values()]
    return max(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1e-9)


def _near_point(fig, pos, tol):
    return any(math.dist(pos, q) < tol for q in fig.points.values())


def _on_any_line(fig, pos, tol):
    for kind, p, q in fig.objects:
        if kind == "circle":
            continue
        P, Q = fig.points[p], fig.points[q]
        dx, dy = Q[0] - P[0], Q[1] - P[1]
        L = math.hypot(dx, dy)
        if L and abs((pos[0] - P[0]) * dy - (pos[1] - P[1]) * dx) / L < tol:
            return True
    return False


REL = 2e-5


def _dists(fig):
    names = sorted(fig.points)
    return {(a, b): math.dist(fig.points[a], fig.points[b]) for a, b in itertools.combinations(names, 2)}


def _same(x, y):
    return abs(x - y) <= REL * max(x, y, 1e-12)


def coincidence_score(fig, new_names, definitional, goal_pts=()):
    """How promising a new point looks: equal lengths it creates (beyond what its definition forces), isosceles and equilateral
    triangles it makes, and — most of all — coincidences that involve the points the goal is about."""
    d = _dists(fig)
    segs = list(d.items())
    mine = [(k, v) for k, v in segs if k[0] in new_names or k[1] in new_names]
    classes = 0
    near_goal = 0
    for k, v in mine:
        peers = [k2 for k2, v2 in segs if k2 != k and _same(v, v2)]
        if peers:
            classes += 1 + 0.25 * min(len(peers), 4)
            if goal_pts and any(set(k2) & set(goal_pts) for k2 in peers + [k]):
                near_goal += 1
    iso = 0
    names = sorted(fig.points)
    for a, b in itertools.combinations(names, 2):
        for c in names:
            if c <= b or c in (a, b) or not ({a, b, c} & set(new_names)):
                continue
            s1, s2, s3 = d[tuple(sorted((a, b)))], d[tuple(sorted((b, c)))], d[tuple(sorted((a, c)))]
            eqs = _same(s1, s2) + _same(s2, s3) + _same(s1, s3)
            if eqs >= 3:
                iso += 2
            elif eqs >= 1:
                iso += 1
    return max(classes + iso + 2 * near_goal - definitional, 0)


def _connect_related(f, n):
    """Join the new point to every point whose distance equals some other distance in the figure (those are the ones that matter)."""
    d = _dists(f)
    tol = 1e-4 * _size(f)
    for q in sorted(f.points):
        if q == n or _covered(f, n, q, tol):
            continue
        key = tuple(sorted((n, q)))
        v = d[key]
        if any(k != key and _same(v, v2) for k, v2 in d.items()):
            f.add_object("segment", n, q)


def candidates(fig, goal_pts=()):
    """(description, modify(fig), new point names, definitional-coincidence count). Cheap ones first; the caller ranks them."""
    size = _size(fig)
    tol = 1e-4 * size
    pts = sorted(fig.points)
    segs = [(o[1], o[2]) for o in fig.objects if o[0] != "circle"]
    lines = list(dict.fromkeys(tuple(sorted(s_)) for s_ in segs))
    out = []

    def nm(f):
        return f.next_label()

    # equilateral triangles on a drawn segment
    for (a, b) in dict.fromkeys(tuple(sorted(s_)) for s_ in segs):
        for deg in (60, -60):
            pos = _rot(fig, a, b, deg)
            if _near_point(fig, pos, tol):
                continue

            def mod(f, a=a, b=b, deg=deg):
                n = nm(f)
                f.add_def(n, {"type": "rot", "p": a, "q": b, "deg": deg})
                f.add_object("segment", a, n)
                f.add_object("segment", b, n)
                _connect_related(f, n)
                return n
            out.append((f"equilateral triangle on {a}{b}" + (" (other side)" if deg < 0 else ""), mod, 2, 0))
    # copy a drawn length onto a ray from V through W
    lengths = {}
    for (a, b) in segs:
        lengths.setdefault(round(math.dist(fig.points[a], fig.points[b]), 6), (a, b))
    for v in pts:
        for w in pts:
            if v == w:
                continue
            for (x, y) in lengths.values():
                if {x, y} == {v, w}:
                    continue
                u = _unit(fig, v, w)
                r = math.dist(fig.points[x], fig.points[y])
                pos = (fig.points[v][0] + u[0] * r, fig.points[v][1] + u[1] * r)
                if _near_point(fig, pos, tol):
                    continue

                def mod(f, v=v, w=w, x=x, y=y):
                    n = nm(f)
                    f.add_def(n, {"type": "copy", "v": v, "w": w, "a": x, "b": y})
                    f.add_object("segment", v, n)
                    _connect_related(f, n)
                    return n
                out.append((f"mark a point on ray {v}{w} at the length {x}{y}", mod, 1, 0))
    # a line through a point parallel to a drawn line
    for (a, b) in lines:
        for p in pts:
            if p in (a, b) or (_covered(fig, a, p, tol) and _covered(fig, b, p, tol)):
                continue

            def mod(f, p=p, a=a, b=b):
                n = nm(f)
                f.add_def(n, {"type": "par", "p": p, "a": a, "b": b, "k": 1})
                f.add_object("line", p, n)
                return n
            out.append((f"line through {p} parallel to {a}{b}", mod, 0, 2 + (3 if p in goal_pts else 0)))
    # extend two lines until they meet
    lines = list(dict.fromkeys(tuple(sorted(s_)) for s_ in segs))
    for (a, b), (c, d) in itertools.combinations(lines, 2):
        if len({a, b, c, d}) < 4 and not ({a, b} & {c, d}) is False and len({a, b, c, d}) < 3:
            continue
        P1, Q1, P2, Q2 = fig.points[a], fig.points[b], fig.points[c], fig.points[d]
        den = (Q1[0] - P1[0]) * (Q2[1] - P2[1]) - (Q1[1] - P1[1]) * (Q2[0] - P2[0])
        if abs(den) < 1e-9 * size * size:
            continue
        t = ((P2[0] - P1[0]) * (Q2[1] - P2[1]) - (P2[1] - P1[1]) * (Q2[0] - P2[0])) / den
        pos = (P1[0] + t * (Q1[0] - P1[0]), P1[1] + t * (Q1[1] - P1[1]))
        if _near_point(fig, pos, tol) or abs(den) < 1e-6 * size * size:
            continue

        def mod(f, a=a, b=b, c=c, d=d):
            n = nm(f)
            f.add_object("line", a, b)
            f.add_object("line", c, d)
            f.add_def(n, {"type": "inter", "o1": ["line", a, b], "o2": ["line", c, d]})
            _connect_related(f, n)
            return n
        out.append((f"extend {a}{b} and {c}{d} until they meet", mod, 0, 0))
    # midpoints
    for (a, b) in lines:
        pos = ((fig.points[a][0] + fig.points[b][0]) / 2, (fig.points[a][1] + fig.points[b][1]) / 2)
        if _near_point(fig, pos, tol):
            continue

        def mod(f, a=a, b=b):
            n = nm(f)
            f.add_def(n, {"type": "mid", "a": a, "b": b})
            _connect_related(f, n)
            return n
        out.append((f"midpoint of {a}{b}", mod, 1, 0))
    # feet of perpendiculars
    for (a, b) in lines:
        for p in pts:
            if p in (a, b) or (_covered(fig, a, p, tol) and _covered(fig, b, p, tol)):
                continue
            pos = _foot(fig, p, a, b)
            if _near_point(fig, pos, tol):
                continue

            def mod(f, p=p, a=a, b=b):
                n = nm(f)
                f.add_def(n, {"type": "foot", "p": p, "obj": ["line", a, b]})
                f.add_object("segment", p, n)
                _connect_related(f, n)
                return n
            out.append((f"perpendicular from {p} to {a}{b}", mod, 0, 0))
    # angle bisectors
    for v in pts:
        for a, c in itertools.combinations([q for q in pts if q != v], 2):
            if _covered(fig, a, c, tol) or not _covered(fig, v, a, tol) or not _covered(fig, v, c, tol):
                continue

            def mod(f, v=v, a=a, c=c):
                n = nm(f)
                f.add_def(n, {"type": "bis", "v": v, "a": a, "c": c})
                f.add_object("segment", v, n)
                _connect_related(f, n)
                return n
            out.append((f"bisector of ∠{a}{v}{c}", mod, 0, 0))
    return out


def _unit(fig, v, w):
    d = (fig.points[w][0] - fig.points[v][0], fig.points[w][1] - fig.points[v][1])
    L = math.hypot(*d) or 1.0
    return d[0] / L, d[1] / L


def _rot(fig, a, b, deg):
    p, q = fig.points[a], fig.points[b]
    t = math.radians(deg)
    dx, dy = q[0] - p[0], q[1] - p[1]
    return (p[0] + dx * math.cos(t) - dy * math.sin(t), p[1] + dx * math.sin(t) + dy * math.cos(t))


def _foot(fig, p, a, b):
    P, A, B = fig.points[p], fig.points[a], fig.points[b]
    dx, dy = B[0] - A[0], B[1] - A[1]
    L2 = dx * dx + dy * dy
    u = ((P[0] - A[0]) * dx + (P[1] - A[1]) * dy) / L2 if L2 else 0
    return (A[0] + u * dx, A[1] + u * dy)


def describe(fig, before):
    """The construction as a list of drawing instructions, each one a line a person could draw exactly with compass and straightedge
    (the compass circles themselves are never drawn)."""
    lines = []
    used = set()
    added = [o for o in fig.objects if o[0] != "circle" and frozenset((o[1], o[2])) not in {frozenset((q[1], q[2])) for q in before.objects}]

    def touch(a, b):
        used.add(frozenset((a, b)))
    for n, d in fig.defs.items():
        if n in before.points:
            continue
        t = d["type"]
        if t == "rot":
            lines.append(f"Draw {d['p']}{n} and {d['q']}{n} so that △{d['p']}{d['q']}{n} is equilateral.")
            touch(d["p"], n)
            touch(d["q"], n)
        elif t == "copy":
            lines.append(f"Draw segment {d['v']}{n} along ray {d['v']}{d['w']} with {d['v']}{n} = {d['a']}{d['b']}.")
            touch(d["v"], n)
        elif t == "mid":
            far = next((o for o in added if n in (o[1], o[2])), None)
            if far is not None:
                other = far[2] if far[1] == n else far[1]
                lines.append(f"Draw segment {n}{other} to {n}, the midpoint of {d['a']}{d['b']}.")
                touch(n, other)
            else:
                lines.append(f"Take {n}, the midpoint of {d['a']}{d['b']}.")
        elif t == "foot":
            lines.append(f"Draw segment {d['p']}{n} perpendicular to line {d['obj'][1]}{d['obj'][2]}, meeting it at {n}.")
            touch(d["p"], n)
        elif t == "bis":
            lines.append(f"Draw ray {d['v']}{n} bisecting ∠{d['a']}{d['v']}{d['c']}.")
            touch(d["v"], n)
        elif t == "par":
            lines.append(f"Draw line {d['p']}{n} through {d['p']} parallel to line {d['a']}{d['b']}.")
            touch(d["p"], n)
        elif t == "inter":
            a1, a2 = d["o1"], d["o2"]
            lines.append(f"Extend line {a1[1]}{a1[2]} and line {a2[1]}{a2[2]} until they meet at {n}.")
            touch(a1[1], a1[2])
            touch(a2[1], a2[2])
    for o in added:
        if frozenset((o[1], o[2])) in used:
            continue
        lines.append(f"Draw {'line' if o[0] == 'line' else 'segment'} {o[1]}{o[2]}.")
    return lines


def _hull(points):
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _inside(hull, pos, tol):
    if len(hull) < 3:
        return True
    for a, b in zip(hull, hull[1:] + hull[:1]):
        if (b[0] - a[0]) * (pos[1] - a[1]) - (b[1] - a[1]) * (pos[0] - a[0]) < -tol * math.dist(a, b):
            return False
    return True


def search(fig, check, goal_pts=(), budget_s=75.0, per_candidate_s=10.0, depth=4, beam=3, per_level=8, log=None):
    """Look for constructions after which `check(fig, deadline)` -> (ok, payload) succeeds. Returns up to three candidate solutions, best first.

    Constructions whose new points stay inside the original figure are tried first (a teacher draws inside the triangle); only if
    none works are points outside allowed. Among the solutions found at the first level where one exists, the simplest wins:
    fewest new points, then fewest new segments. Returns (fig2, payload) or None."""
    t_start = time.monotonic()
    hull = _hull([tuple(p) for p in fig.points.values()])
    size = _size(fig)
    for inside_only, share in ((True, 0.65), (False, 0.35)):
        r = _search(fig, check, goal_pts, t_start + budget_s * (share if inside_only else 1.0) if inside_only else t_start + budget_s,
                    per_candidate_s, depth, beam, per_level, log, hull if inside_only else None, size)
        if r is not None:
            return r
    return None


def _search(fig, check, goal_pts, t_end, per_candidate_s, depth, beam, per_level, log, hull, size):
    frontier = [(fig, 0)]
    seen = set()

    def evaluate(f):
        deadline = time.monotonic() + min(per_candidate_s, max(t_end - time.monotonic(), 0.5))
        F.set_deadline(deadline)
        try:
            return check(f, deadline)
        except (F.Timeout, MathError, TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError):
            return False, None
        finally:
            F.set_deadline(None)
    for level in range(depth):
        scored = []
        for base, _ in frontier:
            for desc, mod, definitional, bonus in candidates(base, goal_pts):
                f = copy.deepcopy(base)
                try:
                    n = mod(f)
                    f.resolve()
                except (MathError, TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError):
                    continue
                if hull is not None and not desc.startswith("line through") and not _inside(hull, f.points[n], 1e-6 * size):
                    continue
                key = (tuple(sorted(f.points)), tuple(sorted((o[0], o[1], o[2]) for o in f.objects)),
                       tuple(sorted((k, repr(sorted(v.items()))) for k, v in f.defs.items())))
                if key in seen:
                    continue
                seen.add(key)
                sc = coincidence_score(f, {n}, definitional, goal_pts) + bonus
                if not desc.startswith("line through") and _on_any_line(base, f.points[n], 1e-6 * size):
                    sc += 3                                  # it lands on a line already in the figure: a neat, cheap point
                if sc > 0:
                    scored.append((sc, desc, f))
        scored.sort(key=lambda t: -t[0])
        if log:
            log(f"level {level + 1}{' (inside the figure)' if hull is not None else ''}: {len(scored)} candidates, best scores {[round(t[0], 1) for t in scored[:8]]}")
        solutions = []
        for sc, desc, f in scored[:per_level]:
            if time.monotonic() > t_end:
                break
            ok, payload = evaluate(f)
            if log:
                log(f"   {desc}  (score {round(sc, 1)})  ->  {'SOLVED' if ok else 'no'}")
            if ok:
                solutions.append((len(f.defs), len(f.objects), -sc, desc, f, payload))
        if solutions:
            solutions.sort(key=lambda t: t[:3])
            return [(t[4], t[5]) for t in solutions[:3]]
        if time.monotonic() > t_end:
            return None
        frontier, fams = [], set()
        for sc, desc, f in scored:                 # keep the best of each kind of construction, then the best overall
            fam = desc.split()[0]
            if fam not in fams:
                fams.add(fam)
                frontier.append((f, sc))
            if len(frontier) >= beam + 1:
                break
        if not frontier:
            return None
    return None


def minimize(made, base, check, budget_s=60.0, per_candidate_s=10.0):
    """Drop every drawn object the solution doesn't need (delta-debugging style), so the proof stays short."""
    t_end = time.monotonic() + budget_s
    base_objs = {tuple(o) for o in base.objects}
    added = [tuple(o) for o in made.objects if tuple(o) not in base_objs]
    keep = list(added)

    def make(objs):
        g = copy.deepcopy(made)
        g.objects = [tuple(o) for o in made.objects if tuple(o) in base_objs] + list(objs)
        g.resolve()
        return g

    def ok(objs):
        if time.monotonic() > t_end:
            return False
        g = make(objs)
        F.set_deadline(time.monotonic() + min(per_candidate_s, max(t_end - time.monotonic(), 0.5)))
        try:
            return bool(check(g, time.monotonic() + per_candidate_s)[0])
        except (F.Timeout, MathError, TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, ArithmeticError):
            return False
        finally:
            F.set_deadline(None)
    n = 2
    while len(keep) >= 1 and time.monotonic() < t_end:
        chunk = max(1, math.ceil(len(keep) / n))
        reduced = False
        for i in range(0, len(keep), chunk):
            trial = keep[:i] + keep[i + chunk:]
            if ok(trial):
                keep = trial
                reduced = True
                n = max(n - 1, 2)
                break
        if not reduced:
            if chunk == 1:
                break
            n = min(n * 2, len(keep))
    return make(keep)

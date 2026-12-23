/*
 * figure.js — lmath's geometry-figure editor. One file, no dependencies.
 *
 *   LmathFigure.mount(element, payload, { run: fn? })  →  controller
 *
 * payload = { kind:'figure', figure:{points:{A:[x,y]}, objects:[['segment','A','B'], ['circle','O','A']], givens:[{type,…}],
 *                                    defs:{D:{type:'on', obj:['segment','A','C'], t:0.4}}, goal:{mode,text}},
 *             angles:[{name,value,numeric}], proof:[{statement,reason}], triangles:['ABC', …] }
 *
 * A point is FREE (it has coordinates) or CONSTRUCTED (a `def`): on a segment at a fraction, a midpoint, where two things
 * cross, the foot of a perpendicular, on a circle, … Constructed points stay exactly where they belong when the figure moves.
 * The same definitions are understood by the Python side (lmath/figure.py), so the editor builds a `figure …` command
 * that rebuilds the figure exactly. On the website `run` executes it and the answer comes back as a new payload.
 */
(function (root) {
  'use strict';

  /* ───────────── pure helpers (unit-tested under node) ───────────── */

  function nextLabel(points) {
    var used = Object.keys(points || {});
    for (var i = 0; i < 26; i++) { var c = String.fromCharCode(65 + i); if (used.indexOf(c) < 0) return c; }
    for (var j = 0; j < 26; j++) for (var k = 1; k < 10; k++) { var d = String.fromCharCode(65 + j) + k; if (used.indexOf(d) < 0) return d; }
    return 'Z9';
  }

  function dist(a, b) { return Math.hypot(a[0] - b[0], a[1] - b[1]); }
  function round(v) { return Math.round(v * 1000) / 1000; }
  function round6(v) { return Math.round(v * 1e6) / 1e6; }

  /* where two drawn objects cross; kinds: segment | ray | line. Returns [x,y] or null. */
  function intersect(kind1, p1, q1, kind2, p2, q2) {
    var d1x = q1[0] - p1[0], d1y = q1[1] - p1[1], d2x = q2[0] - p2[0], d2y = q2[1] - p2[1];
    var den = d1x * d2y - d1y * d2x;
    if (Math.abs(den) < 1e-9) return null;
    var wx = p2[0] - p1[0], wy = p2[1] - p1[1];
    var t = (wx * d2y - wy * d2x) / den, u = (wx * d1y - wy * d1x) / den;
    function ok(kind, s) { return kind === 'line' || (kind === 'ray' ? s >= -1e-9 : s >= -1e-9 && s <= 1 + 1e-9); }
    if (!ok(kind1, t) || !ok(kind2, u)) return null;
    return [p1[0] + t * d1x, p1[1] + t * d1y];
  }

  function distToObject(kind, p, q, x, y) {
    var dx = q[0] - p[0], dy = q[1] - p[1], L2 = dx * dx + dy * dy;
    if (!L2) return Infinity;
    var t = ((x - p[0]) * dx + (y - p[1]) * dy) / L2;
    if (kind === 'segment') t = Math.max(0, Math.min(1, t)); else if (kind === 'ray') t = Math.max(0, t);
    var cx = p[0] + t * dx, cy = p[1] + t * dy;
    return { d: Math.hypot(x - cx, y - cy), at: [cx, cy], t: t };
  }

  /* line (any kind) ∩ circle → points, in order along P→Q; segments and rays keep only the hits that lie on them */
  function lineCircle(pts, circle, obj) {
    var O = pts[circle[1]], A = pts[circle[2]], p = pts[obj[1]], q = pts[obj[2]];
    var r = dist(O, A), dx = q[0] - p[0], dy = q[1] - p[1], a = dx * dx + dy * dy;
    if (!a) return [];
    var fx = p[0] - O[0], fy = p[1] - O[1], b = 2 * (fx * dx + fy * dy), c = fx * fx + fy * fy - r * r, disc = b * b - 4 * a * c;
    if (disc < 0) return [];
    var sq = Math.sqrt(disc), us = sq > 1e-12 ? [(-b - sq) / (2 * a), (-b + sq) / (2 * a)] : [-b / (2 * a)], out = [];
    us.forEach(function (u) {
      if (obj[0] === 'segment' && !(u >= -1e-9 && u <= 1 + 1e-9)) return;
      if (obj[0] === 'ray' && u < -1e-9) return;
      out.push([p[0] + u * dx, p[1] + u * dy]);
    });
    return out;
  }

  function circleCircle(pts, c1, c2) {
    var O1 = pts[c1[1]], A1 = pts[c1[2]], O2 = pts[c2[1]], A2 = pts[c2[2]];
    var r1 = dist(O1, A1), r2 = dist(O2, A2), d = dist(O1, O2);
    if (d < 1e-12 || d > r1 + r2 + 1e-9 || d < Math.abs(r1 - r2) - 1e-9) return [];
    var a = (r1 * r1 - r2 * r2 + d * d) / (2 * d), h = Math.sqrt(Math.max(r1 * r1 - a * a, 0));
    var ux = (O2[0] - O1[0]) / d, uy = (O2[1] - O1[1]) / d, mx = O1[0] + a * ux, my = O1[1] + a * uy;
    return [[mx - h * uy, my + h * ux], [mx + h * uy, my - h * ux]];
  }

  function unit(v) { var d = Math.hypot(v[0], v[1]); return d ? [v[0] / d, v[1] / d] : [0, 0]; }

  /* where a constructed point is (null when the construction has stopped existing) — mirrors eval_def in figure.py */
  function evalDef(fig, d) {
    var pts = fig.points, t = d.type;
    function P(n) { var p = pts[n]; if (!p) throw new Error('missing ' + n); return p; }
    try {
      if (t === 'on') { var p = P(d.obj[1]), q = P(d.obj[2]); return [p[0] + d.t * (q[0] - p[0]), p[1] + d.t * (q[1] - p[1])]; }
      if (t === 'mid') { var a = P(d.a), b = P(d.b); return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; }
      if (t === 'inter') return intersect('line', P(d.o1[1]), P(d.o1[2]), 'line', P(d.o2[1]), P(d.o2[2]));
      if (t === 'foot') {
        var pp = P(d.p), A = P(d.obj[1]), B = P(d.obj[2]), dx = B[0] - A[0], dy = B[1] - A[1], L2 = dx * dx + dy * dy;
        if (!L2) return null;
        var u = ((pp[0] - A[0]) * dx + (pp[1] - A[1]) * dy) / L2; return [A[0] + u * dx, A[1] + u * dy];
      }
      if (t === 'par') { var p0 = P(d.p), a0 = P(d.a), b0 = P(d.b), k = d.k == null ? 1 : d.k; return [p0[0] + k * (b0[0] - a0[0]), p0[1] + k * (b0[1] - a0[1])]; }
      if (t === 'bis') {
        var v = P(d.v), a1 = P(d.a), c1 = P(d.c), ua = unit([a1[0] - v[0], a1[1] - v[1]]), uc = unit([c1[0] - v[0], c1[1] - v[1]]);
        var s = [ua[0] + uc[0], ua[1] + uc[1]]; if (Math.hypot(s[0], s[1]) < 1e-9) return null;
        s = unit(s); var L = Math.min(dist(v, a1), dist(v, c1)); return [v[0] + s[0] * L, v[1] + s[1] * L];
      }
      if (t === 'oncirc') { var O = P(d.circle[1]), A2 = P(d.circle[2]), r = dist(O, A2), ang = d.deg * Math.PI / 180; return [O[0] + r * Math.cos(ang), O[1] + r * Math.sin(ang)]; }
      if (t === 'tan') { var O2 = P(d.circle[1]), A3 = P(d.circle[2]), k2 = d.k == null ? 1 : d.k; return [A3[0] - k2 * (A3[1] - O2[1]), A3[1] + k2 * (A3[0] - O2[0])]; }
      if (t === 'rot') { var rp = P(d.p), rq = P(d.q), ra = d.deg * Math.PI / 180, rx = rq[0] - rp[0], ry = rq[1] - rp[1]; return [rp[0] + rx * Math.cos(ra) - ry * Math.sin(ra), rp[1] + rx * Math.sin(ra) + ry * Math.cos(ra)]; }
      if (t === 'copy') { var cv = P(d.v), cw = P(d.w), ca = P(d.a), cb = P(d.b), cu = unit([cw[0] - cv[0], cw[1] - cv[1]]), cr = dist(ca, cb); return [cv[0] + cu[0] * cr, cv[1] + cu[1] * cr]; }
      if (t === 'lc') { var hits = lineCircle(pts, d.circle, d.obj); return hits[d.which || 0] || null; }
      if (t === 'cc') { var hs = circleCircle(pts, d.c1, d.c2); return hs[d.which || 0] || null; }
    } catch (e) { return null; }
    return null;
  }

  function resolveDefs(fig) {
    var defs = fig.defs || {};
    Object.keys(defs).forEach(function (n) { var p = evalDef(fig, defs[n]); if (p) fig.points[n] = p; });
    return fig;
  }

  function defInputs(d) {
    var out = [];
    ['a', 'b', 'p', 'v', 'c', 'q', 'w'].forEach(function (k) { if (typeof d[k] === 'string') out.push(d[k]); });
    ['obj', 'o1', 'o2', 'circle', 'c1', 'c2'].forEach(function (k) { if (d[k]) out.push(d[k][1], d[k][2]); });
    return out;
  }

  function dependents(fig, name) {
    var defs = fig.defs || {}, out = {}, todo = [name];
    while (todo.length) {
      var n = todo.pop();
      Object.keys(defs).forEach(function (k) { if (!out[k] && defInputs(defs[k]).indexOf(n) >= 0) { out[k] = 1; todo.push(k); } });
    }
    return Object.keys(out);
  }

  function sameObject(a, b) { return a && b && a[0] === b[0] && a[1] === b[1] && a[2] === b[2]; }

  function defUsesObject(d, o) {
    if (d.type === 'tan') return false;
    return ['obj', 'o1', 'o2', 'circle', 'c1', 'c2'].some(function (k) { return d[k] && sameObject(d[k], o); });
  }

  /* remove a point, everything built from it, and the drawn objects and givens that name any of them */
  function removePoint(fig, name) {
    var gone = [name].concat(dependents(fig, name));
    gone.forEach(function (n) { delete fig.points[n]; if (fig.defs) delete fig.defs[n]; });
    fig.objects = fig.objects.filter(function (o) { return gone.indexOf(o[1]) < 0 && gone.indexOf(o[2]) < 0; });
    fig.givens = (fig.givens || []).filter(function (g) {
      var letters = Object.keys(g).filter(function (k) { return k !== 'type'; }).map(function (k) { return String(g[k]); }).join('');
      return !gone.some(function (n) { return letters.indexOf(n) >= 0; });
    });
    return gone;
  }

  function removeObject(fig, index) {
    var o = fig.objects[index]; fig.objects.splice(index, 1);
    Object.keys(fig.defs || {}).forEach(function (n) {
      if (fig.defs[n] && defUsesObject(fig.defs[n], o)) removePoint(fig, n);
    });
  }

  /* fractions worth snapping to when sliding a point along something */
  var NICE = [[1, 2], [1, 3], [2, 3], [1, 4], [3, 4], [1, 5], [2, 5], [3, 5], [4, 5], [1, 6], [5, 6], [1, 8], [3, 8], [5, 8], [7, 8], [1, 10]];
  function snapT(t, lengthPx, tolPx) {
    if (t <= 0 || t >= 1) return { t: round6(t), nice: null };
    var best = null;
    NICE.forEach(function (f) { var v = f[0] / f[1], d = Math.abs(t - v) * lengthPx; if (d <= tolPx && (!best || d < best.d)) best = { d: d, t: v, nice: f[0] + '/' + f[1] }; });
    return best ? { t: best.t, nice: best.nice } : { t: round6(t), nice: null };
  }

  function parseFraction(text) {
    var s = String(text).trim(), m;
    if ((m = /^(-?\d+(?:\.\d+)?)\s*\/\s*(-?\d+(?:\.\d+)?)$/.exec(s)) && parseFloat(m[2]) !== 0) return parseFloat(m[1]) / parseFloat(m[2]);
    if ((m = /^(-?\d+(?:\.\d+)?)\s*%$/.exec(s))) return parseFloat(m[1]) / 100;
    if ((m = /^(-?\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)$/.exec(s)) && parseFloat(m[1]) + parseFloat(m[2]) > 0) return parseFloat(m[1]) / (parseFloat(m[1]) + parseFloat(m[2]));
    if (/^-?\d+(?:\.\d+)?$/.test(s)) return parseFloat(s);
    return null;
  }

  /* is point V on the drawn object (within tol)? */
  function onObject(fig, o, name, tol) {
    var p = fig.points[o[1]], q = fig.points[o[2]], v = fig.points[name];
    if (!p || !q || !v) return false;
    var dx = q[0] - p[0], dy = q[1] - p[1], L = Math.hypot(dx, dy); if (!L) return false;
    var ux = dx / L, uy = dy / L, wx = v[0] - p[0], wy = v[1] - p[1], t = wx * ux + wy * uy, d = Math.abs(wx * uy - wy * ux);
    if (d > tol) return false;
    if (o[0] === 'segment') return t >= -tol && t <= L + tol;
    if (o[0] === 'ray') return t >= -tol;
    return true;
  }

  function figureSize(fig) {
    var xs = [], ys = [];
    Object.keys(fig.points).forEach(function (n) { xs.push(fig.points[n][0]); ys.push(fig.points[n][1]); });
    if (!xs.length) return 0;
    return Math.hypot(Math.max.apply(null, xs) - Math.min.apply(null, xs), Math.max.apply(null, ys) - Math.min.apply(null, ys));
  }

  /* every triangle whose three sides are covered by drawn segments, lines or rays — overlapping ones included */
  function findTriangles(fig) {
    var names = Object.keys(fig.points).sort(), tol = Math.max(0.004 * figureSize(fig), 1e-6), out = [];
    var lines = fig.objects.filter(function (o) { return o[0] !== 'circle'; });
    function covered(a, b) { return lines.some(function (o) { return onObject(fig, o, a, tol) && onObject(fig, o, b, tol); }); }
    for (var i = 0; i < names.length; i++) for (var j = i + 1; j < names.length; j++) for (var k = j + 1; k < names.length; k++) {
      var a = fig.points[names[i]], b = fig.points[names[j]], c = fig.points[names[k]];
      var cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
      if (Math.abs(cross) < tol * tol * 50) continue;
      if (covered(names[i], names[j]) && covered(names[j], names[k]) && covered(names[i], names[k])) out.push(names[i] + names[j] + names[k]);
    }
    return out;
  }

  /* all crossings between drawn objects, each with the definition that would rebuild it */
  function crossings(fig) {
    var os = fig.objects, out = [], pts = fig.points;
    for (var i = 0; i < os.length; i++) for (var j = i + 1; j < os.length; j++) {
      var a = os[i], b = os[j];
      if (!pts[a[1]] || !pts[a[2]] || !pts[b[1]] || !pts[b[2]]) continue;
      if (a[0] !== 'circle' && b[0] !== 'circle') {
        var x = intersect(a[0], pts[a[1]], pts[a[2]], b[0], pts[b[1]], pts[b[2]]);
        if (x) out.push({ pos: x, def: { type: 'inter', o1: a.slice(), o2: b.slice() }, label: 'where ' + a[1] + a[2] + ' and ' + b[1] + b[2] + ' cross' });
      } else if (a[0] === 'circle' && b[0] === 'circle') {
        circleCircle(pts, a, b).forEach(function (h, w) { out.push({ pos: h, def: { type: 'cc', c1: a.slice(), c2: b.slice(), which: w }, label: 'where the circles cross' }); });
      } else {
        var c = a[0] === 'circle' ? a : b, l = a[0] === 'circle' ? b : a;
        lineCircle(pts, c, l).forEach(function (h, w) { out.push({ pos: h, def: { type: 'lc', circle: c.slice(), obj: l.slice(), which: w }, label: 'where ' + l[1] + l[2] + ' meets circle ' + c[1] }); });
      }
    }
    return out;
  }

  /* facts a construction guarantees, as pseudo-givens, so the editor can draw their marks (ticks, right angles, arcs) */
  function constructionGivens(fig) {
    var out = [], defs = fig.defs || {};
    Object.keys(defs).forEach(function (n) {
      var d = defs[n];
      if (d.type === 'mid') out.push({ type: 'congruent_segments', a: d.a + n, b: n + d.b });
      else if (d.type === 'foot') {
        var A = d.obj[1], B = d.obj[2], far = A === n ? B : A;
        out.push({ type: 'measure', angle: d.p + n + far, value: '90' });
      } else if (d.type === 'par') out.push({ type: 'parallel', a: d.p + n, b: d.a + d.b });
      else if (d.type === 'bis') out.push({ type: 'congruent_angles', a: d.a + d.v + n, b: n + d.v + d.c });
      else if (d.type === 'tan') out.push({ type: 'measure', angle: d.circle[1] + d.circle[2] + n, value: '90' });
      else if (d.type === 'rot') { out.push({ type: 'congruent_segments', a: d.p + n, b: d.p + d.q }); out.push({ type: 'congruent_segments', a: d.q + n, b: d.p + d.q }); }
      else if (d.type === 'copy') out.push({ type: 'congruent_segments', a: d.v + n, b: d.a + d.b });
    });
    return out;
  }

  /* the lmath command that rebuilds this figure (and runs the goal) */
  function defCommand(n, d) {
    var seg = function (o) { return o[1] + o[2]; };
    switch (d.type) {
      case 'on': return 'point ' + n + ' on ' + seg(d.obj) + ' at ' + round6(d.t);
      case 'oncirc': return 'point ' + n + ' on circle ' + d.circle[1] + ' at ' + round6(d.deg);
      case 'mid': return 'midpoint ' + n + ' of ' + d.a + d.b;
      case 'inter': return 'intersect ' + n + ' of ' + seg(d.o1) + ' and ' + seg(d.o2);
      case 'lc': return 'intersect ' + n + ' of ' + seg(d.obj) + ' and circle ' + d.circle[1] + (d.which ? ' second' : '');
      case 'cc': return 'intersect ' + n + ' of circle ' + d.c1[1] + ' and circle ' + d.c2[1] + (d.which ? ' second' : '');
      case 'foot': return 'foot ' + n + ' from ' + d.p + ' to ' + seg(d.obj);
      case 'par': return 'parallel ' + n + ' through ' + d.p + ' to ' + d.a + d.b;
      case 'bis': return 'bisect ∠' + d.a + d.v + d.c + ' as ' + n;
      case 'tan': return 'tangent ' + n + ' at ' + d.circle[2] + ' of circle ' + d.circle[1];
      case 'rot': return 'equilateral ' + n + ' on ' + d.p + d.q + (d.deg < 0 ? ' other' : '');
      case 'copy': return 'copy ' + n + ' on ' + d.v + d.w + ' equal ' + d.a + d.b;
    }
    return null;
  }

  function buildCommand(fig, goalText) {
    var defs = fig.defs || {}, parts = ['new'], done = {}, drawn = {}, circles = {};
    Object.keys(fig.points).forEach(function (n) {
      if (!defs[n]) { parts.push('point ' + n + ' (' + round(fig.points[n][0]) + ', ' + round(fig.points[n][1]) + ')'); done[n] = 1; }
    });
    function key(o) { return o[0] === 'circle' ? 'circle:' + o[1] + o[2] : 'L:' + [o[1], o[2]].sort().join(''); }
    function lineDrawn(o) { return !!drawn['L:' + [o[1], o[2]].sort().join('')]; }
    function circleDrawn(c) { return !!circles[c[1]]; }
    var pending = fig.objects.map(function (o) { return { o: o }; }).concat(Object.keys(defs).map(function (n) { return { n: n }; }));
    function ready(it) {
      if (it.o) return done[it.o[1]] && done[it.o[2]];
      var d = defs[it.n];
      if (!defInputs(d).every(function (x) { return done[x]; })) return false;
      var lines = [d.obj, d.o1, d.o2].filter(Boolean), cs = [d.circle, d.c1, d.c2].filter(Boolean);
      return lines.every(lineDrawn) && cs.every(circleDrawn);
    }
    var guard = 0;
    while (pending.length && guard++ < 1000) {
      var idx = -1;
      for (var i = 0; i < pending.length; i++) if (ready(pending[i])) { idx = i; break; }
      if (idx < 0) break;
      var it = pending.splice(idx, 1)[0];
      if (it.o) {
        parts.push(it.o[0] === 'circle' ? 'circle ' + it.o[1] + ' through ' + it.o[2] : it.o[0] + ' ' + it.o[1] + it.o[2]);
        if (it.o[0] === 'circle') circles[it.o[1]] = 1; else drawn[key(it.o)] = 1;
      } else { parts.push(defCommand(it.n, defs[it.n])); done[it.n] = 1; }
    }
    (fig.givens || []).forEach(function (g) { parts.push('given ' + givenText(g)); });
    if (goalText) parts.push(goalText);
    return 'figure ' + parts.join(' ; ');
  }

  function givenText(g) {
    switch (g.type) {
      case 'measure': return g.value === '90' ? 'right ∠' + g.angle : '∠' + g.angle + ' = ' + g.value;
      case 'congruent_angles': return '∠' + g.a + ' ≅ ∠' + g.b;
      case 'bisects': return g.ray + ' bisects ∠' + g.angle;
      case 'parallel': return g.a + ' ∥ ' + g.b;
      case 'perpendicular': return g.a + ' ⊥ ' + g.b;
      case 'tangent': return g.a + ' is tangent to circle ' + g.circle;
      case 'complementary': case 'supplementary': return '∠' + g.a + ' and ∠' + g.b + ' are ' + g.type;
      case 'pair': return '∠' + g.a + ' + ∠' + g.b + ' = ' + g.total;
      case 'cong_tri': return '△' + g.a + ' ≅ △' + g.b;
      case 'sim_tri': return '△' + g.a + ' ~ △' + g.b;
      case 'equilateral': return '△' + g.tri + ' is equilateral';
      case 'shape': return g.pts + ' is a ' + g.kind;
      case 'perp_bisector': return g.a + ' is the perpendicular bisector of ' + g.b;
      case 'greater': return g.kind === 'ang' ? '∠' + g.a + ' > ∠' + g.b : g.a + ' > ' + g.b;
      case 'length': return g.seg + ' = ' + g.value;
      default: return g.a + ' ≅ ' + g.b;
    }
  }

  /* read a given the way the Python side does (just enough to draw it and to build the command) */
  function parseGiven(text) {
    var t = text.replace(/∠/g, ' angle ').replace(/°/g, '').replace(/≅|~=|\bcongruent( to)?\b/g, ' cong ')
      .replace(/∥|\|\||\bparallel( to)?\b/g, ' par ').replace(/⊥|\bperpendicular( to)?\b/g, ' perp ')
      .replace(/\bis tangent to\b|\btangent to\b|\btangent\b/g, ' tan ').replace(/△/g, ' tri ').replace(/\btriangle\b/g, ' tri ')
      .replace(/\bis similar to\b|\bsimilar to\b|\bsimilar\b|~/g, ' sim ').replace(/\bperpendicular bisector\b/g, ' perp bisector ').replace(/\bm\s*angle/g, 'angle').replace(/\s+/g, ' ').trim();
    var ANG = '((?:[A-Z]\\s*){3}|[A-Z](?![A-Z]))', m;
    function nm(s) { return s.replace(/\s/g, ''); }
    if ((m = new RegExp('^right angle ' + ANG + '$').exec(t))) return { type: 'measure', angle: nm(m[1]), value: '90' };
    if ((m = new RegExp('^angle ' + ANG + '\\s*(?:=|cong)\\s*angle ' + ANG + '$').exec(t))) return { type: 'congruent_angles', a: nm(m[1]), b: nm(m[2]) };
    if ((m = new RegExp('^angle ' + ANG + '\\s*=\\s*(.+)$').exec(t)) && !/angle/.test(m[2])) return { type: 'measure', angle: nm(m[1]), value: m[2].trim() };
    if ((m = /^(?:ray )?([A-Z])\s*([A-Z]) bisects angle ((?:[A-Z]\s*){3})$/.exec(t))) return { type: 'bisects', ray: m[1] + m[2], angle: nm(m[3]) };
    if ((m = /^([A-Z])\s*([A-Z]) tan (?:circle )?([A-Z])(?: at ([A-Z]))?$/.exec(t))) {
      var tl = m[1] + m[2];      /* "at T": T is where it touches, and the solver wants that letter first */
      if (m[4]) { if (tl.indexOf(m[4]) < 0) return null; tl = m[4] + tl.replace(m[4], ''); }
      return { type: 'tangent', a: tl, circle: m[3] };
    }
    if ((m = new RegExp('^angle ' + ANG + ' \\+ angle ' + ANG + '\\s*=\\s*(\\d+(?:\\.\\d+)?)$').exec(t))) return { type: 'pair', a: nm(m[1]), b: nm(m[2]), total: m[3] };
    if ((m = /^([A-Z])\s*([A-Z]) par ([A-Z])\s*([A-Z])$/.exec(t))) return { type: 'parallel', a: m[1] + m[2], b: m[3] + m[4] };
    if ((m = /^([A-Z])\s*([A-Z]) perp ([A-Z])\s*([A-Z])$/.exec(t))) return { type: 'perpendicular', a: m[1] + m[2], b: m[3] + m[4] };
    if ((m = /^([A-Z])\s*([A-Z])\s*(?:=|cong)\s*([A-Z])\s*([A-Z])$/.exec(t))) return { type: 'congruent_segments', a: m[1] + m[2], b: m[3] + m[4] };
    if ((m = new RegExp('^angle ' + ANG + ' and angle ' + ANG + ' are (complementary|supplementary)(?: angles)?$').exec(t))) return { type: m[3], a: nm(m[1]), b: nm(m[2]) };
    if ((m = /^tri ((?:[A-Z]\s*){3}) cong tri ((?:[A-Z]\s*){3})$/.exec(t))) return { type: 'cong_tri', a: nm(m[1]), b: nm(m[2]) };
    if ((m = /^tri ((?:[A-Z]\s*){3}) sim tri ((?:[A-Z]\s*){3})$/.exec(t))) return { type: 'sim_tri', a: nm(m[1]), b: nm(m[2]) };
    if ((m = /^tri ((?:[A-Z]\s*){3}) is equilateral$/.exec(t))) return { type: 'equilateral', tri: nm(m[1]) };
    if ((m = /^((?:[A-Z]\s*){3,8}) is (?:a |an )?(isosceles trapezoid|parallelogram|rhombus|rectangle|square|trapezoid|kite|quadrilateral|polygon)$/.exec(t))) return { type: 'shape', kind: m[2], pts: nm(m[1]) };
    if ((m = /^([A-Z])\s*([A-Z]) is (?:the )?perp bisector of ([A-Z])\s*([A-Z])$/.exec(t))) return { type: 'perp_bisector', a: m[1] + m[2], b: m[3] + m[4] };
    if ((m = new RegExp('^(angle ' + ANG + '|[A-Z]\\s*[A-Z])\\s*([<>])\\s*(angle ' + ANG + '|[A-Z]\\s*[A-Z])$').exec(t))) {
      var ka = /^angle/.test(m[1]) ? 'ang' : 'seg', kb = /^angle/.test(m[4]) ? 'ang' : 'seg';
      var a1 = nm(m[1].replace(/^angle /, '')), b1 = nm(m[4].replace(/^angle /, ''));
      if (ka === kb) return { type: 'greater', kind: ka, a: m[3] === '>' ? a1 : b1, b: m[3] === '>' ? b1 : a1 };
    }
    if ((m = /^([A-Z])\s*([A-Z])\s*=\s*(.+)$/.exec(t)) && !/^[A-Z]\s*[A-Z]$/.test(m[3].trim()) && !/angle/.test(m[3])) return { type: 'length', seg: m[1] + m[2], value: m[3].trim() };
    return null;
  }

  /* ───────────── the editor ───────────── */

  var SVGNS = 'http://www.w3.org/2000/svg';
  function mk(tag, attrs, parent) {
    var e = document.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  }
  function h(tag, cls, text, parent) {
    var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; if (parent) parent.appendChild(e); return e;
  }

  var PRESETS = {
    triangle: { points: { A: [0, 0], B: [8, 0], C: [3, 5] }, objects: [['segment', 'A', 'B'], ['segment', 'B', 'C'], ['segment', 'C', 'A']], givens: [], defs: {} },
    cross: { points: { A: [-5, -2], B: [5, 2], C: [-3, 4], D: [3, -4], E: [0, 0] }, objects: [['segment', 'A', 'B'], ['segment', 'C', 'D']], givens: [],
      defs: { E: { type: 'inter', o1: ['segment', 'A', 'B'], o2: ['segment', 'C', 'D'] } } },
    parallel: { points: { A: [-6, 2], B: [6, 2], C: [-6, -2], D: [6, -2], E: [-1, 4], F: [3, -4], G: [0, 2], H: [2, -2] },
      objects: [['segment', 'A', 'B'], ['segment', 'C', 'D'], ['segment', 'E', 'F']], givens: [{ type: 'parallel', a: 'AB', b: 'CD' }],
      defs: { G: { type: 'inter', o1: ['segment', 'A', 'B'], o2: ['segment', 'E', 'F'] }, H: { type: 'inter', o1: ['segment', 'C', 'D'], o2: ['segment', 'E', 'F'] } } },
    cevian: { points: { A: [0, 0], B: [9, 0], C: [3, 6], D: [0, 0] }, objects: [['segment', 'A', 'B'], ['segment', 'B', 'C'], ['segment', 'C', 'A'], ['segment', 'A', 'D']], givens: [],
      defs: { D: { type: 'on', obj: ['segment', 'B', 'C'], t: 0.4 } } },
    overlap: { points: { A: [0, 0], B: [9, 0], C: [7, 5], D: [1, 4], E: [0, 0] },
      objects: [['segment', 'A', 'B'], ['segment', 'B', 'C'], ['segment', 'C', 'D'], ['segment', 'D', 'A'], ['segment', 'A', 'C'], ['segment', 'B', 'D']], givens: [],
      defs: { E: { type: 'inter', o1: ['segment', 'A', 'C'], o2: ['segment', 'B', 'D'] } } },
    inscribed: { points: { O: [0, 0], A: [5, 0], B: [0, 0], C: [0, 0] },
      objects: [['circle', 'O', 'A'], ['segment', 'O', 'A'], ['segment', 'O', 'B'], ['segment', 'A', 'B'], ['segment', 'A', 'C'], ['segment', 'B', 'C']], givens: [],
      defs: { B: { type: 'oncirc', circle: ['circle', 'O', 'A'], deg: 140 }, C: { type: 'oncirc', circle: ['circle', 'O', 'A'], deg: 250 } } },
    equilateral: { points: { A: [0, 0], B: [6, 0], G: [0, 0] }, objects: [['segment', 'A', 'B'], ['segment', 'A', 'G'], ['segment', 'B', 'G']], givens: [],
      defs: { G: { type: 'rot', p: 'A', q: 'B', deg: 60 } } },
    tangent: { points: { O: [0, 0], A: [5, 0], T: [0, 0] }, objects: [['circle', 'O', 'A'], ['segment', 'O', 'A'], ['segment', 'A', 'T']], givens: [],
      defs: { T: { type: 'tan', circle: ['circle', 'O', 'A'], k: 1 } } }
  };

  var HINTS = {
    point: 'Point: click anywhere, on a segment or circle (it will stay on it), or at a crossing.',
    segment: 'Segment: click two points (new ones are made where you click).',
    ray: 'Ray: click the starting point, then a point it passes through.',
    line: 'Line: click two points on it.',
    circle: 'Circle: click the centre, then a point on the circle.',
    midpoint: 'Midpoint: click two points — or just click a segment.',
    foot: 'Perpendicular: click a point, then the line or segment to drop the perpendicular onto.',
    parallel: 'Parallel: click a point, then the line or segment to be parallel to.',
    bisect: 'Angle bisector: click a point on one side, the vertex, then a point on the other side.',
    tangent: 'Tangent: click a point on a circle (or the circle itself).',
    move: 'Move: drag a point. Points on a segment slide along it. Click a point to set it exactly.',
    delete: 'Delete: click a point (what is built from it goes too) or a line, segment, ray or circle.'
  };

  function mount(el, payload, opts) {
    opts = opts || {};
    el.classList.add('lf-root');
    el.innerHTML = '';
    var fig = JSON.parse(JSON.stringify(payload.figure || { points: {}, objects: [], givens: [] }));
    fig.givens = fig.givens || []; fig.defs = fig.defs || {}; fig.objects = fig.objects || [];
    resolveDefs(fig);
    var tool = 'point', pend = [], drag = null, selected = null, hover = null, ghost = null, pinned = {}, hoverTri = null;
    var history = [], future = [];
    var goalText = payload.goal && payload.goal.text ? (payload.goal.mode + ' ' + payload.goal.text) : '';

    var bar = h('div', 'lf-bar', null, el);
    var tools = [['point', 'Point'], ['segment', 'Segment'], ['ray', 'Ray'], ['line', 'Line'], ['circle', 'Circle'], ['midpoint', 'Midpoint'],
      ['foot', 'Perpendicular'], ['parallel', 'Parallel'], ['bisect', 'Bisector'], ['tangent', 'Tangent'], ['move', 'Move'], ['delete', 'Delete']];
    var toolBtns = {};
    tools.forEach(function (t) {
      var b = h('button', '', t[1], bar); b.dataset.tool = t[0]; toolBtns[t[0]] = b;
      b.onclick = function () { tool = t[0]; pend = []; ghost = null; syncTools(); redraw(); };
    });
    var undoBtn = h('button', 'lf-undo', 'Undo', bar), redoBtn = h('button', 'lf-redo', 'Redo', bar);
    var presetSel = h('select', 'lf-preset', null, bar);
    presetSel.innerHTML = '<option value="">Start from…</option><option value="triangle">Triangle</option><option value="cevian">Triangle with a segment to a point on a side</option>'
      + '<option value="overlap">Overlapping triangles (crossing diagonals)</option><option value="cross">Two crossing lines</option><option value="parallel">Parallel lines + transversal</option>'
      + '<option value="inscribed">Circle with an inscribed triangle</option><option value="tangent">Circle with a tangent</option><option value="equilateral">Segment with an equilateral triangle on it</option>';
    var clearBtn = h('button', '', 'Clear', bar);
    var status = h('div', 'lf-status', null, el);

    var main = h('div', 'lf-main', null, el);
    var stageWrap = h('div', 'lf-stage', null, main);
    var svg = mk('svg', { viewBox: '0 0 640 480', preserveAspectRatio: 'xMidYMid meet' }); stageWrap.appendChild(svg);
    var side = h('div', 'lf-side', null, main);

    var selBox = h('div', 'lf-sel', null, side);
    var triBox = h('div', 'lf-tris', null, side);
    h('div', 'lf-ph', 'What you know (givens)', side);
    var gRow = h('div', 'lf-row', null, side);
    var gInput = h('input', 'lf-input', null, gRow); gInput.placeholder = '∠ABC = 50   AB ∥ CD   AB ≅ CD   AT tangent to circle O';
    var gAdd = h('button', '', 'Add', gRow);
    var gMsg = h('div', 'lf-msg', null, side);
    var gList = h('div', 'lf-list', null, side);
    h('div', 'lf-ph', 'What to find or prove', side);
    var qRow = h('div', 'lf-row', null, side);
    var qInput = h('input', 'lf-input', null, qRow); qInput.placeholder = 'find ∠ABC    or    prove ∠ABC = ∠DEF'; qInput.value = goalText;
    var solveBtn = h('button', 'lf-go', opts.run ? 'Solve' : 'Copy command', qRow);
    var cmdBox = h('textarea', 'lf-cmd', null, side); cmdBox.readOnly = true; cmdBox.rows = 3;
    var hint = h('div', 'lf-hint', opts.run ? '' : 'The command above does the same thing in lmath: paste it at the prompt.', side);
    var results = h('div', 'lf-results', null, el);

    function syncTools() {
      Object.keys(toolBtns).forEach(function (k) { toolBtns[k].classList.toggle('on', k === tool); });
      setStatus(HINTS[tool] || '');
    }
    function setStatus(t) { status.textContent = t; }

    /* history */
    function snapshot() { return JSON.stringify({ points: fig.points, objects: fig.objects, givens: fig.givens, defs: fig.defs }); }
    function restore(s) { var o = JSON.parse(s); fig.points = o.points; fig.objects = o.objects; fig.givens = o.givens; fig.defs = o.defs; selected = null; pend = []; }
    function updateUndo() { undoBtn.disabled = history.length < 2; redoBtn.disabled = !future.length; }
    undoBtn.onclick = function () { if (history.length < 2) return; future.push(history.pop()); restore(history[history.length - 1]); refresh(); };
    redoBtn.onclick = function () { if (!future.length) return; var s = future.pop(); history.push(s); restore(s); refresh(); };
    clearBtn.onclick = function () { fig.points = {}; fig.objects = []; fig.givens = []; fig.defs = {}; changed(); };
    presetSel.onchange = function () {
      if (!presetSel.value) return;
      var p = JSON.parse(JSON.stringify(PRESETS[presetSel.value]));
      fig.points = p.points; fig.objects = p.objects; fig.givens = p.givens; fig.defs = p.defs; resolveDefs(fig); presetSel.value = ''; changed();
    };

    /* view: fit all points and circles with a margin, 4:3 */
    var view = { cx: 0, cy: 0, half: 8 };
    function fitView() {
      var xs = [], ys = [];
      Object.keys(fig.points).forEach(function (n) { xs.push(fig.points[n][0]); ys.push(fig.points[n][1]); });
      fig.objects.forEach(function (o) {
        if (o[0] !== 'circle' || !fig.points[o[1]] || !fig.points[o[2]]) return;
        var c = fig.points[o[1]], r = dist(c, fig.points[o[2]]); xs.push(c[0] - r, c[0] + r); ys.push(c[1] - r, c[1] + r);
      });
      if (!xs.length) { view = { cx: 0, cy: 0, half: 8 }; return; }
      var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
      var w = Math.max(x1 - x0, (y1 - y0) * 4 / 3, 8) + 4;
      view = { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, half: w / 2 };
    }
    function sx(x) { return 320 + (x - view.cx) / view.half * 300; }
    function sy(y) { return 240 - (y - view.cy) / view.half * 300; }
    function ux(px) { return view.cx + (px - 320) / 300 * view.half; }
    function uy(py) { return view.cy - (py - 240) / 300 * view.half; }
    function scr(p) { return [sx(p[0]), sy(p[1])]; }
    function unitsPerPx() { return view.half / 300; }

    function svgPoint(ev) {
      var pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
      var m = svg.getScreenCTM(); if (!m) return { x: 0, y: 0 };
      var r = pt.matrixTransform(m.inverse()); return { x: r.x, y: r.y };
    }
    function snap(v) { return Math.round(v * 2) / 2; }

    /* ── what is under the cursor ── */
    function pointAt(px, py, except) {
      var best = null, bd = 14;
      Object.keys(fig.points).forEach(function (n) {
        if (n === except) return;
        var d = Math.hypot(sx(fig.points[n][0]) - px, sy(fig.points[n][1]) - py); if (d < bd) { bd = d; best = n; }
      });
      return best;
    }
    function objectAt(px, py, wantLines) {
      var best = null, bd = 9;
      fig.objects.forEach(function (o, i) {
        var P = fig.points[o[1]], Q = fig.points[o[2]]; if (!P || !Q) return;
        if (o[0] === 'circle') {
          if (wantLines) return;
          var c = scr(P), r = dist(c, scr(Q)), d = Math.abs(Math.hypot(px - c[0], py - c[1]) - r);
          if (d < bd) { bd = d; best = { i: i, circle: true, deg: Math.atan2(-(py - c[1]), px - c[0]) * 180 / Math.PI }; }
          return;
        }
        var r2 = distToObject(o[0], scr(P), scr(Q), px, py);
        if (r2.d < bd) { bd = r2.d; best = { i: i, at: [ux(r2.at[0]), uy(r2.at[1])], t: r2.t, px: r2.at }; }
      });
      return best;
    }
    function lineAt(px, py) { var o = objectAt(px, py, true); return o ? { i: o.i, obj: fig.objects[o.i] } : null; }

    /* what a click here would give: an existing point, or a new one (free, on something, or at a crossing) */
    function pick(px, py, except) {
      var hit = pointAt(px, py, except);
      if (hit) return { name: hit, label: 'point ' + hit };
      var best = null, bd = 12;
      crossings(fig).forEach(function (c) {
        var d = Math.hypot(sx(c.pos[0]) - px, sy(c.pos[1]) - py);
        if (d < bd && !Object.keys(fig.points).some(function (n) { return dist(fig.points[n], c.pos) < 1e-6; })) { bd = d; best = c; }
      });
      if (best) return { make: best.def, pos: best.pos, label: 'new point ' + best.label };
      var ob = objectAt(px, py, false);
      if (ob && ob.circle) {
        var C = fig.objects[ob.i], deg = ob.deg, rest = Math.round(deg / 15) * 15, nice = Math.abs(deg - rest) < 3.5;
        if (nice) deg = rest;
        deg = round6(((deg % 360) + 360) % 360);
        var d0 = { type: 'oncirc', circle: C.slice(), deg: deg };
        return { make: d0, pos: evalDef(fig, d0), label: 'new point on circle ' + C[1] + ' at ' + deg + '°' };
      }
      if (ob) {
        var o = fig.objects[ob.i], P = fig.points[o[1]], Q = fig.points[o[2]], Lpx = dist(scr(P), scr(Q));
        var tt = ob.t, nice2 = null;
        if (o[0] === 'segment' || o[0] === 'ray' || o[0] === 'line') {
          if (o[0] === 'segment') { var sn = snapT(tt, Lpx, 8); tt = sn.t; nice2 = sn.nice; } else tt = round6(tt);
        }
        var d1 = { type: 'on', obj: o.slice(), t: tt };
        return { make: d1, pos: evalDef(fig, d1), label: 'new point on ' + o[1] + o[2] + (nice2 ? ', ' + nice2 + ' of the way from ' + o[1] + ' to ' + o[2] : (o[0] === 'segment' ? ', ' + Math.round(tt * 100) + '% of the way' : '')) };
      }
      var pos = [snap(ux(px)), snap(uy(py))];
      return { make: null, pos: pos, label: 'new point (' + pos[0] + ', ' + pos[1] + ')' };
    }

    function diagTol() { return Math.max(0.002 * figureSize(fig), 1e-6); }

    /* turn a pick into a point name (creating the point if needed) */
    function materialize(pk) {
      if (pk.name) return pk.name;
      var twin = null; Object.keys(fig.points).forEach(function (n) { if (dist(fig.points[n], pk.pos) < diagTol()) twin = n; });
      if (twin) return twin;
      var name = nextLabel(fig.points);
      fig.points[name] = [round6(pk.pos[0]), round6(pk.pos[1])];
      if (pk.make) fig.defs[name] = pk.make;
      return name;
    }
    function addCrossingPoints(o) {
      crossings(fig).forEach(function (c) {
        var uses = [c.def.o1, c.def.o2, c.def.obj, c.def.circle, c.def.c1, c.def.c2].some(function (x) { return x && sameObject(x, o); });
        if (!uses) return;
        if (Object.keys(fig.points).some(function (n) { return dist(fig.points[n], c.pos) < diagTol(); })) return;
        var name = nextLabel(fig.points); fig.points[name] = [round6(c.pos[0]), round6(c.pos[1])]; fig.defs[name] = c.def;
      });
    }
    function addObject(kind, a, b) {
      if (a === b) return;
      var dup = fig.objects.some(function (o) { return o[0] === kind && ((o[1] === a && o[2] === b) || (kind !== 'ray' && kind !== 'circle' && o[1] === b && o[2] === a)); });
      if (dup) return;
      var o = [kind, a, b]; fig.objects.push(o); addCrossingPoints(o);
    }
    function adoptFree(name) { /* a free point that was just placed exactly on nothing stays free */ return name; }

    /* ── pointer handling ── */
    var needs = { segment: 2, ray: 2, line: 2, circle: 2 };

    function construct(p) {
      if (tool === 'midpoint') {
        if (!pend.length) {
          var hitp = pointAt(p.x, p.y);
          if (!hitp) {
            var seg = objectAt(p.x, p.y, true);
            if (seg && fig.objects[seg.i][0] === 'segment') { var so = fig.objects[seg.i]; addMid(so[1], so[2]); return; }
          }
          pend.push(materialize(pick(p.x, p.y))); redraw(); return;
        }
        var b = materialize(pick(p.x, p.y, pend[0])); if (b !== pend[0]) addMid(pend[0], b); pend = []; changed(); return;
      }
      if (tool === 'foot' || tool === 'parallel') {
        if (!pend.length) { pend.push(materialize(pick(p.x, p.y))); setStatus(tool === 'foot' ? 'Now click the line or segment.' : 'Now click the line or segment it should be parallel to.'); redraw(); return; }
        var ln = lineAt(p.x, p.y); if (!ln) { setStatus('Click a line, segment or ray (not empty space).'); return; }
        var o = ln.obj, P = pend[0], name = nextLabel(fig.points);
        if (tool === 'foot') {
          fig.defs[name] = { type: 'foot', p: P, obj: o.slice() }; fig.points[name] = [0, 0]; resolveDefs(fig);
          if (dist(fig.points[name], fig.points[P]) < 1e-9) { delete fig.defs[name]; delete fig.points[name]; setStatus(P + ' is already on that line.'); pend = []; redraw(); return; }
          addObject('segment', P, name);
        } else {
          fig.defs[name] = { type: 'par', p: P, a: o[1], b: o[2], k: 1 }; fig.points[name] = [0, 0]; resolveDefs(fig);
          addObject('line', P, name);
        }
        pend = []; changed(); return;
      }
      if (tool === 'bisect') {
        pend.push(materialize(pick(p.x, p.y)));
        if (pend.length === 3) {
          var nm = nextLabel(fig.points);
          fig.defs[nm] = { type: 'bis', v: pend[1], a: pend[0], c: pend[2] }; fig.points[nm] = [0, 0]; resolveDefs(fig);
          addObject('segment', pend[1], nm); pend = []; changed(); return;
        }
        setStatus(pend.length === 1 ? 'Now the vertex of the angle.' : 'Now a point on the other side.'); redraw(); return;
      }
      if (tool === 'tangent') {
        var A = null, hit2 = pointAt(p.x, p.y);
        if (hit2) {
          fig.objects.forEach(function (c) { if (c[0] === 'circle' && c[1] !== hit2 && Math.abs(dist(fig.points[c[1]], fig.points[hit2]) - dist(fig.points[c[1]], fig.points[c[2]])) < diagTol() * 1.5) A = { name: hit2, circle: c }; });
        } else {
          var ob = objectAt(p.x, p.y, false);
          if (ob && ob.circle) { var pk = pick(p.x, p.y); A = { name: materialize(pk), circle: fig.objects[ob.i] }; }
        }
        if (!A) { setStatus('Click a point that is on a circle, or the circle itself.'); return; }
        var T = nextLabel(fig.points);
        fig.defs[T] = { type: 'tan', circle: ['circle', A.circle[1], A.name], k: 1 }; fig.points[T] = [0, 0]; resolveDefs(fig);
        addObject('segment', A.circle[1], A.name); addObject('segment', A.name, T); changed(); return;
      }
    }
    function addMid(a, b) {
      var name = nextLabel(fig.points); fig.defs[name] = { type: 'mid', a: a, b: b }; fig.points[name] = [0, 0]; resolveDefs(fig); pend = []; changed();
    }

    svg.addEventListener('pointerdown', function (ev) {
      var p = svgPoint(ev), hit = pointAt(p.x, p.y);
      if (tool === 'move') {
        if (hit) { drag = { name: hit, moved: false }; selected = hit; svg.setPointerCapture && svg.setPointerCapture(ev.pointerId); renderSel(); redraw(); }
        else { selected = null; renderSel(); redraw(); }
        return;
      }
      if (tool === 'delete') {
        if (hit) { removePoint(fig, hit); changed(); }
        else { var ob = objectAt(p.x, p.y, false); if (ob) { removeObject(fig, ob.i); changed(); } }
        return;
      }
      if (tool === 'point') { var pk = pick(p.x, p.y); if (!pk.name) { materialize(pk); changed(); } else { selected = pk.name; renderSel(); redraw(); } return; }
      if (needs[tool]) {
        var nm = materialize(pick(p.x, p.y, pend[0]));
        if (!pend.length) { pend = [nm]; redraw(); }
        else { if (nm !== pend[0]) { addObject(tool, pend[0], nm); } pend = []; changed(); }
        return;
      }
      construct(p);
    });
    svg.addEventListener('pointermove', function (ev) {
      var p = svgPoint(ev);
      if (drag) {
        var n = drag.name, d = fig.defs[n], free = !d;
        if (free) { fig.points[n] = (ev.shiftKey || ev.altKey) ? [round6(ux(p.x)), round6(uy(p.y))] : [round6(snap(ux(p.x))), round6(snap(uy(p.y)))]; }
        else if (d.type === 'on') {
          var o = d.obj, P = fig.points[o[1]], Q = fig.points[o[2]], r = distToObject(o[0], scr(P), scr(Q), p.x, p.y), t = r.t;
          if (o[0] === 'segment') { var sn = snapT(t, dist(scr(P), scr(Q)), 8); t = ev.shiftKey ? round6(t) : sn.t; } else t = round6(t);
          d.t = t;
        } else if (d.type === 'oncirc') {
          var O = fig.points[d.circle[1]], deg = Math.atan2(uy(p.y) - O[1], ux(p.x) - O[0]) * 180 / Math.PI, rest = Math.round(deg / 15) * 15;
          d.deg = round6(ev.shiftKey ? deg : (Math.abs(deg - rest) < 3.5 ? rest : deg)); if (d.deg < 0) d.deg += 360;
        } else { return; }
        drag.moved = true; resolveDefs(fig); redraw(true); renderSel(true); return;
      }
      if (tool === 'move') { svg.style.cursor = pointAt(p.x, p.y) ? 'grab' : 'default'; return; }
      if (tool === 'delete') { svg.style.cursor = 'not-allowed'; return; }
      svg.style.cursor = 'crosshair';
      if (tool === 'point' || needs[tool] || tool === 'midpoint' || tool === 'bisect' || ((tool === 'foot' || tool === 'parallel') && !pend.length)) {
        var pk = pick(p.x, p.y, pend[0]); ghost = pk; setStatus((HINTS[tool] || '') + '   →   ' + pk.label); redraw(true);
      } else if (ghost) { ghost = null; redraw(true); }
    });
    svg.addEventListener('pointerleave', function () { if (ghost) { ghost = null; setStatus(HINTS[tool] || ''); redraw(true); } });
    svg.addEventListener('pointerup', function () { if (drag) { var moved = drag.moved; drag = null; if (moved) changed(); } });

    /* ── drawing ── */
    function angleMark(g) {
      var s = g.angle; if (s.length !== 3) return null;
      var V = fig.points[s[1]], A = fig.points[s[0]], C = fig.points[s[2]]; if (!V || !A || !C) return null;
      var a1 = Math.atan2(A[1] - V[1], A[0] - V[0]), a2 = Math.atan2(C[1] - V[1], C[0] - V[0]);
      var d = a2 - a1; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI;
      return { V: V, a1: a1, d: d };
    }
    function rightAngle(V, A, C, size) {
      var X = sx(V[0]), Y = sy(V[1]), a = unit([sx(A[0]) - X, sy(A[1]) - Y]), b = unit([sx(C[0]) - X, sy(C[1]) - Y]);
      mk('path', { d: 'M ' + (X + a[0] * size) + ' ' + (Y + a[1] * size) + ' L ' + (X + (a[0] + b[0]) * size) + ' ' + (Y + (a[1] + b[1]) * size) + ' L ' + (X + b[0] * size) + ' ' + (Y + b[1] * size), class: 'lf-mark' }, svg);
    }

    function redraw(keepSide) {
      svg.innerHTML = '';
      var tris = findTriangles(fig);
      var lit = Object.keys(pinned).filter(function (k) { return pinned[k]; });
      if (hoverTri) lit.push(hoverTri);
      lit.forEach(function (name) {
        if (tris.indexOf(name) < 0) return;
        var pts = name.split('').map(function (n) { return fig.points[n]; });
        mk('polygon', { points: pts.map(function (q) { return sx(q[0]) + ',' + sy(q[1]); }).join(' '), class: 'lf-tri' }, svg);
      });
      fig.objects.forEach(function (o) {
        var P = fig.points[o[1]], Q = fig.points[o[2]]; if (!P || !Q) return;
        var x1 = sx(P[0]), y1 = sy(P[1]), x2 = sx(Q[0]), y2 = sy(Q[1]);
        if (o[0] === 'circle') { mk('circle', { cx: x1, cy: y1, r: Math.hypot(x2 - x1, y2 - y1), class: 'lf-obj lf-circ' }, svg); return; }
        var dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy) || 1, big = 2000;
        if (o[0] === 'line') { x1 -= dx / L * big; y1 -= dy / L * big; x2 += dx / L * big; y2 += dy / L * big; }
        if (o[0] === 'ray') { x2 += dx / L * big; y2 += dy / L * big; }
        mk('line', { x1: x1, y1: y1, x2: x2, y2: y2, class: 'lf-obj' }, svg);
      });
      var tick = {}, marks = (fig.givens || []).concat(constructionGivens(fig));
      marks.forEach(function (g) {
        if (g.type === 'measure' || g.type === 'bisects' || g.type === 'congruent_angles') {
          var names = g.type === 'measure' ? [g.angle] : g.type === 'bisects' ? [g.angle] : [g.a, g.b];
          names.forEach(function (nmx) {
            var m = angleMark({ angle: nmx }); if (!m) return;
            var r = 26, X = sx(m.V[0]), Y = sy(m.V[1]);
            if (g.type === 'measure' && g.value === '90') {
              var A = fig.points[nmx[0]], C = fig.points[nmx[2]]; rightAngle(m.V, A, C, 14);
            } else {
              var e = m.a1 + m.d, sweep = m.d > 0 ? 0 : 1;
              mk('path', { d: 'M ' + (X + Math.cos(m.a1) * r) + ' ' + (Y - Math.sin(m.a1) * r) + ' A ' + r + ' ' + r + ' 0 0 ' + sweep + ' ' + (X + Math.cos(e) * r) + ' ' + (Y - Math.sin(e) * r), class: 'lf-mark' }, svg);
              if (g.type === 'measure') {
                var mid = m.a1 + m.d / 2, t = mk('text', { x: X + Math.cos(mid) * (r + 16), y: Y - Math.sin(mid) * (r + 16) + 4, class: 'lf-val', 'text-anchor': 'middle' }, svg);
                t.textContent = g.value + '°';
              }
            }
          });
        } else if (g.type === 'parallel') {
          [g.a, g.b].forEach(function (seg) {
            var P = fig.points[seg[0]], Q = fig.points[seg[1]]; if (!P || !Q) return;
            var mx = sx((P[0] + Q[0]) / 2), my = sy((P[1] + Q[1]) / 2), ang = Math.atan2(-(Q[1] - P[1]), Q[0] - P[0]) * 180 / Math.PI;
            var t = mk('text', { x: mx, y: my + 5, class: 'lf-par', 'text-anchor': 'middle', transform: 'rotate(' + ang + ' ' + mx + ' ' + my + ')' }, svg); t.textContent = '››';
          });
        } else if (g.type === 'perpendicular') {
          var P1 = fig.points[g.a[0]], Q1 = fig.points[g.a[1]], P2 = fig.points[g.b[0]], Q2 = fig.points[g.b[1]];
          if (P1 && Q1 && P2 && Q2) {
            var X0 = intersect('line', P1, Q1, 'line', P2, Q2);
            if (X0) {
              var far1 = dist(X0, P1) > dist(X0, Q1) ? P1 : Q1, far2 = dist(X0, P2) > dist(X0, Q2) ? P2 : Q2;
              if (dist(X0, far1) > 1e-9 && dist(X0, far2) > 1e-9) rightAngle(X0, far1, far2, 14);
            }
          }
        } else if (g.type === 'tangent') {
          var Ct = null; fig.objects.forEach(function (c) { if (c[0] === 'circle' && c[1] === g.circle) Ct = c; });
          var pa = fig.points[g.a[0]], pb = fig.points[g.a[1]];
          if (Ct && pa && pb) {
            var tp = Math.abs(dist(fig.points[Ct[1]], pa) - dist(fig.points[Ct[1]], fig.points[Ct[2]])) < diagTol() * 1.5 ? g.a[0] : g.a[1];
            var oth = tp === g.a[0] ? g.a[1] : g.a[0];
            rightAngle(fig.points[tp], fig.points[g.circle], fig.points[oth], 14);
          }
        } else if (g.type === 'congruent_segments') {
          var k = (tick[g.a] || tick[g.b] || (Object.keys(tick).length + 1)); tick[g.a] = tick[g.b] = k;
          [g.a, g.b].forEach(function (seg) {
            var P = fig.points[seg[0]], Q = fig.points[seg[1]]; if (!P || !Q) return;
            var mx = sx((P[0] + Q[0]) / 2), my = sy((P[1] + Q[1]) / 2), ang = Math.atan2(sy(Q[1]) - sy(P[1]), sx(Q[0]) - sx(P[0]));
            for (var q = 0; q < k; q++) {
              var off = (q - (k - 1) / 2) * 5, nx = -Math.sin(ang), ny = Math.cos(ang), ax = Math.cos(ang) * off, ay = Math.sin(ang) * off;
              mk('line', { x1: mx + ax + nx * 6, y1: my + ay + ny * 6, x2: mx + ax - nx * 6, y2: my + ay - ny * 6, class: 'lf-mark' }, svg);
            }
          });
        }
      });
      if (ghost && ghost.pos) mk('circle', { cx: sx(ghost.pos[0]), cy: sy(ghost.pos[1]), r: 6, class: 'lf-ghost' }, svg);
      Object.keys(fig.points).forEach(function (n) {
        var P = fig.points[n], X = sx(P[0]), Y = sy(P[1]), on = pend.indexOf(n) >= 0, built = !!fig.defs[n];
        mk('circle', { cx: X, cy: Y, r: on ? 7 : (n === selected ? 6.5 : 4.5), class: 'lf-pt' + (on ? ' pend' : '') + (built ? ' built' : '') + (n === selected ? ' sel' : '') }, svg);
        var t = mk('text', { x: X + 8, y: Y - 8, class: 'lf-lbl' }, svg); t.textContent = n;
      });
      if (!keepSide) { renderTris(); }
    }

    /* ── side panels ── */
    function describe(n) {
      var d = fig.defs[n]; if (!d) return n + ' is a free point: you can put it anywhere.';
      switch (d.type) {
        case 'on': return n + ' is on ' + d.obj[1] + d.obj[2] + ', ' + round6(d.t) + ' of the way from ' + d.obj[1] + ' to ' + d.obj[2] + '.';
        case 'oncirc': return n + ' is on circle ' + d.circle[1] + ' at ' + round6(d.deg) + '° (measured from the positive x-axis).';
        case 'mid': return n + ' is the midpoint of ' + d.a + d.b + '.';
        case 'inter': return n + ' is where ' + d.o1[1] + d.o1[2] + ' and ' + d.o2[1] + d.o2[2] + ' cross.';
        case 'lc': return n + ' is where ' + d.obj[1] + d.obj[2] + ' meets circle ' + d.circle[1] + '.';
        case 'cc': return n + ' is where circle ' + d.c1[1] + ' meets circle ' + d.c2[1] + '.';
        case 'foot': return n + ' is the foot of the perpendicular from ' + d.p + ' to ' + d.obj[1] + d.obj[2] + '.';
        case 'par': return d.p + n + ' is parallel to ' + d.a + d.b + '.';
        case 'bis': return d.v + n + ' bisects ∠' + d.a + d.v + d.c + '.';
        case 'tan': return d.circle[2] + n + ' is tangent to circle ' + d.circle[1] + ' at ' + d.circle[2] + '.';
        case 'rot': return '△' + d.p + d.q + n + ' is equilateral (built on ' + d.p + d.q + ').';
        case 'copy': return d.v + n + ' = ' + d.a + d.b + ' on ray ' + d.v + d.w + '.';
      }
      return n;
    }
    function numberInput(label, value, onSet, parent, width) {
      var wrap = h('label', 'lf-num', null, parent); h('span', '', label, wrap);
      var inp = h('input', 'lf-input', null, wrap); inp.value = value; if (width) inp.style.width = width;
      function go() { onSet(inp.value); }
      inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); go(); } });
      inp.addEventListener('change', go);
      return inp;
    }
    function renderSel(light) {
      if (light && selected && selBox.dataset.for === selected) {
        var d0 = fig.defs[selected], inp0 = selBox.querySelector('.lf-main-in');
        if (inp0 && d0 && d0.type === 'on') inp0.value = round6(d0.t);
        else if (inp0 && d0 && d0.type === 'oncirc') inp0.value = round6(d0.deg);
        else if (!d0 && selBox.querySelectorAll('.lf-main-in').length === 2) { var ins = selBox.querySelectorAll('.lf-main-in'); ins[0].value = round(fig.points[selected][0]); ins[1].value = round(fig.points[selected][1]); }
        return;
      }
      selBox.innerHTML = ''; selBox.dataset.for = selected || '';
      if (!selected || !fig.points[selected]) { selBox.style.display = 'none'; return; }
      selBox.style.display = '';
      var n = selected, d = fig.defs[n];
      h('div', 'lf-ph', 'Point ' + n, selBox);
      h('div', 'lf-seldesc', describe(n), selBox);
      var row = h('div', 'lf-row', null, selBox);
      function apply() { resolveDefs(fig); changed(); }
      if (!d) {
        var ix = numberInput('x', round(fig.points[n][0]), function (v) { var f = parseFraction(v); if (f !== null) { fig.points[n][0] = f; apply(); } }, row, '70px'); ix.classList.add('lf-main-in');
        var iy = numberInput('y', round(fig.points[n][1]), function (v) { var f = parseFraction(v); if (f !== null) { fig.points[n][1] = f; apply(); } }, row, '70px'); iy.classList.add('lf-main-in');
      } else if (d.type === 'on') {
        var it = numberInput('fraction', round6(d.t), function (v) {
          var f = parseFraction(v); if (f === null) return;
          if (d.obj[0] === 'segment') f = Math.max(0, Math.min(1, f));
          d.t = round6(f); apply();
        }, row, '90px'); it.classList.add('lf-main-in');
        [['½', '1/2'], ['⅓', '1/3'], ['⅔', '2/3'], ['¼', '1/4'], ['¾', '3/4']].forEach(function (f) {
          var b = h('button', 'lf-frac', f[0], row); b.title = f[1] + ' of the way from ' + d.obj[1] + ' to ' + d.obj[2]; b.onclick = function () { d.t = parseFraction(f[1]); apply(); };
        });
        h('div', 'lf-hint', 'Type 1/3, 0.4, 40% or 2:3. Measured from ' + d.obj[1] + ' toward ' + d.obj[2] + '.', selBox);
      } else if (d.type === 'oncirc') {
        var idg = numberInput('degrees', round6(d.deg), function (v) { var f = parseFraction(v); if (f !== null) { d.deg = round6(f); apply(); } }, row, '90px'); idg.classList.add('lf-main-in');
        [0, 30, 45, 60, 90, 120, 180, 270].forEach(function (a) { var b = h('button', 'lf-frac', a + '°', row); b.onclick = function () { d.deg = a; apply(); }; });
      }
      var del = h('button', 'lf-x2', 'Delete this point', selBox); del.onclick = function () { removePoint(fig, n); selected = null; changed(); };
    }

    function renderTris() {
      triBox.innerHTML = '';
      var tris = findTriangles(fig);
      if (!tris.length) { triBox.style.display = 'none'; return; }
      triBox.style.display = '';
      h('div', 'lf-ph', 'Triangles in the figure (' + tris.length + ')', triBox);
      var wrap = h('div', 'lf-chips', null, triBox);
      tris.forEach(function (t) {
        var b = h('button', 'lf-chip' + (pinned[t] ? ' on' : ''), '△' + t, wrap);
        b.onmouseenter = function () { hoverTri = t; redraw(true); };
        b.onmouseleave = function () { hoverTri = null; redraw(true); };
        b.onclick = function () { pinned[t] = !pinned[t]; b.classList.toggle('on', !!pinned[t]); redraw(true); };
      });
      if (tris.length > 1) h('div', 'lf-hint', 'Hover or click a triangle to see it. When triangles overlap, name each angle with three letters.', triBox);
    }

    function renderGivens() {
      gList.innerHTML = '';
      (fig.givens || []).forEach(function (g, i) {
        var row = h('div', 'lf-g', null, gList);
        h('span', '', givenText(g), row);
        var x = h('button', 'lf-x', '×', row); x.title = 'Remove'; x.onclick = function () { fig.givens.splice(i, 1); changed(); };
      });
      var built = Object.keys(fig.defs).map(function (n) { return describe(n); }).filter(function (t) { return !/free point/.test(t); });
      if (built.length) { var bl = h('div', 'lf-built', 'Built into the figure: ' + built.join('  '), gList); bl.title = 'These facts come from how the figure was constructed.'; }
    }
    function addGiven() {
      var g = parseGiven(gInput.value);
      if (!g) { gMsg.textContent = "I couldn't read that. Try:  ∠ABC = 50   AB ∥ CD   AB ⊥ CD   AB ≅ CD   ∠ABC ≅ ∠DEF   BD bisects ∠ABC   right ∠ABC   AT tangent to circle O"; return; }
      gMsg.textContent = ''; fig.givens.push(g); gInput.value = ''; changed();
    }
    gAdd.onclick = addGiven;
    gInput.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); addGiven(); } });
    qInput.addEventListener('input', updateCommand);

    function goal() { return qInput.value.trim(); }
    function updateCommand() { cmdBox.value = buildCommand(fig, goal()); }
    solveBtn.onclick = function () {
      updateCommand();
      if (opts.run) { opts.run(cmdBox.value); return; }
      cmdBox.select();
      try { if (root.navigator && root.navigator.clipboard) root.navigator.clipboard.writeText(cmdBox.value); } catch (e) { /* the box is selected for Ctrl+C */ }
      hint.textContent = 'Copied. Paste it at the lmath prompt and press Enter.';
    };

    function renderResults() {
      results.innerHTML = '';
      if (payload.angles && payload.angles.length && payload.angles.some(function (a) { return a.value != null; })) {
        h('div', 'lf-ph', 'Angles found', results);
        var tb = h('table', 'lf-table', null, results);
        payload.angles.forEach(function (a) {
          var tr = h('tr', '', null, tb); h('td', '', 'm' + a.name, tr); h('td', a.value == null ? 'lf-unk' : '', a.value == null ? '?' : a.value + '°', tr);
        });
      }
      if (payload.construction && payload.construction.length) {
        h('div', 'lf-ph', 'Construction added by the solver', results);
        var cl = h('ol', 'lf-list', null, results);
        payload.construction.forEach(function (t) { h('li', '', t, cl); });
      }
      if (payload.lengths && payload.lengths.some(function (a) { return a.value != null; })) {
        h('div', 'lf-ph', 'Lengths found', results);
        var lt = h('table', 'lf-table', null, results);
        payload.lengths.forEach(function (a) {
          if (a.value == null) return;
          var tr = h('tr', '', null, lt); h('td', '', a.name, tr); h('td', '', a.value, tr);
        });
      }
      if (payload.proof && payload.proof.length) {
        h('div', 'lf-ph', 'Two-column proof', results);
        var pt = h('table', 'lf-table lf-proof', null, results);
        var hd = h('tr', '', null, pt); h('th', '', 'Statements', hd); h('th', '', 'Reasons', hd);
        payload.proof.forEach(function (r, i) { var tr = h('tr', '', null, pt); h('td', '', (i + 1) + '. ' + r.statement, tr); h('td', '', r.reason, tr); });
      }
    }

    function refresh() { fitView(); redraw(); renderSel(); renderGivens(); updateCommand(); updateUndo(); }
    function changed() {
      resolveDefs(fig); history.push(snapshot()); if (history.length > 100) history.shift(); future = [];
      if (selected && !fig.points[selected]) selected = null;
      pend = []; ghost = null; setStatus(HINTS[tool] || '');
      refresh();
    }

    history.push(snapshot()); syncTools(); fitView(); redraw(); renderSel(); renderGivens(); updateCommand(); renderResults(); updateUndo();
    return { redraw: redraw, figure: function () { return fig; }, command: function () { return cmdBox.value; }, select: function (n) { selected = n; renderSel(); redraw(); },
             undo: function () { undoBtn.onclick(); }, setTool: function (t) { tool = t; pend = []; syncTools(); } };
  }

  var api = { mount: mount, nextLabel: nextLabel, intersect: intersect, buildCommand: buildCommand, parseGiven: parseGiven, givenText: givenText,
              distToObject: distToObject, evalDef: evalDef, resolveDefs: resolveDefs, findTriangles: findTriangles, lineCircle: lineCircle, circleCircle: circleCircle,
              snapT: snapT, parseFraction: parseFraction, crossings: crossings, removePoint: removePoint, removeObject: removeObject, dependents: dependents,
              constructionGivens: constructionGivens, PRESETS: PRESETS };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.LmathFigure = api;
})(typeof window !== 'undefined' ? window : globalThis);

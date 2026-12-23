// Unit + jsdom tests for the figure editor (source/lmath/assets/figure.js).
const assert = require('assert');
const path = require('path');
const F = require(path.join(__dirname, '..', 'source', 'lmath', 'assets', 'figure.js'));
let n = 0;
function t(name, fn) { fn(); n++; console.log('  ok  ' + name); }

t('parseGiven reads angle-pair sums and a tangent "at" its touching point', () => {
  assert.deepStrictEqual(F.parseGiven('∠ABC + ∠DEF = 180'), { type: 'pair', a: 'ABC', b: 'DEF', total: '180' });
  assert.strictEqual(F.givenText({ type: 'pair', a: 'ABC', b: 'DEF', total: '180' }), '∠ABC + ∠DEF = 180');
  assert.deepStrictEqual(F.parseGiven('PT is tangent to circle O at T'), { type: 'tangent', a: 'TP', circle: 'O' });
});
t('nextLabel picks the first unused capital', () => {
  assert.strictEqual(F.nextLabel({}), 'A');
  assert.strictEqual(F.nextLabel({ A: 1, B: 1, D: 1 }), 'C');
});
t('intersect finds where segments cross and respects their ends', () => {
  const x = F.intersect('segment', [0, 0], [4, 4], 'segment', [0, 4], [4, 0]);
  assert.ok(Math.abs(x[0] - 2) < 1e-9 && Math.abs(x[1] - 2) < 1e-9);
  assert.strictEqual(F.intersect('segment', [0, 0], [1, 1], 'segment', [0, 4], [4, 0]), null);
  assert.ok(F.intersect('line', [0, 0], [1, 1], 'segment', [0, 4], [4, 0]));
  assert.strictEqual(F.intersect('segment', [0, 0], [1, 0], 'segment', [0, 1], [1, 1]), null);
});
t('parseGiven understands every kind of given', () => {
  assert.deepStrictEqual(F.parseGiven('m∠ABC = 3x+10'), { type: 'measure', angle: 'ABC', value: '3x+10' });
  assert.deepStrictEqual(F.parseGiven('∠A = 50'), { type: 'measure', angle: 'A', value: '50' });
  assert.deepStrictEqual(F.parseGiven('right ∠ABC'), { type: 'measure', angle: 'ABC', value: '90' });
  assert.strictEqual(F.parseGiven('AB ∥ CD').type, 'parallel');
  assert.strictEqual(F.parseGiven('AB || CD').type, 'parallel');
  assert.strictEqual(F.parseGiven('AB ⊥ CD').type, 'perpendicular');
  assert.strictEqual(F.parseGiven('AB ≅ AC').type, 'congruent_segments');
  assert.strictEqual(F.parseGiven('∠ABC ≅ ∠DEF').type, 'congruent_angles');
  assert.strictEqual(F.parseGiven('BD bisects ∠ABC').type, 'bisects');
  assert.strictEqual(F.parseGiven('nonsense'), null);
});
t('buildCommand writes a command lmath can run', () => {
  const cmd = F.buildCommand({ points: { A: [0, 0], B: [4, 0], C: [2, 3] }, objects: [['segment', 'A', 'B'], ['segment', 'B', 'C'], ['segment', 'C', 'A']],
    givens: [{ type: 'measure', angle: 'A', value: '50' }] }, 'find ∠C');
  assert.strictEqual(cmd, 'figure new ; point A (0, 0) ; point B (4, 0) ; point C (2, 3) ; segment AB ; segment BC ; segment CA ; given ∠A = 50 ; find ∠C');
});


const near = (a, b, e = 1e-6) => Math.abs(a - b) < e;
t('constructed points are computed exactly and follow their parents', () => {
  const fig = { points: { A: [0, 0], B: [10, 0], C: [0, 6] }, objects: [['segment', 'A', 'B'], ['segment', 'A', 'C']],
    defs: { D: { type: 'on', obj: ['segment', 'A', 'B'], t: 0.4 }, M: { type: 'mid', a: 'B', b: 'C' }, H: { type: 'foot', p: 'C', obj: ['segment', 'A', 'B'] } } };
  F.resolveDefs(fig);
  assert.ok(near(fig.points.D[0], 4) && near(fig.points.D[1], 0));
  assert.deepStrictEqual(fig.points.M, [5, 3]);
  assert.ok(near(fig.points.H[0], 0) && near(fig.points.H[1], 0));
  fig.points.B = [20, 0]; F.resolveDefs(fig);
  assert.ok(near(fig.points.D[0], 8), 'D slid with B');
  assert.deepStrictEqual(fig.points.M, [10, 3]);
});
t('line–circle, circle–circle, bisector, tangent and parallel constructions', () => {
  const pts = { O: [0, 0], A: [5, 0], P: [-8, 0], Q: [8, 0], X: [10, 0] };
  const hits = F.lineCircle(pts, ['circle', 'O', 'A'], ['line', 'P', 'Q']);
  assert.strictEqual(hits.length, 2); assert.ok(near(hits[0][0], -5) && near(hits[1][0], 5));
  assert.strictEqual(F.lineCircle(pts, ['circle', 'O', 'A'], ['segment', 'Q', 'X']).length, 0);
  const cc = F.circleCircle({ O: [0, 0], A: [5, 0], R: [6, 0], S: [11, 0] }, ['circle', 'O', 'A'], ['circle', 'R', 'S']);
  assert.strictEqual(cc.length, 2); assert.ok(near(cc[0][0], 3) && near(Math.abs(cc[0][1]), 4));
  const f = { points: { O: [0, 0], A: [5, 0], V: [0, 0], B: [4, 0], C: [0, 4], T: [0, 0], Q: [0, 0], U: [1, 1], W: [3, 2] },
    defs: { D: { type: 'bis', v: 'V', a: 'B', c: 'C' }, T: { type: 'tan', circle: ['circle', 'O', 'A'], k: 1 }, Q: { type: 'par', p: 'U', a: 'V', b: 'W', k: 1 } } };
  F.resolveDefs(f);
  assert.ok(near(f.points.D[0], f.points.D[1]), 'bisector of a right angle is the diagonal');
  assert.ok(near(f.points.T[0], 5) && near(f.points.T[1], 5), 'tangent at A is perpendicular to OA');
  assert.deepStrictEqual(f.points.Q, [4, 3]);
});
t('overlapping triangles are all found', () => {
  const pr = F.PRESETS.overlap, fig = JSON.parse(JSON.stringify(pr)); F.resolveDefs(fig);
  const tris = F.findTriangles(fig);
  ['ABC', 'ABD', 'ACD', 'BCD', 'ABE', 'BCE', 'CDE', 'ADE'].forEach((x) => assert.ok(tris.indexOf(x) >= 0, x + ' missing: ' + tris));
  assert.strictEqual(tris.length, 8);
  const cev = JSON.parse(JSON.stringify(F.PRESETS.cevian)); F.resolveDefs(cev);
  assert.deepStrictEqual(F.findTriangles(cev).sort(), ['ABC', 'ABD', 'ACD']);
});
t('snapping picks nice fractions only when close, and parses what people type', () => {
  assert.strictEqual(F.snapT(0.334, 300, 8).nice, '1/3');
  assert.strictEqual(F.snapT(0.4, 300, 8).nice, '2/5');
  assert.strictEqual(F.snapT(0.43, 300, 8).nice, null);
  assert.ok(near(F.parseFraction('1/3'), 1 / 3) && near(F.parseFraction('40%'), 0.4) && near(F.parseFraction('2:3'), 0.4) && F.parseFraction('abc') === null);
});
t('deleting a point removes what was built from it; deleting a line removes points that sat on it', () => {
  const fig = { points: { A: [0, 0], B: [10, 0], D: [4, 0], C: [0, 5], M: [2, 0] }, objects: [['segment', 'A', 'B'], ['segment', 'A', 'C'], ['segment', 'C', 'D']],
    givens: [{ type: 'congruent_segments', a: 'AD', b: 'DB' }],
    defs: { D: { type: 'on', obj: ['segment', 'A', 'B'], t: 0.4 }, M: { type: 'mid', a: 'A', b: 'D' } } };
  const gone = F.removePoint(JSON.parse(JSON.stringify(fig)), 'D'); assert.deepStrictEqual(gone.sort(), ['D', 'M']);
  const f2 = JSON.parse(JSON.stringify(fig)); F.removeObject(f2, 0);
  assert.ok(!f2.points.D && !f2.points.M && f2.points.A && f2.points.C);
});
t('the command rebuilds constructions in an order the Python side accepts', () => {
  const fig = JSON.parse(JSON.stringify(F.PRESETS.cevian)); F.resolveDefs(fig);
  assert.strictEqual(F.buildCommand(fig, 'find ∠ADC'),
    'figure new ; point A (0, 0) ; point B (9, 0) ; point C (3, 6) ; segment AB ; segment BC ; segment CA ; point D on BC at 0.4 ; segment AD ; find ∠ADC');
  const ins = JSON.parse(JSON.stringify(F.PRESETS.inscribed)); F.resolveDefs(ins);
  const cmd = F.buildCommand(ins, '');
  assert.ok(cmd.indexOf('circle O through A') < cmd.indexOf('point B on circle O at 140'));
  assert.ok(F.parseGiven('AT tangent to circle O').type === 'tangent' && F.givenText({ type: 'tangent', a: 'AT', circle: 'O' }) === 'AT is tangent to circle O');
});


t('the editor understands the lengths / congruence / quadrilateral givens and the new constructed points', () => {
  const gs = ['AB = 5', '△ABC ≅ △DEF', '△ABC ~ △DEF', 'ABCD is a parallelogram', '∠ABC and ∠DEF are supplementary', 'CD is the perpendicular bisector of AB', 'AB > CD', '∠ABC > ∠DEF', '△ABC is equilateral'];
  gs.forEach((x) => { const g = F.parseGiven(x); assert.ok(g, x); assert.strictEqual(F.givenText(g), x); });
  const fig = JSON.parse(JSON.stringify(F.PRESETS.equilateral)); F.resolveDefs(fig);
  assert.ok(near(fig.points.G[0], 3) && near(fig.points.G[1], 6 * Math.sqrt(3) / 2));
  assert.strictEqual(F.buildCommand(fig, ''), 'figure new ; point A (0, 0) ; point B (6, 0) ; segment AB ; equilateral G on AB ; segment AG ; segment BG');
});

let JSDOM;
try { ({ JSDOM } = require('jsdom')); } catch (e) { console.log('  skip  jsdom not installed (editor mount test)'); console.log(`\n${n} figure tests passed`); process.exit(0); }
const dom = new JSDOM('<div id="r"></div>', { pretendToBeVisual: true });
global.document = dom.window.document;
const root = dom.window.document.getElementById('r');
dom.window.SVGSVGElement.prototype.createSVGPoint = function () { return { x: 0, y: 0, matrixTransform() { return { x: this.x, y: this.y }; } }; };
dom.window.SVGSVGElement.prototype.getScreenCTM = () => ({ inverse: () => ({}) });
t('the editor mounts with a figure, shows givens, marks and results, and builds the command', () => {
  const ctl = F.mount(root, {
    figure: { points: { A: [-5, -2], B: [5, 2], C: [-3, 4], D: [3, -4], E: [0, 0] }, objects: [['segment', 'A', 'B'], ['segment', 'C', 'D']],
      givens: [{ type: 'measure', angle: 'AEC', value: '50' }] },
    angles: [{ name: '∠AEC', value: '50' }, { name: '∠CEB', value: null }],
    proof: [{ statement: 'm∠AEC = 50°', reason: 'Given' }], goal: { mode: 'find', text: '∠CEB' } }, {});
  assert.strictEqual(root.querySelectorAll('.lf-obj').length, 2);
  assert.strictEqual(root.querySelectorAll('.lf-lbl').length, 5);
  assert.strictEqual(root.querySelectorAll('.lf-g').length, 1);
  assert.strictEqual(root.querySelectorAll('.lf-proof tr').length, 2);
  assert.ok(ctl.command().endsWith('find ∠CEB'));
  const calls = [];
  const el2 = dom.window.document.createElement('div');
  F.mount(el2, { figure: { points: {}, objects: [], givens: [] } }, { run: (c) => calls.push(c) });
  el2.querySelector('.lf-go').click();
  assert.deepStrictEqual(calls, ['figure new']);
});

t('the editor: clicking on a segment makes a point that stays on it, dragging slides it, Undo works', () => {
  const el = dom.window.document.createElement('div');
  const ctl = F.mount(el, { figure: JSON.parse(JSON.stringify(F.PRESETS.triangle)) }, {});
  const fig = ctl.figure();
  assert.strictEqual(el.querySelectorAll('.lf-chip').length, 1, 'one triangle listed');
  const svg = el.querySelector('svg');
  // screen position of the middle of AB, exactly: fitView centres on the points, so use the editor's own mapping via a click at the SVG coordinates
  // (the test stubs map client → svg 1:1)
  function click(x, y) { const ev = new dom.window.Event('pointerdown'); ev.clientX = x; ev.clientY = y; svg.dispatchEvent(ev); }
  const xs = [...svg.querySelectorAll('circle.lf-pt')].map((c) => [+c.getAttribute('cx'), +c.getAttribute('cy')]);
  const A = xs[0], B = xs[1];
  ctl.setTool('point');
  click((A[0] + B[0]) / 2 + 3, A[1] + 2);               // near the middle of AB (snaps to 1/2)
  const names = Object.keys(fig.points);
  assert.strictEqual(names.length, 4);
  const D = names[3];
  assert.strictEqual(fig.defs[D].type, 'on');
  assert.strictEqual(fig.defs[D].t, 0.5, 'snapped to the exact half');
  assert.deepStrictEqual(fig.points[D], [4, 0]);
  // moving B drags D along
  fig.points.B = [10, 0]; F.resolveDefs(fig);
  assert.ok(near(fig.points[D][0], 5));
  assert.ok(ctl.command().indexOf('point D on AB at 0.5') > 0);
  ctl.undo();
  assert.strictEqual(Object.keys(ctl.figure().points).length, 3);
});
t('the editor draws circles and marks constructions', () => {
  const el = dom.window.document.createElement('div');
  F.mount(el, { figure: JSON.parse(JSON.stringify(F.PRESETS.tangent)) }, {});
  assert.strictEqual(el.querySelectorAll('circle.lf-circ').length, 1);
  assert.ok(el.querySelectorAll('path.lf-mark').length >= 1, 'right-angle mark for the tangent');
  const el2 = dom.window.document.createElement('div');
  F.mount(el2, { figure: JSON.parse(JSON.stringify(F.PRESETS.overlap)) }, {});
  assert.strictEqual(el2.querySelectorAll('.lf-chip').length, 8);
});
console.log(`\n${n} figure tests passed`);

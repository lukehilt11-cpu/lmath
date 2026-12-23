# lmath

**Math that shows its work.** Type a problem the way you'd write it; lmath answers in exact fractions and radicals, explains every step, and draws the graph.

```text
lmath> 2x^2+3x-1=0
┌───────────────────────────────────────────────────────┐
│ Solve: 2x² + 3x - 1 = 0                               │
├───────────────────────────────────────────────────────┤
│ Step 1: Write in standard form  ax² + bx + c = 0      │
│         2x² + 3x - 1 = 0                              │
│ Step 2: Identify the coefficients                     │
│         a = 2,  b = 3,  c = -1                        │
│ Step 3: Find the discriminant  D = b² − 4ac           │
│         D = (3)² − 4(2)(-1) = 17                      │
│   ↳ D > 0: two real solutions                         │
│ Step 4: Use the quadratic formula  x = (−b ± √D) / 2a │
│         x = (-3 ± √17) / 4                            │
│                                                       │
│ ✓ x = (-3 ± √17)/4                                    │
│   x ≈ 0.280776   or   x ≈ -1.78078                    │
└───────────────────────────────────────────────────────┘
lmath> plot x^2-4x+3        (opens an interactive graph; intercepts and vertex are labelled)
```

Covers Algebra 1 & 2, Geometry, conic sections, trig, Pre-Calc, Calculus, linear algebra, statistics, number theory, physics/chemistry helpers, finance, unit conversion, and practice worksheets.

> **Beta.** This is the **1.4 beta** — mainly a rebuilt geometry figure solver (see [RELEASE_NOTES.md](RELEASE_NOTES.md) for what's new, and the *known limits* there). Betas are marked **Pre-release** on the Releases page. Please try it on real problems and report anything that looks wrong, with the exact command you typed.

**Try it without installing:** the project website runs the real engine in your browser (Pyodide). **Other programs** can use it too, through the HTTP API in [API.md](API.md).

## Install

Download from the **Releases** page (a beta is marked **Pre-release**; GitHub's "Latest" label skips pre-releases, so open the full list):

| | |
|---|---|
| Windows | `lmath-<version>-setup.exe` (the installer asks whether you want lmath, lmath Remote, or both) or `…-windows.zip` (portable, has both) |
| Mac (Apple Silicon) | `lmath-<version>-macos.dmg` → open it → drag **lmath** (and/or **lmath remote**) to Applications (see the note below the table) |
| Any computer with Python | `lmath-remote-<version>.zip` — the same prompt through your lmath API server (see [API.md](API.md)) |
| From source | `pip install -r requirements/runtime.txt` then `python source/engine.py` |

The Mac app isn't signed by Apple, so macOS asks before the first launch: open lmath once, then **System Settings → Privacy & Security → Open Anyway**. It opens a Terminal window (lmath is a text program), and your saved functions are kept in `~/Library/Application Support/lmath`.

## Using it

Just type. Anything that isn't a command is treated as math:

| You type | lmath does |
|---|---|
| `3/4 + 5/6` | exact arithmetic → `19/12` |
| `2x+3=11` | solves it, with steps |
| `r = 5` then `circle r` | variables (`25π`, never `78.5398`) |
| `f(x) = 3x+1` then `f(2)`, `plot f` | your own functions (saved between sessions) |
| `help` / `help solve` | every command, generated from the code |
| `ans` | the previous answer, set by calc, expand, simplify, factor, deriv, integ, limit, taylor, slope, det, solve and system (`ans = 5` is not allowed) |
| `ans1`, `ans2`, … | the separate solutions from the last `solve` / `system`; they stay until the next one |
| `factor x^2-5x+6 && solve ans=0` | chains commands with `&&`: each step is echoed as `[1/2] …` and the chain stops at the first step that fails |
| `solve (x+1)/(x-2)=3`, `solve sqrt(x+2)=x`, `solve 5^x=20`, `solve log(x)+log(x-3)=1`, `solve sin(2x)=sqrt(3)/2` | step-by-step methods for rational (LCD, extraneous roots), radical (isolate, raise, check), exponential/log (same base or logs, domain check) and trig equations (reference angle, quadrants, all solutions in [0, 2π)) |
| `factor x^3-8`, `factor x^3+2x^2-9x-18` | sum/difference of cubes and factoring by grouping, with the pairing shown |
| `radical sqrt(72)`, `radical 2sqrt(18)+sqrt(8)`, `radical 3/(2+sqrt(5))` | simplify and combine radicals, rationalize (monomial or conjugate) |
| `substitute y=2x+1 ; 3x+y=11` | solve a system by substitution (also works with a quadratic) |
| `ftrans x^2 \| -2f(x-3)+1` | explain a function transformation and move the parent's key points |
| `rtri a=3 b=4`, `rtri c=10 A=30`, `rtri 30-60-90 short=4` | right triangles: Pythagorean theorem, special triangles, trig ratios |
| `plot a*x^2+b*x+c` | letters you haven't defined become **sliders**; `with a=2 b=-1` sets the start values |
| `plot x^3-3x tangent at 1`, `… normal at 1` | tangent / normal line and the point of tangency |
| `plot x^2 area from 0 to 2`, `plot sin(x) riemann from 0 to 3 n=6 method=left` | shaded area (with the exact integral) and Riemann rectangles (left, right, mid, trap) |
| `plot x^2-4 table step=1` | a table of values beside the graph |
| `scatter 1 2 3 4 5 \| 1 4 9 16 25 quad` | best-fit curve: `line`, `quad`, `cubic`, `exp`, `power`, `log`, with R² |
| `figure new ; preset cross ; given ∠AEC = 3x+10 ; given ∠DEB = 5x-20 ; find ∠AEC` | the **figure solver**: angles from the drawing + your givens, with reasons and a two-column proof |
| `figure edit` | opens the **drawing editor**: points that stay on their segment or circle, midpoints, perpendiculars, parallels, bisectors, tangents, circles, a list of every (overlapping) triangle, Undo. It writes the `figure …` command for you |
| `figure theorems` | the list of postulates and theorems the solver can use as reasons (✓ now, · planned) |

Everyday notation works: `2x`, `(x+1)(x-1)`, `x^2`, `0.25`, `35%`, `√12`, `π`, `|2x-1|`, `sin(30°)`, `3+2i`. `log` is base 10, `ln` is natural.
Boxes wrap to your window width (tables and matrices are never re-flowed); in a very narrow window they switch to an open layout without side borders. `ans` is saved between sessions.
`steps off` turns the explanations off. `settings` lists the command libraries; `settings calculus` turns one off (hiding it from `help`) or back on, and your choice is remembered — handy for keeping a class to the topics it has covered. `worksheet quad 8` makes a printable problem list with an answer key. `ask …` (optional) turns plain English into lmath commands — set a free `GEMINI_API_KEY` first; the AI only chooses commands, it never does the arithmetic and nothing it writes is run as code.

### Building figures (the figure command)

Points can be *constructed*, so they stay exactly where they belong when something else moves:

| Command | What it makes |
|---|---|
| `point D on AB at 1/3` | a point 1/3 of the way from A to B (`at 0.4`, `at 40%`, `ratio 2:3`; with nothing it uses 0.4, so it is not the midpoint by accident) |
| `midpoint M of AB` | the midpoint (the solver knows AM ≅ MB) |
| `intersect P of AB and CD` | where two lines, segments or rays cross |
| `foot F from P to AB` | the foot of the perpendicular (draws PF; the solver knows PF ⊥ AB) |
| `parallel Q through P to AB` | a line through P parallel to AB (through Q) |
| `bisect ∠BAC as D` | the bisector ray AD |
| `circle O through A` / `circle O radius 5` / `circle O (2, 1) radius 3` | a circle |
| `point P on circle O at 60` | a point on a circle, 60° around from the positive x-axis |
| `tangent T at A of circle O` | the tangent at A (draws AT and the radius OA) |
| `intersect X Y of AB and circle O` | both crossings (`second` picks just the other one) |
| `delete D` | removes D and anything built from it |
| `triangles` | lists every triangle in the figure, overlapping ones included |

Circles come with the circle theorems: every radius is congruent (so triangles with two radii are isosceles), a tangent is perpendicular to the radius, an angle in a semicircle is 90°, and central and inscribed angles are tied to the arcs they cut off. Arcs are written `⌒AB` (the shorter arc), e.g. `find ⌒AB`. Givens can also say `AT tangent to circle O`.

**Lengths, congruence, similarity, quadrilaterals.** Segment lengths are unknowns just like angles: `given AB = 5`, `find CD`. A figure is also searched for congruent and similar triangles, so a proof can run SSS/SAS/ASA/AAS/HL → CPCTC → a length or angle:

| You write | The solver uses |
|---|---|
| `given ABCD is a parallelogram` (also `rhombus`, `rectangle`, `square`, `kite`, `trapezoid`, `isosceles trapezoid`, `quadrilateral`, `polygon`) | the theorems for that shape (opposite sides, diagonals, base angles, polygon angle sums, …) |
| `given △ABC ≅ △DEF`, `△ABC ~ △DEF`, `△ABC is equilateral` | CPCTC / proportional sides |
| `given ∠1 and ∠2 are complementary` / `supplementary`, `AB > CD`, `CD is the perpendicular bisector of AB` | the angle-pair theorems, the Hinge Theorem, the Perpendicular Bisector Theorem |
| `prove △ABC ≅ △DEF`, `prove △ABC ~ △DEF`, `prove AB ≅ CD`, `prove AB ∥ CD` | a two-column proof; a parallel proof uses the converses of the angle theorems and of the Side-Splitter Theorem |
| `prove M is the midpoint of AB`, `prove AD bisects ∠BAC`, `prove ABCD is a rhombus` … | the converse theorems |
| `prove AB + BC > AC`, `prove BC > EF`, `figure sides 3 4 8` | the Triangle Inequality Theorem and its converse, the Hinge Theorem and its converse |
| `equilateral G on AB`, `copy R on VW equal XY` | draw lines by compass and straightedge (the Ruler Postulate for copying a length; an equilateral triangle needs no angle at all) |

`figure theorems` lists the 114 postulates and theorems the solver knows; every ✓ has a test that produces it in a real proof. **Constructions.** When the givens alone don't settle a `find` or `prove`, the solver looks for an auxiliary construction by itself, then solves the extended figure with the same theorems as any other proof (no trigonometry, and no protractor). Every construction is a *line* that could be drawn exactly with a compass and straightedge, and it is worded that way: "Draw line EF through E parallel to line AB", "Draw ray BD bisecting ∠ABC", "Draw segment BG along ray BD with BG = AB", "Extend line AG and line BC until they meet at H". (The compass circles are never drawn.) It tries joining points, an equilateral triangle on a segment, copying a length onto a ray, a median to a midpoint, a perpendicular, an angle bisector, a parallel through a point, and extending two lines until they meet. Constructions that stay inside the figure are tried first, ones whose new points land on lines already there are preferred, and among the solutions found it keeps the one with the fewest lines and drops every line the proof doesn't use. `construct off` turns this off, `construct 90` allows up to 90 seconds (the default is 60). Before it searches, and before every answer, the figure is adjusted numerically so the numeric givens hold exactly (keeping the orientation of your drawing); an answer that disagrees with that numeric model is flagged instead of shown quietly.

You never need coordinates: `triangle ABC ; D on AC ; E on CB ; segment DB ; segment AE ; F = DB meets AE ; given ∠EBD = 20 …` builds a figure from constructions alone (`figure preset langley` is exactly that figure). The solver fits the drawing to your givens, so what you see is **drawn to scale**, and it is **stood upright**: the first side you named (AB in `triangle ABC`) lies along the bottom with A on the left and B on the right, and the third corner is on top. A figure is only ever turned and moved, never mirrored to get there, and a drawing you gave coordinates for is left exactly as you drew it.

**Two engines, one command.** Behind `figure` there are two proof engines, and for every `find` or `prove` both are asked:

- the **figure solver** chases angles and lengths through the figure, shows the step-by-step algebra, and builds its own helper points (equilateral triangles, copied lengths, perpendiculars, …);
- the **theorem prover** reads *claims*: `prove ∠AGH + ∠CHG = 180`, `prove AM = 1/2 AB`, proportions (`prove AD/DB = AE/EC`), inequalities, "is between", "is inside ∠…", parallel / perpendicular conclusions, similar and congruent triangles, quadrilaterals and circles, and it prefers the shortest textbook route.

The clearer proof is shown. The figure solver keeps the step-by-step box unless the prover's proof is clearly shorter (at most 60% of the length), a statement is never listed twice, and if the two ever disagree about a value the figure solver is trusted. When the givens alone settle nothing, the solver's construction search runs first, then the prover's helper lines. A proof is only shown if every letter in it is a point of your figure or one the proof introduces. A figure that merely *looks* like an isosceles trapezoid is not treated as one (a parallelogram fits "AB ∥ CD and AD ≅ BC" too), so say `given ABCD is an isosceles trapezoid`. `engine figure`, `engine prover` or `engine both` (the default) picks who answers. There is no trigonometry in either engine.

**How hard problems are searched.** When the givens alone don't settle a question, the solver looks for helper lines the way a person scans a diagram: it tries things (equal lengths copied onto a ray, equilateral triangles, parallels, perpendiculars, bisectors, midpoints, extended lines), ranks them by the coincidences they create in the figure drawn to scale, and checks each with the solver. It checks with the *cheap* reasoning first (angle chasing, congruence, isosceles) and brings in similarity and proportions only if that finds nothing, and the prover's own helper-line search gets a turn too. Among the constructions that work, the one with the shortest proof wins. If it stops without an answer, the search simply ran out of ideas it knows, not out of rules: the more you tell it (equal sides, a right angle) the more it can do.

More ways to say things: `∠ABC + ∠DEF = 180` as a given, `PT is tangent at T`, `circle O through T`, `polygon ABCDE`, `F = DB meets AE`, and corner givens like `∠A = 50` when exactly two drawn lines leave that point.

**Beta limits.** Hard construction problems can take up to a minute (`construct <seconds>` changes the limit, `construct off` turns the search off) and a few are not solved; it says so instead of guessing. Proofs that need helper lines can be long. When it answers the answer has been right in every test so far, but check anything that matters.

In the editor, click a segment with the Point tool to put a point on it (it snaps to halves, thirds, quarters, … and tells you which), drag it to slide it along, or click a point in Move mode and type exactly where it should be.

## Repository layout

```text
.github/workflows/build.yml   manual build + release + website (asks for a version number)
.gitignore
build.py                      builds for the computer you're on (runs source/build.bat or source/build.sh)
unbuild.py                    removes build files — or the whole project, after a pushed-check
data/                         saved functions, history, last graph (created at run time; git-ignored)
docs/                         documentation and the website (GitHub Pages)
  README.md  API.md           the docs
  RELEASE_NOTES.md            what's new in the current release (becomes the GitHub release text — rewrite it before each release)
  index.html  style.css  app.js   the website
icons/                        app icons (drawn by source/make_icons.py)
requirements/                 runtime.txt · build.txt · api.txt
source/
  engine.py                   the prompt (start here)
  lmath/                      the math package
    parse.py                  ONE reader for everything typed (SymPy, implicit ×, exact decimals)
    fmt.py                    exact-first printing (√, π, x², fractions)
    session.py                variables, functions, settings, saving
    registry.py               @command table → help, typo suggestions, website cheat sheet
    results.py                machine-readable results and the one-line "result"
    figure*.py                the figure solver: model, angle/length rules, reasons catalogue, fit, constructions
    prover*.py                the theorem prover (its own figure model); prover_bridge.py is the translation layer
    commands/                 algebra, algebra2, geometry, conics, trig, calculus, linalg, stats, …
    assets/                   grapher.js/.css — the interactive graph (shared by app and website)
    webapi.py                 what the website calls
  lmath_api/                  the Flask Blueprint API: keys, sessions, safe worker process (see API.md)
  remote/                     lmath_remote.py + .bat/.sh — the API client (attached to each release)
  build.bat  build.sh         the quiet build scripts
  make_icons.py  make_macapp.py  make_web.py  lmath.spec  installer.iss
tests/                        python -m unittest discover -s tests   (+ node tests for the graph, the figure editor and the site)
  random_figures.py           random problems with independently computed answers (test_figure_random.py: an answer is never wrong)
  prover_support/             scaffolding for the theorem prover's own test file (test_prover_theorems.py: every theorem on the list)
```

## Develop

```bash
pip install -r requirements/runtime.txt
python source/engine.py                       # run
python -m unittest discover -s tests          # the Python tests (about 3½ minutes: the figure solver's search is tested for real)
npm install --no-save jsdom && node tests/grapher.test.js && node tests/grapher.dom.test.js && node tests/figure.test.js
python source/make_web.py && python -m http.server -d docs     # preview the website at localhost:8000
```

Adding a command is one function:

```python
@command("area", "Geometry", "area <w> <h>", "Area of a rectangle.", examples=("area 3 4",))
def area(ctx, a):
    w, h = (ctx.number(t) for t in a.words[:2])
    box("Area", [mstr(w * h)])
```

It then appears in `help`, in typo suggestions, and on the website's cheat sheet — and the test suite runs its example automatically.

### Build

```bash
python build.py        # Windows → releases/…-setup.exe + …-windows.zip   Mac → releases/…-macos.dmg (Linux → .tar.gz)
python unbuild.py --clean   # delete build leftovers only (build/, dist/, releases/)
python unbuild.py           # delete EVERYTHING (this whole folder) — only if all work is committed AND pushed
```

`source/build.bat` installs Inno Setup with `winget` if it's missing, and leaves only the finished files in `releases/`.

### Release & website (GitHub)

The workflow never runs on its own — only when you start it: **Actions → build → Run workflow**. It asks for a version number:

- **Version filled in** (e.g. `1.4.0`, or `1.4.0-beta.1` for a beta): tests, builds Windows and Mac, creates the GitHub release and publishes the website. The release text is `docs/RELEASE_NOTES.md` followed by GitHub's auto-generated list of changes. **Any version with a dash suffix (`-beta.1`, `-rc.1`) is published as a pre-release.** The version is stamped into the build, so you don't need to edit any file first (the number in `source/lmath/__init__.py` is only what a build from source reports).
- **Left blank**: tests and builds only. Nothing is released or published; download the builds from the run page to try them.

One-time setup: **Settings → Pages → Source: GitHub Actions**.

## Data folder

`data/state.json` (variables, functions, settings), `data/history.txt`, `data/graph.html`. Set `LMATH_DATA` to use another folder. If the program folder is read-only, lmath uses `~/.lmath/data`.

## Coming from v3

All v3 command names still work. What changed: input is read by one SymPy-based parser (so `2(x+1)`, `x(x+1)`, spaces, decimals just work); results are exact by default; `plot` opens an interactive browser graph (with `plot ascii …` for the terminal); steps are on by default; matrices and statistics are exact; `ask` returns commands instead of Python; `g` is 9.8 m/s² unless you pass `g=`.

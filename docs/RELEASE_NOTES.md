## lmath 1.4.0-beta.1

This is a **beta**: the geometry figure solver was rebuilt, and I'd like it tried on real problems before it becomes the stable release. Everything else works as before.

### What's new — geometry figures (`figure`)

- **Two engines, one command.** A step-by-step angle-and-length solver (which can build its own helper lines) and a theorem prover now answer every `find` / `prove` together, and the clearer proof is shown. The step-by-step algebra is kept unless the prover's proof is clearly shorter. `engine figure | prover | both` picks who answers.
- **No coordinates needed.** `triangle ABC ; D on AC ; E on CB ; F = DB meets AE ; given …` builds a figure from constructions alone. It is fitted to your givens so it is **drawn to scale**, and **stood upright** — your first side on the bottom, left to right, never mirrored. A drawing you gave coordinates for is left exactly as drawn.
- **More things to prove.** Angle sums (`prove ∠AGH + ∠CHG = 180`), ratios (`prove AD/DB = AE/EC`), `AM = 1/2 AB`, inequalities, "is between", "is inside ∠…", parallel / perpendicular / congruent / similar conclusions, quadrilaterals and circles — every theorem on the class list works as a reason.
- **Helper lines.** When the givens alone don't settle a question it looks for constructions (equal lengths copied onto a ray, equilateral triangles, parallels, perpendiculars, bisectors, midpoints, extended lines), cheap rules first, and keeps the one with the shortest proof. A proof only uses points that are in your figure or that the proof itself introduces.
- **Your letters.** `find ∠ACB` answers about ∠ACB, and no statement is ever listed twice in a proof.
- **More ways to say things:** `∠ABC + ∠DEF = 180` as a given, `PT is tangent at T`, `circle O through T`, `polygon ABCDE`, `F = DB meets AE`, `∠A = 50` for a corner.
- **Rigour.** A figure that merely *looks* like an isosceles trapezoid isn't treated as one (a parallelogram fits "AB ∥ CD and AD ≅ BC" too) — say `given ABCD is an isosceles trapezoid`.
- The drawing editor reads the new givens too.

### Fixes

- `prove ∠AED = 90` crashed (and it is the form the error message suggests).
- A false "numeric check" warning on the simplest triangle problem, and corner givens like `∠A = 50` were ignored when drawing to scale.
- A valid, fully determined figure could fail to be fitted to scale from some starting shapes; it now retries from others.
- Two separate figures that happened to lie on one horizontal line could confuse each other.
- A point typed on a segment wasn't always recognised as being on it.
- `PT is tangent to circle O at T` ignored the "at T".

### Known limits (please tell me about these)

- **Hard construction problems can take up to a minute**, and a few aren't solved at all — it says so rather than guessing. When it answers, the answer has been right in every test so far, but that is no guarantee: **check anything that matters**.
- Proofs that need helper lines can be long.
- The theorem prover and the step-by-step solver sometimes phrase the same fact differently.

### Reporting a problem

Open an issue with the **exact command line** you typed (copy it from the prompt) and what you expected. For a figure drawn in the editor, the command it generates is enough.

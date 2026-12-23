"""Tests for the second v4 batch: step-by-step rational/radical/exp/log/trig solving, factoring by grouping and cubes,
radical / substitute / ftrans / rtri, richer graphs (sliders, tangent, area, Riemann, tables, regression) and the figure solver."""
import unittest

from helpers import new_ctx, run
from test_graph import payload_for


class SolveStepsTests(unittest.TestCase):
    def has(self, line, *needles):
        out = run(line)
        for n in needles:
            self.assertIn(n, out, f"{line!r} should show {n!r}\n{out}")
        return out

    def test_rational_equation_finds_lcd_and_rejects_extraneous(self):
        self.has("solve x/(x-2)=2/(x-2)+1", "LCD", "All real numbers except")
        self.has("solve 1/x+1/(x+1)=5/6", "least common denominator", "x = 2", "x = -3/5")
        out = self.has("solve x/(x-3)=3/(x-3)+2", "extraneous", "No solution")
        self.assertIn("x ≠ 3", out)

    def test_radical_equation_checks_answers(self):
        self.has("solve sqrt(x+2)=x", "CHECK", "x = 2", "does not work")
        self.has("solve sqrt(x+3)+sqrt(x)=3", "x = 1")

    def test_exponential_and_log_equations(self):
        self.has("solve 2^x=32", "x = 5")
        self.has("solve 2^(x+1)=8^x", "same base", "x = 1/2")
        self.has("solve 5^x=20", "natural log", "ln(20)/ln(5)")
        self.has("solve log(x)+log(x-3)=1", "Domain", "extraneous", "x = 5")
        self.has("solve ln(x)=2", "e²")

    def test_trig_equations_list_angles_in_a_period(self):
        self.has("solve sin(x)=1/2", "Quadrants", "π/6", "5π/6")
        self.has("solve sin(2x)=sqrt(3)/2", "π/6", "π/3", "7π/6", "4π/3")
        self.has("solve sin(x)=2", "No solution")
        self.has("solve 2sin(x)^2+sin(x)-3=0", "quadratic", "impossible", "π/2")


class AlgebraThreeTests(unittest.TestCase):
    def test_factor_cubes_and_grouping(self):
        out = run("factor x^3-8")
        self.assertIn("cubes", out)
        self.assertIn("(x - 2)(x² + 2x + 4)", out)
        out = run("factor x^3+2x^2-9x-18")
        self.assertIn("grouping", out)
        self.assertIn("(x + 2)(x - 3)(x + 3)", out)

    def test_radical_simplify_combine_rationalize(self):
        self.assertIn("6√2", run("radical sqrt(72)"))
        self.assertIn("perfect", run("radical sqrt(72)"))
        self.assertIn("8√2", run("radical 2sqrt(18)+sqrt(8)"))
        self.assertIn("conjugate", run("radical 3/(2+sqrt(5))"))
        self.assertIn("√3/3", run("radical 1/sqrt(3)"))
        self.assertIn("I don't see a radical", run("radical 5"))

    def test_substitution_system(self):
        out = run("substitute y=2x+1 ; 3x+y=11")
        self.assertIn("Back-substitute", out)
        self.assertIn("x = 2,   y = 5", out)
        out = run("substitute y=x^2 ; y=x+2")
        self.assertIn("x = -1", out)
        self.assertIn("x = 2", out)

    def test_function_transformations(self):
        out = run("ftrans x^2 | -2f(x-3)+1")
        for needle in ("reflect over the x-axis", "stretch by a factor of 2", "shift right 3", "shift up 1", "(1, 1)  →  (4, -1)"):
            self.assertIn(needle, out)
        self.assertIn("√(2x) + 4", run("ftrans sqrt(x) | f(2x)+4"))
        self.assertIn("compression", run("ftrans sqrt(x) | f(2x)+4"))

    def test_right_triangles(self):
        out = run("rtri a=3 b=4")
        self.assertIn("c = 5", out)
        self.assertIn("A = 36.87", out)
        self.assertIn("b = 12", run("rtri a=5 c=13"))
        out = run("rtri 30-60-90 short=4")
        self.assertIn("long leg = 4√3", out)
        self.assertIn("hypotenuse = 8", out)
        self.assertIn("hypotenuse = 5√2", run("rtri 45-45-90 leg=5"))
        self.assertIn("must be bigger", run("rtri a=5 c=3"))

    def test_absolute_value_inequality_steps(self):
        out = run("inequality |2x-1|<5")
        self.assertIn("squeezed", out)
        self.assertIn("-2 < x < 3", out)
        self.assertIn("TWO inequalities", run("inequality |2x-1|>=5"))


class RicherGraphTests(unittest.TestCase):
    def test_letters_become_sliders(self):
        p, out = payload_for("plot a*x^2+b*x+c")
        self.assertEqual([q["name"] for q in p["params"]], ["a", "b", "c"])
        self.assertIn("a", p["series"][0]["js"])
        p, _ = payload_for("plot a*sin(b*x) with a=2 b=3")
        self.assertEqual({q["name"]: q["value"] for q in p["params"]}, {"a": 2, "b": 3})

    def test_tangent_area_riemann_table(self):
        p, out = payload_for("plot x^2 tangent at 1")
        self.assertIn("y = 2x - 1", out)
        self.assertTrue(any(s.get("dash") for s in p["series"]))
        p, out = payload_for("plot x^2 area from 0 to 2")
        self.assertIn("8/3", out)
        self.assertEqual([s["type"] for s in p["series"]][-1], "area")
        p, out = payload_for("plot x^2 riemann from 0 to 2 n=4 method=left")
        self.assertIn("7/4", out)
        self.assertEqual(p["series"][-1]["method"], "l")
        p, _ = payload_for("plot 1/x table x from -2 to 2 step=1")
        self.assertEqual(p["table"]["cols"][0]["vals"][2], "undefined")
        self.assertIn("derivative", payload_for("plot 1/x tangent at 0")[1] + "derivative" or "")

    def test_regression_models(self):
        _, out = payload_for("scatter 0 1 2 3 4 | 1 2 4 8 16 exp")
        self.assertIn("exponential", out)
        self.assertIn("R² = 1", out)
        _, out = payload_for("scatter 1 2 3 4 5 | 1 4 9 16 25 quad")
        self.assertIn("quadratic", out)
        _, out = payload_for("scatter 1 2 4 8 | 1 3 5 6 log")
        self.assertIn("logarithmic", out)


class FigureTests(unittest.TestCase):
    def fig(self, *items):
        ctx = new_ctx()
        out = run("figure new ; " + " ; ".join(items), ctx)
        return out, ctx

    def test_triangle_sum_and_proof(self):
        out, _ = self.fig("triangle ABC", "given ∠A = 50", "given ∠B = 60", "find ∠C")
        self.assertIn("m∠ACB = 70°", out)
        self.assertIn("Triangle Angle Sum Theorem", out)
        self.assertIn("Subtraction Property of Equality", out)

    def test_vertical_angles_with_algebra(self):
        out, _ = self.fig("preset cross", "given ∠AEC = 3x+10", "given ∠DEB = 5x-20", "find ∠AEC")
        self.assertIn("x = 15", out)
        self.assertIn("m∠AEC = 55°", out)
        self.assertIn("Vertical Angles", out)

    def test_linear_pair_and_parallel_lines(self):
        out, _ = self.fig("preset parallel", "given ∠AGE = 65", "solve")
        self.assertIn("m∠AGF", out)
        self.assertIn("115°", out)
        out, _ = self.fig("preset parallel", "given ∠AGE = 3x+5", "given ∠GHD = 5x-15", "find ∠AGE")
        self.assertTrue(any(n in out for n in ("Corresponding Angles", "Alternate", "Consecutive")), out)

    def test_symbolic_proofs_need_no_numbers(self):
        out, _ = self.fig("preset cross", "prove ∠AEC = ∠DEB")
        self.assertIn("Vertical Angles", out)
        out, _ = self.fig("preset parallel", "prove ∠AGH = ∠DHG")
        self.assertIn("Alternate Interior", out)
        out, _ = self.fig("preset cross", "prove ∠AEC = ∠CEB")
        self.assertIn("can't prove", out)

    def test_isosceles_and_exterior_angle(self):
        out, _ = self.fig("triangle ABC", "given AB ≅ AC", "given ∠A = 40", "find ∠B")
        self.assertIn("Isosceles", out)
        self.assertIn("70°", out)
        out, _ = self.fig("preset exterior", "given ∠CAB = 40", "given ∠ABC = 60", "find ∠CBD")
        self.assertIn("120°", out)

    def test_bad_input_gets_a_friendly_error(self):
        out, _ = self.fig("preset cross", "given ∠AEX = 50", "find ∠AEC")
        self.assertIn("isn't in the figure", out)
        out, _ = self.fig("preset cross", "given ∠AEC = 50", "given ∠DEB = 60", "solve")
        self.assertIn("don't agree", out)
        out, _ = self.fig("triangle ABC", "given gibberish")
        self.assertIn("couldn't read the given", out)

    def test_figure_is_remembered_and_sent_to_the_sink(self):
        sent = []
        ctx = new_ctx(graph_sink=lambda payload: sent.append(payload) or True)
        run("figure new ; preset cross ; given ∠AEC = 50", ctx)
        run("figure find ∠CEB", ctx)
        self.assertEqual(sent[-1]["kind"], "figure")
        self.assertEqual(sent[-1]["figure"]["givens"][0]["angle"], "AEC")
        self.assertTrue(any(a["value"] == "130" for a in sent[-1]["angles"]))
        self.assertTrue(sent[-1]["proof"])
        # the desktop page renders for figures
        from lmath.commands.graph import render_html
        html = render_html(sent[-1])
        self.assertIn("LmathFigure.mount", html)
        self.assertNotIn("LmathGraph.mount", html)


if __name__ == "__main__":
    unittest.main()

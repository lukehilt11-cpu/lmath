"""The one-line "result" string every API response carries (works without Flask)."""
import unittest

import helpers  # noqa: F401
from helpers import new_ctx
from lmath.results import run_structured

# command → the exact result string clients get
RESULTS = [
    ("solve x^2-5x+6=0", "x = 2 or x = 3"),
    ("solve 2x+3=11", "x = 4"),
    ("solve 2x^2+3x-1=0", "x = (-3 ± √17)/4"),
    ("solve |2x-1|=5", "x = 3 or x = -2"),
    ("solve x^2+4=0", "x = ±2i"),
    ("solve sin(x)=1/2", "x = π/6 or x = 5π/6"),
    ("solve 3(x+1)=3x+3", "All real numbers (the sides are always equal)"),
    ("system 2x+3y=6 ; x-y=1", "x = 9/5, y = 4/5"),
    ("3/4+5/6", "19/12"),
    ("calc sqrt(48)", "4√3"),
    ("factor 6x^2+11x-10", "(3x - 2)(2x + 5)"),
    ("expand (x+2)^3", "x³ + 6x² + 12x + 8"),
    ("simplify (x^2-9)/(x+3)", "x - 3 (for x ≠ -3)"),
    ("inequality -3<2x+1<=7", "-2 < x ≤ 3"),
    ("slope (0,3) (4,-1)", "slope = -1; y = -x + 3"),
    ("deriv x^3+2x", "3x² + 2"),
    ("integ x^2+3x", "x³/3 + 3x²/2 + C"),
    ("integ sin(x) from 0 to pi", "2"),
    ("limit (x^2-1)/(x-1) at 1", "2"),
    ("limit 1/x at 0", "does not exist"),
    ("trig 30", "sin = 1/2, cos = √3/2, tan = √3/3, csc = 2, sec = 2√3/3, cot = √3"),
    ("linreg 1 2 3 | 3 5 7", "y = 2x + 1; r = 1"),
    ("polydiv x^3-2x^2+x-3 | x-1", "Quotient: x² - x; Remainder: -3"),
    ("quadform 1 -4 13", "x = 2 ± 3i"),
    ("det [[1,2],[3,4]]", "det = -2"),
    ("inv [[4,7],[2,6]]", "det = 10; A⁻¹ = [ 3/5 -7/10 ] [ -1/5 2/5 ]"),
    ("gcd 48 18", "gcd(48, 18) = 6"),
    ("prime 91", "Prime: NO; Factors: 7 × 13"),
    ("balance H2 + O2 -> H2O", "2H2 + O2 → 2H2O"),
    ("kine u=0 a=9.8 t=3", "s = 441/10; u = 0; v = 147/5; a = 49/5; t = 3"),
    ("identify 4x^2+9y^2-16x+18y-11=0", "Ellipse: (x - 2)²/9 + (y + 1)²/4 = 1"),
    ("circle2 x^2+y^2-4x+6y-12=0", "Circle: (x - 2)² + (y + 3)² = 25"),
    ("ellipsec 0 0 5 3", "x²/25 + y²/9 = 1"),
    ("units 5 ft cm", "5 ft = 152.4 cm"),
    ("plot x^2-4x+3", "Graph of y = x² - 4x + 3"),
    ("r = 5", "r = 5"),
    ("f(x) = 3x+1", "f(x) = 3x+1"),
]


class ResultTests(unittest.TestCase):
    def test_result_strings(self):
        ctx = new_ctx()
        for line, want in RESULTS:
            r = run_structured(ctx, line)
            self.assertTrue(r["ok"], line)
            self.assertEqual(r["result"], want, line)

    def test_every_catalog_example_has_a_nonempty_string_result(self):
        from lmath.registry import ORDERED
        ctx = new_ctx()
        for cmd in ORDERED:
            if not cmd.web:
                continue
            for ex in cmd.examples:
                r = run_structured(ctx, ex)
                self.assertTrue(r["ok"], ex)
                self.assertIsInstance(r["result"], str, ex)
                self.assertTrue(r["result"].strip(), f"{ex!r} has an empty result")
                self.assertLess(len(r["result"]), 1100, ex)
                self.assertNotIn("≈ ≈", r["result"], ex)

    def test_result_is_present_in_every_output_mode(self):
        for mode in ("structured", "text", "both"):
            r = run_structured(new_ctx(), "solve x^2=4", output=mode)
            self.assertEqual(r["result"], "x = -2 or x = 2", mode)
        self.assertNotIn("data", run_structured(new_ctx(), "1+1", output="text"))
        self.assertIn("┌", run_structured(new_ctx(), "solve x^2=4", output="text")["text"])

    def test_result_is_null_when_the_command_fails(self):
        r = run_structured(new_ctx(), "solve")
        self.assertFalse(r["ok"])
        self.assertIsNone(r["result"])
        self.assertIn("message", r["error"])

    def test_decimals_stay_out_of_exact_results(self):
        self.assertNotIn("≈", run_structured(new_ctx(), "calc sqrt(2)")["result"])
        self.assertNotIn("≈", run_structured(new_ctx(), "circle 5")["result"])
        self.assertIn("≈", run_structured(new_ctx(), "x^3-2x-5=0")["result"])      # only when no exact form exists


if __name__ == "__main__":
    unittest.main()

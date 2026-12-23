"""The engine against problems it has never seen: random figures whose true answers are computed independently (see random_figures.py).
The property that matters: an answer, when given, is correct. And most of them should be solved, quickly."""
import re
import unittest

import random_figures as RF
from helpers import new_ctx, run
from lmath import figure as F
from lmath import figure_ideal as I


def attempt(problem, budget):
    ctx = new_ctx()
    run(f"figure new ; construct {budget}", ctx)
    out = run(problem["cmd"], ctx)
    name = problem["id"].split(":")[1]
    found = re.findall(rf"m∠(?:{name}|{name[::-1]}) = (-?\d+(?:\.\d+)?)°", " ".join(out.split()))
    return (float(found[-1]) if found else None), out


class RandomFigures(unittest.TestCase):
    PROBLEMS = RF.problems(14, seed=2024)

    def test_an_answer_is_never_wrong_and_most_are_found(self):
        wrong, solved = [], 0
        for p in self.PROBLEMS:
            got, _ = attempt(p, budget=5)
            if got is None:
                continue
            solved += 1
            if got != p["answer"]:
                wrong.append((p["id"], p["answer"], got))
        self.assertEqual(wrong, [], "the engine gave an answer that is not the true value")
        self.assertGreaterEqual(solved, 10, f"only {solved} of {len(self.PROBLEMS)} solved")

    def test_every_one_of_them_can_be_fitted_to_scale(self):
        """The figure is adjusted until the givens hold exactly; a valid, fully determined figure always can be (it used to fail from some starts)."""
        for p in self.PROBLEMS + RF.problems(14, seed=7):
            ctx = new_ctx()
            run(p["cmd"].rsplit(" ; find", 1)[0], ctx)
            self.assertIsNotNone(I.fit(F.Figure.from_dict(ctx.figure)), p["id"])


class Coincidences(unittest.TestCase):
    def test_two_separate_figures_on_one_horizontal_line_do_not_interact(self):
        """A point is tied to the extension of a line only when it is part of the same drawing (the ends of AC happened to lie on the line PR)."""
        out = run("figure new ; point A (-5, 0) ; point B (0, 0) ; point C (5, 0) ; point D (3, 4) ; point P (15, 0) ; point Q (20, 0) ; "
                  "point R (25, 0) ; point S (21, 5) ; segment AC ; segment BD ; segment PR ; segment QS ; given ∠DBC ≅ ∠SQR ; prove ∠ABD = ∠PQS", new_ctx())
        self.assertIn("Supplementary Angles Theorem", out)

    def test_a_capital_that_starts_a_word_is_not_a_point(self):
        out = run("figure new ; point A (0, 0) ; point B (8, 0) ; point C (3, 5) ; segment AB ; segment BC ; segment CA ; "
                  "given AB = 8 ; given BC = 7 ; given CA = 6 ; prove triangle ABC", new_ctx())
        self.assertIn("Converse of the Triangle Inequality Theorem", out)


class Search(unittest.TestCase):
    def test_a_construction_is_found_with_the_cheap_rules_first(self):
        p = {"id": "a110b30x20y70:CED", "answer": 40, "cmd": "figure new ; triangle ABC ; D on AC ; E on CB ; segment DB ; segment AE ; segment DE ; "
             "F = DB meets AE ; given ∠CAB = 110 ; given ∠CBA = 30 ; given ∠DBA = 20 ; given ∠EAB = 70 ; find angle CED"}
        got, out = attempt(p, budget=20)
        self.assertEqual(got, 40.0)
        self.assertIn("Construction", out)


if __name__ == "__main__":
    unittest.main()

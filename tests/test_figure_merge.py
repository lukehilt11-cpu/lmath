"""The two figure engines working as one: the angle solver and the theorem prover answer behind one `figure` command, in one grammar,
and a figure the user never gave coordinates for is drawn to scale and stood upright."""
import math
import unittest

from helpers import new_ctx, run
from lmath import figure as F
from lmath.commands import figure as FC


def drawn(line):
    """(printed output, the figure the editor was sent) for one command line."""
    sent = []
    ctx = new_ctx()
    ctx.graph_sink = lambda payload: sent.append(payload) or True
    out = run(line, ctx)
    return out, (sent[-1]["figure"] if sent else None)


def squash(text):
    return " ".join(text.split())


class Upright(unittest.TestCase):
    def test_langley_stands_on_its_first_side_and_is_not_mirrored(self):
        _, fig = drawn("figure new ; preset langley ; find angle ACB")
        P = fig["points"]
        self.assertAlmostEqual(P["A"][1], 0, places=6)
        self.assertAlmostEqual(P["B"][1], 0, places=6)
        self.assertLess(P["A"][0], P["B"][0], "A is on the left, B on the right")
        self.assertGreater(P["C"][1], 1, "C is above AB")
        self.assertGreater(P["D"][1], 0)
        self.assertGreater(P["E"][1], 0)

    def test_it_is_drawn_to_scale(self):
        _, fig = drawn("figure new ; preset langley ; find angle ACB")
        P = fig["points"]

        def ang(p, v, q):
            a, b = (P[p][0] - P[v][0], P[p][1] - P[v][1]), (P[q][0] - P[v][0], P[q][1] - P[v][1])
            return math.degrees(math.acos((a[0] * b[0] + a[1] * b[1]) / (math.hypot(*a) * math.hypot(*b))))
        self.assertAlmostEqual(ang("E", "B", "D"), 20, places=3)
        self.assertAlmostEqual(ang("D", "B", "A"), 60, places=3)
        self.assertAlmostEqual(ang("E", "A", "B"), 70, places=3)
        self.assertAlmostEqual(ang("C", "A", "E"), 10, places=3)

    def test_the_first_side_is_the_bottom_whatever_its_letters(self):
        _, fig = drawn("figure new ; triangle PQR ; given ∠P = 30 ; given ∠Q = 100 ; find ∠R")
        P = fig["points"]
        self.assertAlmostEqual(P["P"][1], 0, places=6)
        self.assertAlmostEqual(P["Q"][1], 0, places=6)
        self.assertGreater(P["Q"][0], P["P"][0])
        self.assertGreater(P["R"][1], 0)

    def test_a_drawing_the_user_gave_coordinates_for_is_left_alone(self):
        _, fig = drawn("figure new ; point A (5, 5) ; point B (1, 9) ; point C (9, 12) ; segment AB ; segment BC ; segment CA ; given ∠A = 40 ; given ∠C = 60 ; find ∠B")
        self.assertEqual(fig["points"]["A"], [5.0, 5.0])
        self.assertEqual(fig["points"]["B"], [1.0, 9.0])

    def test_turning_never_moves_a_constructed_point(self):
        fig = F.Figure()
        FC.apply_item(None, fig, "triangle ABC")
        FC.apply_item(None, fig, "midpoint M of BC")
        FC.apply_item(None, fig, "foot H from A to BC")
        for n in "ABC":
            x, y = fig.points[n]
            fig.points[n] = (x + 3 * y, y - x)            # skew it so it needs turning
        fig.resolve()
        from lmath import figure_ideal as I
        up = I.upright(fig)
        self.assertAlmostEqual(math.dist(up.points["M"], ((up.points["B"][0] + up.points["C"][0]) / 2, (up.points["B"][1] + up.points["C"][1]) / 2)), 0, places=6)
        self.assertAlmostEqual(up.points["A"][1], 0, places=6)
        self.assertAlmostEqual(up.points["B"][1], 0, places=6)


class OneGrammar(unittest.TestCase):
    def test_your_letters_come_back(self):
        out, _ = drawn("figure new ; preset langley ; find angle ACB")
        self.assertIn("m∠ACB = 20°", squash(out))
        self.assertNotIn("DCE", out)

    def test_angle_sums_can_be_given_and_proved(self):
        out, _ = drawn("figure new ; preset parallel ; prove ∠AGH + ∠CHG = 180")
        self.assertIn("Consecutive Interior Angles Theorem", out)

    def test_prove_an_angle_equals_a_number_no_longer_crashes(self):
        out, _ = drawn("figure new ; point A (-5, 0) ; point B (5, 0) ; point C (0, -4) ; point D (0, 4) ; point E (0, 0) ; segment AB ; segment CD ; "
                       "given AB ⊥ CD ; prove ∠AED = 90")
        self.assertNotIn("Something went wrong", out)
        self.assertIn("Two-column proof", out)

    def test_a_proportion_claim_is_read(self):
        out, _ = drawn("figure new ; triangle ABC ; D on AB at 1/3 ; E on AC at 1/3 ; segment DE ; given DE ∥ BC ; prove AD/DB = AE/EC")
        self.assertIn("Two-column proof", out)

    def test_shorthand_for_where_two_lines_cross(self):
        out, fig = drawn("figure new ; triangle ABC ; D on AC ; E on CB ; segment DB ; segment AE ; F = DB meets AE ; show")
        self.assertIn("F", fig["points"])
        self.assertEqual(fig["defs"]["F"]["type"], "inter")

    def test_tangent_at_a_point(self):
        out, _ = drawn("figure new ; point O (0,0) ; point T (5,0) ; point P (5,8) ; circle O through T ; segment OT ; segment PT ; segment OP ; "
                       "given PT is tangent at T ; given ∠TOP = 58 ; find ∠OPT")
        self.assertIn("m∠OPT = 32°", squash(out))

    def test_polygon_draws_its_sides(self):
        _, fig = drawn("figure new ; point A (0,0) ; point B (4,0) ; point C (5,3) ; point D (1,4) ; polygon ABCD ; show")
        self.assertEqual({tuple(o[1:]) for o in fig["objects"]}, {("A", "B"), ("B", "C"), ("C", "D"), ("D", "A")})

    def test_the_simplest_problem_has_no_false_alarm(self):
        out, _ = drawn("figure new ; triangle ABC ; given ∠A = 50 ; given ∠B = 60 ; find ∠C")
        self.assertIn("m∠ACB = 70°", squash(out))
        self.assertNotIn("Numeric check", out)


class Rigour(unittest.TestCase):
    TRAP = ("point A (0, 0) ; point B (10, 0) ; point C (8.1, 4.08) ; point D (1.9, 4.08) ; segment AB ; segment BC ; segment CD ; segment DA ; ")

    def test_equal_legs_and_parallel_bases_are_not_enough_for_an_isosceles_trapezoid(self):
        out, _ = drawn("figure new ; engine prover ; " + self.TRAP + "given AB ∥ CD ; given AD ≅ BC ; given ∠DAB = 65 ; find ∠ABC")
        self.assertIn("I can't prove", out)          # a parallelogram fits too, and there the answer is 115°

    def test_told_it_is_an_isosceles_trapezoid_the_theorem_does_it(self):
        out, _ = drawn("figure new ; engine prover ; " + self.TRAP + "given ABCD is an isosceles trapezoid ; given ∠DAB = 65 ; find ∠ABC")
        self.assertIn("Isosceles Trapezoid Base Angles Theorem", out)
        self.assertIn("m∠ABC = 65°", squash(out))

    def test_a_parallelogram_gives_the_supplement(self):
        out, _ = drawn("figure new ; " + self.TRAP + "given ABCD is a parallelogram ; given ∠DAB = 65 ; find ∠ABC")
        self.assertIn("m∠ABC = 115°", squash(out))


class Engines(unittest.TestCase):
    def test_the_engine_switch(self):
        for engine in ("figure", "prover", "both"):
            out, _ = drawn(f"figure new ; engine {engine} ; triangle ABC ; given ∠A = 50 ; given ∠B = 60 ; find ∠C")
            self.assertIn("m∠ACB = 70°", squash(out), engine)
        out, _ = drawn("figure new ; engine figure ; preset parallel ; prove ∠AGH + ∠CHG = 180")
        self.assertNotIn("Two-column proof", out)     # the angle solver alone doesn't read that claim

    def test_the_solver_keeps_its_step_by_step_when_both_answer(self):
        out, _ = drawn("figure new ; triangle ABC ; given right ∠C ; given AC = 6 ; given BC = 8 ; find AB")
        self.assertIn("Step 1", out)

    def test_a_long_proof_gives_way_to_a_clearly_shorter_one_and_values_must_agree(self):
        long_rows = [(f"s{i}", "r") for i in range(20)]
        short_rows = [(f"t{i}", "r") for i in range(6)]
        a = FC.Answer("find", "x", long_rows, val=F.sp.Integer(5))
        b = FC.Answer("find", "x", short_rows, val=F.sp.Integer(5), source="prover")
        self.assertIs(FC._pick(a, b), b)
        b2 = FC.Answer("find", "x", short_rows, val=F.sp.Integer(6), source="prover")
        self.assertIs(FC._pick(a, b2), a, "if they disagree the figure solver is trusted")
        c = FC.Answer("find", "x", [(f"u{i}", "r") for i in range(13)], val=F.sp.Integer(5), source="prover")
        self.assertIs(FC._pick(a, c), a, "a slightly shorter proof isn't worth giving up the step-by-step box")

    def test_a_statement_is_said_once(self):
        rows = FC.compact_rows([("a = b", "Given"), ("b = c", "Given"), ("a  =  b", "Substitution"), ("", "x")])
        self.assertEqual(rows, [("a = b", "Given"), ("b = c", "Given")])


class HelperLines(unittest.TestCase):
    def test_every_new_point_is_introduced_where_the_reader_meets_it(self):
        from lmath import prover_bridge as PB
        from lmath import prover_figure as PF
        base = PF.Figure({"A": (0, 0), "B": (4, 0), "C": (0, 4), "D": (4, 4)}, [("segment", "A", "B")], [])
        trial = PF.Figure({"A": (0, 0), "B": (4, 0), "C": (0, 4), "D": (4, 4), "P": (2, 2)},
                          [("segment", "A", "B"), ("segment", "A", "D"), ("segment", "B", "C")], [])
        out = PB._introduce_points(base, trial, ["Draw AD", "Draw BC"])
        self.assertEqual(out, ["Draw AD", "Draw BC", "Label P, where AD crosses BC."])

    def test_a_point_that_cannot_be_placed_keeps_the_original_steps(self):
        from lmath import prover_bridge as PB
        from lmath import prover_figure as PF
        base = PF.Figure({"A": (0, 0), "B": (4, 0)}, [("segment", "A", "B")], [])
        trial = PF.Figure({"A": (0, 0), "B": (4, 0), "Z": (9, 9)}, [("segment", "A", "B")], [])
        self.assertEqual(PB._introduce_points(base, trial, ["Draw AB"]), ["Draw AB"])

    def test_the_prover_alone_solves_a_langley_with_its_own_helper_lines(self):
        ctx = new_ctx()
        ctx.construct_budget = 60
        out = run("figure new ; point A (0, 28.3564) ; point B (-5, 0) ; point C (5, 0) ; point D (2.6604, 13.2683) ; point E (-3.2635, 9.8481) ; "
                  "segment AB ; segment AC ; segment BC ; segment BD ; segment CE ; segment DE ; given ∠DBC = 60 ; given ∠ECB = 50 ; "
                  "given ∠ABD = 20 ; given ∠ACE = 30 ; given AB = AC ; engine prover ; find ∠BDE", ctx)
        flat = squash(out)
        self.assertIn("m∠BDE = 30°", flat)
        self.assertIn("Label", out)                        # every letter the proof uses has been introduced
        self.assertIn("Construction (Parallel Postulate)", out)


class Wording(unittest.TestCase):
    def test_a_long_numeric_chain_says_which_statements_it_combines(self):
        from lmath import figure as FG
        self.assertEqual(FG._ranges([1, 2, 3, 7, 9, 10]), "1–3, 7, 9, 10")
        self.assertEqual(FG._ranges([4]), "4")
        self.assertEqual(FG._said_once([("a", "x"), ("a ", "y"), ("b", "z")]), [("a", "x"), ("b", "z")])


if __name__ == "__main__":
    unittest.main()

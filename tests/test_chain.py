"""`ans` (the previous answer, including from boxed results) and several commands on one line with &&."""
import tempfile
import unittest

import helpers  # noqa: F401
from helpers import new_ctx, run
from lmath.results import run_structured
from lmath.session import Context


class AnsTests(unittest.TestCase):
    def test_ans_after_calc_and_across_lines(self):
        ctx = new_ctx()
        run("calc 4", ctx)
        self.assertIn("= 16", run("calc ans^2", ctx))
        self.assertIn("= 17", run("ans+1", ctx))

    def test_ans_from_factor_expand_simplify_deriv_integ(self):
        ctx = new_ctx()
        run("expand (x+1)^2", ctx)
        self.assertIn("2x + 2", run("deriv ans", ctx))
        run("expand (x+1)^2", ctx)
        self.assertIn("x³/3 + x² + x + C", run("integ ans", ctx))
        run("factor x^2-5x+6", ctx)
        self.assertIn("x = 2", run("solve ans=0", ctx))
        run("simplify (x^2-9)/(x+3)", ctx)
        self.assertIn("= x - 3", run("calc ans", ctx))

    def test_solutions_become_ans_and_numbered_answers(self):
        ctx = new_ctx()
        run("solve x^2-5x+6=0", ctx)
        self.assertIn("= 2", run("calc ans1", ctx))
        self.assertIn("= 3", run("calc ans2", ctx))
        self.assertIn("= 5", run("calc ans1+ans2", ctx))
        run("solve 2x+3=11", ctx)
        self.assertIn("= 8", run("calc ans*2", ctx))

    def test_system_gives_each_variable(self):
        ctx = new_ctx()
        run("system x+y=7 ; x-y=1", ctx)
        self.assertIn("= 4", run("calc ans1", ctx))
        self.assertIn("= 3", run("calc ans2", ctx))

    def test_ans_is_taken_from_boxed_results(self):
        ctx = new_ctx()
        run("gcd 48 18", ctx)
        self.assertIn("= 12", run("calc ans*2", ctx))
        run("det [[1,2],[3,4]]", ctx)
        self.assertIn("= -1", run("calc ans+1", ctx))
        run("circle 5", ctx)
        self.assertIn("= -1", run("calc ans", ctx))

    def test_ans_before_any_answer_is_explained(self):
        self.assertIn("previous answer", run("calc ans+1"))
        self.assertIn("built-in name", run("ans = 5"))

    def test_ans_is_remembered_between_sessions(self):
        with tempfile.TemporaryDirectory() as d:
            run("calc 7/3", Context(data_dir=d))
            self.assertIn("= 7/3", run("calc ans", Context(data_dir=d)))


class ChainTests(unittest.TestCase):
    def test_pipeline_uses_ans(self):
        out = run("factor x^2-5x+6 && solve ans=0")
        self.assertIn("[1/2] factor x^2-5x+6", out)
        self.assertIn("[2/2] solve ans=0", out)
        self.assertIn("(x - 2)(x - 3)", out)
        self.assertIn("x = 2  or  x = 3", out)

    def test_several_calcs(self):
        out = run("calc 2+3 && calc ans*2 && calc ans-1")
        for want in ("= 5", "= 10", "= 9"):
            self.assertIn(want, out)

    def test_solutions_flow_forward(self):
        self.assertIn("= 5", run("solve x^2-5x+6=0 && calc ans1+ans2"))

    def test_a_failing_step_stops_the_line(self):
        out = run("calc 1/0 && calc 5")
        self.assertIn("stopped", out)
        self.assertNotIn("[2/2] calc 5", out)

    def test_spaces_and_blank_parts_are_forgiven(self):
        self.assertIn("= 6", run("calc 2*3&&"))
        self.assertIn("= 4", run("  calc 2+2   "))

    def test_chains_through_the_api_return_the_last_result(self):
        r = run_structured(new_ctx(), "factor x^2-5x+6 && solve ans=0")
        self.assertTrue(r["ok"])
        self.assertEqual(r["result"], "x = 2 or x = 3")
        self.assertEqual(r["command"], "solve")
        self.assertGreaterEqual(len(r["blocks"]), 2)

    def test_chain_respects_turned_off_libraries(self):
        ctx = new_ctx()
        run("settings calculus off", ctx)
        self.assertIn("turned off", " ".join(run("calc 4 && deriv x^2", ctx).split()))


if __name__ == "__main__":
    unittest.main()

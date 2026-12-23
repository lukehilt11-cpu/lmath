"""Result boxes: fit the window, never break the frame, never lose words."""
import re
import unittest

import helpers  # noqa: F401
from helpers import new_ctx, run
from lmath import boxes


class BoxTests(unittest.TestCase):
    def tearDown(self):
        boxes.set_width(None)

    def test_every_box_fits_the_window_at_many_widths(self):
        sample = ["help", "solve 2x^2+3x-1=0", "describe 3 5 7 7 10 12 14 20 21 30", "inv [[4,7],[2,6]]", "factor 6x^2+11x-10",
                  "identify 4x^2+9y^2-16x+18y-11=0", "polygon 6 side 5", "primes 400", "units 5 ft cm"]
        for width in (40, 52, 64, 80, 100, 120):
            boxes.set_width(width)
            ctx = new_ctx()
            run("settings calculus linalg stats geometry trig conics off", ctx)
            for line in sample:
                for l in run(line, ctx).splitlines():
                    self.assertLessEqual(boxes.dwidth(l), width, f"{line!r} at width {width}: {l!r}")

    def test_frame_stays_intact_and_every_row_has_the_same_width(self):
        boxes.set_width(60)
        ctx = new_ctx()
        run("settings all off", ctx)
        rows = run("help", ctx).splitlines()
        self.assertTrue(rows[0].startswith("┌") and rows[-1].startswith("└"))
        self.assertEqual(len({boxes.dwidth(r) for r in rows}), 1, "rows are different widths")
        for r in rows[3:-1]:
            self.assertTrue(r.startswith("│") and r.endswith("│"), r)

    def test_wrapping_loses_no_words(self):
        boxes.set_width(48)
        ctx = new_ctx()
        run("settings algebra algebra2 calculus linalg stats geometry trig conics numtheory science finance units practice graphs off", ctx)
        words = re.sub(r"[│\s]+", " ", " ".join(run("help", ctx).splitlines()[3:-1])).split()
        for w in ("Hidden", "(turned", "off):", "algebra,", "graphs,", "settings"):
            self.assertIn(w, words)

    def test_steps_keep_a_hanging_indent(self):
        rows = boxes.render("T", ["Step 3: " + "word " * 30, "        " + "x + " * 40 + "1"], width=50).splitlines()
        cont = [r for r in rows[3:-1] if not r.startswith("│ Step") and "word" in r][0]
        self.assertTrue(cont.startswith("│         "), cont)

    def test_tables_and_matrices_are_not_reflowed(self):
        out = boxes.render("Matrix", ["[ 1000000  2000000  3000000  4000000 ]", "[ 5000000  6000000  7000000  8000000 ]"], width=30)
        self.assertNotIn("┌", out)
        self.assertIn("[ 1000000  2000000  3000000  4000000 ]", out)
        self.assertTrue(boxes.render("Matrix", ["[ 1  2 ]", "[ 3  4 ]"], width=60).startswith("┌"))

    def test_pre_flag_for_tables(self):
        wide = "x" + " " * 5 + "│ " + "y" * 70
        self.assertNotIn("┌", boxes.render("Table", [wide], width=50, pre=True))
        self.assertIn("┌", boxes.render("Table", [wide], width=50, pre=False))

    def test_very_narrow_windows_fall_back_to_an_open_layout(self):
        out = boxes.render("Solve", ["x = 2 or x = 3"], width=30)
        self.assertNotIn("┌", out)
        self.assertIn("x = 2 or x = 3", out)

    def test_ascii_frames(self):
        import os
        os.environ["LMATH_ASCII"] = "1"
        try:
            out = boxes.render("T", ["hello"], width=40)
        finally:
            del os.environ["LMATH_ASCII"]
        self.assertTrue(out.startswith("+-") and "|" in out and "┌" not in out)

    def test_display_width(self):
        self.assertEqual(boxes.dwidth("abc"), 3)
        self.assertEqual(boxes.dwidth("√π²"), 3)
        self.assertEqual(boxes.dwidth("日本"), 4)
        self.assertEqual(boxes.dwidth("e\u0301"), 1)

    def test_long_title_and_long_words(self):
        for r in boxes.render("T" * 200, ["a" * 200], width=40).splitlines():
            self.assertLessEqual(boxes.dwidth(r), 40)

    def test_default_width_when_not_a_terminal(self):
        self.assertEqual(boxes.terminal_width(), boxes.DEFAULT_WIDTH)
        boxes.set_width(72)
        self.assertEqual(boxes.terminal_width(), 72)

    def test_structured_blocks_are_not_affected_by_wrapping(self):
        from lmath.results import run_structured
        boxes.set_width(40)
        r = run_structured(new_ctx(), "solve 2x^2+3x-1=0")
        self.assertIn("x = (-3 ± √17)/4", r["result"])
        self.assertTrue(any("Use the quadratic formula" in s["text"] for s in r["blocks"][0]["steps"]))


if __name__ == "__main__":
    unittest.main()

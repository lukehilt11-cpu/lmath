"""Tests for the figure construction layer: points that stay on their segment, circles and circle theorems,
overlapping triangles, the reasons catalogue, and that the editor's commands rebuild the same figure in Python."""
import json
import os
import shutil
import subprocess
import re
import unittest

from helpers import new_ctx, run
from lmath import figure as F
from lmath import figure_reasons as R

HERE = os.path.dirname(os.path.abspath(__file__))


def fig_run(*items):
    ctx = new_ctx()
    out = run("figure new ; " + " ; ".join(items), ctx)
    return out, ctx


class ConstructionTests(unittest.TestCase):
    def test_point_on_a_segment_is_exact_and_follows_its_parents(self):
        f = F.Figure()
        f.add_point("A", 0, 0)
        f.add_point("B", 10, 0)
        f.add_object("segment", "A", "B")
        f.add_def("D", {"type": "on", "obj": ["segment", "A", "B"], "t": 0.4})
        f.add_def("M", {"type": "mid", "a": "A", "b": "B"})
        self.assertEqual(f.points["D"], (4.0, 0.0))
        f.points["B"] = (20.0, 0.0)
        f.resolve()
        self.assertEqual((f.points["D"], f.points["M"]), ((8.0, 0.0), (10.0, 0.0)))
        g = F.Figure.from_dict(f.to_dict())
        self.assertEqual(g.defs["D"]["t"], 0.4)

    def test_on_syntax_variants(self):
        for spec, t in (("at 1/3", 1 / 3), ("at 0.25", 0.25), ("at 40%", 0.4), ("ratio 2:3", 0.4), ("", 0.4)):
            _, ctx = fig_run("segment AB" if False else "point A (0,0)", "point B (10,0)", "segment AB", f"point D on AB {spec}".strip())
            self.assertAlmostEqual(ctx.figure["defs"]["D"]["t"], t, places=6, msg=spec)
        out, _ = fig_run("point A (0,0)", "point B (10,0)", "point D on AB")
        self.assertIn("isn't drawn", out)
        out, _ = fig_run("point A (0,0)", "point B (10,0)", "segment AB", "point D on AB at 3/2")
        self.assertIn("between its ends", out)

    def test_overlapping_triangles_and_exterior_angle(self):
        out, _ = fig_run("triangle ABC", "point D on BC at 1/3", "segment AD", "given ∠B = 50", "given ∠BAD = 20", "find ∠ADC")
        self.assertIn("m∠ADC = 70°", out)
        out, _ = fig_run("triangle ABC", "midpoint M of BC", "segment AM", "triangles")
        for t in ("△ABC", "△ABM", "△ACM"):
            self.assertIn(t, out)

    def test_midpoint_foot_parallel_constructions_carry_their_facts(self):
        out, _ = fig_run("triangle ABC", "foot H from A to BC", "given ∠B = 50", "find ∠BAH")
        self.assertIn("m∠BAH = 40°", out)
        self.assertIn("Perpendicular Lines Form Right Angles Theorem", out)
        out, _ = fig_run("triangle ABC", "point D on BC at 1/3", "parallel Q through D to AB", "intersect E of DQ and AC", "given ∠A = 40", "find ∠CED")
        self.assertIn("m∠CED = 40°", out)
        self.assertIn("Corresponding Angles Postulate", out)
        out, _ = fig_run("triangle ABC", "midpoint M of AB", "segment CM", "given CA ≅ CB", "given ∠A = 40", "find ∠B")
        self.assertIn("40°", out)
        self.assertIn("Isosceles Triangle Theorem", out)

    def test_bisector_construction(self):
        out, _ = fig_run("triangle ABC", "bisect ∠BAC as D", "given ∠BAC = 80", "find ∠BAD")
        self.assertIn("m∠BAD = 40°", out)
        self.assertIn("Angle Bisector Theorem", out)

    def test_friendly_errors(self):
        out, _ = fig_run("point A (0,0)", "point B (5,5)", "segment AB", "point A on AB")
        self.assertIn("already exists", out)
        out, _ = fig_run("circle O radius 5 through P", "point P on circle O")
        self.assertIn("already exists", out)
        out, _ = fig_run("circle O radius 5 through P", "point A on circle O at 0")
        self.assertIn("on top of P", out)
        out, _ = fig_run("point A (0,0)", "point B (4,0)", "point C (0,4)", "segment AB", "segment AC", "intersect P of AB and AC")
        self.assertNotIn("don't cross", out)         # they meet at A, which is fine
        out, _ = fig_run("point A (0,0)", "point B (4,0)", "point C (0,3)", "point D (4,3)", "segment AB", "segment CD", "intersect P of AB and CD")
        self.assertIn("don't cross", out)

    def test_delete_removes_dependents(self):
        _, ctx = fig_run("triangle ABC", "midpoint M of BC", "segment AM", "delete B")
        self.assertEqual(sorted(ctx.figure["points"]), ["A", "C"])
        self.assertEqual(ctx.figure["defs"], {})


class CircleTests(unittest.TestCase):
    BASE = ("circle O radius 5 through P", "point A on circle O at 20", "point B on circle O at 140", "point C on circle O at 250",
            "segment OA", "segment OB", "segment AB")

    def test_radii_make_isosceles_triangles(self):
        out, _ = fig_run(*self.BASE, "given ∠AOB = 100", "find ∠OAB")
        self.assertIn("40°", out)
        self.assertIn("all radii are congruent", out)

    def test_central_and_inscribed_angles(self):
        out, _ = fig_run(*self.BASE, "segment AC", "segment BC", "given ∠AOB = 100", "find ∠ACB")
        self.assertIn("m∠ACB = 50°", out)
        self.assertIn("Inscribed Angle Theorem", out)
        self.assertIn("Central Angle Theorem", out)
        out, _ = fig_run(*self.BASE, "segment AC", "segment BC", "given ∠AOB = 100", "find ⌒AB")
        self.assertIn("m⌒AB = 100°", out)

    def test_inscribed_angle_on_the_minor_arc_uses_the_major_arc(self):
        # C sits on the short arc AB, so ∠ACB intercepts the long way round: 2·∠ACB + arc AB = 360
        out, _ = fig_run("circle O radius 5 through P", "point A on circle O at 20", "point B on circle O at 140", "point C on circle O at 80",
                         "segment OA", "segment OB", "segment AC", "segment BC", "given ∠AOB = 120", "find ∠ACB")
        self.assertIn("m∠ACB = 120°", out)

    def test_angle_in_a_semicircle(self):
        out, _ = fig_run("circle O radius 5 through A", "point B on circle O at 180", "point C on circle O at 100", "segment AB", "segment AC", "segment BC", "find ∠ACB")
        self.assertIn("m∠ACB = 90°", out)
        self.assertIn("Inscribed Angle Subtending a Diameter Theorem", out)

    def test_tangent_is_perpendicular_to_the_radius(self):
        out, _ = fig_run("circle O radius 5 through A", "tangent T at A of circle O", "segment OT", "given ∠AOT = 40", "find ∠ATO")
        self.assertIn("m∠ATO = 50°", out)
        self.assertIn("Tangent-Radius Theorem", out)
        out, _ = fig_run("circle O radius 5 through A", "point T (5, 5)", "segment OA", "segment AT", "segment OT", "given AT tangent to circle O", "given ∠AOT = 45", "find ∠ATO")
        self.assertIn("m∠ATO = 45°", out)

    def test_circle_intersections(self):
        _, ctx = fig_run("point A (-8,0)", "point B (8,0)", "segment AB", "point P (0,5)", "circle O (0,0) through P", "intersect X Y of AB and circle O")
        self.assertEqual((ctx.figure["points"]["X"][0], ctx.figure["points"]["Y"][0]), (-5.0, 5.0))
        _, ctx = fig_run("point A (-8,0)", "point B (8,0)", "segment AB", "point P (0,5)", "circle O (0,0) through P", "intersect Y of AB and circle O second")
        self.assertEqual(ctx.figure["points"]["Y"][0], 5.0)
        _, ctx = fig_run("circle O radius 5 through P", "point R (6, 0)", "circle R radius 5 through S", "intersect X Y of circle O and circle R")
        self.assertAlmostEqual(ctx.figure["points"]["X"][0], 3.0)
        self.assertAlmostEqual(abs(ctx.figure["points"]["X"][1]), 4.0)

    def test_arcs_do_not_break_older_figures(self):
        out, _ = fig_run("preset cross", "given ∠AEC = 50", "solve")
        self.assertIn("m∠AEC", out)
        self.assertNotIn("⌒", out)


class CatalogueTests(unittest.TestCase):
    def test_catalogue_has_the_whole_list(self):
        self.assertEqual(len(R.ALL), 114)
        self.assertEqual(len(set(R.ALL)), 114)
        self.assertTrue(R.IMPLEMENTED <= set(R.ALL))

    def test_theorems_command(self):
        out = run("figure theorems")
        self.assertIn("Inscribed Angle Theorem", out)
        self.assertIn("✓", out)
        self.assertIn("Pythagorean Theorem", out)


LANGLEY = ("point A (-10.5, -6.5)", "point B (-6, -6.5)", "point C (-8, 2.5)", "segment AC", "segment CB", "segment AB", "point D on AC at 0.6",
           "segment DB", "point E on CB at 0.25", "segment DE", "segment AE", "intersect F of DB and AE",
           "given ∠EBD = 20", "given ∠DBA = 60", "given ∠EAB = 70", "given ∠CAE = 10")


class BenchmarkTests(unittest.TestCase):
    """The teacher's acceptance prompts. They must keep running."""

    def test_find_angle_ACB_uses_the_letters_the_user_wrote(self):
        out, _ = fig_run(*LANGLEY, "find angle ACB")
        self.assertIn("m∠ACB = 20°", out)
        self.assertIn("m∠EBD = 20°", out)                    # his own letters, not whichever point happens to be nearest
        self.assertNotIn("m∠EBF", out)

    def test_find_angle_DEA_adventitious_angles(self):
        """Needs an auxiliary construction. It must be found by the solver, and the proof must stay synthetic (no trigonometry)."""
        out, _ = fig_run(*LANGLEY, "construct 100", "find angle DEA")
        flat = " ".join(out.split())
        self.assertIn("m∠DEA = 20°", flat)
        self.assertIn("Construction", flat)
        self.assertNotIn("Protractor", flat)
        self.assertNotIn("Mark ", flat)                     # constructions are drawn lines, not loose points
        for banned in ("Law of Sines", "Law of Cosines", "sin ", "cos "):
            self.assertNotIn(banned, flat)
        self.assertNotIn("I can't find", flat)
        self.assertNotIn("Solve the equations above together", flat)       # the last line names the statements it combines
        self.assertRegex(flat, r"solve statements [\d–, ]+ together")
        rows = [l for l in out.splitlines() if re.match(r"\s*\d+\. ", l)]
        statements = [l.split("│")[0].split(". ", 1)[1].strip() for l in rows]
        self.assertEqual(len(statements), len(set(statements)), "no statement is made twice")

    def test_without_constructions_it_says_so(self):
        out, _ = fig_run(*LANGLEY, "construct off", "find angle DEA")
        self.assertIn("I can't find", " ".join(out.split()))


class ConstructionSearchTests(unittest.TestCase):
    """The solver adds auxiliary constructions by itself, and checks its answers against a numeric model of the figure."""

    def test_parallel_through_a_point(self):
        out, _ = fig_run("point A (0,6)", "point B (8,6)", "point C (1,0)", "point D (9,0)", "point E (4,3)", "segment AB", "segment CD", "segment EA",
                         "segment EC", "given AB ∥ CD", "given ∠EAB = 30", "given ∠ECD = 40", "construct 60", "find ∠AEC")
        flat = " ".join(out.split())
        self.assertIn("m∠AEC = 70°", flat)
        self.assertIn("through E parallel to line AB", flat)
        self.assertIn("Parallel Postulate", flat)
        self.assertNotIn("Protractor", flat)

    def test_langley_with_rounded_coordinates(self):
        """Points typed to three decimals (not exactly on their lines) must still count as lying on them."""
        out, _ = fig_run("point A (-5, -2)", "point B (-2, -2)", "point C (-3.5, 4)", "point D (-4.278, 0.887)", "point E (-3, 2)", "point F (-3.814, 0.371)",
                         "segment AC", "segment CB", "segment BA", "segment DB", "segment AE", "segment DE",
                         "given ∠CBD = 20", "given ∠DBA = 60", "given ∠CAB = 80", "given ∠CAE = 10", "construct 90", "find angle DEA")
        self.assertIn("m∠DEA = 20°", " ".join(out.split()))

    def test_a_non_langley_setup_says_the_angle_is_not_a_whole_number(self):
        # base angles 70 and 80 (not isosceles): the angle is about 8.8°, so there is nothing clean to prove
        out, _ = fig_run("point A (-5, -2)", "point B (-2, -2)", "point C (-3.5, 4)", "point D (-4.278, 0.887)", "point E (-3, 2)",
                         "segment AC", "segment CB", "segment BA", "segment DB", "segment AE", "segment DE",
                         "given ∠CBD = 60", "given ∠DBA = 20", "given ∠CAB = 70", "given ∠CAE = 10", "construct off", "find angle DEA")
        flat = " ".join(out.split())
        self.assertIn("I can't find", flat)
        self.assertIn("not a whole number", flat)

    def test_the_fitted_figure_keeps_the_drawings_orientation(self):
        """∠CBD = 60 and ∠DBA = 20 must put ray BD *between* BC and BA, as drawn (an unsigned fit gave 3.66° here; the true value is 2.122°)."""
        from lmath import figure_ideal as I
        _, ctx = fig_run("point A (-5, -2)", "point B (-2, -2)", "point C (-3.5, 4)", "point D (-4.278, 0.887)", "point E (-3, 2)", "point F (-3.814, 0.371)",
                         "segment AC", "segment CB", "segment BA", "segment DB", "segment AE", "segment DE",
                         "given ∠CBD = 60", "given ∠DBA = 20", "given ∠CAE = 10", "given ∠EAB = 70")
        fitted = I.fit(F.Figure.from_dict(ctx.figure))
        self.assertAlmostEqual(I.measure(fitted, "ABC"), 80.0, places=3)
        self.assertAlmostEqual(I.measure(fitted, "DEA"), 2.1220, places=3)

    def test_a_crashing_candidate_never_breaks_the_command(self):
        out, _ = fig_run("point A (-5, -2)", "point B (-2, -2)", "point C (-3.5, 4)", "point D (-4.278, 0.887)", "point E (-3, 2)", "point F (-3.814, 0.371)",
                         "segment AC", "segment CB", "segment BA", "segment DB", "segment AE", "segment DE",
                         "given ∠CBD = 60", "given ∠DBA = 20", "given ∠CAE = 10", "given ∠EAB = 70", "construct 15", "find angle DEA")
        flat = " ".join(out.split())
        self.assertNotIn("Something went wrong", flat)
        self.assertIn("I can't find", flat)
        self.assertIn("2.122", flat)

    def test_langley_needs_no_coordinates(self):
        out, _ = fig_run("triangle ABC", "point D on AC", "point E on BC", "segment DB", "segment AE", "segment DE", "intersect F of DB and AE",
                         "given ∠CBD = 20", "given ∠DBA = 60", "given ∠CAE = 10", "given ∠EAB = 70", "construct 100", "find angle DEA")
        flat = " ".join(out.split())
        self.assertIn("m∠DEA = 20°", flat)
        self.assertNotIn("Protractor", flat)
        lines = [seg for seg in flat.split("│") if seg.strip().startswith(("Draw ", "Extend "))]
        self.assertLessEqual(len(lines), 6, lines)           # a short construction, not a pile of extra lines

    def test_no_construction_when_none_is_needed(self):
        out, _ = fig_run("triangle ABC", "given ∠A = 50", "given ∠B = 60", "construct 60", "find ∠C")
        self.assertNotIn("Construction", out)
        self.assertIn("m∠ACB = 70°", out)

    def test_figure_is_fitted_to_the_givens(self):
        from lmath import figure_ideal as I
        _, ctx = fig_run(*LANGLEY)
        fitted = I.fit(F.Figure.from_dict(ctx.figure))
        self.assertIsNotNone(fitted)
        for what, want in (("DBA", 60), ("EBD", 20), ("EAB", 70), ("CAE", 10), ("DEA", 20), ("ACB", 20)):
            self.assertAlmostEqual(I.measure(fitted, what), want, places=3, msg=what)

    def test_the_trig_fallback_is_gone(self):
        out, _ = fig_run(*LANGLEY, "construct off", "find angle DEA")
        flat = " ".join(out.split())
        self.assertIn("I can't find", flat)
        self.assertNotIn("Law of", flat)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class EditorParityTests(unittest.TestCase):
    """Whatever the editor builds, the command it writes must rebuild the same points in Python."""

    def test_every_preset_round_trips(self):
        js = os.path.join(HERE, "..", "source", "lmath", "assets", "figure.js").replace("\\", "/")
        script = ("const F=require(%r);const out={};Object.keys(F.PRESETS).forEach(k=>{const f=JSON.parse(JSON.stringify(F.PRESETS[k]));F.resolveDefs(f);"
                  "out[k]={cmd:F.buildCommand(f,''),pts:f.points};});console.log(JSON.stringify(out));" % js)
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data)
        for name, d in data.items():
            ctx = new_ctx()
            out = run(d["cmd"], ctx)
            self.assertIsNotNone(getattr(ctx, "figure", None), f"{name}: {out}")
            pts = ctx.figure["points"]
            self.assertEqual(sorted(pts), sorted(d["pts"]), name)
            for n, (x, y) in d["pts"].items():
                self.assertAlmostEqual(pts[n][0], x, places=3, msg=f"{name} {n}")
                self.assertAlmostEqual(pts[n][1], y, places=3, msg=f"{name} {n}")


if __name__ == "__main__":
    unittest.main()

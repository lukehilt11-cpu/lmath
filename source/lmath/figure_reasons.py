"""
figure_reasons.py — the postulates, theorems and properties the figure solver is meant to know (the teacher's own list),
and which of them it can already use as a reason in a proof.

`IMPLEMENTED` must only name reasons that the solver really writes (a test checks each one appears in figure.py).
"""

GROUPS = [
    ("Segments, angles and equality", [
        "Segment Addition Postulate", "Converse of the Segment Addition Postulate",
        "Angle Addition Postulate", "Converse of the Angle Addition Postulate",
        "Midpoint Theorem", "Converse of the Midpoint Theorem",
        "Angle Bisector Theorem", "Converse of the Angle Bisector Theorem",
        "Reflexive Property of Congruence", "Reflexive Property of Equality",
        "Symmetric Property of Congruence", "Symmetric Property of Equality",
        "Transitive Property of Congruence", "Transitive Property of Equality",
        "Addition Property of Equality", "Subtraction Property of Equality",
        "Multiplication Property of Equality", "Division Property of Equality",
        "Substitution Property of Equality", "Ruler Postulate", "Protractor Postulate"]),
    ("Angle pairs", [
        "Linear Pair Postulate", "Converse of the Linear Pair Postulate",
        "Vertical Angles Theorem", "Converse of the Vertical Angles Theorem",
        "Complementary Angles Theorem (Same Angle)", "Complementary Angles Theorem (Congruent Angles)",
        "Converse of the Complementary Angles Theorem",
        "Supplementary Angles Theorem (Same Angle)", "Supplementary Angles Theorem (Congruent Angles)",
        "Converse of the Supplementary Angles Theorem",
        "Perpendicular Lines Form Right Angles Theorem", "Right Angles Are Congruent Theorem"]),
    ("Parallel and perpendicular lines", [
        "Corresponding Angles Postulate", "Converse of the Corresponding Angles Postulate",
        "Alternate Interior Angles Theorem", "Converse of the Alternate Interior Angles Theorem",
        "Alternate Exterior Angles Theorem", "Converse of the Alternate Exterior Angles Theorem",
        "Consecutive Interior Angles Theorem", "Converse of the Consecutive Interior Angles Theorem",
        "Consecutive Exterior Angles Theorem", "Converse of the Consecutive Exterior Angles Theorem",
        "Transitive Property of Parallel Lines", "Transitive Property of Perpendicular Lines",
        "Perpendicular Transversal Theorem", "Converse of the Perpendicular Transversal Theorem"]),
    ("Triangles", [
        "Triangle Angle Sum Theorem", "Exterior Angle Theorem",
        "Triangle Inequality Theorem", "Converse of the Triangle Inequality Theorem",
        "Hinge Theorem", "Converse of the Hinge Theorem",
        "SSS Congruence Postulate", "SAS Congruence Postulate", "ASA Congruence Postulate",
        "AAS Congruence Theorem", "HL Congruence Theorem", "CPCTC",
        "Isosceles Triangle Theorem", "Converse of the Isosceles Triangle Theorem",
        "Equilateral Triangle Theorem", "Equiangular Triangle Theorem",
        "Triangle Midsegment Theorem", "Perpendicular Bisector Theorem", "Converse of the Perpendicular Bisector Theorem"]),
    ("Similarity and right triangles", [
        "AA Similarity Postulate", "SAS Similarity Theorem", "SSS Similarity Theorem",
        "Side-Splitter Theorem", "Converse of the Side-Splitter Theorem",
        "Triangle Angle Bisector Proportionality Theorem", "Converse of the Triangle Angle Bisector Proportionality Theorem",
        "Pythagorean Theorem", "Converse of the Pythagorean Theorem",
        "Geometric Mean Altitude Theorem", "Geometric Mean Leg Theorem",
        "45-45-90 Triangle Theorem", "30-60-90 Triangle Theorem"]),
    ("Polygons and quadrilaterals", [
        "Polygon Interior Angle Sum Theorem", "Polygon Exterior Angle Sum Theorem",
        "Parallelogram Opposite Sides Congruent Theorem", "Converse of the Parallelogram Opposite Sides Congruent Theorem",
        "Parallelogram Opposite Angles Congruent Theorem", "Converse of the Parallelogram Opposite Angles Congruent Theorem",
        "Parallelogram Consecutive Angles Supplementary Theorem", "Converse of the Parallelogram Consecutive Angles Supplementary Theorem",
        "Parallelogram Diagonals Bisect Theorem", "Converse of the Parallelogram Diagonals Bisect Theorem",
        "Rhombus Four Congruent Sides Theorem", "Rhombus Perpendicular Diagonals Theorem",
        "Converse of the Rhombus Perpendicular Diagonals Theorem", "Rhombus Angle Bisector Diagonals Theorem",
        "Converse of the Rhombus Angle Bisector Diagonals Theorem",
        "Rectangle Four Right Angles Theorem", "Rectangle Congruent Diagonals Theorem",
        "Converse of the Rectangle Congruent Diagonals Theorem", "Square Corollary / Properties Theorem",
        "Isosceles Trapezoid Base Angles Theorem", "Converse of the Isosceles Trapezoid Base Angles Theorem",
        "Isosceles Trapezoid Congruent Diagonals Theorem", "Converse of the Isosceles Trapezoid Congruent Diagonals Theorem",
        "Trapezoid Midsegment Theorem", "Kite Perpendicular Diagonals Theorem", "Kite Opposite Angles Theorem"]),
    ("Circles", [
        "Tangent-Radius Theorem", "Converse of the Tangent-Radius Theorem", "Two Tangents from Exterior Point Theorem",
        "Central Angle Theorem", "Inscribed Angle Theorem", "Inscribed Angle Subtending a Diameter Theorem",
        "Intersecting Chords Theorem", "Intersecting Secants Theorem", "Secant-Tangent Theorem"]),
]

ALL = [name for _, names in GROUPS for name in names]

# Reasons the solver can write in a proof. tests/reason_scenarios.py holds one real scenario for each; test_figure_reasons.py runs them all
# and checks this set is exactly that list.
FALSE_CONVERSES = {"Converse of the Vertical Angles Theorem"}      # not a theorem: the solver explains why instead of "proving" it
NOT_USED = {"Protractor Postulate"}                                 # deliberately kept out of the solver's constructions

IMPLEMENTED = set(ALL) - FALSE_CONVERSES - NOT_USED


def status_lines():
    lines = []
    for title, names in GROUPS:
        lines.append(f"■ {title}")
        for n in names:
            mark = "✗" if n in FALSE_CONVERSES else ("–" if n in NOT_USED else ("✓" if n in IMPLEMENTED else "·"))
            lines.append(f"   {mark} {n}")
        lines.append("")
    lines.append(f"✓ = the solver can write it as a reason ({len(IMPLEMENTED)} of {len(ALL)});   ✗ = not a true statement, so the solver explains why it can't prove it;   "
                 "– = deliberately never used (constructions are done with a compass and ruler, not a protractor).")
    return lines

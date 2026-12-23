"""One scenario per reason the figure solver claims to know: (command, text that must appear in the answer).
test_figure_reasons.py runs every one, and checks figure_reasons.IMPLEMENTED is exactly the set of keys here."""
import math

T = "triangle ABC ; "
CROSS = "preset cross ; "
TWO_TRIS = ("point A (0,0) ; point B (4,0) ; point C (1,3) ; point D (10,0) ; point E (14,0) ; point F (11,3) ; "
            "segment AB ; segment BC ; segment CA ; segment DE ; segment EF ; segment FD ; ")
PAR = ("point A (0,0) ; point B (6,0) ; point C (8,4) ; point D (2,4) ; segment AB ; segment BC ; segment CD ; segment DA ; "
       "segment AC ; segment BD ; intersect E of AC and BD ; ")
TRANSV = ("point A (-6,2) ; point B (6,2) ; point C (-6,-2) ; point D (6,-2) ; point E (-1,4) ; point F (3,-4) ; "
          "segment AB ; segment CD ; segment EF ; intersect G of AB and EF ; intersect H of CD and EF ; ")
THREE = ("point A (-6,4) ; point B (6,4) ; point C (-6,0) ; point D (6,0) ; point P (-6,-4) ; point Q (6,-4) ; point E (-2,6) ; point F (2,-6) ; "
         "segment AB ; segment CD ; segment PQ ; segment EF ; intersect G of AB and EF ; intersect H of CD and EF ; intersect I of PQ and EF ; ")
RIGHT2 = ("point A (0,0) ; point B (5,0) ; point C (0,5) ; point D (3,3) ; point P (10,0) ; point Q (15,0) ; point R (10,5) ; point S (13,3) ; "
          "segment AB ; segment AC ; segment AD ; segment PQ ; segment PR ; segment PS ; ")


def circle_chords():
    # circle centre O(0,0) radius 5; chords AB and CD cross at P
    A, B = (-5.0, 0.0), (3.0, 4.0)
    C, D = (0.0, 5.0), (3.0, -4.0)
    return A, B, C, D


S = {}

# ── segments, angles, equality ────────────────────────────────────────────────────────────
S["Segment Addition Postulate"] = (T + "point D on AB at 0.4 ; given AD = 3 ; given DB = 4 ; find AB", "Segment Addition Postulate")
S["Converse of the Segment Addition Postulate"] = (T + "point D on AB at 0.4 ; given AD = 3 ; given DB = 4 ; given AB = 7 ; prove D is between A and B", "Converse of the Segment Addition Postulate")
S["Angle Addition Postulate"] = (T + "point D on BC at 0.5 ; segment AD ; given ∠BAD = 20 ; given ∠DAC = 30 ; find ∠BAC", "Angle Addition Postulate")
S["Converse of the Angle Addition Postulate"] = (T + "point D on BC at 0.5 ; segment AD ; given ∠BAD = 20 ; given ∠DAC = 30 ; given ∠BAC = 50 ; prove D is in the interior of angle BAC", "Converse of the Angle Addition Postulate")
S["Midpoint Theorem"] = (T + "midpoint M of BC ; given BM = 5 ; find MC", "Midpoint Theorem")
S["Converse of the Midpoint Theorem"] = (T + "point M on BC at 0.5 ; given BM ≅ MC ; prove M is the midpoint of BC", "Converse of the Midpoint Theorem")
S["Angle Bisector Theorem"] = (T + "bisect ∠BAC as D ; given ∠BAC = 80 ; find ∠BAD", "Angle Bisector Theorem")
S["Converse of the Angle Bisector Theorem"] = (T + "point D on BC at 0.5 ; segment AD ; given ∠BAD = 30 ; given ∠DAC = 30 ; prove AD bisects ∠BAC", "Converse of the Angle Bisector Theorem")
S["Reflexive Property of Congruence"] = (T + "midpoint M of BC ; segment AM ; given AB ≅ AC ; prove △ABM ≅ △ACM", "Reflexive Property of Congruence")
S["Reflexive Property of Equality"] = (T + "point D on AB at 0.4 ; point E on AC at 0.4 ; segment DE ; given DE ∥ BC ; prove △ADE ~ △ABC", "Reflexive Property of Equality")
S["Symmetric Property of Congruence"] = (T + "midpoint M of BC ; segment AM ; given AC ≅ AB ; prove △ABM ≅ △ACM", "Symmetric Property of Congruence")
S["Symmetric Property of Equality"] = (TWO_TRIS + "given ∠FDE ≅ ∠CAB ; prove ∠CAB = ∠FDE", "Symmetric Property of Equality")
S["Transitive Property of Congruence"] = (TWO_TRIS + "given AB ≅ DE ; given DE ≅ EF ; prove AB ≅ EF", "Transitive Property of Congruence")
S["Transitive Property of Equality"] = (TWO_TRIS + "given ∠CAB ≅ ∠FDE ; given ∠FDE ≅ ∠FED ; prove ∠CAB = ∠FED", "Transitive Property of Equality")
S["Addition Property of Equality"] = (CROSS + "given ∠AEC = 2x-10 ; given ∠DEB = 50 ; find ∠AEC", "Addition Property of Equality")
S["Subtraction Property of Equality"] = (CROSS + "given ∠AEC = 3x+10 ; given ∠DEB = 55 ; find ∠AEC", "Subtraction Property of Equality")
S["Multiplication Property of Equality"] = (CROSS + "given ∠AEC = x/2 ; given ∠DEB = 30 ; find ∠AEC", "Multiplication Property of Equality")
S["Division Property of Equality"] = (CROSS + "given ∠AEC = 2x+10 ; given ∠DEB = 50 ; find ∠AEC", "Division Property of Equality")
S["Substitution Property of Equality"] = (CROSS + "given ∠AEC = 3x+10 ; given ∠DEB = 5x-20 ; find ∠AEC", "Substitution Property of Equality")
S["Ruler Postulate"] = (T + "copy R on AB equal AC ; segment CR ; given ∠CAB = 40 ; find ∠ACR", "Ruler Postulate")

# ── angle pairs ───────────────────────────────────────────────────────────────────────────
S["Linear Pair Postulate"] = (CROSS + "given ∠AEC = 50 ; find ∠AED", "Linear Pair Postulate")
S["Converse of the Linear Pair Postulate"] = ("point B (0,0) ; point A (-4,0) ; point C (4,0) ; point D (1,3) ; segment AB ; segment BC ; segment BD ; "
                                            "given ∠ABD = 110 ; given ∠DBC = 70 ; prove A, B, C are collinear", "Converse of the Linear Pair Postulate")
S["Vertical Angles Theorem"] = (CROSS + "given ∠AEC = 50 ; find ∠DEB", "Vertical Angles Theorem")
S["Converse of the Vertical Angles Theorem"] = (CROSS + "prove ∠AEC and ∠AED are vertical angles", "Converse of the Vertical Angles Theorem")
S["Complementary Angles Theorem (Same Angle)"] = (RIGHT2 + "given ∠BAD and ∠DAC are complementary ; given ∠QPS and ∠DAC are complementary ; prove ∠BAD = ∠QPS", "Complementary Angles Theorem (Same Angle)")
S["Complementary Angles Theorem (Congruent Angles)"] = (RIGHT2 + "given ∠BAD and ∠DAC are complementary ; given ∠QPS and ∠SPR are complementary ; given ∠BAD ≅ ∠QPS ; prove ∠DAC = ∠SPR", "Complementary Angles Theorem (Congruent Angles)")
S["Converse of the Complementary Angles Theorem"] = (RIGHT2 + "given ∠BAD and ∠DAC are complementary ; given ∠BAD ≅ ∠QPS ; prove ∠QPS and ∠DAC are complementary", "Converse of the Complementary Angles Theorem")
S["Supplementary Angles Theorem (Same Angle)"] = (RIGHT2 + "given ∠BAD and ∠DAC are supplementary ; given ∠QPS and ∠DAC are supplementary ; prove ∠BAD = ∠QPS", "Supplementary Angles Theorem (Same Angle)")
S["Supplementary Angles Theorem (Congruent Angles)"] = (RIGHT2 + "given ∠BAD and ∠DAC are supplementary ; given ∠QPS and ∠SPR are supplementary ; given ∠BAD ≅ ∠QPS ; prove ∠DAC = ∠SPR", "Supplementary Angles Theorem (Congruent Angles)")
S["Converse of the Supplementary Angles Theorem"] = (RIGHT2 + "given ∠BAD and ∠DAC are supplementary ; given ∠BAD ≅ ∠QPS ; prove ∠QPS and ∠DAC are supplementary", "Converse of the Supplementary Angles Theorem")
S["Perpendicular Lines Form Right Angles Theorem"] = (TRANSV + "given AB ⊥ EF ; find ∠AGE", "Perpendicular Lines Form Right Angles Theorem")
S["Right Angles Are Congruent Theorem"] = (RIGHT2 + "given ∠BAC = 90 ; given ∠QPR = 90 ; prove ∠BAC = ∠QPR", "Right Angles Are Congruent Theorem")

# ── parallel and perpendicular lines ──────────────────────────────────────────────────────
S["Corresponding Angles Postulate"] = (TRANSV + "given AB ∥ CD ; given ∠AGE = 65 ; find ∠CHE", "Corresponding Angles Postulate")
S["Converse of the Corresponding Angles Postulate"] = (TRANSV + "given ∠AGE = 65 ; given ∠CHG = 65 ; prove AB ∥ CD", "Converse of the Corresponding Angles Postulate")
S["Alternate Interior Angles Theorem"] = (TRANSV + "given AB ∥ CD ; given ∠AGH = 100 ; find ∠GHD", "Alternate Interior Angles Theorem")
S["Converse of the Alternate Interior Angles Theorem"] = (TRANSV + "given ∠AGH = 100 ; given ∠GHD = 100 ; prove AB ∥ CD", "Converse of the Alternate Interior Angles Theorem")
S["Alternate Exterior Angles Theorem"] = (TRANSV + "given AB ∥ CD ; given ∠AGE = 50 ; find ∠DHF", "Alternate Exterior Angles Theorem")
S["Converse of the Alternate Exterior Angles Theorem"] = (TRANSV + "given ∠AGE = 50 ; given ∠DHF = 50 ; prove AB ∥ CD", "Converse of the Alternate Exterior Angles Theorem")
S["Consecutive Interior Angles Theorem"] = (TRANSV + "given AB ∥ CD ; given ∠AGH = 100 ; find ∠GHC", "Consecutive Interior Angles Theorem")
S["Converse of the Consecutive Interior Angles Theorem"] = (TRANSV + "given ∠AGH = 100 ; given ∠GHC = 80 ; prove AB ∥ CD", "Converse of the Consecutive Interior Angles Theorem")
S["Consecutive Exterior Angles Theorem"] = (TRANSV + "given AB ∥ CD ; given ∠AGE = 50 ; find ∠CHF", "Consecutive Exterior Angles Theorem")
S["Converse of the Consecutive Exterior Angles Theorem"] = (TRANSV + "given ∠AGE = 50 ; given ∠CHF = 130 ; prove AB ∥ CD", "Converse of the Consecutive Exterior Angles Theorem")
S["Transitive Property of Parallel Lines"] = (THREE + "given AB ∥ CD ; given CD ∥ PQ ; given ∠AGE = 65 ; find ∠PIE", "Transitive Property of Parallel Lines")
S["Transitive Property of Perpendicular Lines"] = (TRANSV + "given AB ⊥ EF ; given CD ⊥ EF ; prove AB ∥ CD", "Transitive Property of Perpendicular Lines")
S["Perpendicular Transversal Theorem"] = (TRANSV + "given AB ∥ CD ; given EF ⊥ AB ; find ∠GHD", "Perpendicular Transversal Theorem")
S["Converse of the Perpendicular Transversal Theorem"] = (TRANSV + "given ∠AGH = 90 ; given ∠GHD = 90 ; prove AB ∥ CD", "Converse of the Perpendicular Transversal Theorem")

# ── triangles ─────────────────────────────────────────────────────────────────────────────
S["Triangle Angle Sum Theorem"] = (T + "given ∠A = 50 ; given ∠B = 60 ; find ∠C", "Triangle Angle Sum Theorem")
S["Exterior Angle Theorem"] = ("point A (0,0) ; point B (6,0) ; point C (2,4) ; point D (9,0) ; segment AB ; segment BC ; segment CA ; segment BD ; given ∠A = 50 ; given ∠C = 60 ; find ∠CBD", "Exterior Angle Theorem")
S["Triangle Inequality Theorem"] = (TWO_TRIS + "given AB = 4 ; given BC = 5 ; given CA = 6 ; prove AB + BC > CA", "Triangle Inequality Theorem")
S["Converse of the Triangle Inequality Theorem"] = ("sides 3 4 8", "Converse of the Triangle Inequality Theorem")
S["Hinge Theorem"] = (TWO_TRIS + "given AB ≅ DE ; given CA ≅ FD ; given ∠CAB = 70 ; given ∠FDE = 50 ; prove BC > EF", "Hinge Theorem")
S["Converse of the Hinge Theorem"] = (TWO_TRIS + "given AB ≅ DE ; given CA ≅ FD ; given BC > EF ; prove ∠CAB > ∠FDE", "Converse of the Hinge Theorem")
SSS_FIG = "point A (0,0) ; point B (4,0) ; point C (4,3) ; point D (0,3) ; segment AB ; segment BC ; segment CD ; segment DA ; segment AC ; "
S["SSS Congruence Postulate"] = (T + "midpoint M of BC ; segment AM ; given AB ≅ AC ; prove △ABM ≅ △ACM", "SSS Congruence Postulate")
S["SAS Congruence Postulate"] = (SSS_FIG + "given AB ≅ CD ; given ∠BAC ≅ ∠DCA ; prove △ABC ≅ △CDA", "SAS Congruence Postulate")
S["ASA Congruence Postulate"] = (SSS_FIG + "given ∠BAC ≅ ∠DCA ; given ∠BCA ≅ ∠DAC ; prove △ABC ≅ △CDA", "ASA Congruence Postulate")
S["AAS Congruence Theorem"] = (SSS_FIG + "given ∠BAC ≅ ∠DCA ; given ∠B ≅ ∠D ; prove △ABC ≅ △CDA", "AAS Congruence Theorem")
S["HL Congruence Theorem"] = (SSS_FIG + "given ∠B = 90 ; given ∠D = 90 ; given AB ≅ CD ; prove △ABC ≅ △CDA", "HL Congruence Theorem")
S["CPCTC"] = (SSS_FIG + "given AB ≅ CD ; given BC ≅ DA ; given ∠B = 90 ; given ∠BAC = 30 ; find ∠DAC", "CPCTC")
S["Isosceles Triangle Theorem"] = (T + "given AB ≅ AC ; given ∠A = 40 ; find ∠B", "Isosceles Triangle Theorem")
S["Converse of the Isosceles Triangle Theorem"] = (T + "given ∠B = 50 ; given ∠C = 50 ; given AC = 7 ; find AB", "Converse of the Isosceles Triangle Theorem")
S["Equilateral Triangle Theorem"] = (T + "given AB ≅ BC ; given BC ≅ CA ; find ∠A", "Equilateral Triangle Theorem")
S["Equiangular Triangle Theorem"] = (T + "given ∠A = 60 ; given ∠B = 60 ; given AB = 5 ; find BC", "Equiangular Triangle Theorem")
S["Triangle Midsegment Theorem"] = (T + "midpoint D of AB ; midpoint E of AC ; segment DE ; given BC = 12 ; find DE", "Triangle Midsegment Theorem")
S["Perpendicular Bisector Theorem"] = ("point A (-4,0) ; point B (4,0) ; point M (0,0) ; point P (0,5) ; segment AB ; segment MP ; segment PA ; segment PB ; "
                                     "given MP is the perpendicular bisector of AB ; given PA = 6 ; find PB", "Perpendicular Bisector Theorem")
S["Converse of the Perpendicular Bisector Theorem"] = ("point A (-4,0) ; point B (4,0) ; point P (0,5) ; segment AB ; segment PA ; segment PB ; "
                                                     "given PA ≅ PB ; prove P is on the perpendicular bisector of AB", "Converse of the Perpendicular Bisector Theorem")

# ── similarity and right triangles ────────────────────────────────────────────────────────
S["AA Similarity Postulate"] = (T + "point D on AB at 0.4 ; point E on AC at 0.4 ; segment DE ; given DE ∥ BC ; prove △ADE ~ △ABC", "AA Similarity Postulate")
S["SAS Similarity Theorem"] = (TWO_TRIS + "given AB = 4 ; given CA = 6 ; given DE = 8 ; given FD = 12 ; given ∠CAB ≅ ∠FDE ; prove △ABC ~ △DEF", "SAS Similarity Theorem")
S["SSS Similarity Theorem"] = (TWO_TRIS + "given AB = 3 ; given BC = 4 ; given CA = 5 ; given DE = 6 ; given EF = 8 ; given FD = 10 ; prove △ABC ~ △DEF", "SSS Similarity Theorem")
S["Side-Splitter Theorem"] = (T + "point D on AB at 0.4 ; point E on AC at 0.4 ; segment DE ; given DE ∥ BC ; given AD = 4 ; given DB = 6 ; given AE = 6 ; find EC", "Side-Splitter Theorem")
S["Converse of the Side-Splitter Theorem"] = (T + "point D on AB at 0.4 ; point E on AC at 0.4 ; segment DE ; given AD = 4 ; given DB = 6 ; given AE = 6 ; given EC = 9 ; prove DE ∥ BC", "Converse of the Side-Splitter Theorem")
S["Triangle Angle Bisector Proportionality Theorem"] = (T + "point D on BC at 0.4 ; segment AD ; given ∠BAD ≅ ∠DAC ; given AB = 6 ; given AC = 9 ; given BD = 4 ; find DC", "Triangle Angle Bisector Proportionality Theorem")
S["Converse of the Triangle Angle Bisector Proportionality Theorem"] = (T + "point D on BC at 0.4 ; segment AD ; given AB = 6 ; given AC = 9 ; given BD = 4 ; given DC = 6 ; prove AD bisects ∠BAC", "Converse of the Triangle Angle Bisector Proportionality Theorem")
S["Pythagorean Theorem"] = (T + "given ∠C = 90 ; given AC = 3 ; given BC = 4 ; find AB", "Pythagorean Theorem")
S["Converse of the Pythagorean Theorem"] = (T + "given AC = 3 ; given BC = 4 ; given AB = 5 ; find ∠C", "Converse of the Pythagorean Theorem")
S["Geometric Mean Altitude Theorem"] = ("point C (0,0) ; point A (9,0) ; point B (0,12) ; segment CA ; segment CB ; segment AB ; foot H from C to AB ; given ∠ACB = 90 ; given AH = 5.4 ; given HB = 9.6 ; find CH",
                                      "Geometric Mean Altitude Theorem")
S["Geometric Mean Leg Theorem"] = ("point C (0,0) ; point A (9,0) ; point B (0,12) ; segment CA ; segment CB ; segment AB ; foot H from C to AB ; given ∠ACB = 90 ; given AH = 5.4 ; given AB = 15 ; find AC",
                                 "Geometric Mean Leg Theorem")
S["45-45-90 Triangle Theorem"] = (T + "given ∠C = 90 ; given ∠A = 45 ; given AC = 5 ; find AB", "45-45-90 Triangle Theorem")
S["30-60-90 Triangle Theorem"] = (T + "given ∠C = 90 ; given ∠A = 30 ; given BC = 5 ; find AB", "30-60-90 Triangle Theorem")

# ── polygons and quadrilaterals ───────────────────────────────────────────────────────────
S["Polygon Interior Angle Sum Theorem"] = ("point A (0,0) ; point B (6,0) ; point C (8,4) ; point D (2,4) ; segment AB ; segment BC ; segment CD ; segment DA ; "
                                         "given ABCD is a quadrilateral ; given ∠DAB = 80 ; given ∠ABC = 100 ; given ∠BCD = 90 ; find ∠CDA", "Polygon Interior Angle Sum Theorem")
S["Polygon Exterior Angle Sum Theorem"] = ("point A (0,0) ; point B (6,0) ; point C (2,4) ; point P (9,0) ; point Q (0,6) ; point R (-1,-2) ; segment AP ; segment BQ ; segment CR ; given ABC is a polygon ; "
                                         "given ∠CBP = 110 ; given ∠ACQ = 130 ; find ∠BAR", "Polygon Exterior Angle Sum Theorem")
PARF = "point A (0,0) ; point B (6,0) ; point C (8,4) ; point D (2,4) ; segment AB ; segment BC ; segment CD ; segment DA ; segment AC ; segment BD ; intersect E of AC and BD ; "
S["Parallelogram Opposite Sides Congruent Theorem"] = (PARF + "given ABCD is a parallelogram ; given AB = 7 ; find CD", "Parallelogram Opposite Sides Congruent Theorem")
S["Converse of the Parallelogram Opposite Sides Congruent Theorem"] = (PARF + "given AB ≅ CD ; given BC ≅ DA ; prove ABCD is a parallelogram", "Converse of the Parallelogram Opposite Sides Congruent Theorem")
S["Parallelogram Opposite Angles Congruent Theorem"] = (PARF + "given ABCD is a parallelogram ; given ∠DAB = 70 ; find ∠BCD", "Parallelogram Opposite Angles Congruent Theorem")
S["Converse of the Parallelogram Opposite Angles Congruent Theorem"] = (PARF + "given ∠DAB = 70 ; given ∠BCD = 70 ; given ∠ABC = 110 ; given ∠CDA = 110 ; prove ABCD is a parallelogram", "Converse of the Parallelogram Opposite Angles Congruent Theorem")
S["Parallelogram Consecutive Angles Supplementary Theorem"] = (PARF + "given ABCD is a parallelogram ; given ∠DAB = 70 ; find ∠ABC", "Parallelogram Consecutive Angles Supplementary Theorem")
S["Converse of the Parallelogram Consecutive Angles Supplementary Theorem"] = (PARF + "given ∠DAB and ∠ABC are supplementary ; given ∠ABC and ∠BCD are supplementary ; given ∠BCD and ∠CDA are supplementary ; prove ABCD is a parallelogram", "Converse of the Parallelogram Consecutive Angles Supplementary Theorem")
S["Parallelogram Diagonals Bisect Theorem"] = (PARF + "given ABCD is a parallelogram ; given AE = 5 ; find EC", "Parallelogram Diagonals Bisect Theorem")
S["Converse of the Parallelogram Diagonals Bisect Theorem"] = (PARF + "given AE ≅ EC ; given BE ≅ ED ; prove ABCD is a parallelogram", "Converse of the Parallelogram Diagonals Bisect Theorem")
S["Rhombus Four Congruent Sides Theorem"] = (PARF + "given ABCD is a rhombus ; given AB = 5 ; find BC", "Rhombus Four Congruent Sides Theorem")
S["Rhombus Perpendicular Diagonals Theorem"] = (PARF + "given ABCD is a rhombus ; find ∠AEB", "Rhombus Perpendicular Diagonals Theorem")
S["Converse of the Rhombus Perpendicular Diagonals Theorem"] = (PARF + "given AB ≅ CD ; given BC ≅ DA ; given ∠AEB = 90 ; prove ABCD is a rhombus", "Converse of the Rhombus Perpendicular Diagonals Theorem")
S["Rhombus Angle Bisector Diagonals Theorem"] = (PARF + "given ABCD is a rhombus ; given ∠DAB = 80 ; find ∠BAC", "Rhombus Angle Bisector Diagonals Theorem")
S["Converse of the Rhombus Angle Bisector Diagonals Theorem"] = (PARF + "given AB ≅ CD ; given BC ≅ DA ; given ∠DAC ≅ ∠CAB ; prove ABCD is a rhombus", "Converse of the Rhombus Angle Bisector Diagonals Theorem")
S["Rectangle Four Right Angles Theorem"] = (PARF + "given ABCD is a rectangle ; find ∠ABC", "Rectangle Four Right Angles Theorem")
S["Rectangle Congruent Diagonals Theorem"] = (PARF + "given ABCD is a rectangle ; given AC = 10 ; find BD", "Rectangle Congruent Diagonals Theorem")
S["Converse of the Rectangle Congruent Diagonals Theorem"] = (PARF + "given AB ≅ CD ; given BC ≅ DA ; given AC ≅ BD ; prove ABCD is a rectangle", "Converse of the Rectangle Congruent Diagonals Theorem")
S["Square Corollary / Properties Theorem"] = (PARF + "given ABCD is a square ; find ∠AEB", "Square Corollary / Properties Theorem")
ITRAP = "point A (0,0) ; point B (8,0) ; point C (6,3) ; point D (2,3) ; segment AB ; segment BC ; segment CD ; segment DA ; segment AC ; segment BD ; "
S["Isosceles Trapezoid Base Angles Theorem"] = (ITRAP + "given ABCD is an isosceles trapezoid ; given ∠DAB = 65 ; find ∠ABC", "Isosceles Trapezoid Base Angles Theorem")
S["Converse of the Isosceles Trapezoid Base Angles Theorem"] = (ITRAP + "given AB ∥ CD ; given ∠DAB = 65 ; given ∠ABC = 65 ; prove ABCD is an isosceles trapezoid", "Converse of the Isosceles Trapezoid Base Angles Theorem")
S["Isosceles Trapezoid Congruent Diagonals Theorem"] = (ITRAP + "given ABCD is an isosceles trapezoid ; given AC = 9 ; find BD", "Isosceles Trapezoid Congruent Diagonals Theorem")
S["Converse of the Isosceles Trapezoid Congruent Diagonals Theorem"] = (ITRAP + "given AB ∥ CD ; given AC ≅ BD ; prove ABCD is an isosceles trapezoid", "Converse of the Isosceles Trapezoid Congruent Diagonals Theorem")
S["Trapezoid Midsegment Theorem"] = ("point A (0,0) ; point B (10,0) ; point C (7,4) ; point D (3,4) ; segment AB ; segment BC ; segment CD ; segment DA ; midpoint M of BC ; midpoint N of DA ; segment MN ; "
                                   "given ABCD is a trapezoid ; given AB = 10 ; given CD = 4 ; find MN", "Trapezoid Midsegment Theorem")
S["Kite Perpendicular Diagonals Theorem"] = ("point A (0,4) ; point B (-3,0) ; point C (0,-2) ; point D (3,0) ; segment AB ; segment BC ; segment CD ; segment DA ; segment AC ; segment BD ; intersect E of AC and BD ; given ABCD is a kite ; find ∠AEB",
                                           "Kite Perpendicular Diagonals Theorem")
S["Kite Opposite Angles Theorem"] = ("point A (0,4) ; point B (-3,0) ; point C (0,-2) ; point D (3,0) ; segment AB ; segment BC ; segment CD ; segment DA ; segment AC ; segment BD ; intersect E of AC and BD ; given ABCD is a kite ; given ∠ABC = 100 ; find ∠CDA",
                                    "Kite Opposite Angles Theorem")

# ── circles ───────────────────────────────────────────────────────────────────────────────
CIRC = "circle O radius 5 through P ; point A on circle O at 20 ; point B on circle O at 140 ; point C on circle O at 250 ; segment OA ; segment OB ; segment AB ; segment AC ; segment BC ; "
S["Tangent-Radius Theorem"] = ("circle O radius 5 through A ; tangent T at A of circle O ; segment OT ; given ∠AOT = 40 ; find ∠ATO", "Tangent-Radius Theorem")
S["Converse of the Tangent-Radius Theorem"] = ("circle O radius 5 through A ; point T (5, 5) ; segment OA ; segment AT ; given ∠OAT = 90 ; prove AT is tangent to circle O", "Converse of the Tangent-Radius Theorem")
S["Central Angle Theorem"] = (CIRC + "given ∠AOB = 100 ; find ⌒AB", "Central Angle Theorem")
S["Inscribed Angle Theorem"] = (CIRC + "given ∠AOB = 100 ; find ∠ACB", "Inscribed Angle Theorem")
S["Inscribed Angle Subtending a Diameter Theorem"] = ("circle O radius 5 through A ; point B on circle O at 180 ; point C on circle O at 100 ; segment AB ; segment AC ; segment BC ; find ∠ACB", "Inscribed Angle Subtending a Diameter Theorem")

_TWOTAN = ("circle O (0,0) radius 5 through R ; point P (13,0) ; point A on circle O at 67.3801350519596 ; point B on circle O at -67.3801350519596 ; "
           "segment OA ; segment OB ; segment PA ; segment PB ; given PA is tangent to circle O ; given PB is tangent to circle O ; ")
S["Two Tangents from Exterior Point Theorem"] = (_TWOTAN + "given PA = 12 ; find PB", "Two Tangents from Exterior Point Theorem")
_SECTAN = ("circle O (0,0) radius 5 through X ; point P (13,0) ; point A on circle O at 67.3801350519596 ; point Y on circle O at 180 ; "
           "segment OA ; segment PA ; segment PY ; given PA is tangent to circle O ; ")
S["Secant-Tangent Theorem"] = (_SECTAN + "given PX = 8 ; given PY = 18 ; find PA", "Secant-Tangent Theorem")
_P = (13.0, 0.0)
_d = (math.cos(math.radians(160)), math.sin(math.radians(160)))
# second secant from P: solve |P + t d|² = 25
_b = 2 * (_P[0] * _d[0] + _P[1] * _d[1]); _c = _P[0] ** 2 + _P[1] ** 2 - 25
_disc = _b * _b - 4 * _c
_t1, _t2 = (-_b - math.sqrt(_disc)) / 2, (-_b + math.sqrt(_disc)) / 2
_U = (_P[0] + _t1 * _d[0], _P[1] + _t1 * _d[1]); _V = (_P[0] + _t2 * _d[0], _P[1] + _t2 * _d[1])
S["Intersecting Secants Theorem"] = ("circle O (0,0) radius 5 through X ; point P (13,0) ; point Y on circle O at 180 ; "
                                   f"point U ({_U[0]:.6f}, {_U[1]:.6f}) ; point V ({_V[0]:.6f}, {_V[1]:.6f}) ; segment PY ; segment PV ; "
                                   f"given PX = 8 ; given PY = 18 ; given PU = {math.dist(_P, _U):.6f} ; find PV", "Intersecting Secants Theorem")
S["Intersecting Chords Theorem"] = ("point A (-5,0) ; point B (3,4) ; point C (0,5) ; point D (3,-4) ; circle O (0,0) through A ; segment AB ; segment CD ; intersect P of AB and CD ; "
                                  "given PA = 6.3877 ; given PB = 2.5551 ; given PC = 2.2583 ; find PD", "Intersecting Chords Theorem")

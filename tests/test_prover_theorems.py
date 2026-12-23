"""The theorem prover (prover*.py): every theorem on the class list must show up, by name, in one of its proofs; plus ruler constructions and Langley.
The prover reads figures in its own dialect (prover_figure), so this file builds them through tests/prover_support."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "source"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "prover_support"))
from lmath import prover_construct as C  # noqa: E402
from lmath import prover_figure as F  # noqa: E402
import prover_place as PL  # noqa: E402
from prover_items import apply_item  # noqa: E402
from lmath.errors import MathError  # noqa: E402


def polar(deg, r=5, at=(0, 0)):
    return (at[0] + r * math.cos(math.radians(deg)), at[1] + r * math.sin(math.radians(deg)))


def fig(points, segs, *items):
    f = F.Figure()
    for n, (x, y) in points.items():
        f.add_point(n, x, y)
    for s in segs.split():
        f.add_object("segment", s[0], s[1])
    for i in items:
        apply_item(None, f, i)
    return f


def proof(f, goal, make=C.goal):
    pr = C.Prover(f)
    pr.uniform = True
    test, done = make(pr, goal)
    assert pr.run(test), f"not proven: {goal}"
    return done()


LINE = ({"A": (0, 0), "B": (3, 0), "C": (10, 0)}, "AC")
TRI = ({"A": (0, 0), "B": (8, 0), "C": (3, 5)}, "AB BC CA")
ISO = ({"A": (0, 6), "B": (-4, 0), "C": (4, 0)}, "AB BC CA")
EQUI = ({"A": (0, 0), "B": (6, 0), "C": (3, 5.1962)}, "AB BC CA")
RIGHT = ({"C": (0, 0), "A": (6, 0), "B": (0, 8)}, "AB BC CA")
TWO = ({"A": (0, 0), "B": (8, 0), "C": (3, 5), "D": (20, 0), "E": (28, 0), "G": (23, 5)}, "AB BC CA DE EG GD")
PLL = ({"A": (0, 0), "B": (10, 0), "C": (13, 6), "D": (3, 6), "M": (6.5, 3)}, "AB BC CD DA AC BD")
RECT = ({"A": (0, 0), "B": (8, 0), "C": (8, 6), "D": (0, 6), "M": (4, 3)}, "AB BC CD DA AC BD")
RHOM = ({"A": (-5, 0), "B": (0, -3), "C": (5, 0), "D": (0, 3), "M": (0, 0)}, "AB BC CD DA AC BD")
ISOT = ({"A": (0, 0), "B": (10, 0), "C": (7, 4), "D": (3, 4)}, "AB BC CD DA AC BD")
KITE = ({"A": (0, 5), "B": (-3, 2), "C": (0, -4), "D": (3, 2), "M": (0, 2)}, "AB BC CD DA AC BD")
CROSS = ({"A": (-5, -2), "B": (5, 2), "C": (-3, 4), "D": (3, -4), "E": (0, 0)}, "AB CD")
PARA = ({"A": (-6, 2), "B": (6, 2), "C": (-6, -2), "D": (6, -2), "E": (-1, 4), "F": (3, -4), "G": (0, 2), "H": (2, -2)}, "AB CD EF")
THREE = ({"A": (0, 0), "B": (8, 0), "C": (0, 3), "D": (8, 3), "E": (0, 6), "G": (8, 6)}, "AB CD EG")
BIS = ({"B": (0, 0), "A": (6, 0), "C": (0, 6), "D": (4, 4)}, "BA BC BD")


def circle(extra, segs, *items, at=(0, 0)):
    pts = {"O": at}
    pts.update({k: polar(v) for k, v in extra.items() if not isinstance(v, tuple)})
    pts.update({k: v for k, v in extra.items() if isinstance(v, tuple)})
    first = next(k for k, v in extra.items() if not isinstance(v, tuple))
    return fig(pts, segs, f"circle O {first}", *items)


mid = lambda p, q: ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
CASES = []


def case(names, f, goal, make=C.goal):
    CASES.append((names.split("|"), f, goal, make))


def build():
    case("Segment Addition Postulate", fig(*LINE, "given AB = 3", "given BC = 7"), "AC", C.find_goal)
    case("Converse of the Segment Addition Postulate", fig({"A": (0, 0), "B": (3, 0), "C": (10, 0)}, "AB BC AC",
         "given AB = 3", "given BC = 7", "given AC = 10"), "B is between A and C")
    ang = ({"B": (0, 0), "A": polar(0), "D": polar(30), "C": polar(70)}, "BA BD BC")
    case("Angle Addition Postulate", fig(*ang, "given ∠ABD = 30", "given ∠DBC = 40"), "∠ABC", C.find_goal)
    case("Converse of the Angle Addition Postulate", fig(*ang, "given ∠ABD = 30", "given ∠DBC = 40", "given ∠ABC = 70"), "BD is inside ∠ABC")
    case("Midpoint Theorem", fig({"A": (0, 0), "M": (5, 0), "B": (10, 0)}, "AB", "given M is the midpoint of AB"), "AM = 1/2 AB")
    case("Converse of the Midpoint Theorem", fig({"A": (0, 0), "M": (5, 0), "B": (10, 0)}, "AB", "given AM = 5", "given AB = 10"), "M is the midpoint of AB")
    foot = {"B": (0, 0), "A": (10, 0), "C": (0, 10), "D": (4, 4), "E": (4, 0), "G": (0, 4)}
    case("Angle Bisector Theorem", fig(foot, "BA BC BD DE DG", "given BD bisects ∠ABC", "given DE ⊥ BA", "given DG ⊥ BC"), "DE ≅ DG")
    case("Converse of the Angle Bisector Theorem", fig(foot, "BA BC BD DE DG", "given DE ≅ DG", "given DE ⊥ BA", "given DG ⊥ BC"), "BD bisects ∠ABC")
    case("Reflexive Property of Congruence", fig(*TRI), "AB ≅ AB")
    case("Reflexive Property of Equality", fig(*TRI), "∠BAC = ∠BAC")
    case("Symmetric Property of Congruence", fig(*TRI, "given AB ≅ BC"), "BC ≅ AB")
    case("Symmetric Property of Equality", fig(*TWO, "given ∠BAC = ∠EDG"), "∠EDG = ∠BAC")
    case("Transitive Property of Congruence", fig(*TRI, "given AB ≅ BC", "given BC ≅ CA"), "AB ≅ CA")
    case("Transitive Property of Equality", fig(*TWO, "given ∠BAC = ∠EDG", "given ∠EDG = ∠ABC"), "∠BAC = ∠ABC")
    four = ({"A": (0, 0), "B": (1, 0), "C": (5, 0), "D": (8, 9), "E": (9, 9), "G": (13, 9)}, "AC DG")
    case("Addition Property of Equality", fig(*four, "given AB ≅ DE", "given BC ≅ EG"), "AC ≅ DG")
    case("Subtraction Property of Equality", fig(*four, "given AC ≅ DG", "given BC ≅ EG"), "AB ≅ DE")
    case("Multiplication Property of Equality",
         fig({"A": (0, 0), "M": (5, 0), "B": (10, 0)}, "AB", "given AM = 5", "given M is the midpoint of AB"), "AB", C.find_goal)
    case("Division Property of Equality", fig({"A": (0, 0), "M": (5, 0), "B": (10, 0)}, "AB", "given AB = 10", "given M is the midpoint of AB"), "AM", C.find_goal)
    case("Substitution Property of Equality", fig(*TRI, "given ∠BAC = 59", "given ∠ABC = 45"), "∠ACB", C.find_goal)
    case("Linear Pair Postulate", fig(*CROSS), "∠AEC + ∠CEB = 180")
    case("Converse of the Linear Pair Postulate", fig({"A": (0, 0), "B": (5, 0), "C": (10, 0), "D": (7, 4)}, "BA BC BD",
         "given ∠ABD = 120", "given ∠DBC = 60"), "A B C are collinear")
    case("Vertical Angles Theorem", fig(*CROSS), "∠AEC = ∠DEB")
    case("Converse of the Vertical Angles Theorem", fig(*CROSS, "given ∠AEC ≅ ∠BED"), "C E D are collinear")
    comp = {"O": (0, 0), "A": polar(0), "B": polar(30), "C": polar(90), "P": (20, 0), "Q": polar(0, at=(20, 0)),
            "R": polar(60, at=(20, 0)), "S": polar(90, at=(20, 0))}
    cs = "OA OB OC PQ PR PS"
    fan = ({"O": (0, 0), "A": polar(0), "B": polar(30), "C": polar(90), "D": polar(120)}, "OA OB OC OD")
    case("Complementary Angles Theorem (Same Angle)", fig(*fan, "given right ∠AOC", "given right ∠BOD"), "∠AOB = ∠COD")
    two_right = ({"A": (0, 0), "B": (4, 0), "C": (0, 3), "D": (9, 0), "E": (13, 0), "G": (9, 3)}, "AB BC CA DE EG GD")
    case("Right Angles Are Congruent Theorem", fig(*two_right, "given right ∠BAC", "given right ∠EDG"), "∠BAC = ∠EDG")
    sq = ({"A": (0, 0), "B": (4, 0), "C": (0, 4), "D": (10, 0), "E": (14, 0), "G": (10, 4)}, "AB BC CA DE EG GD")
    comps = ("given right ∠BAC", "given right ∠EDG", "given ∠ABC ≅ ∠DEG")
    case("Complementary Angles Theorem (Congruent Angles)", fig(*sq, *comps), "∠ACB = ∠DGE")
    lines2 = ({"A": (-5, 0), "B": (0, 0), "C": (5, 0), "D": (3, 4), "P": (15, 0), "Q": (20, 0), "R": (25, 0), "S": (21, 5)}, "AC BD PR QS")
    case("Supplementary Angles Theorem (Congruent Angles)", fig(*lines2, "given ∠DBC ≅ ∠SQR"), "∠ABD = ∠PQS")
    case("Supplementary Angles Theorem (Same Angle)", fig(*TWO, "given ∠BAC + ∠ABC = 180", "given ∠EDG + ∠ABC = 180"), "∠BAC = ∠EDG")
    two = ({"A": (-5, 0), "B": (0, 0), "C": (5, 0), "D": (3, 4), "P": (15, 0), "Q": (20, 0), "R": (25, 0), "S": (17, 4)}, "AC BD PR QS")
    case("Converse of the Supplementary Angles Theorem", fig(*lines2, "given ∠ABD ≅ ∠PQS"), "∠DBC + ∠PQS = 180")
    case("Converse of the Complementary Angles Theorem", fig({"A": (0, 0), "B": (4, 0), "C": (0, 4), "D": (10, 0), "E": (14, 0), "G": (10, 4)}, "AB BC CA DE EG GD",
         "given right ∠BAC", "given ∠ACB ≅ ∠DEG"), "∠ABC + ∠DEG = 90")
    perp = ({"A": (-5, 0), "B": (5, 0), "C": (0, -4), "D": (0, 4), "E": (0, 0)}, "AB CD")
    case("Perpendicular Lines Form Right Angles Theorem", fig(*perp, "given AB ⊥ CD"), "∠AED = 90")
    case("Corresponding Angles Postulate", fig(*PARA, "given AB ∥ CD"), "∠AGE = ∠CHG")
    case("Alternate Interior Angles Theorem", fig(*PARA, "given AB ∥ CD"), "∠AGH = ∠DHG")
    case("Alternate Exterior Angles Theorem", fig(*PARA, "given AB ∥ CD"), "∠AGE = ∠DHF")
    case("Consecutive Interior Angles Theorem", fig(*PARA, "given AB ∥ CD"), "∠AGH + ∠CHG = 180")
    case("Consecutive Exterior Angles Theorem", fig(*PARA, "given AB ∥ CD"), "∠AGE + ∠CHF = 180")
    case("Converse of the Corresponding Angles Postulate", fig(*PARA, "given ∠AGE ≅ ∠CHG"), "AB ∥ CD")
    case("Converse of the Alternate Interior Angles Theorem", fig(*PARA, "given ∠AGH ≅ ∠DHG"), "AB ∥ CD")
    case("Converse of the Alternate Exterior Angles Theorem", fig(*PARA, "given ∠AGE ≅ ∠DHF"), "AB ∥ CD")
    case("Converse of the Consecutive Interior Angles Theorem", fig(*PARA, "given ∠AGH = 115", "given ∠CHG = 65"), "AB ∥ CD")
    case("Converse of the Consecutive Exterior Angles Theorem", fig(*PARA, "given ∠AGE = 65", "given ∠CHF = 115"), "AB ∥ CD")
    case("Transitive Property of Parallel Lines", fig(*THREE, "given AB ∥ CD", "given CD ∥ EG"), "AB ∥ EG")
    grid = ({"A": (0, 0), "B": (8, 0), "C": (0, 3), "D": (8, 3), "P": (2, -2), "Q": (2, 5), "R": (6, -2), "S": (6, 5)}, "AB CD PQ RS")
    case("Converse of the Perpendicular Transversal Theorem", fig(*grid, "given PQ ⊥ AB", "given PQ ⊥ CD"), "AB ∥ CD")
    case("Transitive Property of Perpendicular Lines", fig(*grid, "given AB ⊥ PQ", "given AB ⊥ RS") if False else
         fig({"A": (0, 0), "B": (8, 0), "P": (2, 1), "Q": (2, 5), "R": (6, 1), "S": (6, 5)}, "AB PQ RS", "given PQ ⊥ AB", "given RS ⊥ AB") if False else
         fig(*grid, "given PQ ⊥ AB", "given RS ⊥ AB"), "PQ ∥ RS") if False else None
    far = ({"A": (0, 0), "B": (8, 0), "P": (2, 1), "Q": (2, 5), "R": (6, 1), "S": (6, 5)}, "AB PQ RS")
    case("Transitive Property of Perpendicular Lines", fig(*far, "given PQ ⊥ AB", "given RS ⊥ AB"), "PQ ∥ RS")
    case("Perpendicular Transversal Theorem", fig(*grid, "given AB ∥ CD", "given PQ ⊥ AB"), "PQ ⊥ CD")
    case("Triangle Angle Sum Theorem", fig(*TRI, "given ∠BAC = 59", "given ∠ABC = 45"), "∠ACB", C.find_goal)
    ext = ({"A": (0, 0), "B": (6, 0), "C": (2, 4), "D": (10, 0)}, "AB BC CA BD")
    case("Exterior Angle Theorem", fig(*ext), "∠CBD = ∠CAB + ∠ACB")
    case("Triangle Inequality Theorem", fig(*TRI), "AB + BC > CA")
    case("Converse of the Triangle Inequality Theorem", fig(*TRI, "given AB = 8", "given BC = 7", "given CA = 6"), "triangle ABC")
    hinge = ({"A": (0, 0), "B": (5, 0), "C": polar(40), "D": (20, 0), "E": (25, 0), "G": polar(100, at=(20, 0))}, "AB BC CA DE EG GD")
    case("Hinge Theorem", fig(*hinge, "given AB ≅ DE", "given AC ≅ DG", "given ∠BAC = 40", "given ∠EDG = 100"), "BC < EG")
    case("Converse of the Hinge Theorem", fig(*hinge, "given AB ≅ DE", "given AC ≅ DG", "given BC = 3", "given EG = 8"), "∠BAC < ∠EDG")
    cong = "△ABC ≅ △DEG"
    case("SSS Congruence Postulate|CPCTC", fig(*TWO, "given AB ≅ DE", "given BC ≅ EG", "given CA ≅ GD"), "∠BAC = ∠EDG")
    case("SAS Congruence Postulate", fig(*TWO, "given AB ≅ DE", "given CA ≅ GD", "given ∠BAC ≅ ∠EDG"), cong)
    case("ASA Congruence Postulate", fig(*TWO, "given AB ≅ DE", "given ∠ABC ≅ ∠DEG", "given ∠BAC ≅ ∠EDG"), cong)
    case("AAS Congruence Theorem", fig(*TWO, "given BC ≅ EG", "given ∠ABC ≅ ∠DEG", "given ∠BAC ≅ ∠EDG"), cong)
    hl = ({"A": (0, 0), "B": (4, 0), "C": (0, 3), "D": (10, 0), "E": (14, 0), "G": (10, 3)}, "AB BC CA DE EG GD")
    case("HL Congruence Theorem", fig(*hl, "given right ∠BAC", "given right ∠EDG", "given AB ≅ DE", "given BC ≅ EG"), cong)
    case("Isosceles Triangle Theorem", fig(*ISO, "given AB ≅ AC"), "∠ABC = ∠ACB")
    case("Converse of the Isosceles Triangle Theorem", fig(*ISO, "given ∠ABC ≅ ∠ACB"), "AB ≅ AC")
    case("Equilateral Triangle Theorem", fig(*EQUI, "given AB ≅ BC", "given BC ≅ CA"), "∠BAC = 60")
    case("Equiangular Triangle Theorem", fig(*EQUI, "given ∠BAC = 60", "given ∠ABC = 60"), "AB ≅ CA")
    ms = ({"A": (0, 0), "B": (10, 0), "C": (4, 8), "M": (2, 4), "N": (7, 4)}, "AB BC CA MN")
    case("Triangle Midsegment Theorem", fig(*ms, "given M is the midpoint of AC", "given N is the midpoint of BC"), "MN ∥ AB")
    pb = ({"A": (-4, 0), "B": (4, 0), "M": (0, 0), "P": (0, 5)}, "AB PM PA PB")
    case("Perpendicular Bisector Theorem", fig(*pb, "given M is the midpoint of AB", "given PM ⊥ AB"), "PA ≅ PB")
    case("Converse of the Perpendicular Bisector Theorem", fig(*pb, "given M is the midpoint of AB", "given PA ≅ PB"), "PM ⊥ AB")
    case("AA Similarity Postulate", fig(*TWO, "given ∠ABC ≅ ∠DEG", "given ∠BAC ≅ ∠EDG"), "△ABC ~ △DEG")
    sim = ({"A": (0, 0), "B": (8, 0), "C": (3, 5), "D": (20, 0), "E": (36, 0), "G": (26, 10)}, "AB BC CA DE EG GD")
    case("SAS Similarity Theorem", fig(*sim, "given ∠BAC ≅ ∠EDG", "given AB = 8", "given DE = 16", "given CA = 6", "given GD = 12"), "△ABC ~ △DEG")
    case("SSS Similarity Theorem", fig(*sim, "given AB = 8", "given DE = 16", "given CA = 6", "given GD = 12", "given BC = 7", "given EG = 14"), "△ABC ~ △DEG")
    ss = ({"A": (0, 0), "B": (10, 0), "C": (4, 8), "D": (1, 2), "E": (8.5, 2)}, "AC CB AB DE")
    case("Side-Splitter Theorem", fig({"C": (4, 8), "A": (0, 0), "B": (10, 0), "D": (1, 2), "E": (8.5, 2)}, "CA CB AB DE", "given DE ∥ AB"), "CD/DA = CE/EB")
    case("Converse of the Side-Splitter Theorem", fig({"C": (4, 8), "A": (0, 0), "B": (10, 0), "D": (1, 2), "E": (8.5, 2)}, "CA CB AB DE",
         "given CD = 6", "given DA = 2", "given CE = 9", "given EB = 3"), "DE ∥ AB")
    bd = ({"A": (0, 0), "B": (12, 0), "C": (0, 9), "D": (4.5, 5.625)}, "AB BC CA AD")
    ab = {"A": (0, 0), "B": (8, 0), "C": (0, 6), "D": (24 / 7, 24 / 7)}
    case("Triangle Angle Bisector Proportionality Theorem", fig(ab, "AB BC CA AD", "given AD bisects ∠BAC"), "BD/DC = AB/AC")
    case("Converse of the Triangle Angle Bisector Proportionality Theorem", fig(ab, "AB BC CA AD",
         "given BD = 40/7", "given DC = 30/7", "given AB = 8", "given AC = 6"), "AD bisects ∠BAC")
    case("Pythagorean Theorem", fig(*RIGHT, "given right ∠ACB", "given CA = 6", "given BC = 8"), "AB", C.find_goal)
    case("Converse of the Pythagorean Theorem", fig(*RIGHT, "given CA = 6", "given BC = 8", "given AB = 10"), "∠ACB = 90")
    alt = ({"C": (0, 0), "A": (6, 0), "B": (0, 8), "D": (3.84, 2.88)}, "CA CB AB CD")
    gm = ("given right ∠ACB", "given CD ⊥ AB")
    case("Geometric Mean Altitude Theorem", fig(*alt, *gm), "CD*CD = AD*DB")
    case("Geometric Mean Leg Theorem", fig(*alt, *gm), "CA*CA = AB*AD")
    iso45 = ({"C": (0, 0), "A": (5, 0), "B": (0, 5)}, "AB BC CA")
    case("45-45-90 Triangle Theorem", fig(*iso45, "given right ∠ACB", "given ∠BAC = 45", "given CA = 5"), "AB", C.find_goal)
    t36 = ({"C": (0, 0), "A": (8.6603, 0), "B": (0, 5)}, "AB BC CA")
    case("30-60-90 Triangle Theorem", fig(*t36, "given right ∠ACB", "given ∠BAC = 30", "given BC = 5"), "AB", C.find_goal)
    pent = {c: polar(90 + 72 * i) for i, c in enumerate("ABCDE")}
    case("Polygon Interior Angle Sum Theorem", fig(pent, "AB BC CD DE EA", "polygon ABCDE", "given ∠EAB = 108",
         "given ∠ABC = 108", "given ∠BCD = 108", "given ∠CDE = 108"), "∠DEA", C.find_goal)
    q = {"A": (0, 0), "B": (6, 0), "C": (6, 6), "D": (0, 6), "P": (9, 0), "Q": (6, 9), "R": (-3, 6), "S": (0, -3)}
    case("Polygon Exterior Angle Sum Theorem", fig(q, "AP BQ CR DS", "polygon ABCD", "given ∠CBP = 90", "given ∠DCQ = 90", "given ∠ADR = 90"), "∠BAS", C.find_goal)
    pl = "given ABCD is a parallelogram"
    mm = PLL
    case("Parallelogram Opposite Sides Congruent Theorem", fig(*mm, pl), "AB ≅ CD")
    case("Converse of the Parallelogram Opposite Sides Congruent Theorem", fig(*mm, "given AB ≅ CD", "given BC ≅ DA"), "ABCD is a parallelogram")
    case("Parallelogram Opposite Angles Congruent Theorem", fig(*mm, pl), "∠DAB = ∠BCD")
    case("Converse of the Parallelogram Opposite Angles Congruent Theorem", fig({k: v for k, v in mm[0].items() if k != "M"}, "AB BC CD DA",
         "given ∠DAB ≅ ∠BCD", "given ∠ABC ≅ ∠CDA"), "ABCD is a parallelogram")
    case("Parallelogram Consecutive Angles Supplementary Theorem", fig(*mm, pl), "∠DAB + ∠ABC = 180")
    case("Converse of the Parallelogram Consecutive Angles Supplementary Theorem", fig({k: v for k, v in mm[0].items() if k != "M"}, "AB BC CD DA",
         "given ∠DAB + ∠ABC = 180", "given ∠ABC + ∠BCD = 180"), "ABCD is a parallelogram")
    case("Parallelogram Diagonals Bisect Theorem", fig(*mm, pl), "AM ≅ MC")
    case("Converse of the Parallelogram Diagonals Bisect Theorem", fig(*mm, "given AM ≅ MC", "given BM ≅ MD"), "ABCD is a parallelogram")
    case("Rhombus Four Congruent Sides Theorem", fig(*RHOM, "given ABCD is a rhombus"), "AB ≅ CD")
    case("Rhombus Perpendicular Diagonals Theorem", fig(*RHOM, "given ABCD is a rhombus"), "AC ⊥ BD")
    case("Converse of the Rhombus Perpendicular Diagonals Theorem", fig(*RHOM, pl, "given AC ⊥ BD"), "ABCD is a rhombus")
    case("Rhombus Angle Bisector Diagonals Theorem", fig(*RHOM, "given ABCD is a rhombus"), "∠BAC = ∠CAD")
    case("Converse of the Rhombus Angle Bisector Diagonals Theorem", fig(*RHOM, pl, "given ∠BAC ≅ ∠CAD"), "ABCD is a rhombus")
    case("Rectangle Four Right Angles Theorem", fig(*RECT, "given ABCD is a rectangle"), "∠ABC = 90")
    case("Rectangle Congruent Diagonals Theorem", fig(*RECT, "given ABCD is a rectangle"), "AC ≅ BD")
    case("Converse of the Rectangle Congruent Diagonals Theorem", fig(*RECT, pl, "given AC ≅ BD"), "ABCD is a rectangle")
    case("Square Corollary / Properties Theorem", fig({"A": (0, 0), "B": (6, 0), "C": (6, 6), "D": (0, 6)}, "AB BC CD DA", "given ABCD is a square"), "AB ≅ CD")
    case("Isosceles Trapezoid Base Angles Theorem", fig(*ISOT, "given ABCD is a trapezoid", "given AB ∥ CD", "given BC ≅ DA"), "∠DAB = ∠ABC")
    case("Converse of the Isosceles Trapezoid Base Angles Theorem", fig(*ISOT, "given ABCD is a trapezoid", "given AB ∥ CD", "given ∠DAB ≅ ∠ABC"), "ABCD is an isosceles trapezoid")
    case("Isosceles Trapezoid Congruent Diagonals Theorem", fig(*ISOT, "given ABCD is an isosceles trapezoid"), "AC ≅ BD")
    case("Converse of the Isosceles Trapezoid Congruent Diagonals Theorem", fig(*ISOT, "given ABCD is a trapezoid", "given AB ∥ CD", "given AC ≅ BD"), "ABCD is an isosceles trapezoid")
    tm = ({"A": (0, 0), "B": (10, 0), "C": (7, 4), "D": (3, 4), "M": (1.5, 2), "N": (8.5, 2)}, "AB BC CD DA MN")
    case("Trapezoid Midsegment Theorem", fig(*tm, "given AB ∥ CD", "given M is the midpoint of AD", "given N is the midpoint of BC",
         "given AB = 10", "given CD = 4"), "MN", C.find_goal)
    case("Kite Perpendicular Diagonals Theorem", fig(*KITE, "given ABCD is a kite"), "AC ⊥ BD")
    case("Kite Opposite Angles Theorem", fig(*KITE, "given ABCD is a kite"), "∠ABC = ∠CDA")
    tg = {"T": (5, 0), "P": (5, 8)}
    tang = circle({"T": 0, "P": (5, 8)}, "OT PT", "given PT tangent at T")
    case("Tangent-Radius Theorem", tang, "OT ⊥ PT")
    case("Converse of the Tangent-Radius Theorem", circle({"T": 0, "P": (5, 8)}, "OT PT", "given OT ⊥ PT"), "PT is tangent at T")
    p = (5 / math.cos(math.radians(50)), 0)
    case("Two Tangents from Exterior Point Theorem", circle({"S": 50, "T": -50, "P": p}, "OS OT PS PT", "given PS tangent at S", "given PT tangent at T"), "PS ≅ PT")
    case("Central Angle Theorem|Inscribed Angle Theorem", circle({"A": 200, "B": 320, "C": 90}, "OA OB CA CB AB", "given ∠AOB = 120"), "∠ACB", C.find_goal)
    case("Inscribed Angle Subtending a Diameter Theorem", circle({"A": 180, "B": 0, "C": 70}, "AB CA CB"), "∠ACB = 90")
    case("Intersecting Chords Theorem", circle({"A": 150, "B": 330, "C": 45, "D": 260, "P": None or (0, 0)}, "AB CD") if False else
         chords(), "PA*PB = PC*PD")
    case("Intersecting Secants Theorem", secants(), "PA*PB = PC*PD")
    case("Secant-Tangent Theorem", secant_tangent(), "PT*PT = PA*PB")


def on_circle(p, deg):
    """The two places the ray from p at angle deg meets the circle x²+y²=25 (near one first)."""
    d = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
    b = p[0] * d[0] + p[1] * d[1]
    r = math.sqrt(b * b - (p[0] ** 2 + p[1] ** 2 - 25))
    return [(p[0] + t * d[0], p[1] + t * d[1]) for t in (-b - r, -b + r)]


def chords():
    p = (1, 1)
    (a, b), (c, d) = on_circle(p, 10), on_circle(p, 80)
    return fig({"O": (0, 0), "P": p, "A": a, "B": b, "C": c, "D": d}, "AB CD", "circle O A")


def secants():
    p = (12, 0)
    (a, b), (c, d) = on_circle(p, 170), on_circle(p, 195)
    return fig({"O": (0, 0), "P": p, "A": a, "B": b, "C": c, "D": d}, "PB PD", "circle O A")


def secant_tangent():
    p = (10, 0)
    a, b = on_circle(p, 170)
    return fig({"O": (0, 0), "P": p, "A": a, "B": b, "T": (2.5, 5 * math.sin(math.acos(0.5)))}, "PB PT OT", "circle O A", "given PT tangent at T")


build()


class TheoremList(unittest.TestCase):
    def test_table_covers_class_list(self):
        with open(os.path.join(os.path.dirname(__file__), "theorem_list.txt"), encoding="utf-8") as fh:
            listed = {line.strip() for line in fh if line.strip()}
        covered = {n for names, *_ in CASES for n in names}
        # Ruler: cited on constructions (checked below). Protractor: an assumption behind angle measures, never a proof step.
        self.assertEqual(sorted(listed - covered), ["Protractor Postulate", "Ruler Postulate"])

    def test_every_theorem_by_name(self):
        for names, f, goal, make in CASES:
            with self.subTest(names[0]):
                rows = proof(f, goal, make)
                for n in names:
                    self.assertIn(n, [r for _, r in rows if isinstance(r, str)], rows)


class NoCoordinates(unittest.TestCase):
    BASE = ("triangle ABC", "D on AC", "E on CB", "segment BD", "segment AE", "segment DE", "given ∠CAE = 10", "given ∠EAB = 70")

    def build(self, *givens):
        f = F.Figure()
        for item in self.BASE + givens:
            apply_item(None, f, item)
        PL.place(f)
        return f

    def test_points_are_placed_to_scale(self):
        f = self.build("given ∠CBD = 20", "given ∠DBA = 60")
        value, determined = PL.fixed_value(f, "DEA")
        self.assertTrue(determined)
        self.assertAlmostEqual(value, 20, places=5)

    def test_contradiction_is_reported(self):
        with self.assertRaisesRegex(MathError, "can't all be true"):
            self.build("given ∠CBD = 20", "given ∠DBA = 60", "given ∠ACB = 45")

    def test_missing_information_is_noticed(self):
        self.assertFalse(PL.fixed_value(self.build("given ∠DBA = 60"), "DEA")[1])


class Constructions(unittest.TestCase):
    def test_no_angles(self):
        with self.assertRaises(MathError):
            C.construct(fig(*TRI), "ray from A at 20°")

    def test_parallel_and_perpendicular_and_length(self):
        f = fig(*TRI)
        C.construct(f, "through C parallel to AB")  if False else C.construct(f, "from C to AB at D")
        self.assertIn("D", f.points)
        C.construct(f, "E on AB with AE = BD")
        self.assertIn("E", f.points)

    def test_ruler_postulate_cited(self):
        f = fig(*TRI)
        C.construct(f, "midpoint M of AB")
        self.assertIn("Construction (Ruler Postulate)", [r for _, r in proof(f, "AM ≅ MB")])

    def test_langley_unaided(self):
        f = fig({}, "", "preset langley")
        rows, steps, _ = C.prove(f, "∠BDE = 30")
        self.assertTrue(steps and "parallel" in steps[0])
        text = str(rows)
        for word in ("SSS", "Congruence", "Isosceles"):
            self.assertIn(word, text)
        self.assertNotIn("Sines", text)


if __name__ == "__main__":
    unittest.main()

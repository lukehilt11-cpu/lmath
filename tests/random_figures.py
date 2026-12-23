"""Random problems with known answers, to test the figure engine on things nobody wrote a case for.

Triangle ABC with D on AC and E on CB, integer angles at A and B and at the two cevians; a target angle is picked whose true value is a whole
number. The truth is computed here with coordinates and trigonometry — the solver never sees any of that — so a test can check the one property
that matters most: when the engine answers, the answer is right. Some of these are plain angle chases and some need helper lines."""
import math, random, json, sys
def pt(ang_deg, origin, dist=1.0): return (origin[0]+dist*math.cos(math.radians(ang_deg)), origin[1]+dist*math.sin(math.radians(ang_deg)))
def inter(p, d1, q, d2):
    # p + t d1 = q + s d2
    det = d1[0]*(-d2[1]) - d1[1]*(-d2[0])
    t = ((q[0]-p[0])*(-d2[1]) - (q[1]-p[1])*(-d2[0])) / det
    return (p[0]+t*d1[0], p[1]+t*d1[1])
def ang(p, v, q):
    a=(p[0]-v[0],p[1]-v[1]); b=(q[0]-v[0],q[1]-v[1])
    return math.degrees(math.acos(max(-1,min(1,(a[0]*b[0]+a[1]*b[1])/(math.hypot(*a)*math.hypot(*b))))))
def make(alpha,beta,x,y):
    A=(0.0,0.0); B=(1.0,0.0)
    d=lambda a:(math.cos(math.radians(a)),math.sin(math.radians(a)))
    C=inter(A,d(alpha),B,d(180-beta))
    D=inter(A,d(alpha),B,d(180-x))     # on AC: ray from B making angle x with BA
    E=inter(B,d(180-beta),A,d(y))      # on CB: ray from A making angle y with AB
    return dict(A=A,B=B,C=C,D=D,E=E)
TARGETS=[("DEA","D","E","A"),("BDE","B","D","E"),("CDE","C","D","E"),("CED","C","E","D"),("AED","A","E","D"),("DEB","D","E","B"),("ADE","A","D","E"),("AEB","A","E","B")]
def problems(n=12, seed=7):
    rnd=random.Random(seed); out=[]; seen=set()
    tries=0
    while len(out)<n and tries<20000:
        tries+=1
        alpha=rnd.choice(range(30,140,10)); beta=rnd.choice(range(30,140,10))
        if alpha+beta>=170: continue
        x=rnd.choice(range(10,beta,10)); y=rnd.choice(range(10,alpha,10))
        P=make(alpha,beta,x,y)
        # D must be on segment AC and E on segment CB
        if not (0<math.dist(P["A"],P["D"])<math.dist(P["A"],P["C"]) and 0<math.dist(P["B"],P["E"])<math.dist(P["B"],P["C"])): continue
        name,a,b,c=rnd.choice(TARGETS)
        v=ang(P[a],P[b],P[c])
        if abs(v-round(v))>1e-6: continue
        key=(alpha,beta,x,y,name)
        if key in seen: continue
        seen.add(key)
        cmd=("figure new ; triangle ABC ; D on AC ; E on CB ; segment DB ; segment AE ; segment DE ; F = DB meets AE ; "
             f"given ∠CAB = {alpha} ; given ∠CBA = {beta} ; given ∠DBA = {x} ; given ∠EAB = {y} ; find angle {name}")
        out.append({"id":f"a{alpha}b{beta}x{x}y{y}:{name}","cmd":cmd,"answer":int(round(v))})
    return out

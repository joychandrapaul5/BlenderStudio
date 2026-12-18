# Fits the left hand onto the door lever: fingertips wrap the bar, palm sits behind it, nothing pokes through.
# python -I grip_fit.py   (prints the best GRIP_P values; paste them into leo_build.py)
import sys, os, random, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = ["x", "--", "/home/claude/gf", "4", "240", "none"]
ns = {"__name__": "leo", "__file__": os.path.join(HERE, "leo_build.py")}
exec(compile(open(os.path.join(HERE, "leo_build.py")).read(), "leo_build.py", "exec"), ns)
from mathutils import Vector
LEO, state, GRIP_P, lever_pivot, LEVER_L, LEVER_R = (ns[k] for k in ("LEO", "state", "GRIP_P", "lever_pivot", "LEVER_L", "LEVER_R"))
def seg_dist(p, a, b):
    ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared)); return (p - (a + ab * t)).length
def metrics():
    m = lever_pivot.matrix_world; a = m.translation + m @ Vector((0, 0, 0)) * 0; a = m @ Vector((0, 0.026, 0)); b = m @ Vector((-LEVER_L, 0.026, 0))
    P = LEO.pose.bones; W = LEO.matrix_world; out = {}
    for f in "12345":
        pts = [W @ P[f"finger{f}-{j}.L"].tail for j in (1, 2, 3)] + [W @ P[f"finger{f}-{j}.L"].head for j in (1, 2, 3)]
        out[f] = [seg_dist(q, a, b) for q in pts]
    out["wrist"] = seg_dist(W @ P["wrist.L"].tail, a, b); out["wrist_h"] = seg_dist(W @ P["wrist.L"].head, a, b)
    return out
def score(par):
    GRIP_P.update(par); state(1285); m = metrics(); s = 0.0
    for f in "2345":
        tip = m[f][2]; mid = m[f][1]; base = m[f][0]
        s += (tip - 0.017) ** 2 * 3 + (mid - 0.019) ** 2 + (base - 0.03) ** 2 * 0.5
        for d in m[f]: s += max(0, 0.0125 - d) ** 2 * 40            # penetration
    s += (m["1"][2] - 0.017) ** 2 * 2 + sum(max(0, 0.0125 - d) ** 2 * 40 for d in m["1"])
    s += (m["wrist"] - 0.045) ** 2 * 1.5
    return s
best = dict(off=Vector(GRIP_P["off"]), rx=GRIP_P["rx"], ry=GRIP_P["ry"], rz=GRIP_P["rz"], cs=GRIP_P["cs"], pole=Vector(GRIP_P["pole"]))
bs = score(best); rnd = random.Random(1); print("start", round(bs, 5))
for it in range(260):
    k = 1.0 if it < 120 else 0.4
    c = dict(best); c["off"] = best["off"] + Vector((rnd.gauss(0, .012 * k), rnd.gauss(0, .012 * k), rnd.gauss(0, .012 * k)))
    for a in ("rx", "ry", "rz"): c[a] = best[a] + rnd.gauss(0, 14 * k)
    c["cs"] = min(1.25, max(0.5, best["cs"] + rnd.gauss(0, .08 * k)))
    sc_ = score(c)
    if sc_ < bs: best, bs = c, sc_
    if it % 40 == 0: print(it, round(bs, 5), flush=True)
score(best)
print("BEST", round(bs, 5), "off", tuple(round(v, 4) for v in best["off"]), "rx", round(best["rx"], 1), "ry", round(best["ry"], 1), "rz", round(best["rz"], 1), "cs", round(best["cs"], 2))
m = metrics(); print({k: [round(x, 3) for x in v] if isinstance(v, list) else round(v, 3) for k, v in m.items()})

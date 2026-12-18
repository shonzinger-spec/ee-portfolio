"""Fit a binary linear head on fixed gradient features, then freeze Q5 weights."""
import random
rng = random.Random(51)
kernels = [[-0.5, 0., 0.5], [0.5, 0., -0.5]]
def features(x):
    out = []
    for k in kernels:
        v = [max(0., sum(a*b for a,b in zip(k,x[i:i+3]))) for i in range(14)]
        out.extend(max(v[i:i+2]) for i in range(0,14,2))
    return out

weights = [0.] * 14
for epoch in range(1000):
    slope = rng.choice([-6,-4,-2,2,4,6])
    y = 1 if slope > 0 else -1
    f = features([slope*(j-8)+rng.randint(-2,2) for j in range(16)])
    margin = y*sum(a*b for a,b in zip(weights,f))
    if margin < 6:
        weights = [a + 0.015*y*b for a,b in zip(weights,f)]
def emit(name, rows):
    print("static const int8_t %s[2][%d] = {" % (name,len(rows[0])))
    for row in rows:
        q = [round(x*32) for x in row]
        assert all(-127 <= a <= 127 for a in q)
        print("    {" + ", ".join(map(str,q)) + "},")
    print("};")
emit("filters", kernels)
emit("head", [weights, [-x for x in weights]])

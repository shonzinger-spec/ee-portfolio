"""Single-line outage screening. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(123)
data = dict(
    axis="Outage index",
    unit="pu",
    names=["Lowest voltage", "Highest voltage"],
    parameter="Scenario",
    source="study.py",
    cases={},
    metrics={},
)


def record(label, x, *ys, **metrics):
    assert len(ys) == len(data["names"]) and np.all(np.diff(x) > 0)
    series = np.array([x, *ys], float)
    assert np.isfinite(series).all()
    indices = np.linspace(0, len(x) - 1, min(len(x), 900), dtype=int)
    data["cases"][label] = series[:, indices].tolist()
    data["metrics"][label] = {key: float(value) for key, value in metrics.items()}


from pypower.case300 import case300
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.makeB import makeB
from pypower.makeSbus import makeSbus
from pypower.fdpf import fdpf
from pypower.ppoption import ppoption
from scipy.sparse.csgraph import connected_components

for scale in [1, 0.95]:
    p = ext2int(case300())
    b = p["bus"]
    b[:, 2:4] *= scale
    S = makeSbus(100, b, p["gen"])
    initial = b[:, 7] * np.exp(1j * np.deg2rad(b[:, 8]))
    rows = []
    islands = 0
    for i in range(len(p["branch"])):
        br = np.delete(p["branch"], i, axis=0)
        Y, *_ = makeYbus(100, b, br)
        if connected_components(Y, directed=False)[0] > 1:
            islands += 1
            continue
        B, D = makeB(100, b, br, 2)
        V, ok, _ = fdpf(
            Y,
            S,
            initial.copy(),
            B,
            D,
            *[np.where(b[:, 1] == j)[0] for j in [3, 2, 1]],
            ppoption(VERBOSE=0, PF_MAX_IT_FD=60),
        )
        if ok:
            rows.append([i, min(abs(V)), max(abs(V))])
    assert len(rows) > 200 and islands > 0
    record(
        f"{scale:.0%} load",
        *np.array(rows).T,
        islands=islands,
        solved=len(rows),
        unresolved=len(p["branch"]) - islands - len(rows),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

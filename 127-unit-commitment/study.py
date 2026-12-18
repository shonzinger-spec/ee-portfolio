"""Three-day thermal dispatch. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import optimize

rng = np.random.default_rng(127)
data = dict(
    axis="Hour",
    unit="MW",
    names=["Base unit", "Peaker"],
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


h = np.arange(72)
demand = 74 + 26 * np.cos((h - 18) * np.pi / 12)
for reserve in [5, 22]:
    P, U, S = np.eye(432).reshape(3, 2, 72, 432)
    rows = []

    def bound(x, l, r):
        rows.append((x, l, r))

    for i in h:
        bound(P[:, i].sum(0), demand[i], demand[i])
        bound(85 * U[0, i] + 50 * U[1, i], demand[i] + reserve, np.inf)
        for j, cap in enumerate([85, 50]):
            bound(P[j, i] - cap * U[j, i], -np.inf, 0)
            bound(P[j, i] - 12 * U[j, i], 0, np.inf)
            change = U[j, i] - (U[j, i - 1] if i else 0)
            bound(S[j, i] - change, 0, np.inf)
            for k in range(i, min(i + 3, 72)):
                bound(U[j, k] - change, 0, np.inf)
            for k in range(i, min(i + 2, 72)):
                bound(U[j, k] - change, -np.inf, 1)
    A, l, r = zip(*rows)
    cost = np.repeat([20, 42, 75, 95, 600, 320], 72)
    sol = optimize.milp(
        cost,
        integrality=np.repeat([0, 0, 1, 1, 1, 1], 72),
        bounds=optimize.Bounds(0, np.repeat([78, 50, 1, 1, 1, 1], 72)),
        constraints=optimize.LinearConstraint(np.array(A), l, r),
    )
    assert sol.success and np.allclose((P @ sol.x).sum(0), demand)
    record(
        f"{reserve} MW reserve",
        h,
        *(P @ sol.x),
        cost=sol.fun,
        starts=round((S @ sol.x).sum()),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

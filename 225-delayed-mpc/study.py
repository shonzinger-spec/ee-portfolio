"""Predictive control with transport delay. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import optimize

rng = np.random.default_rng(225)
data = dict(
    axis="Sample",
    unit="relative",
    names=["Output", "Target"],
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


t = np.arange(90)
target = np.where(t < 20, 0.2, np.where(t < 62, 0.85, 0.4))
for lag in [2, 7]:
    q = [0.2] * lag
    y = 0.2
    last = 0.2
    out = []
    guess = np.full(10, 0.2)

    def residual(u):
        pred = y
        err = []
        for j, val in enumerate(q + list(u)):
            pred += 0.15 * (val - pred**1.3)
            err.extend([pred - target[min(i + j, 89)], 10 * max(0, pred - 0.88)])
        return np.r_[err, 0.25 * np.diff(np.r_[last, u])]

    for i in t:
        sol = optimize.least_squares(residual, guess, bounds=(0, 1.15))
        guess = np.r_[sol.x[1:], sol.x[-1]]
        last = sol.x[0]
        q.append(last)
        y += 0.15 * (q.pop(0) - y**1.3)
        out.append(y)
    assert max(out) < 0.89 and abs(y - 0.4) < 0.01
    record(
        f"Delay {lag}", t, out, target, tracking_rms=np.mean((out - target) ** 2) ** 0.5
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

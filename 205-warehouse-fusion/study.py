"""Warehouse robot localization. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(205)
data = dict(
    axis="Time (s)",
    unit="m",
    names=["East", "North"],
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


t = np.arange(401) * 0.1
velocity = np.repeat([[1, 0], [0, 1], [-1, 0], [0, -1]], 100, axis=0)
truth = np.vstack(([0, 0], np.cumsum(0.1 * velocity, axis=0)))
odo = 0.103 * velocity + rng.normal(0, 0.003, velocity.shape)
fix = truth + rng.normal(0, 0.05, truth.shape)
for blocked in [False, True]:
    state = np.zeros(2)
    path = [state.copy()]
    P = 0
    for i, d in enumerate(odo, 1):
        state += d
        P += 0.00006
        if i % 10 == 0 and not (blocked and 100 <= i <= 210):
            gain = P / (P + 0.05**2)
            state += gain * (fix[i] - state)
            P *= 1 - gain
        path.append(state.copy())
    err = np.linalg.norm(path - truth, axis=1)
    assert err[-1] < 0.15 and max(err) < 0.6
    record(
        "Blocked aisle" if blocked else "Regular fixes",
        t,
        *np.array(path).T,
        peak_m=max(err),
        closing_error_m=err[-1],
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

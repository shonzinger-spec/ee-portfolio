"""Delayed fluid-loop recovery. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(137)
data = dict(
    axis="Normalized time",
    unit="relative",
    names=["Pressure", "Setpoint"],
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


t = np.arange(600) * 0.01
for predictive in [False, True]:
    p = 1
    q = [1] * 12
    out = []
    est = 1
    for s in t:
        drain = (
            0.15 if 1 < s < 3 else 1 + 2 * np.exp(-max(0, s - 3) * 5) * (s >= 3)
        ) * np.sqrt(p)
        last = p
        flow = q.pop(0)
        p += 0.01 * (flow - drain)
        est += 0.35 * (flow - (p - last) / 0.01 - est)
        predicted = p + 0.01 * (sum(q) - len(q) * est) if predictive else p
        q.append(np.clip((est if predictive else 1) + 5 * (1 - predicted), 0, 3))
        out.append(p)
    assert min(out) > 0 and abs(out[-1] - 1) < 0.01
    record(
        "Predictive" if predictive else "Feedback",
        t,
        out,
        np.ones_like(t),
        minimum=min(out),
        peak=max(out),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

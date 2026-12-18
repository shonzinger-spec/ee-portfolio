"""Pantograph contact loss. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import integrate

rng = np.random.default_rng(169)
data = dict(
    axis="Time (s)",
    unit="mm",
    names=["Wire", "Shoe"],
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


t = np.linspace(0, 2, 801)
for force in [30, 210]:

    def dynamics(t, state):
        w, u, p, v = state
        contact = 2e5 * max(0, p - w)
        return (
            u,
            (contact - 4000 * w - 40 * u + force * np.sin(40 * t)) / 4,
            v,
            (80 - 2000 * p - 50 * v - contact) / 6,
        )

    w, u, p, v = integrate.solve_ivp(
        dynamics, [0, 2], [0.013, 0, 0.0134, 0], t_eval=t, max_step=0.0005
    ).y
    gap = np.maximum(0, w - p)
    assert max(abs(w)) < 0.1
    record(
        f"{force} N forcing",
        t,
        w * 1000,
        p * 1000,
        open_percent=100 * np.mean(gap > 0),
        arc_proxy_seconds=np.sum((gap > 0) * np.exp(-gap / 0.002)) * 0.0025,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

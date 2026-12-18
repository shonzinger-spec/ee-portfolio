"""Robotic leg takeoff and landing. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import integrate

rng = np.random.default_rng(209)
data = dict(
    axis="Time (s)",
    unit="m",
    names=["Hip", "Foot"],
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


t = np.linspace(0, 1.4, 701)
for stroke in [0.12, 0.22]:

    def force(s, h, v):
        length = 0.65 + stroke * (0.1 < s < 0.23)
        return max(0, 1800 * (length - h) - 55 * v) if h < length else 0

    def rhs(s, state):
        h, v = state
        return v, force(s, h, v) / 8 - 9.81

    h, v = integrate.solve_ivp(
        rhs, [0, 1.4], [0.65 - 8 * 9.81 / 1800, 0], t_eval=t, max_step=0.0005
    ).y
    foot = np.maximum(h - 0.65 - stroke * ((t > 0.1) & (t < 0.23)), 0)
    loads = [force(*row) for row in zip(t, h, v)]
    assert max(foot) > 0.01 and min(loads) == 0 and min(h) > 0
    record(
        f"{stroke} m extension", t, h, foot, apex_m=max(h), peak_contact_N=max(loads)
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

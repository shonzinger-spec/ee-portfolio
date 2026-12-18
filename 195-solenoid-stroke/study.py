"""Solenoid travel and valve flow. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import integrate

rng = np.random.default_rng(195)
data = dict(
    axis="Normalized time",
    unit="relative",
    names=["Travel", "Flow"],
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


t = np.linspace(0, 12, 601)
for damping in [1, 3]:

    def rhs(s, state):
        flux, x, v = state
        return (
            4 * (np.tanh(2 * (1 < s < 7)) - flux),
            v,
            3 * flux**2 / (1 + 0.4 * x) ** 2 - 2 * x - damping * v,
        )

    flux, x, v = integrate.solve_ivp(rhs, [0, 12], [0, 0, 0], t_eval=t, max_step=0.01).y
    opening = np.clip(x, 0, 1)
    flow = opening * np.sqrt(1 - 0.45 * opening)
    assert max(flow) < 1 and max(x) > 0.6 and np.all(flow >= 0)
    record(
        f"Damping {damping}",
        t,
        x,
        flow,
        peak_travel=max(x),
        volume_proxy=integrate.trapezoid(flow, t),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

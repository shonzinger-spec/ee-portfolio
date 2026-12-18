"""Transient coupling across an isolation barrier. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import integrate

rng = np.random.default_rng(197)
data = dict(
    axis="Normalized time",
    unit="relative",
    names=["Input", "Pickup"],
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
for shunt in [0.1, 1, 4]:
    C = np.array([[shunt + 0.4, -0.2], [-0.2, 1.2]])

    def rhs(s, v):
        return np.linalg.solve(
            C, [-0.4 * (s - 2) * np.exp(-((s - 2) ** 2)) - v[0], -v[1]]
        )

    _, pickup = integrate.solve_ivp(rhs, [0, 12], [0, 0], t_eval=t, max_step=0.01).y
    assert min(np.linalg.eigvalsh(C)) > 0 and max(abs(pickup)) < 1
    record(
        f"Shunt {shunt}",
        t,
        np.exp(-((t - 2) ** 2)),
        pickup,
        peak_percent=max(abs(pickup)) * 100,
        residual=pickup[-1],
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

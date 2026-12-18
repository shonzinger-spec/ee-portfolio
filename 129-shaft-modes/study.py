"""Turbine shaft resonance screening. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(129)
data = dict(
    axis="Series compensation (%)",
    unit="Hz",
    names=["Electrical complement", "Torsional mode"],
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


x = np.linspace(1, 90, 400)
for stiffness in [18000, 30000]:
    M = np.diag([2, 1, 3])
    K = stiffness * np.array([[1, -1, 0], [-1, 2, -1], [0, -1, 1]])
    A = np.block([[np.zeros((3, 3)), np.eye(3)], [-np.linalg.solve(M, K), -np.eye(3)]])
    poles = np.linalg.eigvals(A)
    mode = min(poles.imag[poles.imag > 1]) / (2 * np.pi)
    f = 60 * (1 - np.sqrt(x / 100))
    assert poles.real.max() < 1e-6 and abs(f - mode).min() < 0.1
    record(
        f"{stiffness} shaft stiffness",
        x,
        f,
        np.full_like(f, mode),
        crossing_percent=x[np.argmin(abs(f - mode))],
        mode_Hz=mode,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

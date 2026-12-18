"""Audio-frequency rail shunting. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(163)
data = dict(
    axis="Distance (km)",
    unit="V",
    names=["Clear", "Shunted"],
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


x = np.linspace(0, 2, 101)
D = np.diff(np.eye(len(x)), axis=0)
for f in [1000, 2400]:
    z = 0.02 * (0.09 + 0.12 + 2j * np.pi * f * 0.0014)

    def solve(shunt):
        y = np.full(len(x), 0.02 / 8)
        y[0] += 1
        y[-1] += 0.2
        y[50] += shunt
        return abs(np.linalg.solve(D.T @ D / z + np.diag(y), np.eye(len(x))[0]))

    clear = solve(0)
    loaded = solve(16)
    assert loaded[-1] < clear[-1]
    record(
        f"{f} Hz",
        x,
        clear,
        loaded,
        attenuation_dB=20 * np.log10(clear[-1] / loaded[-1]),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

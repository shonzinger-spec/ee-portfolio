"""E-band backhaul in rain. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(213)
data = dict(
    axis="Distance (km)",
    unit="dB",
    names=["70 GHz loss", "80 GHz loss"],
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


km = np.linspace(0.1, 10, 200)
for rain in [0, 5, 25]:

    def loss(f, k, alpha, gas):
        return 20 * np.log10(4 * np.pi * f * 1e9 * km * 1000 / 299792458) + km * (
            gas + k * rain**alpha
        )

    a = loss(70, 1.03, 0.73, 0.45)
    b = loss(80, 1.17, 0.71, 0.35)
    assert np.all(np.diff(a) > 0) and np.all(np.diff(b) > 0)
    record(f"{rain} mm/h", km, a, b, loss70_dB=a[-1], loss80_dB=b[-1])

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

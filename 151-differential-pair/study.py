"""Differential microstrip geometry. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(151)
data = dict(
    axis="Width (mm)",
    unit="Ω",
    names=["Differential", "Target"],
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


w = np.linspace(0.08, 0.6, 521)
u = w / 0.18
ee = 2.4 + 1.4 / np.sqrt(1 + 12 / u)
single = np.where(
    u <= 1,
    60 * np.log(8 / u + u / 4),
    120 * np.pi / (u + 1.393 + 0.667 * np.log(u + 1.444)),
) / np.sqrt(ee)
for gap in [0.1, 0.2, 0.35]:
    z = 2 * single * (1 - 0.48 * np.exp(-0.96 * gap / 0.18))
    assert np.all(np.diff(z) < 0) and min(abs(z - 100)) < 0.2
    record(
        f"{gap} mm gap",
        w,
        z,
        w * 0 + 100,
        width_mm=w[np.argmin(abs(z - 100))],
        samples_in_band=sum(abs(z - 100) <= 1),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

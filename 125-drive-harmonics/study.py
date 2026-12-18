"""Drive harmonics and feeder resonance. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(125)
data = dict(
    axis="Frequency (Hz)",
    unit="Ω",
    names=["Drive bus", "Supply bus"],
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


f = np.arange(30, 2001, 2)
s = 2j * np.pi * f
for c in [100, 250, 500]:
    y = 1 / (0.04 + s * 0.0004)
    g = 1 / (0.02 + s * 0.0002)
    shunt = 0.05 + s * c * 1e-6
    drive = 1 / (shunt + y * g / (y + g))
    supply = drive * y / (y + g)
    assert np.allclose(shunt * drive + g * supply, 1)
    record(
        f"{c} µF",
        f,
        abs(drive),
        abs(supply),
        peak_Hz=f[abs(drive).argmax()],
        fifth_ohm=abs(drive[135]),
        seventh_ohm=abs(drive[195]),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

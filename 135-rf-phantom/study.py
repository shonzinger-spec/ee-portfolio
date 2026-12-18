"""RF absorption in a layered phantom. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(135)
data = dict(
    axis="Depth (cells)",
    unit="relative",
    names=["Accumulated loss", "Field envelope"],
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


x = np.arange(400)
for loss in [0.008, 0.05]:
    eps = np.where(x > 85, 3.0, 1.0)
    sigma = np.where((x > 145) & (x < 215), loss, 0.001)
    E = np.zeros(400)
    H = np.zeros(399)
    heat = E.copy()
    peak = E.copy()
    for k in range(830):
        H += 0.8 * np.diff(E)
        E[1:-1] += 0.8 * (np.diff(H) - sigma[1:-1] * E[1:-1]) / eps[1:-1]
        E[45] += np.sin(0.22 * k) * np.exp(-(((k - 85) / 35) ** 2))
        heat += sigma * E**2
        peak = np.maximum(peak, abs(E))
    assert 0 < peak[280] < peak[85] < 2 and min(heat) >= 0
    record(
        f"Loss {loss}", x, heat, peak, layer_fraction=heat[146:215].sum() / heat.sum()
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

"""Sensor amplifier tolerance budget. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(159)
data = dict(
    axis="Temperature (°C)",
    unit="V",
    names=["Worst corner", "Three sigma"],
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


from itertools import product

t = np.arange(-40, 126)
for years in [0, 10]:
    tol = (
        np.array([0.002, 0.01, 0.01])[:, None]
        + abs(t - 25) * np.array([10, 50, 25])[:, None] * 1e-6
        + years * 0.0002
    )

    def voltage(a, b, c):
        return (0.4 + a) * (1 + 5 * (1 + b) / (1 + c))

    corner = np.max(
        [
            voltage(*(tol * np.array(signs)[:, None]))
            for signs in product([-1, 1], repeat=3)
        ],
        axis=0,
    )
    rss = 2.4 + np.linalg.norm(tol * np.array([6, 2, 2])[:, None], axis=0)
    mc = voltage(*(rng.normal(size=(3, 10000, 1)) * tol[:, None, :] / 3))
    assert np.all(corner > rss) and np.allclose(mc.std(0) * 3, rss - 2.4, rtol=0.05)
    record(
        f"Year {years}",
        t,
        corner,
        rss,
        maximum_V=max(corner),
        hot_sigma_mV=mc[:, -1].std() * 1000,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

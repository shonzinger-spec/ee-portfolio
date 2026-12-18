"""56 Gb/s PAM4 decision feedback. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(109)
data = dict(
    axis="Symbol index",
    unit="level",
    names=["Channel", "Equalized"],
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


levels = np.arange(-3, 4, 2)
s = rng.choice(levels, 4000)


def slice_level(x):
    return np.clip(2 * np.round((x + 3) / 2) - 3, -3, 3)


for noise in [0.13, 0.38]:
    y = np.convolve(s, [1, 0.65, -0.25])[: len(s)] + rng.normal(0, noise, len(s))
    P = np.eye(5) * 100
    w = np.zeros(5)
    a = np.zeros_like(y)
    dec = a.copy()
    for i in range(2, len(y)):
        u = np.r_[y[i - 2 : i + 1], dec[i - 2 : i]]
        a[i] = u @ w
        dec[i] = s[i] if i < 600 else slice_level(a[i])
        gain = P @ u / (0.999 + u @ P @ u)
        w += gain * (dec[i] - a[i])
        P = (P - np.outer(gain, u @ P)) / 0.999

    def error(z):
        return np.mean(z[600:] != s[600:])

    assert error(dec) < error(slice_level(y))
    record(
        f"Noise σ {noise}",
        np.arange(600, 800),
        y[600:800],
        a[600:800],
        raw_SER=error(slice_level(y)),
        equalized_SER=error(dec),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

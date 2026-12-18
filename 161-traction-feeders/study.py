"""DC traction along a 30 km corridor. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(161)
data = dict(
    axis="Time (s)",
    unit="V",
    names=["Eastbound", "Westbound"],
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


t = np.arange(0, 1201, 3)
n = 61
for spacing in [10, 15]:
    feeds = (np.arange(n) % (spacing * 2) == 0) * 50
    D = np.diff(np.eye(n), axis=0)
    R = np.linalg.inv(D.T @ D / 0.004 + np.diag(feeds))
    out = []
    for s in t:
        pos = np.rint([s / 20, 60 - s / 20]).astype(int)
        power = np.bincount(
            pos,
            weights=1e6 * (1 + 0.5 * np.sin(s / 50 + np.array([0, 2]))),
            minlength=n,
        )
        v = np.full(n, 750.0)
        for _ in range(25):
            v = 750 - R @ (power / v)
        assert min(v) > 400 and max(abs(v - 750 + R @ (power / v))) < 0.001
        out.append(v[pos])
    record(f"{spacing} km spacing", t, *np.array(out).T, minimum_V=np.min(out))

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

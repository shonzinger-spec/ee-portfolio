"""Adaptive biphasic discharge into a dummy load. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(133)
data = dict(
    axis="Normalized time",
    unit="relative",
    names=["Terminal voltage", "Stored energy"],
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


t = np.linspace(0, 5, 501)
for r in [0.6, 1.4, 2]:
    v = 1
    energy = 0
    terminal = []
    stored = []
    for _ in t:
        terminal.append(v * (1 if v > 0.7 else -1) if v > 0.4 else 0)
        stored.append(v * v)
        if v > 0.4:
            current = v / (r * (1 + 0.2 * v))
            energy += 2 * v * current * 0.01
            v -= 0.01 * current
    assert abs(1 - energy - v * v) < 0.02 and 0.38 < v <= 0.4
    record(
        f"Load ×{r}",
        t,
        terminal,
        stored,
        active_duration=0.01 * np.count_nonzero(terminal),
        remaining_fraction=v * v,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

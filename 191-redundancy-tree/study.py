"""Common causes in a voting system. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(191)
data = dict(
    axis="Time (relative)",
    unit="probability",
    names=["With common cause", "Independent"],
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


t = np.linspace(0, 2, 201)
p = 1 - np.exp(-t * 0.1)
base = 3 * p * p - 2 * p**3
for rate in [0.005, 0.04]:
    fail = 1 - (1 - base) * np.exp(-rate * t)
    times = np.sort(rng.exponential(10, (100000, 3)), axis=1)[:, 1]
    samples = np.sort(np.minimum(times, rng.exponential(1 / rate, len(times))))
    difference = max(abs(np.searchsorted(samples, t) / len(samples) - fail))
    assert difference < 0.01 and np.all(fail >= base - 1e-12)
    record(
        f"Shared rate {rate}",
        t,
        fail,
        base,
        maximum_sampling_error=difference,
        final_probability=fail[-1],
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

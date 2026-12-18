"""Multi-detector pulse fusion. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import signal

rng = np.random.default_rng(193)
data = dict(
    axis="Time bin",
    unit="counts",
    names=["Fused", "Expected"],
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


t = np.arange(400)
truth = 20 + 45 * np.exp(-(((t - 225) / 29) ** 2))
for n in [3, 7]:
    counts = rng.poisson(truth, (n, len(t)))
    counts[0, 100:110] += 220
    fused = signal.convolve(
        np.pad(np.median(counts, axis=0), 2, mode="edge"), np.ones(5) / 5, mode="valid"
    )

    def rms(x):
        return np.mean((x - truth) ** 2) ** 0.5

    assert rms(fused) < rms(counts.mean(0))
    record(
        f"{n} counters",
        t,
        fused,
        truth,
        median_RMSE=rms(fused),
        mean_RMSE=rms(counts.mean(0)),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

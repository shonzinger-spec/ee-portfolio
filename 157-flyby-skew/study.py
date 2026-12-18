"""DDR fly-by timing compensation. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(157)
data = dict(
    axis="Tap",
    unit="ps",
    names=["Uncorrected", "Matched"],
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


tap = np.arange(8)
arrival = tap * 8 * 6.1 + np.array([12, 24, 15, 21, 10, 16, 19, 12])
for grid in [0.05, 0.5]:
    extension = grid * np.round((max(arrival) - arrival) / 6.1 / grid)
    corrected = arrival + extension * 6.1
    assert np.ptp(corrected) <= 6.1 * grid
    record(
        f"{grid} mm grid",
        tap + 1,
        arrival,
        corrected,
        residual_ps=np.ptp(corrected),
        total_added_mm=sum(extension),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

"""Three-level traction inverter. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import signal

rng = np.random.default_rng(165)
data = dict(
    axis="Time (ms)",
    unit="A",
    names=["Phase A", "Phase B"],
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


t = np.arange(4000) * 1e-5
for freq in [1200, 2400]:
    cmd = 0.9 * np.sin(2 * np.pi * 50 * t[:, None] + np.arange(3) * 2 * np.pi / 3)
    cmd -= (cmd.max(1) + cmd.min(1))[:, None] / 2
    carrier = abs(2 * ((t * freq) % 1) - 1)[:, None]
    pole = 400 * ((cmd > carrier).astype(int) - (cmd < carrier - 1).astype(int))
    currents = signal.lfilter(
        [0.002], [1, -0.999], pole - pole.mean(1)[:, None], axis=0
    )
    assert np.max(abs(currents.sum(1))) < 1e-8 and len(np.unique(pole)) == 3
    record(
        f"{freq} Hz",
        t * 1000,
        *currents[:, :2].T,
        peak_A=abs(currents).max(),
        switches=np.count_nonzero(np.diff(pole, axis=0)),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

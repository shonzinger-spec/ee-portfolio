"""Interleaved fuel-cell boost link. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(179)
data = dict(
    axis="Time (ms)",
    unit="V",
    names=["Stack", "DC link"],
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


t = np.arange(12000) * 1e-6
for shift in [0, 0.5]:
    current = np.full(2, 12.0)
    bus = 360
    out = []
    amps = []
    for s in t:
        stack = 220 - 5 * np.log1p(current.sum()) - 0.2 * current.sum()
        off = (s * 10000 + np.array([0, shift])) % 1 >= 0.45
        current = np.maximum(0, current + 0.001 * (stack - 0.1 * current - off * bus))
        bus += 0.0005 * (off @ current - 4500 / bus)
        out.append([stack, bus])
        amps.append(current.sum())
    assert 300 < bus < 420 and min(amps) >= 0
    record(
        f"{shift} cycle offset",
        t * 1000,
        *np.array(out).T,
        last_cycle_ripple_A=np.ptp(amps[-100:]),
        final_bus_V=bus,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

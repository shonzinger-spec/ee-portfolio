"""2.4 GHz synthesizer acquisition. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(224)
data = dict(
    axis="Time (µs)",
    unit="MHz",
    names=["VCO", "Target"],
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


for mismatch in [0, 0.15]:
    dt = 1 / 24e6
    C = np.diag([20, 400, 10]) * 1e-12
    G = np.array([[1.5, -0.5, -1], [-0.5, 0.5, 0], [-1, 0, 1]]) / 1000
    inv = np.linalg.inv(C + dt * G)
    v = np.zeros(3)
    phase = 0
    out = []
    for k in range(6000):
        f = 2350 + 48 * v[2] + 2 * v[2] ** 2
        phase = np.clip(phase + 1 - f / 2400, -1, 1)
        v = inv @ (C @ v + [dt * 1e-4 * phase * (1 + mismatch * (phase > 0)), 0, 0])
        out.append(f)
    assert abs(out[-1] - 2400) < 0.1
    record(
        f"{mismatch:.0%} pump skew",
        np.arange(k + 1) / 24,
        out,
        np.full(k + 1, 2400),
        peak_MHz=max(out),
        tail_rms_kHz=np.std(out[-500:]) * 1000,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

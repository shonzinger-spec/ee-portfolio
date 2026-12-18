"""Grid-following solar current control. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(171)
data = dict(
    axis="Time (ms)",
    unit="A",
    names=["Direct", "Quadrature"],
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


t = np.arange(3000) * 0.00005
for limit in [330, 400]:
    current = np.zeros(2)
    acc = current.copy()
    out = []
    for s in t:
        angle = 314 * s + np.arange(3) * 2 * np.pi / 3
        grid = (
            np.array([np.cos(angle), -np.sin(angle)])
            @ (325 * np.cos(angle) * (0.7 if 0.06 < s < 0.1 else 1))
            * 2
            / 3
        )
        err = np.array([30 * (s > 0.02), 0]) - current
        coupling = 0.942 * np.array([-current[1], current[0]])
        cmd = grid + coupling + 2 * err + acc
        voltage = cmd / max(1, np.linalg.norm(cmd) / limit)
        acc += 0.005 * (err + voltage - cmd)
        current = current + 0.00005 / 0.003 * (
            voltage - grid - 0.1 * current - coupling
        )
        out.append(current)
    assert np.max(np.abs(out)) < 50
    record(
        f"{limit} V ceiling",
        t * 1000,
        *np.array(out).T,
        final_direct_A=current[0],
        peak_cross_A=max(abs(np.array(out)[:, 1])),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

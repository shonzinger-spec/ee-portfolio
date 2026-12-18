"""Interconnect wear at a constriction. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(105)
data = dict(
    axis="Distance (µm)",
    unit="relative",
    names=["Damage", "Uniform line"],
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


x = np.linspace(0, 100, 201)
for w in [0.45, 0.8]:
    area = np.where(abs(x - 50) < 10, w, np.where(abs(x - 85) < 2, 0.62, 1))
    current = (1 + 0.65 * np.sin(np.arange(500) * 0.1))[:, None]

    def wear(j):
        return np.mean(
            j * j * np.exp(8000 * (1 / 330 - 1 / (320 + 10 * j * j))), axis=0
        )

    damage = wear(current / area)
    base = wear(current) * np.ones_like(x)
    assert np.all(damage >= base) and damage.argmax() == area.argmin()
    record(
        f"Neck {w:.0%}",
        x,
        damage,
        base,
        peak_ratio=max(damage / base),
        hotspot_um=x[damage.argmax()],
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

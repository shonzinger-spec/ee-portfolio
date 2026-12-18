"""Bypass loop layout audit. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(155)
data = dict(
    axis="Capacitor distance (mm)",
    unit="nH",
    names=["Loop estimate", "Budget"],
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


import sexpdata

dist = np.linspace(0.15, 6, 80)
for count in [0, 2]:
    estimates = []
    for length in dist:
        text = (
            f'(kicad_pcb (footprint "U1" (at 0 0) (pad "1" (net 1 "VDD"))) (footprint "C1" (at {length} 0) (pad "1" (net 1 "VDD"))) (segment (start 0 0) (end {length} 0) (width 0.5) (net 1)) '
            + ("(via (at 0 0) (net 1))" if count else "")
            + (f"(via (at {length} 0) (net 1))" if count else "")
            + ")"
        )
        _, ic, cap, track, *vias = sexpdata.loads(text)
        assert ic[3][2] == cap[3][2] and track[4][1] == ic[3][2][1]
        route = np.linalg.norm(np.subtract(cap[2][1:], ic[2][1:]))
        estimates.append(1.257 * 0.1 * route / track[3][1] + 0.35 * len(vias))
    assert np.all(np.diff(estimates) > 0)
    record(
        f"{count} vias",
        dist,
        estimates,
        np.ones_like(dist),
        max_passing_mm=max(dist[np.array(estimates) < 1]),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

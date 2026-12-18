"""Copper and drill rule checks. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(153)
data = dict(
    axis="Feature index",
    unit="ratio",
    names=["Margin factor", "Minimum"],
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


import re

copper = """%FSLAX33Y33*%
%MOMM*%
%ADD10C,0.140*%
%ADD11C,0.550*%
D10*
X000200Y001000D02*
X005000Y001000D01*
D11*
X001000Y002000D03*
X003000Y002000D03*"""
drill = """M48
METRIC
T01C0.300
T01
X1.0Y2.0
X3.0Y2.0
M30"""
width, pad = map(float, re.findall(r"ADD\d+C,([\d.]+)", copper))
points = np.array(re.findall(r"X(\d+)Y(\d+)D0\d", copper), float) / 1000
hole = float(re.search(r"T01C([\d.]+)", drill)[1])
assert np.allclose(
    points[2:], np.array(re.findall(r"X([\d.]+)Y([\d.]+)", drill), float)
)
for rule in [0.1, 0.15, 0.2]:
    factors = [
        width / rule,
        (points[0, 0] - width / 2) / rule,
        (pad - hole) / 2 / rule,
        8 * hole / 1.6,
        (points[3, 0] - points[2, 0] - pad) / rule,
    ]
    assert factors[2] < factors[0]
    record(
        f"{rule} mm rule",
        np.arange(1, 6),
        factors,
        np.ones(5),
        violations=sum(v < 1 for v in factors),
        minimum_factor=min(factors),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

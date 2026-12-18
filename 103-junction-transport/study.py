"""Carrier transport through a PN junction. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import optimize

rng = np.random.default_rng(103)
data = dict(
    axis="Position (Debye lengths)",
    unit="relative",
    names=["Electrons", "Holes"],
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


from scipy.special import exprel

x = np.linspace(-8, 8, 61)
h = x[1] - x[0]
d = np.where(x < 0, -5, 5)
eq = np.arcsinh(d / 2)
state = np.array([eq, eq, -eq]).ravel()
for bias in [0, 1, 2]:

    def equations(state, flux=False):
        p, a, b = state.reshape(3, -1)
        n = np.exp(a)
        holes = np.exp(b)
        left = 1 / exprel(np.diff(p))
        right = 1 / exprel(-np.diff(p))
        j = n[1:] * left - n[:-1] * right
        k = holes[1:] * right - holes[:-1] * left
        if flux:
            return j - k
        return np.r_[
            p[0] - eq[0] - bias,
            np.diff(p, 2) / h**2 + d[1:-1] - n[1:-1] + holes[1:-1],
            p[-1] - eq[-1],
            a[0] - eq[0],
            np.diff(j),
            a[-1] - eq[-1],
            b[0] + eq[0],
            np.diff(k),
            b[-1] + eq[-1],
        ]

    sol = optimize.root(equations, state, tol=1e-10)
    state = sol.x
    current = equations(state, True) / h
    assert sol.success and np.ptp(current) < 1e-6
    record(
        f"{bias} thermal volts",
        x,
        *np.exp(state.reshape(3, -1)[1:]),
        current=current.mean(),
        flux_spread=np.ptp(current),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

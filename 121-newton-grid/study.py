"""Newton power flow on 118 buses. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(121)
data = dict(
    axis="Bus",
    unit="pu",
    names=["Voltage", "Nominal"],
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


from pypower.case118 import case118
from pypower.ext2int import ext2int
from pypower.makeYbus import makeYbus
from pypower.makeSbus import makeSbus

for load in [1, 1.2]:
    p = ext2int(case118())
    bus = p["bus"]
    bus[:, 2:4] *= load
    Y, F, T = makeYbus(100, bus, p["branch"])
    S = makeSbus(100, bus, p["gen"])
    a = np.where(bus[:, 1] != 3)[0]
    b = np.where(bus[:, 1] == 1)[0]
    V = bus[:, 7] * np.exp(1j * np.deg2rad(bus[:, 8]))
    for it in range(15):
        I = Y @ V
        err = S - V * I.conj()
        rhs = np.r_[err[a].real, err[b].imag]
        if max(abs(rhs)) < 1e-9:
            break
        delta = np.column_stack([1j * np.diag(V)[:, a], np.diag(V / abs(V))[:, b]])
        J = delta * I.conj()[:, None] + V[:, None] * (Y @ delta).conj()
        step = np.linalg.solve(np.vstack([J[a].real, J[b].imag]), rhs)
        mag = abs(V)
        mag[b] += step[len(a) :]
        V = mag * np.exp(1j * np.angle(V))
        V[a] *= np.exp(1j * step[: len(a)])
    f, t = p["branch"][:, :2].astype(int).T
    loss = 100 * np.real(V[f] * (F @ V).conj() + V[t] * (T @ V).conj()).sum()
    assert max(abs(rhs)) < 1e-8 and loss > 0
    record(
        f"{load:.0%} load",
        bus[:, 0] + 1,
        abs(V),
        np.ones(len(V)),
        loss_MW=loss,
        max_mismatch_pu=max(abs(rhs)),
        iterations=it,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

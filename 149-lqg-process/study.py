"""Coupled process regulation with LQG. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import signal, linalg

rng = np.random.default_rng(149)
data = dict(
    axis="Time (s)",
    unit="relative",
    names=["Channel A", "Channel B"],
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


A, B, *_ = signal.cont2discrete(
    (np.array([[-0.2, 0.4], [0.25, -0.3]]), np.eye(2), np.eye(2), np.zeros((2, 2))),
    0.05,
)
I = np.eye(2)
noise = rng.normal(size=(500, 4))
P = linalg.solve_discrete_are(A.T, I, 0.0004 * I, 0.01 * I)
L = P @ np.linalg.inv(P + 0.01 * I)
for r in [0.1, 4]:
    X = linalg.solve_discrete_are(A, B, I, r * I)
    K = np.linalg.solve(r * I + B.T @ X @ B, B.T @ X @ A)
    state = np.array([1.0, -0.5])
    est = np.zeros(2)
    out = []
    effort = []
    for n in noise:
        est += L @ (state + 0.1 * n[:2] - est)
        u = -K @ est
        state = A @ state + B @ u + 0.02 * n[2:]
        est = A @ est + B @ u
        out.append(state)
        effort.append(u)
    assert max(abs(np.linalg.eigvals(A - B @ K))) < 1
    record(
        f"Effort weight {r}",
        np.arange(len(out)) * 0.05,
        *np.array(out).T,
        rms_output=np.std(out),
        rms_input=np.std(effort),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

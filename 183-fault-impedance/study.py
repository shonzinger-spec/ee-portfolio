"""Network impedance and fault exposure. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(183)
data = dict(
    axis="Fault resistance (pu)",
    unit="pu",
    names=["Near bus", "Remote bus"],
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


r = np.linspace(0, 0.6, 121)
for length in [1, 2]:
    D = np.array([[1, 0, 0], [-1, 1, 0], [0, -1, 1]])
    Y = (
        D.T
        @ np.diag(1 / np.array([0.02 + 0.08j, 0.03 + 0.04j, length * (0.04 + 0.06j)]))
        @ D
    )
    Z = np.linalg.inv(Y)
    current = abs(1 / (Z.diagonal()[:, None] + r))
    assert np.all(current[0] > current[2]) and np.allclose(Z @ Y, np.eye(3))
    record(
        f"Feeder ×{length}",
        r,
        current[0],
        current[2],
        remote_I2t_proxy=current[2, 0] ** 2 * 0.1,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

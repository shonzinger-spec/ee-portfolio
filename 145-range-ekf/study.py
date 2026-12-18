"""Range-aided vehicle odometry. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(145)
data = dict(
    axis="Time (s)",
    unit="m",
    names=["East", "North"],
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


t = np.arange(400) * 0.1
for period in [2, 25]:
    truth = np.zeros(3)
    state = truth.copy()
    P = np.eye(3) * 0.02
    path = []
    err = []
    for i in range(len(t)):
        a = state[2]
        d = 0.105 + rng.normal(0, 0.003)
        truth += np.array([0.1 * np.cos(truth[2]), 0.1 * np.sin(truth[2]), 0.016])
        state += [d * np.cos(a), d * np.sin(a), 0.016 + rng.normal(0, 0.003)]
        F = np.array([[1, 0, -d * np.sin(a)], [0, 1, d * np.cos(a)], [0, 0, 1]])
        P = F @ P @ F.T + np.diag([0.0001, 0.0001, 0.00002])
        if i % period == 0:
            for beacon in [[10, 0], [-10, 8], [2, 16]]:
                delta = state[:2] - beacon
                r = np.linalg.norm(delta)
                H = np.r_[delta / r, 0]
                K = P @ H / (H @ P @ H + 0.01)
                state += K * (
                    np.linalg.norm(truth[:2] - beacon) + rng.normal(0, 0.1) - r
                )
                P -= np.outer(K, H @ P)
        path.append(state[:2].copy())
        err.append(np.linalg.norm(state[:2] - truth[:2]))
    assert min(np.linalg.eigvalsh(P)) > 0 and max(err) < 2
    record(
        f"Every {period} steps",
        t,
        *np.array(path).T,
        mean_error_m=np.mean(err),
        peak_error_m=max(err),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

"""Sliding-mode pendulum stabilization. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import integrate

rng = np.random.default_rng(143)
data = dict(
    axis="Time (s)",
    unit="rad",
    names=["Angle", "Vertical"],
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


t = np.linspace(0, 5, 501)
for width in [0.05, 0.8]:

    def dynamics(s, state):
        angle, speed = state
        torque = np.clip(
            -9.81 * np.sin(angle)
            - 3 * speed
            - 5 * np.clip((speed + 3 * angle) / width, -1, 1),
            -12,
            12,
        )
        return speed, 9.81 * np.sin(angle) + torque + 8 * (2 < s < 2.12)

    a, v = integrate.solve_ivp(dynamics, [0, 5], [0.65, 0], max_step=0.003, t_eval=t).y
    assert abs(a[-1]) < 0.002
    record(f"Band {width}", t, a, 0 * t, rebound_rad=max(a[200:]), final_rad=a[-1])

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

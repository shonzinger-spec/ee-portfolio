"""Battery charge and resistance tracking. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(177)
data = dict(
    axis="Time (s)",
    unit="%",
    names=["Reference", "Estimated"],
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


t = np.arange(800)


def ocv(x):
    return 3 + 0.8 * x + 0.15 * x * x


for cooling in [0.002, 0.02]:
    soc = 0.8
    estimate = 0.7
    temp = 25
    R = 0.01
    P = 0.01
    Q = 0.0001
    out = []
    for s in t:
        i = 15 if s % 100 < 65 else -8
        r = 0.015 * np.exp(-0.018 * (temp - 25))
        temp += i * i * r / 100 - cooling * (temp - 25)
        soc -= i / 36000
        estimate -= i / 36000
        measured = ocv(soc) - i * r + rng.normal(0, 0.005)
        H = 0.8 + 0.3 * estimate
        P += 1e-8
        Q += 1e-9
        residual = measured - ocv(estimate) + i * R
        variance = P * H * H + i * i * Q + 0.005**2
        estimate += P * H * residual / variance
        R -= Q * i * residual / variance
        P *= 1 - P * H * H / variance
        Q *= 1 - Q * i * i / variance
        out.append([100 * soc, 100 * estimate])
    assert abs(soc - estimate) < 0.03 and R > 0
    record(
        f"Cooling {cooling}",
        t,
        *np.array(out).T,
        temperature_C=temp,
        estimated_mohm=R * 1000,
        actual_mohm=r * 1000,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

"""Field-dependent conduction in a phantom. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(139)
data = dict(
    axis="Column",
    unit="relative",
    names=["Midline field", "Off-axis field"],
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


y, x = np.mgrid[-20:21, -20:21]
for gap in [6, 12]:
    p = np.zeros_like(x, float)
    fixed = (abs(x) == gap) & (y == 0)
    for step in range(2400):
        p[fixed] = np.sign(x[fixed])
        flux = np.zeros_like(p)
        for axis in [0, 1]:
            diff = np.diff(p, axis=axis)
            flux += np.diff(
                diff * (1 + np.tanh(4 * abs(diff))), axis=axis, prepend=0, append=0
            )
        p += 0.115 * flux * (~fixed)
    field = np.hypot(*np.gradient(p))
    assert np.max(abs(p + p[:, ::-1])) < 1e-8 and abs(p).max() <= 1
    record(
        f"{gap * 2} cells",
        x[0],
        field[20],
        field[28],
        central_field=field[20, 20],
        residual=abs(flux[~fixed]).max(),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

"""Active bearing rotor orbit. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(207)
data = dict(
    axis="Time (ms)",
    unit="µm",
    names=["Horizontal", "Vertical"],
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


import ctypes, subprocess, tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    lib = Path(tmp) / "bearing.so"
    subprocess.run(["cc", "-shared", "-fPIC", "pid.c", "-o", str(lib)], check=True)
    control = ctypes.CDLL(str(lib)).control
    control.argtypes = [ctypes.c_double] * 4
    control.restype = ctypes.c_double
    t = np.arange(6000) * 0.00002
    for damping in [90, 290]:
        x = np.array([45.0, 0])
        v = np.zeros(2)
        total = v.copy()
        out = []
        for s in t:
            total = np.clip(total + x * 0.00002, -0.2, 0.2)
            force = np.array([control(*args, damping) for args in zip(x, v, total)])
            v += 0.00002 * (
                force
                + 20000 * x
                + 300000 * np.array([np.sin(450 * s), np.cos(450 * s)])
            )
            x = x + 0.00002 * v
            out.append(x)
        radius = np.linalg.norm(out, axis=1)
        assert max(radius[-500:]) < 10
        record(
            f"Damping {damping}",
            t * 1000,
            *np.array(out).T,
            tail_radius_um=max(radius[-500:]),
        )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

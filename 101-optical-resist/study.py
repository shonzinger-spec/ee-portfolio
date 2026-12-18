"""Projection lithography and resist threshold. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(101)
data = dict(
    axis="Wafer position (nm)",
    unit="relative",
    names=["Intensity", "Developed"],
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


n = 256
x = np.arange(-128, 128) * 10
u, v = np.meshgrid(np.fft.fftfreq(n, 10), np.fft.fftfreq(n, 10))
mask = (abs(x[:, None]) < 660) & (abs(x % 200 - 100) < 50) & (abs(x) < 400)
for na in [0.85, 0.55, 1.2]:
    intensity = np.mean(
        [
            abs(
                np.fft.ifft2(
                    np.fft.fft2(mask)
                    * ((u - a * na / 193) ** 2 + v * v < (na / 193) ** 2)
                )
            )
            ** 2
            for a in np.linspace(-0.6, 0.6, 5)
        ],
        axis=0,
    )
    assert intensity.sum() <= mask.sum() + 1e-6
    cut = intensity[128]
    developed = cut > 0.27
    record(
        f"NA {na}",
        x,
        cut,
        developed.astype(float),
        printed_width_nm=10 * developed.sum(),
        segments=np.count_nonzero(np.diff(developed.astype(int)) == 1),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

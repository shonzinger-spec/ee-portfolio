"""OFDM pilot interpolation. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(217)
data = dict(
    axis="Subcarrier",
    unit="dB",
    names=["Actual gain", "Estimated gain"],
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


k = np.arange(256)
h = np.zeros(10)
h[[0, 3, 9]] = [1, 0.4, -0.5]
H = np.fft.fft(h, 256)
s = rng.choice([1, -1], 256) + 1j * rng.choice([1, -1], 256)
noise = 0.002 * (rng.normal(size=256) + 1j * rng.normal(size=256))
for spacing in [4, 16, 32]:
    pilots = k[::spacing]
    tones = np.delete(k, pilots)
    tx = s.copy()
    tx[pilots] = 1
    x = np.fft.ifft(tx)
    y = np.convolve(np.r_[x[-16:], x], h)[16:272]
    assert np.allclose(np.fft.fft(y), H * tx)
    rx = np.fft.fft(y + noise)
    estimate = np.interp(k, pilots, rx[pilots], period=256)
    eq = rx[tones] / estimate[tones]
    ser = np.mean(np.sign(eq.real) + 1j * np.sign(eq.imag) != tx[tones])
    record(
        f"Every {spacing} tones",
        k,
        20 * np.log10(abs(H)),
        20 * np.log10(abs(estimate)),
        symbol_error_rate=ser,
        channel_rmse=np.mean(abs(estimate - H) ** 2) ** 0.5,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

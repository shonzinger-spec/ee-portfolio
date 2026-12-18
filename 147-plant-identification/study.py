"""Identifying a resonant plant. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np
from scipy import signal

rng = np.random.default_rng(147)
data = dict(
    axis="Frequency (Hz)",
    unit="dB",
    names=["Estimate", "Known response"],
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


fs = 500
t = np.arange(32768) / fs
b, a = signal.iirpeak(38, 5, fs=fs)
for label, u in [
    ("Chirp", signal.chirp(t, 2, t[-1], 160)),
    ("Binary", signal.max_len_seq(15, length=len(t))[0].astype(float) * 2 - 1),
]:
    y = signal.lfilter(b, a, u) + rng.normal(0, 0.01, len(t))
    f, S = signal.csd(u, y, fs, nperseg=2048)
    H = S / signal.welch(u, fs, nperseg=2048)[1]
    ref = signal.freqz(b, a, worN=f, fs=fs)[1]
    use = (f > 3) & (f < 150)
    peak = f[use][abs(H[use]).argmax()]
    assert abs(peak - 38) < 2
    record(
        label,
        f[use],
        20 * np.log10(abs(H[use])),
        20 * np.log10(abs(ref[use])),
        peak_Hz=peak,
        phase_at_peak_deg=np.angle(H[f == peak][0], deg=True),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

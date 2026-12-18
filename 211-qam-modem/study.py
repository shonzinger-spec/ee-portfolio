"""64-QAM baseband modem. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(211)
data = dict(
    axis="Symbol",
    unit="level",
    names=["Transmitted I", "Received I"],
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


bits = rng.integers(0, 2, (8000, 2, 3))
values = bits @ [4, 2, 1]
gray = np.arange(8) ^ (np.arange(8) >> 1)
levels = 2 * np.argsort(gray)[values] - 7
symbols = levels @ [1, 1j]
pulse = np.hanning(10)[1:-1]
pulse /= np.linalg.norm(pulse)
tx = symbols[:, None] * pulse
for snr in [14, 22, 30]:
    noise = (rng.normal(size=tx.shape) + 1j * rng.normal(size=tx.shape)) * np.sqrt(
        21 * 10 ** (-snr / 10)
    )
    rx = (tx + noise) @ pulse
    decoded = gray[
        np.clip(np.rint((np.c_[rx.real, rx.imag] + 7) / 2).astype(int), 0, 7)
    ]
    ber = np.mean(((decoded ^ values)[..., None] & [4, 2, 1]) != 0)
    assert np.allclose(tx @ pulse, symbols) and ber < 0.15
    record(
        f"{snr} dB",
        np.arange(150),
        symbols.real[:150],
        rx.real[:150],
        bit_error_rate=ber,
        evm_percent=100 * np.linalg.norm(rx - symbols) / np.linalg.norm(symbols),
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

"""Sallen–Key production yield. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(223)
data = dict(
    axis="Frequency (Hz)",
    unit="dB",
    names=["Median", "5th percentile"],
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


import tempfile, subprocess
from pathlib import Path

for tol in [0.01, 0.05]:
    with tempfile.TemporaryDirectory() as tmp:
        deck = ["Yield", "Vin in 0 ac 1"]
        for i, row in enumerate(1 + tol * rng.normal(size=(1000, 8))):
            src = "in"
            for j, (r, s, c, d) in enumerate(row.reshape(2, 4)):
                k = f"{i}_{j}"
                deck.extend(
                    [
                        f"R{k}a {src} a{k} {10000 * r}",
                        f"R{k}b a{k} b{k} {10000 * s}",
                        f"C{k}a a{k} o{k} {2e-8 * c}",
                        f"C{k}b b{k} 0 {1e-8 * d}",
                        f"E{k} o{k} 0 b{k} 0 1",
                    ]
                )
                src = "o" + k
        deck += [
            ".control",
            "save " + " ".join(f"v(o{i}_1)" for i in range(1000)),
            "ac dec 40 100 10000",
            "set wr_singlescale",
            "wrdata out all",
            "quit",
            ".endc",
            ".end",
        ]
        Path(tmp, "batch.cir").write_text("\n".join(deck) + "\n")
        subprocess.run(
            ["ngspice", "-b", "batch.cir"],
            cwd=tmp,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        raw = np.loadtxt(Path(tmp, "out"))
        gain = 20 * np.log10(abs(raw[:, -2000::2] + 1j * raw[:, -1999::2]))
        nominal = -20 * np.log10(1 + (2 * np.pi * 1000 * 1e4 * np.sqrt(2) * 1e-8) ** 4)
        mid = np.median(gain, axis=1)
        assert abs(mid[40] - nominal) < 0.2 and mid[-1] < -65
        record(
            f"{tol:.0%} sigma",
            raw[:, 0],
            mid,
            np.percentile(gain, 5, axis=1),
            yield_percent=100 * np.mean(abs(gain[40] - nominal) < 1),
        )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))

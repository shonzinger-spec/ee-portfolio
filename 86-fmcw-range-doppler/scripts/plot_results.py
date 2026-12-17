"""Render the default range-Doppler map to docs/img/range_doppler.png.

Runs the project's own simulation (default Config, default seed), so every
plotted value is computed in this run.  Usage (from the project folder):
    python3 scripts/plot_results.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from fmcw.model import Config, simulate


def main() -> None:
    cfg = Config()
    ranges, velocities, matrix, detections = simulate(cfg)
    amp = np.array(matrix, dtype=float)  # [range_bin][doppler_bin]
    db = 20.0 * np.log10(np.maximum(amp / amp.max(), 1e-30))

    fig, ax = plt.subplots(figsize=(10, 6))
    im = ax.imshow(
        db.T, origin="lower", aspect="auto", cmap="viridis", vmin=-90, vmax=0,
        extent=[ranges[0], ranges[-1], velocities[0], velocities[-1]],
    )
    fig.colorbar(im, ax=ax, label="Level relative to peak (dB)")
    ax.scatter([d["range_m"] for d in detections],
               [d["closing_velocity_m_s"] for d in detections],
               s=140, facecolors="none", edgecolors="red", linewidths=1.5,
               label="Extracted peaks")
    for t in cfg.targets:
        ax.plot(t.range_m, t.closing_velocity_m_s, "w+", ms=12, mew=1.5)
    ax.plot([], [], "w+", ms=12, mew=1.5, label="Simulated target (input)")
    ax.set_xlabel("Range (m)")
    ax.set_ylabel("Closing velocity (m/s)")
    ax.set_title(f"Simulated FMCW range-Doppler map ({cfg.chirps} chirps x {cfg.samples_per_chirp} samples, seed {cfg.seed})")
    ax.legend(loc="upper right")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "range_doppler.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

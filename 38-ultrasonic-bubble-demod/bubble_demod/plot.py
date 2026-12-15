from __future__ import annotations

from pathlib import Path
import os
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "bubble-demod-mplconfig"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_result(features, result, config, output):
    time = features["time_s"]
    stride = max(1, len(time) // 20_000)
    t = time[::stride]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    axes[0].plot(t, features["amplitude"][::stride], color="#175cd3")
    axes[0].set_ylabel("I/Q amplitude"); axes[0].grid(alpha=0.2)
    axes[1].plot(t, features["phase_rad"][::stride], color="#7f56d9")
    axes[1].set_ylabel("Phase (rad)"); axes[1].grid(alpha=0.2)
    axes[2].plot(t, result["score"][::stride], color="#039855", label="max amplitude/phase z-score")
    axes[2].axhline(config.z_threshold, color="#d92d20", ls="--", label="alarm threshold")
    axes[2].fill_between(t, 0, result["score"][::stride], where=result["alarm"][::stride], color="#f04438", alpha=0.25)
    axes[2].set_ylabel("Score"); axes[2].set_xlabel("Time (s)"); axes[2].legend(); axes[2].grid(alpha=0.2)
    fig.suptitle("Synthetic CW ultrasound bubble-change detection")
    fig.tight_layout(); Path(output).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160); plt.close(fig)

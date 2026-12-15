from __future__ import annotations

from pathlib import Path
import os
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "fall-fsm-mplconfig"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_scenarios(series, output):
    fig, axes = plt.subplots(len(series), 1, figsize=(10, 10), sharex=True)
    for ax, (name, (data, result)) in zip(axes, series.items()):
        t = data["time_s"]
        ax.plot(t, result["magnitude_g"], lw=0.8, color="#175cd3", label="|accel| (g)")
        if result["impact_time_s"] is not None:
            ax.axvline(result["impact_time_s"], color="#f79009", ls=":", label="impact")
        if result["alarm_time_s"] is not None:
            ax.axvline(result["alarm_time_s"], color="#d92d20", ls="--", label="alarm")
        ax.set_ylabel(name); ax.grid(alpha=0.2); ax.legend(loc="upper right", fontsize=8)
    axes[-1].set_xlabel("Time (s)")
    fig.suptitle("Synthetic inertial scenarios and FSM events")
    fig.tight_layout(); Path(output).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160); plt.close(fig)

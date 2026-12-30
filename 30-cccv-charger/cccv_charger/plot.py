from __future__ import annotations

from pathlib import Path
import os
import tempfile
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cccv-charger-mplconfig"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_charge(result: dict[str, Any], output: str | Path) -> None:
    rows = result["samples"]
    time_h = [float(r["time_s"]) / 3600 for r in rows]
    fig, (axv, axi, axs) = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    axv.plot(time_h, [r["cell_voltage_v"] for r in rows], color="#175cd3", label="cell terminal")
    axv.axhline(result["config"]["voltage_limit_v"], color="#d92d20", ls="--", label="CV limit")
    axv.set_ylabel("Voltage (V)"); axv.legend(loc="lower right"); axv.grid(alpha=0.2)
    axi.plot(time_h, [r["charge_current_a"] for r in rows], color="#039855", label="measured current")
    axi.plot(time_h, [r["current_reference_a"] for r in rows], color="#f79009", ls="--", label="current reference")
    axi.set_ylabel("Current (A)"); axi.legend(loc="upper right"); axi.grid(alpha=0.2)
    axs.plot(time_h, [r["soc"] for r in rows], color="#7f56d9")
    axs.set_ylabel("State of charge"); axs.set_xlabel("Time (hours)"); axs.set_ylim(0, 1.05); axs.grid(alpha=0.2)
    changes = [(a["mode"], b["mode"], float(b["time_s"]) / 3600) for a, b in zip(rows, rows[1:]) if a["mode"] != b["mode"]]
    for _, name, at in changes:
        for ax in (axv, axi, axs):
            ax.axvline(at, color="#667085", ls=":", lw=1)
        axs.annotate(name, (at, 0.08), xytext=(4, 0), textcoords="offset points", fontsize=9)
    fig.suptitle("Simulated CC-CV charge control (idealized cell)"); fig.tight_layout()
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160); plt.close(fig)

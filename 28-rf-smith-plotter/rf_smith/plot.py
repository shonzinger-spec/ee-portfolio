from __future__ import annotations

from pathlib import Path
import os
import tempfile
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "rf-smith-mplconfig"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .design import smith_coordinates


def plot_match(result: dict[str, Any], output_path: str | Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.set_aspect("equal"); ax.set_xlim(-1.05, 1.05); ax.set_ylim(-1.05, 1.05)
    ax.add_patch(plt.Circle((0, 0), 1, fill=False, color="#344054", linewidth=1.3))
    theta = np.linspace(0, 2 * np.pi, 600)
    ax.plot(np.cos(theta), np.sin(theta), color="#344054", lw=1)
    # Constant-resistance and constant-reactance Smith-chart grids.
    for r in (0.2, 0.5, 1, 2, 5):
        center = r / (1 + r); radius = 1 / (1 + r)
        circle = plt.Circle((center, 0), radius, fill=False, color="#d0d5dd", lw=0.6)
        ax.add_patch(circle)
    for x in (-5, -2, -1, -0.5, -0.2, 0.2, 0.5, 1, 2, 5):
        center = complex(1, 1 / x); radius = abs(1 / x)
        circle = plt.Circle((center.real, center.imag), radius, fill=False, color="#e4e7ec", lw=0.45)
        ax.add_patch(circle)
    colors = plt.cm.viridis(np.linspace(0.12, 0.9, max(1, len(result["solutions"]))))
    for color, solution in zip(colors, result["solutions"]):
        coords = [smith_coordinates(complex(*z), result["target_ohm"]) for z in solution["trajectory_ohm"]]
        shunt = solution.get("shunt", {}).get("type", "")[:1].upper()
        series = solution.get("series", {}).get("type", "")[:1].upper()
        label = f"{solution['topology']}: shunt {shunt}, series {series}"
        ax.plot([p.real for p in coords], [p.imag for p in coords], "o-", color=color, lw=1.4, ms=4,
                label=label)
    ax.plot(0, 0, marker="x", color="#d92d20", ms=9, mew=2, label="50 Ω target")
    ax.axhline(0, color="#98a2b3", lw=0.5); ax.axvline(0, color="#98a2b3", lw=0.5)
    ax.set_title("Ideal lumped matching trajectories (normalized to target resistance)")
    ax.set_xlabel("Re{Γ}"); ax.set_ylabel("Im{Γ}"); ax.legend(loc="lower left", fontsize=8)
    ax.grid(False); fig.tight_layout()
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=180); plt.close(fig)

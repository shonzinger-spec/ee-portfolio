from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .design import add_part, gamma, part_order, part_reactance


def describe(solution: dict[str, Any]) -> str:
    parts = [f"{place} {'L' if solution[place]['type'] == 'inductor' else 'C'}" for place in part_order(solution)]
    return ", then ".join(parts) or "already matched"


def path_points(solution: dict[str, Any], match: dict[str, Any], points: int = 80) -> np.ndarray:
    """Reflection along the path: each part is brought in gradually, which traces an arc."""
    z = complex(*match["load_ohm"])
    path = [np.array([gamma(z, match["target_ohm"])])]
    share = np.linspace(0, 1, points)[1:]
    for place in part_order(solution):
        reactance = part_reactance(solution[place], match["frequency_hz"])
        # A growing series part adds reactance; a growing shunt part adds susceptance.
        steps = add_part(z, place, reactance * share if place == "series" else reactance / share)
        path.append(gamma(steps, match["target_ohm"]))
        z = complex(steps[-1])
    return np.concatenate(path)


def plot_match(match: dict[str, Any], sweep_hz: np.ndarray, curves: list[np.ndarray], output_path: str | Path) -> None:
    fig, (ax, side) = plt.subplots(1, 2, figsize=(13, 6.6), gridspec_kw={"width_ratios": [1.15, 1]})
    ax.set_aspect("equal")
    ax.set_xlim(-1.05, 1.05)
    ax.set_ylim(-1.05, 1.05)
    edge = plt.Circle((0, 0), 1, fill=False, color="#344054", linewidth=1.3)
    ax.add_patch(edge)
    for r in (0.2, 0.5, 1, 2, 5):
        ax.add_patch(plt.Circle((r / (1 + r), 0), 1 / (1 + r), fill=False, color="#d0d5dd", lw=0.6))
    for x in (-5, -2, -1, -0.5, -0.2, 0.2, 0.5, 1, 2, 5):
        arc = plt.Circle((1, 1 / x), abs(1 / x), fill=False, color="#d0d5dd", lw=0.6)
        ax.add_patch(arc)
        arc.set_clip_path(edge)
    ax.plot([-1, 1], [0, 0], color="#98a2b3", lw=0.5)
    colors = plt.cm.viridis(np.linspace(0.1, 0.85, max(1, len(match["solutions"]))))
    for color, solution, curve in zip(colors, match["solutions"], curves):
        label = describe(solution)
        path = path_points(solution, match)
        ax.plot(path.real, path.imag, color=color, lw=1.6, label=label)
        corners = gamma(np.array([complex(*z) for z in solution["trajectory_ohm"]]), match["target_ohm"])
        ax.plot(corners.real, corners.imag, "o", color=color, ms=4)
        side.plot(sweep_hz / 1e9, curve, color=color, label=label)
    ax.plot(0, 0, marker="x", color="#d92d20", ms=9, mew=2, ls="", label=f"{match['target_ohm']:g} Ω target")
    ax.set_title("Path of each match from load to target")
    ax.set_xlabel("Re{Γ}")
    ax.set_ylabel("Im{Γ}")
    ax.legend(loc="lower left", fontsize=8)
    side.set_title("Reflection away from the design frequency")
    side.set_xlabel("Frequency (GHz)")
    side.set_ylabel("|Γ|")
    side.set_ylim(bottom=0)
    side.grid(alpha=0.3)
    side.legend(fontsize=8)
    fig.tight_layout()
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)

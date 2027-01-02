"""Tables, summary and figures for the via search."""

from __future__ import annotations

import csv
from dataclasses import asdict
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Config, Result, even_pattern, solve, via_segment_w_k


def _table(path: Path, header: list[str], rows) -> None:
    with path.open("w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([header, *rows])


def _millimetres(c: Config, k, n: int):
    """Distance from the middle of the board."""
    return (np.asarray(k) - (n - 1) / 2) * c.cell_m * 1e3


def write_outputs(c: Config, history: list[Result], out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    start, best = history[0], history[-1]
    even = {side**2: solve(c, even_pattern(c, side)).junction_c for side in range(1, min(c.pad_x_cells, c.pad_y_cells, math.isqrt(len(history) - 1)) + 1)}
    _table(out / "optimization_history.csv", ["via_count", "junction_proxy_c", "even_grid_c"],
           ([n, f"{r.junction_c:.5f}", f"{even[n]:.5f}" if n in even else ""] for n, r in enumerate(history)))
    _table(out / "via_pattern.csv", ["x_mm", "y_mm"], ([f"{_millimetres(c, x, c.nx):g}", f"{_millimetres(c, y, c.ny):g}"] for x, y in sorted(best.vias)))
    _table(out / "temperature_mesh.csv", ["layer", "x_mm", "y_mm", "temperature_c"],
           ([k, f"{_millimetres(c, x, c.nx):g}", f"{_millimetres(c, y, c.ny):g}", f"{best.temperatures_c[k, y, x]:.3f}"]
            for k in range(c.layer_count) for y in range(c.ny) for x in range(c.nx)))
    summary = {"claim_boundary": "Synthetic resistor-network screening model; not CAD/FEA, calibrated, or a board sign-off.",
               "config": asdict(c), "via_resistance_top_to_bottom_k_w": (c.layer_count - 1) / via_segment_w_k(c),
               "junction_without_vias_c": start.junction_c, "junction_with_all_vias_c": best.junction_c, "vias": len(best.vias),
               "first_via_helps_c": start.junction_c - history[1].junction_c if len(history) > 1 else None,
               "last_via_helps_c": history[-2].junction_c - best.junction_c if len(history) > 1 else None,
               "even_grid_c": {str(n): v for n, v in even.items()}, "heat_in_w": c.power_w, "heat_out_w": best.heat_out_w}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")

    half_x, half_y = c.nx * c.cell_m * 500, c.ny * c.cell_m * 500
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.3), constrained_layout=True)
    low, high = c.ambient_c, start.temperatures_c.max()
    for ax, r, title in zip(axes, (start, best), ("Top copper without vias", f"Top copper with {len(best.vias)} vias")):
        im = ax.imshow(r.temperatures_c[0], origin="lower", extent=(-half_x, half_x, -half_y, half_y), cmap="inferno", vmin=low, vmax=high)
        ax.set(title=title, xlabel="x (mm)", ylabel="y (mm)")
    fig.colorbar(im, ax=axes[:2], label="Temperature (°C)", shrink=.85)
    a = axes[2]
    px, py, w = c.pad_x_cells * c.cell_m * 1e3, c.pad_y_cells * c.cell_m * 1e3, c.search_cells * c.cell_m * 500
    a.add_patch(plt.Rectangle((-px / 2, -py / 2), px, py, facecolor="#f4d6a0", edgecolor="k", label="chip pad"))
    if best.vias:
        x, y = zip(*best.vias)
        a.scatter(_millimetres(c, x, c.nx), _millimetres(c, y, c.ny), s=22, color="tab:blue", label="via", zorder=3)
    a.set(title="Where the vias go", xlabel="x (mm)", ylabel="y (mm)", xlim=(-w, w), ylim=(-w, w), aspect="equal")
    a.legend(loc="upper right", fontsize=8)
    fig.savefig(out / "temperature_map.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(range(len(history)), [r.junction_c for r in history], "o-", ms=4, color="#126782", label="pattern found by the search")
    ax.plot(list(even), list(even.values()), "s", color="tab:orange", label="even square grid under the chip")
    ax.set(xlabel="Number of vias", ylabel="Estimated chip temperature (°C)", title="Each further via helps less")
    ax.legend()
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(out / "optimization.png", dpi=150)
    plt.close(fig)
    return summary

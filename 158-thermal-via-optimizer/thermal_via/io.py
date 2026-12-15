"""Persist thermal maps, via coordinates, optimization history and figures."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Config, Result, via_conductance_w_k


def write_outputs(config: Config, baseline: Result, optimized: Result,
                  history: list[dict[str, float | int]], out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "temperature_mesh.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["layer", "x_m", "y_m", "temperature_c"])
        for layer, temp in enumerate(optimized.temperatures_c):
            for y in range(config.ny):
                for x in range(config.nx):
                    writer.writerow([layer, x*config.dx_m, y*config.dx_m, f"{temp[y,x]:.8f}"])
    with (out / "via_pattern.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["x_cell", "y_cell", "x_m", "y_m"])
        for x, y in optimized.vias_xy:
            writer.writerow([x, y, x*config.dx_m, y*config.dx_m])
    with (out / "optimization_history.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["via_count", "junction_proxy_c"])
        writer.writeheader()
        writer.writerows(history)
    improvement_c = baseline.junction_proxy_c - optimized.junction_proxy_c
    summary = {
        "model": "steady_state_3D_layered_resistive_thermal_mesh",
        "claim_boundary": "Synthetic homogenized screening model; not CAD/FEA, transient, calibrated, or a component/board sign-off result.",
        "mesh": {"nx": config.nx, "ny": config.ny, "copper_layers": config.layer_count,
                 "cell_pitch_m": config.dx_m, "board_thickness_m": config.board_thickness_m,
                 "copper_thickness_m": config.copper_thickness_m, "k_copper_w_mk": config.k_copper_w_mk,
                 "k_fr4_w_mk": config.k_fr4_w_mk},
        "source": {"power_w": config.power_w, "pad_center_xy": list(config.pad_center_xy),
                   "pad_width_cells": config.pad_width_cells, "junction_to_pad_k_w": config.junction_to_pad_k_w},
        "boundary": {"ambient_c": config.ambient_c, "top_convection_w_m2k": config.top_convection_w_m2k,
                     "chassis_contact_w_m2k": config.chassis_contact_w_m2k},
        "via_model": {"drill_diameter_m": config.via_drill_m, "plating_m": config.via_plating_m,
                      "barrel_conductance_w_k": via_conductance_w_k(config),
                      "fill_conduction_included": False},
        "via_budget": config.via_budget,
        "selected_vias_xy": [list(v) for v in optimized.vias_xy],
        "baseline_junction_proxy_c": baseline.junction_proxy_c,
        "optimized_junction_proxy_c": optimized.junction_proxy_c,
        "junction_proxy_reduction_c": improvement_c,
        "baseline_pad_max_c": baseline.pad_temperature_c,
        "optimized_pad_max_c": optimized.pad_temperature_c,
        "optimized_top_plane_max_c": float(np.max(optimized.temperatures_c[0])),
        "optimized_bottom_plane_max_c": float(np.max(optimized.temperatures_c[-1])),
        "heat_input_w": optimized.heat_input_w,
        "heat_to_ambient_w": optimized.heat_to_ambient_w,
        "energy_balance_error_w": optimized.heat_to_ambient_w - optimized.heat_input_w,
        "optimizer": "deterministic greedy search over candidate cells with Euclidean spacing constraint",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), constrained_layout=True)
    extent = (0, config.nx*config.dx_m*1e3, 0, config.ny*config.dx_m*1e3)
    for ax, layer, title in ((axes[0], 0, "Top copper"), (axes[1], config.layer_count-1, "Bottom copper")):
        im = ax.imshow(optimized.temperatures_c[layer], origin="lower", extent=extent, cmap="inferno", aspect="equal")
        if layer == 0:
            ax.scatter([v[0]*config.dx_m*1e3 for v in optimized.vias_xy],
                       [v[1]*config.dx_m*1e3 for v in optimized.vias_xy],
                       s=22, facecolors="none", edgecolors="#57e7ff", linewidths=1.1, label="Thermal vias")
            ax.legend(loc="upper right", fontsize=8)
        ax.set_title(title)
        ax.set_xlabel("x (mm)")
        ax.set_ylabel("y (mm)")
    fig.colorbar(im, ax=axes, label="Temperature (°C)", shrink=.82)
    fig.suptitle("Optimized steady-state PCB thermal mesh (synthetic)")
    fig.savefig(out / "temperature_map.svg")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot([r["via_count"] for r in history], [r["junction_proxy_c"] for r in history], "o-", color="#126782")
    ax.set(xlabel="Selected via count", ylabel="Junction proxy (°C)", title="Greedy via-placement trace")
    ax.grid(True, alpha=.3)
    fig.tight_layout()
    fig.savefig(out / "optimization.svg")
    plt.close(fig)
    return summary

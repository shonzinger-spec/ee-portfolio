"""CSV, JSON and SVG outputs for metro-depot profile runs."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Config, run


def write_outputs(config: Config, result: dict[str, np.ndarray], out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "track_profile.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "x_km", "rail_voltage_v", "mean_rebar_voltage_v", "mean_soil_potential_v",
                    "rail_leakage_a_per_cell", "rebar_to_soil_a_per_cell"])
        for ti, t in enumerate(result["time_s"]):
            for ix, x in enumerate(result["x_km"]):
                w.writerow([t, x, result["rail_voltage_v"][ti, ix], result["rebar_voltage_v"][ti, ix].mean(),
                            result["soil_potential_v"][ti, ix].mean(), result["rail_leakage_a_per_cell"][ti, ix],
                            result["rebar_to_soil_a_per_cell"][ti, ix]])
    with (out / "soil_mesh_potential.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "x_km", *[f"soil_y_{y:g}m_v" for y in result["y_m"]]])
        for ti, t in enumerate(result["time_s"]):
            for ix, x in enumerate(result["x_km"]):
                w.writerow([t, x, *result["soil_potential_v"][ti, ix]])
    with (out / "train_profile.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", *[f"{tr.name}_position_km" for tr in config.trains],
                    *[f"{tr.name}_current_a" for tr in config.trains]])
        for ti, t in enumerate(result["time_s"]):
            w.writerow([t, *result["train_position_km"][ti], *result["train_current_a"][ti]])
    balance = result["source_current_a"] - result["station_return_current_a"] - result["total_rail_leakage_a"]
    summary = {
        "model": "quasi_static_dc_distributed_rail_rebar_soil_resistor_network",
        "claim_boundary": "Synthetic reduced-order screening model; not finite-element analysis, compliance, corrosion-rate prediction, or electrical-safety design.",
        "geometry": {"track_length_km": config.length_km, "rail_nodes": config.nx,
                     "soil_nodes_x": config.nx, "soil_nodes_y": config.soil_ny,
                     "soil_width_m": config.soil_width_m, "return_points_km": list(config.train_return_points_km)},
        "soil_resistivity_ohm_m": config.soil_resistivity_ohm_m,
        "time": {"duration_s": config.duration_s, "step_s": config.dt_s, "samples": len(result["time_s"])},
        "trains": [{"name": tr.name, "initial_km": tr.initial_km, "speed_m_s": tr.speed_m_s,
                    "start_s": tr.start_s, "schedule": [seg.__dict__ for seg in tr.schedule]} for tr in config.trains],
        "maximum_rail_potential_v": float(np.max(result["rail_voltage_v"])),
        "maximum_rebar_potential_v": float(np.max(result["rebar_voltage_v"])),
        "maximum_absolute_soil_potential_v": float(np.max(np.abs(result["soil_potential_v"]))),
        "maximum_rail_leakage_a_per_cell": float(np.max(np.abs(result["rail_leakage_a_per_cell"]))),
        "maximum_outward_rebar_current_a_per_cell": float(np.max(result["rebar_to_soil_a_per_cell"])),
        "maximum_current_balance_error_a": float(np.max(np.abs(balance))),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    fig, axes = plt.subplots(3, 1, figsize=(10, 9))
    t, x = result["time_s"], result["x_km"]
    for i in np.linspace(0, len(t)-1, min(5, len(t)), dtype=int):
        axes[0].plot(x, result["rail_voltage_v"][i], label=f"{t[i]:g} s")
    axes[0].set(ylabel="Rail potential (V)")
    axes[0].legend(ncol=5, fontsize=8); axes[0].grid(True, alpha=.25)
    im = axes[1].pcolormesh(x, result["y_m"], result["soil_potential_v"][-1].T, shading="auto", cmap="coolwarm")
    axes[1].set(ylabel="Lateral coordinate (m)", title=f"Soil potential at t={t[-1]:g} s")
    fig.colorbar(im, ax=axes[1], label="Potential (V)")
    axes[2].plot(x, result["rail_leakage_a_per_cell"][-1]*1000, label="rail to rebar leakage")
    axes[2].plot(x, result["rebar_to_soil_a_per_cell"][-1]*1000, label="rebar to soil (outward positive)")
    axes[2].set(xlabel="Track coordinate (km)", ylabel="Current per cell (mA)")
    axes[2].legend(fontsize=8); axes[2].grid(True, alpha=.25)
    fig.suptitle("Metro depot stray-current and grounding mesh screening (synthetic)")
    fig.tight_layout(); fig.savefig(out / "depot_stray_current.svg"); plt.close(fig)
    return summary

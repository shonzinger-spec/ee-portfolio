"""Persistent time-series outputs for the traction corridor profile."""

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
    with (out / "train_loads.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "train", "position_km", "substation", "power_mw", "pantograph_voltage_kv", "sag_pct"])
        for ti, train in enumerate(config.trains):
            for k, t in enumerate(result["time_s"]):
                si = int(result["train_substation_index"][k, ti])
                if not result["train_on_line"][k, ti]:
                    w.writerow([t, train.name, "", "", "", "", ""])  # past the end of the line
                    continue
                w.writerow([t, train.name, result["train_position_km"][k, ti], si,
                            result["train_power_w"][k, ti]/1e6, result["pantograph_voltage_v"][k, ti]/1e3,
                            result["pantograph_sag_pct"][k, ti]])
    with (out / "grid_profile.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "VUF_pct", "Va_kv", "Vb_kv", "Vc_kv", "Ia_a", "Ib_a", "Ic_a"])
        for k, t in enumerate(result["time_s"]):
            w.writerow([t, result["vuf_pct"][k], *[abs(v)/1e3 for v in result["phase_voltage_v"][k]],
                        *[abs(i) for i in result["phase_current_a"][k]]])
    with (out / "substation_power.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", *[f"SS{i}_P_MW" for i in range(len(config.substation_positions_km))],
                    *[f"SS{i}_Q_MVAr" for i in range(len(config.substation_positions_km))]])
        for k, t in enumerate(result["time_s"]):
            s = result["substation_power_va"][k]
            w.writerow([t, *[z.real/1e6 for z in s], *[z.imag/1e6 for z in s]])
    min_voltage = float(np.nanmin(result["pantograph_voltage_v"]))
    max_voltage = float(np.nanmax(result["pantograph_voltage_v"]))
    summary = {
        "model": "quasi_static_single_phase_traction_loads_on_three_phase_source_equivalent",
        "claim_boundary": "Illustrative 50 Hz phasor screening model; not a full railway load-flow, protection, harmonic, or design approval study.",
        "corridor": {"length_km": config.track_length_km, "substations_km": list(config.substation_positions_km),
                     "phase_pairs": list(config.substation_phase_pairs), "nominal_catenary_kv": config.traction_voltage_v/1e3,
                     "grid_line_kv": config.grid_line_voltage_v/1e3},
        "time": {"duration_s": config.duration_s, "step_s": config.dt_s, "samples": int(len(result["time_s"]))},
        "trains": [{"name": t.name, "initial_position_km": t.initial_position_km, "speed_m_s": t.speed_m_s,
                    "start_s": t.start_s, "power_segments": [seg.__dict__ for seg in t.power_segments]} for t in config.trains],
        "power_factor": config.power_factor,
        "maximum_voltage_unbalance_factor_pct": float(np.max(result["vuf_pct"])),
        "mean_voltage_unbalance_factor_pct": float(np.mean(result["vuf_pct"])),
        "minimum_pantograph_voltage_kv": min_voltage/1e3,
        "maximum_pantograph_voltage_kv": max_voltage/1e3,
        "train_voltage_limits_kv": [config.minimum_train_voltage_v/1e3, config.maximum_train_voltage_v/1e3],
        "samples_outside_voltage_limits": int(np.sum(np.any(result["voltage_outside_limits"], axis=1))),
        "trains_leaving_the_line": [t.name for i, t in enumerate(config.trains) if not result["train_on_line"][-1, i]],
        "maximum_sag_pct": float(np.nanmax(result["pantograph_sag_pct"])),
        "minimum_sag_pct_regen_rise": float(np.nanmin(result["pantograph_sag_pct"])),
        "grid_impedance_ohm_per_phase": [config.grid_source_impedance_ohm.real, config.grid_source_impedance_ohm.imag],
        "catenary_loop_impedance_ohm_per_km": [config.catenary_loop_impedance_ohm_per_km.real,
                                                config.catenary_loop_impedance_ohm_per_km.imag],
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    t = result["time_s"]
    axes[0].plot(t, result["vuf_pct"], color="#7d3668")
    axes[0].set_ylabel("Negative-sequence VUF (%)")
    axes[0].grid(True, alpha=.25)
    for i, train in enumerate(config.trains):
        axes[1].plot(t, result["pantograph_voltage_v"][:, i]/1e3, label=train.name)
    axes[1].axhline(config.traction_voltage_v/1e3, color="#555", ls="--", label="Nominal")
    axes[1].set(xlabel="Time (s)", ylabel="Pantograph voltage (kV)")
    axes[1].legend(ncol=4, fontsize=8)
    axes[1].grid(True, alpha=.25)
    fig.suptitle("25 kV traction catenary sag and upstream phase unbalance (synthetic)")
    fig.tight_layout()
    fig.savefig(out / "traction_profile.svg")
    plt.close(fig)
    return summary

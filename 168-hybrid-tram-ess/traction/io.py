"""CSV, JSON and SVG reporting for tram storage simulations."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Config, simulate


def write_outputs(config: Config, demand_kw: np.ndarray, result: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    keys = ("power_demand_kw", "battery_power_kw", "cap_power_kw", "battery_only_power_kw",
            "battery_soc", "battery_soc_end", "cap_soc", "cap_soc_end", "battery_only_soc",
            "unmet_power_kw", "curtailed_regen_kw")
    with (out / "power_soc_profile.csv").open("w", newline="") as f:
        w = csv.writer(f); w.writerow(["time_s", *keys])
        for i, t in enumerate(result["time_s"]):
            w.writerow([t, *[result[k][i] for k in keys]])
    summary = {"model": "synthetic_tram_battery_ultracapacitor_power_split",
               "claim_boundary": "Cycle-throughput reduction is a comparative proxy, not a chemistry-specific life prediction or vehicle-range claim.",
               "time_step_s": config.dt_s, "samples": len(demand_kw),
               "battery_capacity_kwh": config.battery_capacity_kwh,
               "ultracapacitor_capacity_kwh": config.cap_capacity_kwh,
               "battery_initial_soc": config.battery_initial_soc,
               "ultracapacitor_initial_soc": config.cap_initial_soc,
               "battery_only_peak_power_kw": result["battery_only_peak_power_kw"],
               "hybrid_battery_peak_power_kw": result["battery_peak_power_kw"],
               "battery_only_throughput_kwh": result["battery_only_throughput_kwh"],
               "hybrid_battery_throughput_kwh": result["battery_throughput_kwh"],
               "battery_only_efc_proxy": result["battery_only_equivalent_full_cycles"],
               "hybrid_battery_efc_proxy": result["battery_equivalent_full_cycles"],
               "battery_cycle_throughput_reduction_pct_proxy": result["battery_cycle_throughput_reduction_pct_proxy"],
               "total_unmet_traction_energy_kwh": float(np.sum(result["unmet_power_kw"])*config.dt_s/3600),
               "total_curtailed_regen_energy_kwh": float(np.sum(result["curtailed_regen_kw"])*config.dt_s/3600),
               "net_storage_energy_change_kwh": result["net_storage_energy_change_kwh"],
               "storage_conversion_losses_kwh": result["storage_conversion_losses_kwh"],
               "storage_energy_balance_error_kwh": result["storage_energy_balance_error_kwh"]}
    (out/"summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n")
    t = result["time_s"]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    axes[0].plot(t, demand_kw, label="traction (+) / regen (−)", color="#273c75")
    axes[0].plot(t, result["battery_power_kw"], label="hybrid battery", alpha=.85)
    axes[0].plot(t, result["cap_power_kw"], label="ultracapacitor", alpha=.85)
    axes[0].set_ylabel("Power (kW)"); axes[0].legend(ncol=3, fontsize=8); axes[0].grid(True, alpha=.25)
    axes[1].plot(t, result["battery_soc"]*100, label="hybrid battery")
    axes[1].plot(t, result["cap_soc"]*100, label="ultracapacitor")
    axes[1].plot(t, result["battery_only_soc"]*100, label="battery-only", ls="--")
    axes[1].set_ylabel("State of charge (%)"); axes[1].legend(ncol=3, fontsize=8); axes[1].grid(True, alpha=.25)
    axes[2].plot(t, result["battery_power_kw"], label="hybrid battery")
    axes[2].plot(t, result["battery_only_power_kw"], label="battery-only", ls="--")
    axes[2].set(xlabel="Time (s)", ylabel="Battery power (kW)"); axes[2].legend(fontsize=8); axes[2].grid(True, alpha=.25)
    fig.suptitle("Hybrid tram storage response (synthetic duty cycle)")
    fig.tight_layout(); fig.savefig(out/"hybrid_storage.svg"); plt.close(fig)
    return summary

"""CSV, JSON and plot output for tram storage simulations."""

from __future__ import annotations

import csv
from dataclasses import asdict
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import Config


def plot(r: dict, path: Path) -> None:
    t = r["time_s"]
    fig, (a1, a2, a3) = plt.subplots(3, 1, figsize=(10, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1.3, 1.1]})
    a1.step(t, r["power_demand_kw"], where="post", color="k", lw=1.6, label="tram")
    a1.step(t, r["battery_power_kw"], where="post", color="tab:blue", label="battery")
    a1.step(t, r["cap_power_kw"], where="post", color="tab:orange", label="ultracapacitor")
    a1.set(ylabel="Power (kW)", title="Who supplies the tram (+) and who takes its braking energy (−)")
    a2.step(t, r["battery_power_kw"], where="post", color="tab:blue", label="battery with capacitor")
    a2.step(t, r["battery_only_power_kw"], where="post", color="tab:red", ls="--", label="battery alone")
    a2.set_ylabel("Battery power (kW)")
    a3.plot(t, 100 * r["cap_soc"], color="tab:orange", label="ultracapacitor")
    a3.plot(t, 100 * r["battery_soc"], color="tab:blue", label="battery")
    a3.set(ylabel="Charge (%)", xlabel="Time (s)", ylim=(0, 100))
    for ax in (a1, a2, a3):
        ax.legend(ncol=3, fontsize=8, loc="upper right")
        ax.grid(alpha=.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def write_outputs(config: Config, result: dict, sizes: list[dict], out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    columns = ("time_s", "power_demand_kw", "battery_power_kw", "cap_power_kw", "battery_only_power_kw", "battery_soc", "cap_soc",
               "battery_only_soc", "unserved_kw", "lost_braking_kw")
    with (out / "power_soc_profile.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(columns)
        w.writerows([f"{v:.8g}" for v in row] for row in zip(*(result[k] for k in columns)))
    with (out / "capacitor_sizes.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, sizes[0], lineterminator="\n")
        w.writeheader()
        w.writerows({k: f"{v:.5g}" for k, v in row.items()} for row in sizes)
    summary = {"claim_boundary": "Synthetic trip and energy-level storage models; no life prediction, vehicle range or sizing advice.",
               "config": asdict(config), "samples": len(result["time_s"]),
               "with_capacitor": result["hybrid"], "battery_alone": result["battery_only"],
               "capacitor_charge_range": [float(result["cap_soc"].min()), float(result["cap_soc"].max())],
               "stored_energy_change_kwh": result["stored_energy_change_kwh"], "conversion_losses_kwh": result["conversion_losses_kwh"]}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(result, out / "hybrid_storage.png")
    return summary

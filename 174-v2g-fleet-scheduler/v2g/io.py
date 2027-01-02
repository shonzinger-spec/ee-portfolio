"""Tables, summary and figure for the comparison."""

from __future__ import annotations

import csv
from dataclasses import asdict
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Config, Fleet, _prepare


def plot(prices: np.ndarray, fleet: Fleet, c: Config, cases: dict, path: Path) -> None:
    once, smart, both = cases["charge at once"], cases["charge at the best hours"], cases["also feed the grid"]
    hours = np.arange(len(prices)) * c.dt_hours
    fig, ax = plt.subplots(3, 1, figsize=(10, 8.5), sharex=True, gridspec_kw={"height_ratios": [1, 2, 1.1]})
    ax[0].step(hours, 100 * prices, where="post", color="k")
    ax[0].set(ylabel="Price (cents/kWh)", title=f"{fleet.count} cars: when they charge and when they feed the grid")
    ax[1].step(hours, once["grid_import_kw"], where="post", color="tab:red", label="charge at once")
    ax[1].step(hours, both["grid_import_kw"] - both["grid_export_kw"], where="post", color="tab:blue", label="best hours, also feeding the grid")
    ax[1].step(hours, smart["grid_import_kw"], where="post", color="tab:green", ls="--", lw=1, label="best hours only")
    for limit in (c.import_limit_kw, -c.export_limit_kw):
        ax[1].axhline(limit, color="gray", ls=":", lw=1)
    ax[1].set_ylabel("Power from the grid (kW)")
    ax[1].legend(fontsize=8)
    connected = _prepare(prices, fleet, c)[1]
    for case, color, name in ((once, "tab:red", "charge at once"), (both, "tab:blue", "also feeding the grid")):
        share = case["energy_kwh"][:, :-1] / fleet.capacity_kwh[:, None]
        with np.errstate(invalid="ignore"):
            ax[2].plot(hours, 100 * (share * connected).sum(axis=0) / connected.sum(axis=0), color=color, label=name)
    ax[2].set(xlabel="Hour of the day", ylabel="Mean charge of\nconnected cars (%)")
    ax[2].legend(fontsize=8)
    for a in ax:
        a.grid(alpha=.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def describe(case: dict | None) -> dict | None:
    if case is None:
        return None
    return {**{k: case[k] for k in ("total_cost", "energy_bought_cost", "energy_sold_income", "wear_cost", "throughput_kwh")},
            "highest_import_kw": float(case["grid_import_kw"].max()), "highest_export_kw": float(case["grid_export_kw"].max()), "cars_ready_in_time": int(case["targets_met"].sum())}


def write_outputs(prices: np.ndarray, fleet: Fleet, c: Config, cases: dict, out: Path) -> dict:
    best = cases["also feed the grid"]
    if best is None:
        raise ValueError("no schedule has every car ready in time within these limits")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "grid_dispatch.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["hour", "price_per_kwh", "charge_at_once_import_kw", "import_kw", "export_kw"])
        for k, price in enumerate(prices):
            w.writerow([f"{v:.7g}" for v in (k * c.dt_hours, price, cases["charge at once"]["grid_import_kw"][k], best["grid_import_kw"][k], best["grid_export_kw"][k])])
    with (out / "vehicle_outcomes.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["vehicle", "arrival_hour", "departure_hour", "initial_soc", "target_soc", "departure_soc", "charge_kwh", "discharge_kwh"])
        for i in range(fleet.count):
            w.writerow([i, *(f"{v:.5g}" for v in (fleet.arrival_hour[i], fleet.departure_hour[i], fleet.initial_soc[i], fleet.target_soc[i], best["energy_kwh"][i, -1] / fleet.capacity_kwh[i],
                                                  best["charge_kw"][i].sum() * c.dt_hours, best["discharge_kw"][i].sum() * c.dt_hours))])
    summary = {"claim_boundary": "Synthetic fleet and prices; wear is a fixed cost per kWh, not battery aging. Not financial advice.",
               "cars": fleet.count, "config": asdict(c), "cases": {name: describe(case) for name, case in cases.items()}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(prices, fleet, c, cases, out / "fleet_dispatch.png")
    return summary

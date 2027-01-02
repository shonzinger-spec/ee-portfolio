"""CSV, JSON and plot outputs for stray-current runs."""

from __future__ import annotations

import csv
from dataclasses import asdict
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Config, cases, run, steel_charge, summarise


def plot(config: Config, r: dict, others: dict[str, dict], path: Path) -> None:
    t, x, k = r["time_s"], r["x_km"], int(np.argmax(r["stray_current_a"]))
    fig, ax = plt.subplots(2, 2, figsize=(11, 7))
    for i, train in enumerate(config.trains):
        ax[0, 0].step(t, r["train_current_a"][:, i], where="post", label=train.name)
    ax[0, 0].axvline(t[k], color="gray", ls=":", label=f"largest leakage, {t[k]:g} s")
    ax[0, 0].set(xlabel="Time (s)", ylabel="Train current (A)", title="Train current (+ driving, − braking)")
    ax[0, 1].plot(x, r["rail_voltage_v"][k], color="tab:purple")
    ax[0, 1].set(xlabel="Position (km)", ylabel="Rail voltage to earth (V)", title=f"Rail voltage at {t[k]:g} s")
    leak = 1000 * r["rail_leakage_a_per_m"][k]
    ax[1, 0].plot(x, leak, color="k", lw=1)
    ax[1, 0].fill_between(x, leak, 0, where=leak >= 0, interpolate=True, color="tab:red", alpha=.5, label="leaves the rail")
    ax[1, 0].fill_between(x, leak, 0, where=leak <= 0, interpolate=True, color="tab:blue", alpha=.5, label="comes back")
    ax[1, 0].set(xlabel="Position (km)", ylabel="Leakage (mA per metre)", title=f"Leakage along the track at {t[k]:g} s")
    for a in (ax[0, 1], ax[1, 0]):
        for p, i in zip(r["train_position_km"][k], r["train_current_a"][k]):
            if i:
                a.axvline(p, color="gray", ls=":")
    for name, other in others.items():
        ax[1, 1].plot(t, other["stray_current_a"], label=name)
    ax[1, 1].set(xlabel="Time (s)", ylabel="Leaked current (A)", yscale="log", title="Total current leaving the rails")
    for a in ax.ravel():
        a.grid(alpha=.3)
        if a.get_legend_handles_labels()[0]:
            a.legend(fontsize=8)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _table(path: Path, header: list[str], rows) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows([v if isinstance(v, str) else f"{v:.8g}" for v in row] for row in rows)


def write_outputs(config: Config, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    others = {name: run(c) for name, c in cases(config).items()}
    r, x = others["as built"], others["as built"]["x_km"]
    _table(out / "track_profile.csv", ["time_s", "x_km", "rail_voltage_v", "mean_rebar_voltage_v", "mean_soil_potential_v", "rail_leakage_a_per_m", "steel_to_soil_a_per_m"],
           ([t, x[i], r["rail_voltage_v"][k, i], r["rebar_voltage_v"][k, i].mean(), r["soil_potential_v"][k, i].mean(), r["rail_leakage_a_per_m"][k, i], r["steel_to_soil_a_per_m"][k, i]]
            for k, t in enumerate(r["time_s"]) for i in range(len(x))))
    _table(out / "train_profile.csv", ["time_s", *[f"{t.name}_position_km" for t in config.trains], *[f"{t.name}_current_a" for t in config.trains],
                                       *[f"substation_{s:g}km_current_a" for s in config.substations_km], "stray_current_a"],
           np.column_stack([r["time_s"], r["train_position_km"], r["train_current_a"], r["substation_current_a"], r["stray_current_a"]]))
    _table(out / "steel_charge.csv", ["x_km", "charge_leaving_steel_c_per_m"], zip(x, steel_charge(r)))
    summary = {"claim_boundary": "Synthetic resistor network for learning; not a standard assessment, corrosion prediction or electrical-safety design.",
               "config": asdict(config), **{name: summarise(c, others[name]) for name, c in cases(config).items()}}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    plot(config, r, others, out / "stray_current.png")
    return summary

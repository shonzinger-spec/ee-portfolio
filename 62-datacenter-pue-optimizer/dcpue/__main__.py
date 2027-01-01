from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import load_profile, optimize_profile


def main() -> None:
    ap = argparse.ArgumentParser(description="Optimize a data-center cooling forecast dispatch")
    ap.add_argument("--profile", type=Path, default=Path("data/example_profile.csv"))
    ap.add_argument("--out", type=Path, default=Path("output"))
    args = ap.parse_args()
    profile = load_profile(args.profile)
    result = optimize_profile(profile)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps(result["summary"], indent=2) + "\n")
    keys = ("time_h", "it_load_kw", "dry_bulb_c", "relative_humidity_pct", "wet_bulb_c")
    dispatch_fields = tuple(result["dispatch"][0].keys())
    with open(args.out / "dispatch.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*keys, *dispatch_fields]); w.writeheader()
        for i, row in enumerate(result["dispatch"]):
            record = {key: float(profile[key][i]) for key in keys}
            w.writerow({**record, **row})
    time, dispatch = profile["time_h"], result["dispatch"]
    fig, ax = plt.subplots(4, 1, figsize=(11, 10), sharex=True, constrained_layout=True)
    ax[0].plot(time, profile["it_load_kw"], color="#22577a")
    ax[0].set_ylabel("IT load (kW)")
    ax[1].plot(time, profile["dry_bulb_c"], label="dry bulb", color="#8d99ae")
    ax[1].plot(time, profile["wet_bulb_c"], label="wet bulb", color="#2a9d8f")
    ax[1].plot(time, [x["tower_water_c"] for x in dispatch], label="tower water", color="#e76f51")
    ax[1].set_ylabel("Temperature (°C)")
    ax[2].stackplot(time, [x["economizer_load_kw"] for x in dispatch], [x["mechanical_cooling_load_kw"] for x in dispatch],
                    labels=("outside air, through the towers", "chillers"), colors=("#8ecae6", "#e76f51"), step="mid")
    ax[2].set_ylabel("Cooling (kW)")
    ax[3].plot(time, [x["pue"] for x in dispatch], label="planned PUE")
    ax[3].set_ylabel("PUE"); ax[3].set_xlabel("Forecast time (h)")
    for axis in ax:
        axis.grid(alpha=.25)
    for axis in ax[1:]:
        axis.legend(loc="lower right", fontsize=8)
    fig.suptitle("Forecast-optimized data-center cooling dispatch")
    fig.savefig(args.out / "pue_dispatch.png", dpi=140)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()

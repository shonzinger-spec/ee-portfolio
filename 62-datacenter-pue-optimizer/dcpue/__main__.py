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
    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True, constrained_layout=True)
    ax[0].plot(profile["time_h"], profile["it_load_kw"], color="#22577a")
    ax[0].set_ylabel("IT load (kW)"); ax[0].grid(alpha=.25)
    ax[1].plot(profile["time_h"], profile["wet_bulb_c"], label="wet bulb", color="#2a9d8f")
    ax[1].plot(profile["time_h"], [x["tower_approach_c"] for x in result["dispatch"]],
               label="tower approach", color="#e76f51")
    ax[1].set_ylabel("Temperature (°C)"); ax[1].legend(); ax[1].grid(alpha=.25)
    ax[2].plot(profile["time_h"], [x["pue"] for x in result["dispatch"]], label="optimized PUE")
    ax[2].set_ylabel("PUE"); ax[2].set_xlabel("Forecast time (h)"); ax[2].grid(alpha=.25)
    ax[2].legend()
    fig.suptitle("Forecast-optimized data-center cooling dispatch")
    fig.savefig(args.out / "pue_dispatch.png", dpi=140)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()

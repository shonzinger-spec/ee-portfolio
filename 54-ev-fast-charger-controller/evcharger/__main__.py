from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import Pack, simulate


def main() -> None:
    ap = argparse.ArgumentParser(description="Run an illustrative 800 V EV fast-charge/BMS simulation")
    ap.add_argument("--duration-s", type=float, default=3600.0)
    ap.add_argument("--initial-soc", type=float, default=0.72)
    ap.add_argument("--initial-temp-c", type=float, default=25.0)
    ap.add_argument("--thermal-resistance-k-per-w", type=float, default=0.04)
    ap.add_argument("--out", type=Path, default=Path("output"))
    args = ap.parse_args()
    out = simulate(duration_s=args.duration_s,
                   pack=Pack(initial_soc=args.initial_soc, initial_core_temp_c=args.initial_temp_c,
                             pack_thermal_resistance_k_per_w=args.thermal_resistance_k_per_w))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps(out["summary"], indent=2) + "\n")
    keys = ("time_s", "soc", "core_temp_c", "current_a", "current_target_a", "current_limit_a",
            "pack_voltage_v", "max_cell_terminal_v", "status", "telemetry_valid")
    with open(args.out / "trace.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(keys); w.writerows(zip(*(out[k] for k in keys)))
    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True, constrained_layout=True)
    ax[0].plot(out["time_s"], out["current_a"], label="charger current", color="#287271")
    ax[0].plot(out["time_s"], out["current_target_a"], label="BMS request", color="#e76f51", alpha=.8)
    ax[0].set_ylabel("Current (A)"); ax[0].legend(); ax[0].grid(alpha=.25)
    ax[1].plot(out["time_s"], out["max_cell_terminal_v"], color="#22577a")
    ax[1].axhline(4.15, ls="--", color="#e76f51", label="cell voltage limit")
    ax[1].set_ylabel("Max cell terminal (V)"); ax[1].legend(); ax[1].grid(alpha=.25)
    ax[2].plot(out["time_s"], out["core_temp_c"], color="#bc6c25")
    for threshold in (45, 50, 55): ax[2].axhline(threshold, ls="--", lw=.8, alpha=.7)
    ax[2].set_ylabel("Core temperature (°C)"); ax[2].set_xlabel("Time (s)"); ax[2].grid(alpha=.25)
    fig.suptitle("800 V class charger/BMS — simulated pack")
    fig.savefig(args.out / "charge_profile.png", dpi=140)
    print(json.dumps({k: v for k, v in out["summary"].items()
                      if k not in ("pack_assumptions", "charger_assumptions")}, indent=2))


if __name__ == "__main__":
    main()

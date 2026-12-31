from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import load_cycle, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate EV regenerative-braking energy on a speed trace")
    parser.add_argument("--cycle", type=Path, default=Path("data/ftp75.txt"))
    parser.add_argument("--out", type=Path, default=Path("output"))
    args = parser.parse_args()
    t, v = load_cycle(args.cycle)
    result = simulate(t, v)
    args.out.mkdir(parents=True, exist_ok=True)
    summary = result["summary"]
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    columns = ["time_s", "speed_mps", "acceleration_mps2", "wheel_power_w", "braking_mechanical_w",
               "regen_mechanical_w", "regen_dc_w", "friction_brake_w", "wheel_brake_torque_nm",
               "regen_wheel_torque_nm", "friction_brake_torque_nm", "regen_torque_nm",
               "battery_charge_limit_w", "regen_efficiency", "soc", "battery_drawn_w"]
    with open(args.out / "trace.csv", "w", newline="") as f:
        writer = csv.writer(f); writer.writerow(columns)
        writer.writerows([f"{x:.9g}" for x in row] for row in zip(*(result[c] for c in columns)))
    fig, ax = plt.subplots(2, 1, figsize=(12, 7), sharex=True, constrained_layout=True)
    ax[0].plot(result["time_s"], result["speed_mps"] * 3.6, color="#22577a", lw=1)
    ax[0].set_ylabel("Speed (km/h)"); ax[0].grid(alpha=.25)
    ax[1].plot(result["time_s"], result["regen_dc_w"] / 1000, label="Battery regen", color="#2a9d8f")
    ax[1].plot(result["time_s"], result["friction_brake_w"] / 1000, label="Friction brakes", color="#e76f51", alpha=.85)
    ax[1].set_ylabel("Brake power (kW)"); ax[1].set_xlabel("Time (s)"); ax[1].legend(); ax[1].grid(alpha=.25)
    fig.suptitle("FTP-75 prescribed trace — illustrative EV model")
    fig.savefig(args.out / "regen_profile.png", dpi=140)
    print(json.dumps({k: v for k, v in summary.items() if k != "vehicle_assumptions"}, indent=2))


if __name__ == "__main__":
    main()

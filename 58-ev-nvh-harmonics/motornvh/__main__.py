from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import compare


def main() -> None:
    ap = argparse.ArgumentParser(description="Compare simulated motor NVH with 6th/12th-order feed-forward current injection")
    ap.add_argument("--out", type=Path, default=Path("output"))
    args = ap.parse_args()
    result = compare()
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"synthetic_model": "nonlinear stator force harmonics plus single-mode mount proxy",
               "config": result["compensated"]["config"].__dict__, **result["metrics"]}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    base, comp = result["baseline"], result["compensated"]
    with open(args.out / "trace.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "electrical_angle_rad", "iq_base_a", "injection_6_a", "injection_12_a",
                    "baseline_torque_ripple_nm", "compensated_torque_ripple_nm", "baseline_mount_acceleration_m_s2",
                    "compensated_mount_acceleration_m_s2"])
        w.writerows(zip(base["time_s"], base["theta_e_rad"], base["iq_base_a"], comp["injection_6_a"],
                        comp["injection_12_a"], base["residual_torque_ripple_nm"],
                        comp["residual_torque_ripple_nm"], base["mount_acceleration_m_s2"],
                        comp["mount_acceleration_m_s2"]))
    fig, ax = plt.subplots(2, 1, figsize=(11, 7), constrained_layout=True)
    # Show a short window after startup to make the harmonic cancellation visible.
    start = int(.10 * base["config"].sample_rate_hz); end = int(.14 * base["config"].sample_rate_hz)
    ax[0].plot(base["time_s"][start:end], base["residual_torque_ripple_nm"][start:end], label="injection off", alpha=.8)
    ax[0].plot(comp["time_s"][start:end], comp["residual_torque_ripple_nm"][start:end], label="feed-forward on")
    ax[0].set_ylabel("Torque ripple (N·m)"); ax[0].legend(); ax[0].grid(alpha=.25)
    ax[1].plot(base["time_s"][start:end], base["mount_acceleration_m_s2"][start:end], label="injection off", alpha=.8)
    ax[1].plot(comp["time_s"][start:end], comp["mount_acceleration_m_s2"][start:end], label="feed-forward on")
    ax[1].set_ylabel("Mount acceleration proxy (m/s²)"); ax[1].set_xlabel("Time (s)"); ax[1].legend(); ax[1].grid(alpha=.25)
    fig.suptitle("6th/12th electrical-order feed-forward — synthetic motor/mount")
    fig.savefig(args.out / "harmonic_cancellation.png", dpi=140)
    print(json.dumps(result["metrics"], indent=2))


if __name__ == "__main__":
    main()

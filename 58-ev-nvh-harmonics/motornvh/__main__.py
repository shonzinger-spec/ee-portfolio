from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from dataclasses import asdict

from .model import compare, sensitivity


def main() -> None:
    ap = argparse.ArgumentParser(description="Compare simulated motor NVH with 6th/12th-order feed-forward current injection")
    ap.add_argument("--out", type=Path, default=Path("output"))
    args = ap.parse_args()
    result = compare()
    base, comp = result["baseline"], result["compensated"]
    cases = sensitivity()
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"synthetic_model": "nonlinear stator force harmonics plus single-mode mount proxy",
               "config": asdict(comp["config"]), "baseline": base["metrics"], "compensated": comp["metrics"],
               "reductions_with_perfect_knowledge": result["reductions"], "reductions_with_errors": cases}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with open(args.out / "trace.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "electrical_angle_rad", "iq_base_a", "injection_6_a", "injection_12_a",
                    "baseline_torque_ripple_nm", "compensated_torque_ripple_nm", "baseline_mount_acceleration_m_s2",
                    "compensated_mount_acceleration_m_s2"])
        columns = (base["time_s"], base["theta_e_rad"], base["iq_base_a"], comp["injection_6_a"], comp["injection_12_a"],
                   base["torque_ripple_nm"], comp["torque_ripple_nm"], base["mount_acceleration_m_s2"],
                   comp["mount_acceleration_m_s2"])
        w.writerows([f"{value:.9g}" for value in row] for row in zip(*columns))
    fig, ax = plt.subplots(3, 1, figsize=(11, 9.5), constrained_layout=True)
    # Show a short window after startup to make the harmonic cancellation visible.
    window = (base["time_s"] >= .10) & (base["time_s"] < .14)
    for axis, name, label in ((ax[0], "torque_ripple_nm", "Torque ripple (N·m)"),
                              (ax[1], "mount_acceleration_m_s2", "Mount acceleration proxy (m/s²)")):
        axis.plot(base["time_s"][window], base[name][window], label="injection off", alpha=.8)
        axis.plot(comp["time_s"][window], comp[name][window], label="injection on, perfect knowledge")
        axis.set_ylabel(label); axis.set_xlabel("Time (s)"); axis.legend(loc="upper right"); axis.grid(alpha=.25)
    names = [row["case"] for row in cases][::-1]
    ax[2].barh(names, [row["torque_ripple_reduction_pct"] for row in cases][::-1], color="#2a9d8f")
    ax[2].axvline(0, color="black", lw=.8)
    ax[2].set_xlabel("Torque ripple reduction (%)"); ax[2].grid(axis="x", alpha=.25)
    fig.suptitle("6th/12th electrical-order feed-forward — synthetic motor/mount")
    fig.savefig(args.out / "harmonic_cancellation.png", dpi=140)
    print(json.dumps({key: summary[key] for key in ("baseline", "compensated", "reductions_with_perfect_knowledge")}, indent=2))
    for row in cases:
        print(f"{row['case']}: torque ripple {row['torque_ripple_reduction_pct']:.1f}%, vibration {row['vibration_proxy_reduction_pct']:.1f}% smaller")


if __name__ == "__main__":
    main()

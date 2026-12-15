"""CSV, JSON, and SVG evidence outputs for traction slip simulations."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import Config, Run, compare


def write_outputs(config: Config, fixed: Run, controlled: Run, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "trajectory.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "surface", "vehicle_speed_m_s", "wheel_speed_rad_s", "measured_vehicle_speed_m_s",
                    "measured_wheel_rim_speed_m_s", "slip_ratio_fixed", "slip_ratio_controlled",
                    "adhesion_mu_fixed", "adhesion_mu_controlled", "requested_torque_nm",
                    "applied_torque_fixed_nm", "applied_torque_controlled_nm", "torque_cap_nm"])
        for i, t in enumerate(controlled.time_s):
            w.writerow([f"{t:.8g}", controlled.surface[i], f"{controlled.vehicle_speed_m_s[i]:.8g}",
                        f"{controlled.wheel_speed_rad_s[i]:.8g}", f"{controlled.measured_vehicle_speed_m_s[i]:.8g}",
                        f"{controlled.measured_wheel_rim_speed_m_s[i]:.8g}", f"{fixed.slip_ratio[i]:.8g}",
                        f"{controlled.slip_ratio[i]:.8g}", f"{fixed.adhesion_mu[i]:.8g}",
                        f"{controlled.adhesion_mu[i]:.8g}", f"{controlled.requested_torque_nm[i]:.8g}",
                        f"{fixed.applied_torque_nm[i]:.8g}", f"{controlled.applied_torque_nm[i]:.8g}",
                        f"{controlled.torque_cap_nm[i]:.8g}"])
    summary = compare(config, fixed, controlled)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    t = controlled.time_s
    axes[0].plot(t, fixed.slip_ratio, label="Fixed torque", alpha=.7)
    axes[0].plot(t, controlled.slip_ratio, label="Torque cap", lw=1.4)
    axes[0].axhline(config.slip_alarm, color="#aa3333", ls="--", label="Slip alarm")
    axes[0].set_ylabel("Longitudinal slip ratio")
    axes[0].legend(ncol=3, fontsize=8)
    axes[0].grid(True, alpha=.25)
    colors = {"dry": "#d9e8c4", "wet": "#c5e6f2", "leaf": "#f3dfac", "ice": "#d6d9f2"}
    for surface in config.surfaces:
        for ax in axes:
            ax.axvspan(surface.start_s, surface.end_s, color=colors.get(surface.name, "#eeeeee"), alpha=.25, lw=0)
    axes[1].plot(t, controlled.applied_torque_nm, label="Applied torque")
    axes[1].plot(t, controlled.torque_cap_nm, label="Controller cap", alpha=.75)
    axes[1].set(xlabel="Time (s)", ylabel="Torque (N·m)")
    axes[1].legend(fontsize=8)
    axes[1].grid(True, alpha=.25)
    fig.suptitle("Wheel-slip traction response across synthetic rail conditions")
    fig.tight_layout()
    fig.savefig(out / "slip_response.svg")
    plt.close(fig)
    return summary

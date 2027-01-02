"""Run one disturbance of the average HVDC link model and export its results."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import load_scenario, simulate

COLUMNS = ("time_s", "power_mw", "received_mw", "alpha_deg", "gamma_deg", "current_ka", "current_order_ka", "rectifier_vdc_kv",
           "inverter_vdc_kv", "negative_sequence_pct", "phase_angle_disturbance_deg")


def plot(path: Path, r: dict) -> None:
    fig, axs = plt.subplots(3, 1, figsize=(9, 7.5), sharex=True)
    t = r["time_s"]
    axs[0].plot(t, r["power_mw"], label="sent")
    axs[0].plot(t, r["received_mw"], label="received")
    axs[0].axhline(r["target_power_mw"], color="0.4", ls="--", lw=1, label="requested")
    axs[0].set(ylabel="Power (MW)", title=r["scenario"])
    axs[1].plot(t, r["current_ka"], label="current")
    axs[1].plot(t, r["current_order_ka"], "--", label="current order")
    axs[1].set(ylabel="DC current (kA)")
    axs[2].plot(t, r["alpha_deg"], label="sending end, firing angle")
    axs[2].plot(t, r["gamma_deg"], label="receiving end, extinction angle")
    axs[2].set(ylabel="Angle (degrees)", xlabel="Time (s)")
    end = r["disturbance_end_s"] if r["disturbance_end_s"] is not None else t[-1]
    for ax in axs:
        ax.axvspan(r["disturbance_start_s"], end, color="C1", alpha=.1)
        ax.legend(loc="lower right", fontsize=8)
        ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    try:
        result = simulate(load_scenario(args.scenario))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    plot(out / "control_plot.png", result)
    arrays = [result.pop(name) for name in COLUMNS]
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    with (out / "link_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows([f"{v:.6f}" for v in row] for row in zip(*(a[::2] for a in arrays)))
    del result["firing_schedule_first_two_cycles"]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

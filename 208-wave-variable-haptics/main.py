#!/usr/bin/env python3
"""Run the delayed bilateral haptics example and save review artifacts."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from haptics.simulation import Config, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=4.0)
    parser.add_argument("--dt", type=float, default=0.0005)
    parser.add_argument("--delay", type=float, default=0.08, help="one-way network delay in seconds")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    config = Config(duration=args.duration, dt=args.dt, delay_s=args.delay)
    wave = run(config, "wave")
    direct = run(config, "direct")
    cols = ("time", "master_position", "slave_position", "master_velocity", "slave_velocity",
            "master_force", "slave_force", "hand_force", "contact_force", "mechanical_energy",
            "channel_energy", "source_work", "dissipated_energy", "energy_residual")
    with (args.output_dir / "wave_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f); writer.writerow(cols)
        for i in range(len(wave["time"])):
            writer.writerow([float(wave[key][i]) for key in cols])
    summary = {"wave": wave["summary"], "direct_delayed": direct["summary"],
               "interpretation": "Synthetic finite-duration model; see README for assumptions and limits."}
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    t = wave["time"]
    fig, axes = plt.subplots(3, 1, figsize=(9, 8), sharex=True, constrained_layout=True)
    axes[0].plot(t, wave["master_position"], label="master")
    axes[0].plot(t, wave["slave_position"], label="slave")
    axes[0].axhline(config.contact_plane_m, color="0.4", linestyle="--", label="wall plane")
    axes[0].set_ylabel("Position (m)"); axes[0].legend(ncol=3)
    axes[1].plot(t, wave["contact_force"], label="wave channel")
    axes[1].plot(t, direct["contact_force"], label="direct delayed comparator", alpha=0.8)
    axes[1].set_ylabel("Contact force (N)"); axes[1].legend()
    axes[2].plot(t, wave["mechanical_energy"], label="mechanical")
    axes[2].plot(t, wave["channel_energy"], label="wave delay storage")
    axes[2].plot(t, wave["energy_residual"], label="energy balance residual")
    axes[2].set_ylabel("Energy (J)"); axes[2].set_xlabel("Time (s)"); axes[2].legend()
    fig.suptitle(f"Bilateral haptics, {wave['summary']['effective_delay_s']:.3f} s one-way delay")
    fig.savefig(args.output_dir / "response.svg")
    print(json.dumps(summary, indent=2))
    return 0 if wave["summary"]["finite"] and direct["summary"]["finite"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

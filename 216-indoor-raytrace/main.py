#!/usr/bin/env python3
"""Simulate a 6 GHz indoor signal/SINR grid with simplified geometric paths."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from raytrace import Config, simulate_grid


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--grid-m", type=float, default=0.5)
    parser.add_argument("--frequency-ghz", type=float, default=6.0)
    args = parser.parse_args()
    from dataclasses import replace
    config = replace(Config(), grid_m=args.grid_m, frequency_hz=args.frequency_ghz * 1e9)
    result = simulate_grid(config)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "coverage_grid.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(result["rows"][0]))
        writer.writeheader(); writer.writerows(result["rows"])
    (args.output_dir / "summary.json").write_text(json.dumps(
        {"config": result["config"], "wavelength_m": result["wavelength_m"],
         "noise_dbm": result["noise_dbm"], "summary": result["summary"]}, indent=2) + "\n")

    xs = sorted({r["x_m"] for r in result["rows"]})
    ys = sorted({r["y_m"] for r in result["rows"]})
    signal = np.array([r["signal_dbm"] for r in result["rows"]]).reshape(len(ys), len(xs))
    sinr = np.array([r["sinr_db"] for r in result["rows"]]).reshape(len(ys), len(xs))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
    for ax, data, title, label in ((axes[0], signal, "Serving signal", "Received power (dBm)"),
                                   (axes[1], sinr, "Downlink SINR", "SINR (dB)")):
        image = ax.contourf(xs, ys, data, levels=24, cmap="viridis")
        fig.colorbar(image, ax=ax, label=label)
        for wall in config.walls:
            ax.plot([wall.start[0], wall.end[0]], [wall.start[1], wall.end[1]],
                    color="white", linewidth=3, solid_capstyle="round")
        ax.scatter(*config.serving_ap, marker="^", s=90, c="red", edgecolor="white", label="serving AP")
        ax.scatter(*config.interferer_ap, marker="^", s=90, c="orange", edgecolor="white", label="interferer")
        ax.set(xlim=(0, config.width_m), ylim=(0, config.height_m), xlabel="x (m)", ylabel="y (m)", title=title)
        ax.set_aspect("equal"); ax.legend(loc="upper right", fontsize=8)
    fig.suptitle("Synthetic 6 GHz indoor link — idealized 2D propagation")
    fig.savefig(args.output_dir / "indoor_coverage.svg")
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

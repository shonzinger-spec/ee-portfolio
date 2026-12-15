#!/usr/bin/env python3
"""Optimize illustrative coupled-line and Wilkinson RF networks."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from rf_networks import Substrate, optimize_networks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--center-ghz", type=float, default=2.4)
    parser.add_argument("--er", type=float, default=3.48)
    parser.add_argument("--height-mm", type=float, default=0.508)
    parser.add_argument("--points", type=int, default=61)
    args = parser.parse_args()
    substrate = Substrate(er=args.er, height_m=args.height_mm * 1e-3)
    result = optimize_networks(substrate, args.center_ghz * 1e9, args.points)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("coupler_sweep.csv", result["coupler_rows"]),
                       ("wilkinson_sweep.csv", result["divider_rows"])):
        with (args.output_dir / name).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
    summary = {k: v for k, v in result.items()
               if k not in {"frequency_hz", "coupler_rows", "divider_rows"}}
    summary["frequency_points"] = args.points
    summary["model_notes"] = [
        "Coupled-line S matrix is an ideal matched TEM approximation; return loss, isolation, and finite directivity are not predicted.",
        "Wilkinson model uses lossless microstrip quarter-wave branches and an ideal lumped isolation resistor.",
        "Neither model includes full-wave EM, conductor/dielectric loss, fabrication tolerance, or measured hardware.",
    ]
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    fghz = result["frequency_hz"] / 1e9
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), constrained_layout=True)
    axes[0].plot(fghz, [r["through_db"] for r in result["coupler_rows"]], label="through")
    axes[0].plot(fghz, [r["coupled_db"] for r in result["coupler_rows"]], label="coupled")
    axes[0].axhline(-10, color="0.4", linestyle="--", label="10 dB target")
    axes[0].set(title="Coupled-line TEM approximation", xlabel="Frequency (GHz)", ylabel="S magnitude (dB)")
    axes[0].grid(True, alpha=0.3); axes[0].legend()
    axes[1].plot(fghz, [r["output1_db"] for r in result["divider_rows"]], label="output 1")
    axes[1].plot(fghz, [r["output2_db"] for r in result["divider_rows"]], label="output 2")
    axes[1].plot(fghz, [r["isolation_db"] for r in result["divider_rows"]], label="output isolation")
    axes[1].plot(fghz, [r["s11_db"] for r in result["divider_rows"]], label="input return")
    axes[1].set(title="Wilkinson divider network model", xlabel="Frequency (GHz)", ylabel="S magnitude (dB)")
    axes[1].grid(True, alpha=0.3); axes[1].legend()
    fig.savefig(args.output_dir / "network_sweeps.svg")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

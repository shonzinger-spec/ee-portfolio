import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import MODES, Cell, extract_snm, mismatch, sigmas_to_failure, simulate, write_margin

SUPPLIES = (0.55, 0.60, 0.65, 0.70, 0.75, 0.80)
NAMES = {"hold": "hold margin", "read": "read margin", "write": "write margin"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Illustrative 6T SRAM stability simulator")
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent / "examples/cell.json")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--mismatch-mv", type=float, default=25.0, help="random threshold difference of each transistor, one sigma")
    parser.add_argument("--cells", type=int, default=300, help="cells in the mismatch study")
    args = parser.parse_args()
    try:
        cell = Cell(**json.loads(args.input.read_text()))
        spread = mismatch(cell, args.mismatch_mv / 1000, args.cells)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"vdd_v": cell.vdd_v, "modes": {}}
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    for ax, mode in zip(axes, MODES):
        r = extract_snm(cell, mode)
        report["modes"][mode] = {"snm_v": r["snm_v"], "snm_over_vdd": r["snm_over_vdd"]}
        ax.plot(r["input_v"], r["qb_from_q_v"], label="inverter B")
        ax.plot(r["q_from_qb_v"], r["input_v"], label="inverter A")
        title = f"{mode.title()}: margin {r['snm_v']:.3f} V" if mode != "write" else "Write a 0: only one state is left"
        ax.set(title=title, xlabel="Q (V)", ylabel="Q-bar (V)", xlim=(0, cell.vdd_v), ylim=(0, cell.vdd_v))
        ax.grid(alpha=.25)
        ax.legend()
    fig.tight_layout()
    fig.savefig(args.output / "butterfly.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4))
    for mode in MODES:
        r = simulate(cell, mode, 0.3)
        ax.plot(r["time_ns"], r["q_v"], label=f"{mode} Q")
        ax.plot(r["time_ns"], r["qb_v"], ls="--", label=f"{mode} Q-bar")
        report["modes"][mode]["stored_bit_after"] = r["stored_bit"]
    ax.set(xlabel="Time (ns)", ylabel="Storage voltage (V)", title="A stored 1 while it is held, read and overwritten")
    ax.grid(alpha=.25)
    ax.legend(ncol=2)
    fig.tight_layout()
    fig.savefig(args.output / "transients.png", dpi=160)
    plt.close(fig)
    report["write_margin_v"] = write_margin(cell)
    report["write_success"] = report["modes"]["write"]["stored_bit_after"] == 0

    rows = []
    for supply in SUPPLIES:
        scaled = replace(cell, vdd_v=supply)
        try:
            rows.append({"vdd_v": supply, "hold": extract_snm(scaled, "hold")["snm_v"], "read": extract_snm(scaled, "read")["snm_v"],
                         "write_margin": write_margin(scaled)})
        except ValueError:
            continue  # below the thresholds this model says nothing
    report["vdd_sweep"] = rows
    if rows:
        with (args.output / "vdd_sweep.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        fig, ax = plt.subplots(figsize=(7, 4))
        for key, marker in (("hold", "o"), ("read", "s"), ("write_margin", "^")):
            ax.plot([r["vdd_v"] for r in rows], [r[key] for r in rows], marker=marker, label=key.replace("_", " "))
        ax.set(xlabel="VDD (V)", ylabel="Margin (V)", title="Margins against supply voltage, perfectly matched cell")
        ax.grid(alpha=.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(args.output / "snm_vs_vdd.png", dpi=160)
        plt.close(fig)

    table = [{"margin": NAMES[key], "matched_cell_v": {"hold": report["modes"]["hold"]["snm_v"], "read": report["modes"]["read"]["snm_v"],
                                                      "write": report["write_margin_v"]}[key],
              "average_v": float(np.mean(v)), "spread_one_sigma_v": float(np.std(v, ddof=1)), "worst_cell_v": float(np.min(v)),
              "sigmas_to_failure": sigmas_to_failure(v), "failed_cells": int(np.sum(v <= 0))} for key, v in spread.items()]
    report["mismatch"] = {"threshold_spread_mv": args.mismatch_mv, "cells": args.cells, "margins": table}
    with (args.output / "mismatch.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(table[0])
        writer.writerows([f"{v:.5f}" if isinstance(v, float) else v for v in row.values()] for row in table)
    fig, ax = plt.subplots(figsize=(8, 4))
    for key, color in (("hold", "#7a8794"), ("read", "#d97706"), ("write", "#1769aa")):
        ax.hist(1000 * spread[key], bins=40, alpha=.65, color=color, label=NAMES[key])
    ax.set(xlabel="Margin (mV)", ylabel="Cells", title=f"{args.cells} cells with {args.mismatch_mv:g} mV of random threshold difference")
    ax.grid(alpha=.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.output / "mismatch.png", dpi=160)
    plt.close(fig)
    (args.output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

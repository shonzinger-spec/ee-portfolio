#!/usr/bin/env python3
"""Run a seeded 64x8 narrowband MU-MIMO precoding comparison."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from mimo_precoder import Config, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--symbols", type=int, default=30000)
    parser.add_argument("--seed", type=int, default=212)
    parser.add_argument("--snr-db", nargs="+", type=float, default=[-5, 0, 5, 10, 15, 20, 25, 30])
    args = parser.parse_args()
    config = Config(symbols=args.symbols, seed=args.seed, snr_db=tuple(args.snr_db))
    result = run(config)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    sweep_rows = []
    user_rows = []
    summary_rows = []
    for row in result["rows"]:
        sinr_db = row["sinr_db"]
        empirical_db = 10 * np.log10(np.maximum(row["empirical_sinr_linear"], np.finfo(float).tiny))
        sweep_rows.append({
            "snr_db": row["snr_db"], "method": row["method"],
            "sum_rate_bps_hz": row["sum_rate_bps_hz"],
            "mean_sinr_db": float(np.mean(sinr_db)), "min_sinr_db": float(np.min(sinr_db)),
            "mean_empirical_sinr_db": float(np.mean(empirical_db)),
            "max_analytic_empirical_delta_db": float(np.max(np.abs(sinr_db - empirical_db))),
            "max_leakage_ratio": float(np.max(row["leakage_ratio"])),
            "max_offdiag_abs": row["max_offdiag_abs"], "tx_power_w": row["tx_power_w"],
            "noise_var": row["noise_var"],
        })
        for index, value in enumerate(sinr_db):
            user_rows.append({"snr_db": row["snr_db"], "method": row["method"],
                              "user": index, "sinr_db": float(value),
                              "empirical_sinr_db": float(empirical_db[index]),
                              "leakage_ratio": float(row["leakage_ratio"][index])})
        summary_rows.append({k: v for k, v in row.items()
                             if k not in {"precoder", "effective_channel", "sinr_linear",
                                          "sinr_db", "empirical_sinr_linear", "leakage_ratio"}})
    for name, rows in (("snr_sweep.csv", sweep_rows), ("per_user_sinr.csv", user_rows)):
        with (args.output_dir / name).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)

    summary = {"config": result["config"], "channel_condition_number": result["channel_condition_number"],
               "results": summary_rows,
               "note": "Synthetic narrowband channel; analytical SINR plus finite-sample Monte Carlo check."}
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), constrained_layout=True)
    for method in ("zf", "mmse"):
        rows = [x for x in sweep_rows if x["method"] == method]
        axes[0].plot([x["snr_db"] for x in rows], [x["sum_rate_bps_hz"] for x in rows],
                     marker="o", label=method.upper())
    axes[0].set_xlabel("Nominal per-user SNR (dB)"); axes[0].set_ylabel("Sum spectral efficiency (bit/s/Hz)")
    axes[0].grid(True, alpha=0.3); axes[0].legend()
    target = min(config.snr_db, key=lambda x: abs(x - 20.0))
    for method in ("zf", "mmse"):
        row = next(x for x in result["rows"] if x["method"] == method and x["snr_db"] == target)
        axes[1].plot(np.arange(config.users), row["sinr_db"], marker="o", label=method.upper())
    axes[1].set_xlabel("User index"); axes[1].set_ylabel(f"Analytical SINR at {target:g} dB (dB)")
    axes[1].grid(True, alpha=0.3); axes[1].legend()
    fig.suptitle("64-element ULA serving 8 users — ZF and MMSE")
    fig.savefig(args.output_dir / "mimo_results.svg")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the default scenario set and plot channel readings and trip output.

Usage (from the project folder): PYTHONPATH=. python scripts/plot_results.py
"""
from __future__ import annotations

import csv
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sis.simulation import simulate

ROOT = Path(__file__).resolve().parents[1]


def _col(rows, key):
    return [float(r[key]) if r[key] != "" else float("nan") for r in rows]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        summary = simulate(ROOT / "examples" / "scenarios.json", Path(tmp))
        thr = summary["thresholds"]
        names = [s["scenario"] for s in summary["scenarios"]]
        fig, axes = plt.subplots(len(names), 1, figsize=(10, 14), sharex=False)
        for ax, name in zip(axes, names):
            with (Path(tmp) / name / "samples.csv").open() as f:
                rows = list(csv.DictReader(f))
            x = [int(r["sample"]) for r in rows]
            ax.plot(x, _col(rows, "process_pressure_bar"), color="0.5", lw=1, label="process pressure")
            ax.plot(x, _col(rows, "channel_a_bar"), "o-", color="#1f77b4", ms=4, label="channel A reading")
            ax.plot(x, _col(rows, "channel_b_bar"), "s--", color="#ff7f0e", ms=4, label="channel B reading")
            ax.axhline(thr["trip_pressure_bar"], color="#d62728", ls="--", lw=1, label="trip threshold")
            ax.axhline(thr["reset_pressure_bar"], color="#bcbd22", ls=":", lw=1, label="reset threshold")
            ax.set_ylabel("Pressure (bar)")
            ax.set_title(name.replace("_", " "), fontsize=10)
            ax.grid(alpha=0.25)
            ax.set_xticks(x)
            ax2 = ax.twinx()
            ax2.step(x, [int(r["trip_output"]) for r in rows], where="post", color="k", lw=1.5, label="trip output (latched)")
            ax2.set_ylim(-0.1, 1.6)
            ax2.set_yticks([0, 1])
            ax2.set_ylabel("Trip output")
            if ax is axes[0]:
                h1, l1 = ax.get_legend_handles_labels()
                h2, l2 = ax2.get_legend_handles_labels()
                fig.legend(h1 + h2, l1 + l2, fontsize=8, loc="lower center", ncol=6)
        axes[-1].set_xlabel("Sample")
        fig.suptitle("1oo2 voting logic: channel readings and trip output per scenario (synthetic)")
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        out = ROOT / "docs" / "img" / "scenarios.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=150)
        print(f"wrote {out}")


if __name__ == "__main__":
    main()

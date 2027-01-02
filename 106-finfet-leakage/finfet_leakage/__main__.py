import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import PATHS, FinFET, sweep, swing_mv_per_decade


def main() -> None:
    parser = argparse.ArgumentParser(description="Educational sub-10-nm FinFET leakage profiler")
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent / "examples" / "device.json")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        cfg = json.loads(args.input.read_text())
        base, lengths, temperatures = FinFET(**cfg["device"]), cfg["channel_lengths_nm"], cfg["temperatures_k"]
        rows = sweep(lengths, temperatures, base)
        if not rows:
            raise ValueError("at least one length and one temperature are needed")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot use {args.input}: {error}")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "leakage_sweep.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(rows[0])
        writer.writerows([f"{v:.6g}" if isinstance(v, float) else v for v in row.values()] for row in rows)
    swings = {f"{length:g}": swing_mv_per_decade(replace(base, channel_length_nm=float(length), temperature_k=300.0)) for length in lengths}
    summary = {"status": "illustrative physics model, not fitted to a device", "rows": len(rows),
               "gate_width_um": base.width_um, "natural_length_nm": base.natural_length_nm,
               "lowest_leakage_na_per_um": min(r["leakage_na_per_um"] for r in rows),
               "highest_leakage_na_per_um": max(r["leakage_na_per_um"] for r in rows),
               "swing_at_300_k_mv_per_decade": swings,
               "largest_path": {f"{t:g} K": {f"{r['channel_length_nm']:g} nm": r["largest_path"] for r in rows if r["temperature_k"] == t} for t in temperatures},
               "warning": "not a calibrated device model; see docs/model.md"}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    chosen = sorted({min(temperatures), min(temperatures, key=lambda t: abs(t - 300)), max(temperatures)})
    fig, axes = plt.subplots(1, len(chosen), figsize=(4.6 * len(chosen), 4.8), sharey=True, squeeze=False)
    for ax, temp in zip(axes[0], chosen):
        part = sorted((r for r in rows if r["temperature_k"] == temp), key=lambda r: r["channel_length_nm"])
        x = [r["channel_length_nm"] for r in part]
        for (key, name), color in zip(PATHS.items(), ("#d97706", "#1769aa", "#7a8794")):
            ax.semilogy(x, [1e9 * r[key] / base.width_um for r in part], marker="o", ms=3, color=color, label=name)
        ax.semilogy(x, [r["leakage_na_per_um"] for r in part], "k--", lw=1, label="total")
        ax.set(xlabel="Channel length (nm)", title=f"{temp:g} K")
        ax.grid(True, alpha=.3)
    axes[0][0].set_ylabel("Leakage (nA per µm of gate width)")
    axes[0][-1].legend()
    fig.suptitle("Where an illustrative FinFET leaks while it is off")
    fig.tight_layout()
    fig.savefig(args.output / "leakage_profile.png", dpi=160)
    plt.close(fig)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

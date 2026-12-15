from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import analyze, demo_network, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Lumped PDN impedance screening model (not a field solver).")
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    network = demo_network()
    result = analyze(network)
    with (args.out / "impedance.csv").open("w", newline="") as fp:
        writer = csv.writer(fp)
        writer.writerow(["frequency_hz", "impedance_ohm", "real_ohm", "imag_ohm", *[f"branch_{k}_ohm" for k in result["branch_impedances"]]])
        for i, (f, z) in enumerate(zip(result["frequency_hz"], result["impedance_complex"])):
            writer.writerow([f"{f:.9g}", f"{abs(z):.9g}", f"{z.real:.9g}", f"{z.imag:.9g}", *[f"{abs(b[i]):.9g}" for b in result["branch_impedances"].values()]])
    report = summary(network, result)
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    f, z = result["frequency_hz"], result["impedance_ohm"]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.loglog(f, z, color="#125b9a", lw=1.8, label="Total |Z|")
    if network.target_impedance_ohm is not None:
        ax.axhline(network.target_impedance_ohm, color="#b22222", ls="--", label="Illustrative target")
    for peak in result["peaks"]:
        ax.scatter(peak["frequency_hz"], peak["impedance_ohm"], color="#df6b00", zorder=3)
        ax.annotate(f"{peak['frequency_hz'] / 1e6:.2g} MHz\n{peak['impedance_ohm']:.3g} Ω",
                    (peak["frequency_hz"], peak["impedance_ohm"]), xytext=(5, 8), textcoords="offset points", fontsize=8)
    ax.set(xlabel="Frequency (Hz)", ylabel="Impedance magnitude (Ω)", title="PDN impedance screening — lumped synthetic example")
    ax.grid(True, which="both", alpha=.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(args.out / "impedance.svg")
    plt.close(fig)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

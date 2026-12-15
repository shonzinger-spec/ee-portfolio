#!/usr/bin/env python3
"""Plot fixed-point sweep energy ratios written by equalizer_demo."""

import csv
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: plot_response.py input.csv output.png", file=sys.stderr)
        return 2
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    frequencies = []
    response_db = []
    with input_path.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            input_energy = int(row["input_energy_q30"])
            output_energy = int(row["output_energy_q30"])
            if input_energy <= 0 or output_energy <= 0:
                raise ValueError("sweep energies must be positive")
            frequencies.append(int(row["frequency_hz"]))
            response_db.append(10.0 * math.log10(output_energy / input_energy))
    if len(frequencies) < 3:
        raise ValueError("sweep must contain at least three frequencies")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    axis.semilogx(frequencies, response_db, marker="o", linewidth=1.8)
    axis.axhline(0.0, color="black", linewidth=0.8)
    axis.set_title("Three-band fixed-point equalizer response")
    axis.set_xlabel("Frequency (Hz)")
    axis.set_ylabel("Measured gain (dB)")
    axis.grid(True, which="both", alpha=0.3)
    axis.set_xlim(min(frequencies), max(frequencies))
    figure.savefig(output_path, dpi=160)
    plt.close(figure)
    print(f"points={len(frequencies)} output={output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

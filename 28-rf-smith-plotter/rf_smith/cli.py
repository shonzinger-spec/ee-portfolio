from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .design import describe_sensitivity, match_load, microstrip_impedance, reflection_at
from .plot import plot_match


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate microstrip and synthesize an ideal lumped match")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--plot", required=True, type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    frequency = float(data["frequency_hz"])
    load = complex(*data["load_ohm"])
    source = complex(*data["source_ohm"])
    match = match_load(load, frequency, float(data.get("target_ohm", 50)))
    for solution in match["solutions"]:
        solution["sensitivity"] = describe_sensitivity(solution, match)
    microstrip = microstrip_impedance(float(data["microstrip_width_mm"]) * 1e-3,
                                      float(data["substrate_height_mm"]) * 1e-3,
                                      float(data["epsilon_r"]))
    mismatch = (load - source.conjugate()) / (load + source)
    result = {"frequency_hz": frequency, "source_ohm": [source.real, source.imag],
              "source_reflection_at_load": [mismatch.real, mismatch.imag],
              "microstrip": microstrip, "matching": match}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    sweep = frequency * np.linspace(0.8, 1.2, 201)
    curves = [reflection_at(solution, match, sweep) for solution in match["solutions"]]
    with args.output.with_name("sweep.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["frequency_ghz", *(f"{i + 1}_{s['topology']}" for i, s in enumerate(match["solutions"]))])
        writer.writerows([f"{f / 1e9:.4f}", *(f"{curve[k]:.6f}" for curve in curves)] for k, f in enumerate(sweep))
    plot_match(match, sweep, curves, args.plot)
    print(f"microstrip {microstrip['z0_ohm']:.1f} ohm; {len(match['solutions'])} ideal matches at {frequency / 1e9:g} GHz")
    for solution in match["solutions"]:
        s = solution["sensitivity"]
        print(f"{solution['topology']}: reflection below {s['reflection_limit']:g} from {s['low_edge_hz'] / 1e9:.2f} to "
              f"{s['high_edge_hz'] / 1e9:.2f} GHz; {s['worst_reflection_with_tolerance']:.3f} with parts {s['part_tolerance']:.0%} off")


if __name__ == "__main__":
    main()

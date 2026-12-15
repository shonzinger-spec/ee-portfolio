from __future__ import annotations

import argparse
import json
from pathlib import Path

from .design import match_load, microstrip_impedance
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
    microstrip = microstrip_impedance(float(data["microstrip_width_mm"]) * 1e-3,
                                      float(data["substrate_height_mm"]) * 1e-3,
                                      float(data["epsilon_r"]))
    result = {"frequency_hz": frequency, "source_ohm": [source.real, source.imag],
              "source_reflection_at_load": [((load - source.conjugate()) / (load + source)).real,
                                             ((load - source.conjugate()) / (load + source)).imag],
              "microstrip": microstrip, "matching": match}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    if match["status"] == "feasible":
        plot_match(match, args.plot)
    print(f"{match['status']}: {len(match['solutions'])} ideal matching solutions at {frequency / 1e9:g} GHz")
    if match["status"] != "feasible":
        raise SystemExit(2)


if __name__ == "__main__":
    main()

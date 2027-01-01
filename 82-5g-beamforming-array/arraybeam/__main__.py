from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .model import Config, array_factor_power, element_phases, sample_principal_plane, summarize
from .plots import write_2d, write_3d


def main() -> None:
    parser = argparse.ArgumentParser(description="Idealized phased-array steering demonstration")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--elements", type=int, default=64)
    parser.add_argument("--frequency-ghz", type=float, default=28.0)
    parser.add_argument("--angle-deg", type=float, default=45.0)
    parser.add_argument("--spacing-wavelengths", type=float, default=0.5)
    parser.add_argument("--phase-bits", type=int, default=9)
    parser.add_argument("--step-deg", type=float, default=0.1)
    args = parser.parse_args()
    cfg = Config(elements=args.elements, frequency_hz=args.frequency_ghz * 1e9,
                 steering_angle_deg=args.angle_deg,
                 spacing_wavelengths=args.spacing_wavelengths,
                 phase_bits=args.phase_bits,
                 sweep_step_deg=args.step_deg)
    try:
        cfg.validate()
    except ValueError as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    phases = element_phases(cfg)
    with (args.output / "element_phases.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("element_index", "position_m", "continuous_phase_deg", "quantized_phase_deg", "phase_error_deg", "equivalent_relative_delay_s"))
        for p in phases:
            writer.writerow((p.index, p.position_m, p.continuous_phase_deg, p.quantized_phase_deg, p.phase_error_deg, p.equivalent_relative_delay_s))
    pattern = sample_principal_plane(cfg)
    with (args.output / "principal_plane.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("angle_from_broadside_deg", "normalized_array_factor_power", "normalized_power_db"))
        for angle, power in pattern:
            writer.writerow((angle, power, 10.0 * math.log10(max(power, 1e-12))))
    summary = summarize(cfg)
    summary["phase_convention"] = "excitation phase = -360 * (x/lambda) * sin(steering angle); array axis x, broadside 0 degrees"
    summary["pattern_scope"] = "isotropic elements, uniform amplitude, narrowband phase shifters, ideal free-space array factor"
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    write_2d(args.output / "pattern_2d.svg", cfg)
    write_3d(args.output / "pattern_3d.svg", cfg)
    print(json.dumps(summary, indent=2))
    for warning in summary["warnings"]:
        print(f"WARNING: {warning}")


if __name__ == "__main__":
    main()

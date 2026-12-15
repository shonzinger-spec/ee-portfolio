from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .model import Geometry, evaluate, solve_gap, solve_width
from .plots import write_plots


def main() -> None:
    parser = argparse.ArgumentParser(description="Quasi-static grounded CPW impedance calculator")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--width-mm", type=float, default=0.67)
    parser.add_argument("--gap-mm", type=float, default=0.20)
    parser.add_argument("--substrate-mm", type=float, default=0.50)
    parser.add_argument("--er", type=float, default=4.2)
    parser.add_argument("--copper-um", type=float, default=35.0)
    parser.add_argument("--ground-width-mm", type=float, default=5.0)
    parser.add_argument("--target-ohm", type=float, default=50.0)
    args = parser.parse_args()
    if not args.output.exists():
        args.output.mkdir(parents=True)
    os.environ.setdefault("MPLCONFIGDIR", str(args.output / ".mplconfig"))
    geometry = Geometry(args.width_mm, args.gap_mm, args.substrate_mm, args.er,
                        args.copper_um/1000.0, args.ground_width_mm)
    geometry.validate()
    report = evaluate(geometry)
    width_solution = solve_width(args.target_ohm, geometry)
    gap_solution = solve_gap(args.target_ohm, geometry)
    write_plots(args.output, geometry, args.target_ohm)
    summary = {
        "geometry": geometry.__dict__,
        "nominal_result": report.__dict__,
        "target_impedance_ohm": args.target_ohm,
        "width_mm_for_target_with_other_geometry_fixed": width_solution,
        "gap_mm_for_target_with_other_geometry_fixed": gap_solution,
        "width_solution_result_ohm": evaluate(Geometry(width_solution, geometry.gap_mm,
            geometry.substrate_height_mm, geometry.relative_permittivity,
            geometry.copper_thickness_mm, geometry.coplanar_ground_width_mm)).characteristic_impedance_ohm,
        "gap_solution_result_ohm": evaluate(Geometry(geometry.width_mm, gap_solution,
            geometry.substrate_height_mm, geometry.relative_permittivity,
            geometry.copper_thickness_mm, geometry.coplanar_ground_width_mm)).characteristic_impedance_ohm,
        "model_scope": "quasi-static conformal-map GCPW with finite coplanar ground and first-order slot sidewall correction",
        "limitations": ["wide-ground approximation", "top and bottom grounds assumed stitched equipotential", "no frequency dispersion or loss", "no solder mask, etch, roughness, via inductance, or full-wave field solution"],
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

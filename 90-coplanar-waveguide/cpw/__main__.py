from __future__ import annotations

import argparse
import json
import os
from dataclasses import replace
from pathlib import Path

from .field import field_solution
from .model import Geometry, Tolerances, evaluate, impedance_range, solve_gap, solve_width
from .plots import write_plots


FORMULA_LIMIT_PERCENT = 4.0


def size_by_field(solve, name: str, target_ohm: float, geometry: Geometry) -> float | None:
    """Size that gives the target in the field solution: correct the formula's target until they agree."""
    aim = target_ohm
    try:
        for _ in range(4):
            size = solve(aim, geometry)
            aim *= target_ohm / field_solution(replace(geometry, **{f"{name}_mm": size}))[0]
        return solve(aim, geometry)
    except ValueError:
        return None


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
    parser.add_argument("--etch-um", type=float, default=25.0, help="the trace may come out this much wider or narrower, and each gap the opposite")
    parser.add_argument("--er-tolerance", type=float, default=0.2)
    parser.add_argument("--height-tolerance-percent", type=float, default=10.0)
    args = parser.parse_args()
    os.environ.setdefault("MPLCONFIGDIR", str(args.output / ".mplconfig"))
    geometry = Geometry(args.width_mm, args.gap_mm, args.substrate_mm, args.er,
                        args.copper_um/1000.0, args.ground_width_mm)
    warnings = []
    sizes = {}
    try:
        report = evaluate(geometry)
        lowest, highest = impedance_range(geometry, Tolerances(args.etch_um/1000.0, args.er_tolerance, args.height_tolerance_percent/100.0))
        if not (args.target_ohm > 0 and args.target_ohm < float("inf")):
            raise ValueError("target impedance must be finite and positive")
    except ValueError as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, solve in (("width", solve_width), ("gap", solve_gap)):
        try:
            sizes[name] = solve(args.target_ohm, geometry)
        except ValueError as error:
            sizes[name] = None
            warnings.append(str(error))
    field_z0, field_er = field_solution(geometry)
    difference = 100.0 * (report.characteristic_impedance_ohm / field_z0 - 1.0)
    if abs(difference) > FORMULA_LIMIT_PERCENT:
        warnings.append(f"the formula is {abs(difference):.1f}% {'high' if difference > 0 else 'low'} for this shape; use the field solution")
    write_plots(args.output, geometry, args.target_ohm)
    summary = {
        "geometry": geometry.__dict__,
        "nominal_result": report.__dict__,
        "target_impedance_ohm": args.target_ohm,
        "width_mm_for_target_with_other_geometry_fixed": sizes["width"],
        "gap_mm_for_target_with_other_geometry_fixed": sizes["gap"],
        "field_solution": {"characteristic_impedance_ohm": field_z0, "effective_permittivity": field_er,
                           "formula_difference_percent": difference,
                           "width_mm_for_target": size_by_field(solve_width, "width", args.target_ohm, geometry),
                           "gap_mm_for_target": size_by_field(solve_gap, "gap", args.target_ohm, geometry)},
        "manufacturing_range_ohm": {"lowest": lowest, "highest": highest, "etch_um": args.etch_um,
                                    "relative_permittivity": args.er_tolerance, "height_percent": args.height_tolerance_percent},
        "warnings": warnings,
        "model_scope": "quasi-static conformal-map GCPW with finite coplanar ground and first-order slot sidewall correction",
        "limitations": ["wide-ground approximation", "top and bottom grounds assumed stitched equipotential", "no frequency dispersion or loss", "no solder mask, etch, roughness, via inductance, or full-wave field solution"],
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    for warning in warnings:
        print(f"WARNING: {warning}")


if __name__ == "__main__":
    main()

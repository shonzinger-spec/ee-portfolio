"""Run the Lorenz system freely, then with feedback, and try the feedback under less than ideal conditions."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .model import load_scenario, robustness, simulate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output/demo")
    args = parser.parse_args()
    try:
        name, cfg = load_scenario(args.scenario)
        result = simulate(cfg)
        study = robustness(cfg)
    except (OSError, ValueError, KeyError, TypeError, FloatingPointError) as error:
        parser.error(str(error))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "trajectory.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["time_s", "x", "y", "z", "V_half_norm_squared", "control_input", "controlled", "Vdot"])
        writer.writerows([*row[:6], int(row[6]), row[7]] for row in result["trace"])
    with (out / "robustness.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, study[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: f"{v:.4g}" if isinstance(v, float) else "never" if v is None else v for k, v in row.items()} for row in study)
    summary = {"scenario": name, "lorenz_parameters": {"sigma": cfg.sigma, "rho": cfg.rho, "beta": cfg.beta},
               "control_gain": cfg.damping_gain, "control_start_s": cfg.control_start_s, "sample_time_s": cfg.dt_s, **result["summary"],
               "robustness": study,
               "claim_boundary": "The proof needs exact, continuous and unlimited feedback and the exact equations. Everything else is simulation."}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

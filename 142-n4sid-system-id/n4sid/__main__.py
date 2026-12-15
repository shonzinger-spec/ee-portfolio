"""Estimate a discrete MIMO state-space model from CSV logs or a demo."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .model import (Config, identify_n4sid, load_scenario, read_csv_log,
                    synthetic_plant, synthetic_inputs, simulate)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", help="JSON synthetic plant scenario")
    parser.add_argument("--csv", help="headered input/output CSV log")
    parser.add_argument("--inputs", help="comma-separated input column names")
    parser.add_argument("--outputs", help="comma-separated output column names")
    parser.add_argument("--order", type=int, default=2)
    parser.add_argument("--block-rows", type=int, default=12)
    parser.add_argument("--sample-time", type=float, default=.01)
    parser.add_argument("--output", default="output/identified")
    args = parser.parse_args()

    reference = None
    if args.scenario:
        name, reference, u, y, cfg = load_scenario(args.scenario)
        source = "deterministic synthetic plant"
    elif args.csv:
        if not args.inputs or not args.outputs:
            parser.error("--csv requires --inputs and --outputs")
        u, y = read_csv_log(args.csv, _columns(args.inputs), _columns(args.outputs))
        cfg = Config(args.order, args.block_rows, args.sample_time)
        name, source = Path(args.csv).name, "user-supplied CSV log"
    else:
        parser.error("provide either --scenario or --csv")

    r = identify_n4sid(u, y, cfg)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    _write_input_log(out / "input_output_log.csv", u, y)
    model = {key: np.asarray(r[key]).tolist() for key in ("A", "B", "C", "D", "Q", "S", "R")}
    model.update({"order": r["order"], "sample_time_s": r["sample_time_s"],
                  "input_count": r["input_count"], "output_count": r["output_count"]})
    (out / "identified_model.json").write_text(json.dumps(model, indent=2) + "\n")
    with (out / "singular_values.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["index", "singular_value", "relative_to_largest"])
        largest = max(float(r["singular_values"][0]), 1e-300)
        writer.writerows([[i, f"{v:.12g}", f"{v/largest:.12g}"]
                          for i, v in enumerate(r["singular_values"], 1)])
    summary = {
        "scenario": name,
        "source": source,
        "samples": int(len(u)),
        "input_channels": int(u.shape[1]),
        "output_channels": int(y.shape[1]),
        "order": r["order"],
        "block_rows": r["block_rows"],
        "projection_columns": r["projection_column_count"],
        "singular_values_first_12": np.asarray(r["singular_values"][:12]).tolist(),
        "identified_spectral_radius": r["spectral_radius"],
        "identified_training_state_output_rmse": r["output_rmse"],
        "identified_training_rmse_by_output": np.asarray(r["output_rmse_by_channel"]).tolist(),
    }
    if reference is not None:
        errors = _markov_errors(reference, model, horizon=16)
        summary["synthetic_reference_markov_relative_rmse"] = errors
        summary["reference_is_synthetic_only"] = True
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def _columns(text: str) -> list[str]:
    result = [part.strip() for part in text.split(",") if part.strip()]
    if not result:
        raise ValueError("column list cannot be empty")
    return result


def _write_input_log(path: Path, u: np.ndarray, y: np.ndarray) -> None:
    names = [*[f"u{i+1}" for i in range(u.shape[1])], *[f"y{i+1}" for i in range(y.shape[1])]]
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(names)
        writer.writerows(np.column_stack((u, y)))


def _markov_errors(reference, model: dict, horizon: int) -> dict[str, float]:
    A, B, C, D = (np.asarray(model[k], dtype=float) for k in ("A", "B", "C", "D"))
    true = [reference.D]
    fitted = [D]
    ap, at = np.eye(A.shape[0]), np.eye(reference.A.shape[0])
    for _ in range(1, horizon):
        fitted.append(C @ ap @ B)
        true.append(reference.C @ at @ reference.B)
        ap, at = ap @ A, at @ reference.A
    numerator = sum(float(np.sum((a-b)**2)) for a,b in zip(fitted,true))
    denominator = sum(float(np.sum(a*a)) for a in true)
    return {"horizon": horizon, "relative_rmse": float(np.sqrt(numerator/max(denominator,1e-30)))}


if __name__ == "__main__":
    main()

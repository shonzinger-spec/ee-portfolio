"""Estimate a discrete MIMO state-space model from CSV logs or a demo."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .model import Config, identify_and_check, load_scenario, read_csv_log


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
    parser.add_argument("--learn", type=float, default=.7, help="share of the log to learn from; the rest is for testing")
    args = parser.parse_args()
    if not args.scenario and not args.csv:
        parser.error("provide either --scenario or --csv")
    if args.csv and not (args.inputs and args.outputs):
        parser.error("--csv requires --inputs and --outputs")
    try:
        _run(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


def _run(args: argparse.Namespace) -> None:

    reference = None
    if args.scenario:
        name, reference, u, y, cfg = load_scenario(args.scenario)
        source = "deterministic synthetic plant"
    else:
        u, y = read_csv_log(args.csv, _columns(args.inputs), _columns(args.outputs))
        cfg = Config(args.order, args.block_rows, args.sample_time)
        name, source = Path(args.csv).name, "user-supplied CSV log"

    r = identify_and_check(u, y, cfg, args.learn)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    _write_input_log(out / "input_output_log.csv", u, y)
    _write_test(out / "test_prediction.csv", y, r, cfg.sample_time_s)
    model = {key: np.asarray(r[key]).tolist() for key in ("A", "B", "C", "D", "input_mean", "output_mean", "Q", "S", "R")}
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
        "suggested_order": r["suggested_order"],
        "singular_values_first_12": np.asarray(r["singular_values"][:12]).tolist(),
        "identified_spectral_radius": r["spectral_radius"],
        "learned_samples": r["learned_samples"],
        "test_samples": r["test_samples"],
        "test_fit_percent_by_output": r["test_fit_percent"].tolist(),
        "test_rmse_by_output": r["test_rmse_by_channel"].tolist(),
        "one_step_rmse_by_output": r["one_step_rmse_by_channel"].tolist(),
    }
    warnings = []
    if r["suggested_order"] != r["order"]:
        warnings.append(f"the singular values suggest order {r['suggested_order']}, not {r['order']}")
    if r["spectral_radius"] >= 1:
        warnings.append("the model is unstable")
    if min(r["test_fit_percent"]) < 50:
        warnings.append("the model explains little of the data it has not seen")
    summary["warnings"] = warnings
    if reference is not None:
        errors = _markov_errors(reference, model, horizon=16)
        summary["synthetic_reference_markov_relative_rmse"] = errors
        summary["reference_is_synthetic_only"] = True
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def _write_test(path: Path, y: np.ndarray, r: dict, sample_time: float) -> None:
    first = r["learned_samples"]
    names = [f"{kind}_y{i+1}" for kind in ("measured", "predicted") for i in range(y.shape[1])]
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["time_s", *names])
        for k, row in enumerate(np.column_stack((y[first:], r["test_predicted"])), first):
            writer.writerow([f"{k*sample_time:.6g}", *(f"{v:.7g}" for v in row)])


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

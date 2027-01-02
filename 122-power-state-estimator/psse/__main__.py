import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Branch, ConvergenceError, Grid, Measurement, robust_estimate

THRESHOLD = 3.0


def readings(grid: Grid, cfg: dict, truth: np.ndarray) -> list[Measurement]:
    """Simulated meters: the true value, random error, and one large error."""
    rng, bad = np.random.default_rng(cfg.get("seed", 0)), cfg.get("bad_data", {})
    if bad and bad["name"] not in [s["name"] for s in cfg["measurements"]]:
        raise ValueError("bad_data names an unknown measurement")
    result = []
    for spec in cfg["measurements"]:
        place = {k: spec.get(k) for k in ("bus", "f", "t", "branch")}
        m = Measurement(spec["kind"], 0.0, spec["sigma"]**2, source=spec["source"], name=spec["name"], **place)
        grid.check(m)
        value = grid.predict(truth, m) + rng.normal(0, spec["sigma"]) + (bad["offset"] if bad and m.name == bad["name"] else 0)
        result.append(Measurement(m.kind, value, m.variance, source=m.source, name=m.name, **place))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Mixed SCADA/PMU AC WLS state estimator")
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent / "examples/grid.json")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        cfg = json.loads(args.input.read_text())
        true_vm, true_va = np.array(cfg["true_vm"], float), np.array(cfg["true_va_deg"], float)
        if len(true_vm) != len(true_va):
            raise ValueError("true_vm and true_va_deg must have the same length")
        grid = Grid(len(true_vm), [Branch(**b) for b in cfg["branches"]], cfg.get("reference", 0))
        if true_va[grid.reference]:
            raise ValueError("the reference bus must have angle zero")
        meters = readings(grid, cfg, grid.pack(true_vm, np.deg2rad(true_va)))
        result = robust_estimate(grid, meters, THRESHOLD)
    except (OSError, ValueError, KeyError, TypeError, ConvergenceError) as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    used, angle = result.measurements, np.rad2deg(result.angle_rad)
    spread = np.sqrt(np.diag(result.covariance))
    summary = {
        "measurement_count": len(meters), "used_measurements": len(used), "rejected_measurements": result.rejected,
        "unsettled_suspects": result.suspects, "unchecked_measurements": result.unchecked,
        "iterations": result.iterations, "max_normalized_residual": float(np.max(result.normalized_residual)),
        "voltage_pu": result.voltage.tolist(), "angle_deg": angle.tolist(),
        "largest_expected_voltage_error_pu": float(np.max(spread[grid.n - 1:])),
        "largest_expected_angle_error_deg": float(np.rad2deg(np.max(spread[:grid.n - 1]))),
        "max_abs_voltage_error_pu": float(np.max(np.abs(result.voltage - true_vm))),
        "max_abs_angle_error_deg": float(np.max(np.abs(angle - true_va))),
        "measurement_sources": {s: sum(m.source == s for m in used) for s in ("SCADA", "PMU")}}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (args.output / "residuals.csv").write_text("name,source,kind,residual,normalized_residual\n" + "".join(
        f"{m.name},{m.source},{m.kind},{r:.9g},{n:.6g}\n" for m, r, n in zip(used, result.residual, result.normalized_residual)))
    fig, axs = plt.subplots(2, 1, figsize=(8, 7))
    bus = np.arange(grid.n)
    axs[0].plot(bus, true_vm, "o-", label="true")
    axs[0].errorbar(bus, result.voltage, 2 * spread[grid.n - 1:], fmt="s--", capsize=4, label="estimated, with two standard errors")
    axs[0].set(xlabel="Bus", ylabel="Voltage (pu)", title="State estimate", xticks=bus)
    axs[1].bar([m.name for m in used], result.normalized_residual)
    axs[1].axhline(THRESHOLD, color="r", ls="--", label="limit for a bad reading")
    axs[1].tick_params(axis="x", rotation=70)
    axs[1].set(ylabel="Normalized residual", title="After removing " + (", ".join(result.rejected) or "nothing"))
    for ax in axs:
        ax.legend()
        ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(args.output / "estimate.png", dpi=150)
    plt.close(fig)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

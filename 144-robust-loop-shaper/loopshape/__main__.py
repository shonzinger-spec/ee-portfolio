"""Design a controller for an uncertain flexible actuator and export its evaluation."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import (check_random_plants, controller_frequency, design_controller, load_scenario, plant_frequency, settling_time,
                    step_response, weights)


def write_csv(path: Path, header: list[str], rows) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows([f"{v:.7g}" if isinstance(v, float) else v for v in row] for row in rows)


def plot(path: Path, title: str, w, sizes, limits, t, responses) -> None:
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.4))
    db = lambda x: 20 * np.log10(x)
    axs[0].semilogx(w, db(sizes["loop"]), color="0.5", lw=1, label="open loop, nominal")
    for name, label, color in (("sensitivity", "error, worst plant", "C0"), ("complementary", "output, worst plant", "C1")):
        axs[0].semilogx(w, db(sizes[name]), color=color, label=label)
        axs[0].semilogx(w, -db(limits[name]), color=color, ls="--", lw=1, label="its limit")
    axs[0].set(ylim=(-80, 25), xlabel="Frequency (rad/s)", ylabel="Size (dB)", title="Response over frequency")
    for name, y in responses.items():
        axs[1].plot(t, y, lw=2 if name == "nominal" else .6, color="C0" if name == "nominal" else "0.6", zorder=2 if name == "nominal" else 1)
    axs[1].set(xlabel="Time (s)", ylabel="Position", title="Step response: nominal (blue) and all corner plants")
    for ax in axs:
        ax.grid(alpha=.3)
    axs[0].legend(fontsize=8)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output/design")
    args = parser.parse_args()
    try:
        name, base, cfg = load_scenario(args.scenario)
        design = design_controller(base, cfg)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    controller, cases, metrics = design["controller"], design["cases"], design["metrics"]
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    duration = 15 / cfg.target_bandwidth_rad_s
    stable = all(m["stable"] for m in metrics)
    responses = {c.name: step_response(c, controller, duration)[1] for c in (cases if stable else cases[:1])}
    t = np.linspace(0, duration, len(responses["nominal"]))
    settling = {k: settling_time(t, y) for k, y in responses.items()}
    slowest = None if None in settling.values() else max(settling.values())
    summary = {
        "scenario": name, "controller_family": "K (s+z) / (s (s+p))", "controller": asdict(controller),
        "uncertainty_cases": len(cases), "constraints_met": design["constraints_met"], "missed_requirements": design["missed"],
        "weights_met": design["weights_met"], "worst_over_corner_plants": design["worst"],
        "random_plants": check_random_plants(base, controller, cfg),
        "parameters_at_search_limit": design["at_search_limit"],
        "optimizer_success": design["optimizer_success"], "optimizer_message": design["optimizer_message"],
        "nominal_step_final_value": float(responses["nominal"][-1]), "nominal_step_peak_value": float(responses["nominal"].max()),
        "nominal_step_2pct_settling_time_s": settling["nominal"], "slowest_2pct_settling_time_s": slowest,
        "highest_step_peak_value": float(max(y.max() for y in responses.values())),
        "claim_boundary": "Sampled frequencies and sampled plants only; not formal H-infinity synthesis or a robust-stability proof."}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    columns = [k for k in metrics[0] if k != "closed_loop_poles"]
    write_csv(out / "robust_cases.csv", [*columns, "max_pole_real_part"],
              ([*(m[k] for k in columns), float(np.max(m["closed_loop_poles"].real))] for m in metrics))
    w = np.unique(np.concatenate([np.geomspace(cfg.frequency_min_rad_s, cfg.frequency_max_rad_s, 600),
                                  np.linspace(.85, 1.15, 200) * base["mode1_rad_s"], np.linspace(.85, 1.15, 200) * base["mode2_rad_s"]]))
    s = 1j * w
    loops = np.array([plant_frequency(c, s) for c in cases]) * controller_frequency(controller, s)
    sizes = {"loop": np.abs(loops[0]), "sensitivity": np.abs(1 / (1 + loops)).max(0), "complementary": np.abs(loops / (1 + loops)).max(0)}
    ws, wt, _ = weights(cfg, s)
    write_csv(out / "frequency_response.csv", ["frequency_rad_s", "nominal_loop_magnitude_db", "nominal_loop_phase_deg",
                                               "worst_sensitivity_magnitude", "worst_complementary_magnitude"],
              zip(w.tolist(), (20 * np.log10(sizes["loop"])).tolist(), np.degrees(np.unwrap(np.angle(loops[0]))).tolist(),
                  sizes["sensitivity"].tolist(), sizes["complementary"].tolist()))
    everything = np.array(list(responses.values()))
    write_csv(out / "nominal_step.csv", ["time_s", "output", "lowest_of_corner_plants", "highest_of_corner_plants"],
              zip(t.tolist(), responses["nominal"].tolist(), everything.min(0).tolist(), everything.max(0).tolist()))
    plot(out / "overview.png", name, w, sizes, {"sensitivity": ws, "complementary": wt}, t, responses)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

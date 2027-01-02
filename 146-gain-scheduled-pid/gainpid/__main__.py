"""Compare the scheduled pump controller with controllers that keep one set of gains."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import TRACE, command_jitter, load_scenario, simulate, tune


def plot(path: Path, title: str, runs: dict) -> None:
    fig, axs = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True)
    for (name, run), color in zip(runs.items(), ("C0", "0.45", "C2", "C1")):
        trace = run["trace"]
        style = {"color": color, "lw": 2 if name == "scheduled" else 1, "zorder": 3 if name == "scheduled" else 2}
        axs[0].plot(trace[:, 0], trace[:, 2], label=name.replace("_", " "), **style)
        axs[1].plot(trace[:, 0], trace[:, 2] - trace[:, 1], **style)
    axs[0].plot(trace[:, 0], trace[:, 1], "k--", lw=1, label="requested")
    axs[0].set(ylabel="Flow", title=title)
    axs[1].axhspan(-.02, .02, color="0.85", zorder=0)
    axs[1].set(ylabel="Flow minus request", xlabel="Time (s)", ylim=(-.15, .15))
    axs[0].legend(fontsize=8, ncol=2)
    for ax in axs:
        ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def write_csv(path: Path, header, rows) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output/demo")
    args = parser.parse_args()
    try:
        name, cfg, segments, disturbances = load_scenario(args.scenario)
        places = {"fixed_mid_flow": (cfg.reference_min + cfg.reference_max) / 2, "fixed_low_flow": cfg.reference_min, "fixed_high_flow": cfg.reference_max}
        gains = {"scheduled": None, **{key: tune(flow, cfg) for key, flow in places.items()}}
        runs = {key: simulate(cfg, segments, disturbances, g) for key, g in gains.items()}
        jitter = {key: command_jitter(cfg, segments, g) for key, g in gains.items()}
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "scheduled_trace.csv", TRACE, runs["scheduled"]["trace"])
    write_csv(out / "fixed_trace.csv", TRACE, runs["fixed_mid_flow"]["trace"])
    s = runs["scheduled"]["schedule"]
    write_csv(out / "gain_schedule.csv", ["reference", "kp", "ki", "kd"], [[f"{v:.8g}" for v in row] for row in zip(s.reference, s.kp, s.ki, s.kd)])
    write_csv(out / "steps.csv", ["controller", *runs["scheduled"]["steps"][0]],
              [[key, *(f"{v:.5g}" if isinstance(v, float) else v for v in step.values())] for key, run in runs.items() for step in run["steps"]])
    summary = {"scenario": name, "units": "all variables normalized; no physical pump units", "controllers": {}}
    for key, run in runs.items():
        times = [step["settling_time_s"] for step in run["steps"]]
        summary["controllers"][key] = {**run["metrics"], "changes_settled": sum(t is not None for t in times), "changes": len(times),
                                       "slowest_settling_time_s": None if None in times else max(times),
                                       "largest_overshoot": max(step["overshoot"] for step in run["steps"]),
                                       "command_noise_per_sensor_noise_at_low_flow": jitter[key]}
    summary["claim_boundary"] = "Synthetic reduced-order plant and normalized values only; no hardware, safety, or industrial performance validation."
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    plot(out / "overview.png", name, runs)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

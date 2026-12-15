from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from .planner import JointMove, plan_synchronized


def load_moves(path: Path) -> list[JointMove]:
    payload = json.loads(path.read_text())
    if not isinstance(payload, dict) or not isinstance(payload.get("joints"), list):
        raise ValueError("input JSON must contain a joints array")
    moves = [JointMove(**item) for item in payload["joints"]]
    names = [move.name for move in moves]
    if len(names) != len(set(names)):
        raise ValueError("joint names must be unique")
    return moves


def write_outputs(moves: list[JointMove], output: Path, sample_period_s: float) -> dict:
    if not np.isfinite(sample_period_s) or sample_period_s <= 0:
        raise ValueError("sample period must be finite and positive")
    output.mkdir(parents=True, exist_ok=True)
    plans, duration = plan_synchronized(moves)
    times = np.arange(0.0, duration, sample_period_s)
    times = np.unique(np.append(times, duration))
    states = {plan.move.name: plan.sample(times) for plan in plans}
    csv_path = output/"trajectory.csv"
    with csv_path.open("w", newline="") as f:
        writer = csv.writer(f)
        header = ["time_s"]
        for plan in plans:
            header.extend([f"{plan.move.name}_position", f"{plan.move.name}_velocity",
                           f"{plan.move.name}_acceleration", f"{plan.move.name}_jerk"])
        writer.writerow(header)
        for index, time_s in enumerate(times):
            row = [f"{time_s:.12g}"]
            for plan in plans:
                row.extend(f"{values[index]:.12g}" for values in states[plan.move.name])
            writer.writerow(row)
    joint_summaries = []
    for plan in plans:
        pos, vel, acc, jerk = states[plan.move.name]
        joint_summaries.append({
            "name": plan.move.name,
            "start_position": plan.move.start_position,
            "target_position": plan.move.target_position,
            "duration_s": plan.duration_s,
            "time_scale_factor": plan.time_scale,
            "max_abs_velocity_sampled": float(np.max(np.abs(vel))),
            "max_abs_acceleration_sampled": float(np.max(np.abs(acc))),
            "max_abs_jerk_sampled": float(np.max(np.abs(jerk))),
            "max_velocity_limit": plan.move.max_velocity,
            "max_acceleration_limit": plan.move.max_acceleration,
            "max_jerk_limit": plan.move.max_jerk,
            "final_position_error": float(pos[-1]-plan.move.target_position),
            "boundary_assumption": "zero initial/final velocity and acceleration",
        })
    summary = {"model": "independent rest-to-rest joint profiles, time-stretched to a shared duration",
               "duration_s": duration, "sample_period_s": sample_period_s,
               "sample_count": len(times), "joints": joint_summaries,
               "limitations": ["constant jerk within each of seven phases; jerk steps at phase boundaries",
                   "rest-to-rest only; nonzero boundary velocity/acceleration is not supported",
                   "per-joint independent limits and synchronization; no torque, collision, coupling, or controller model",
                   "synthetic kinematic plan; no robot hardware validation"]}
    (output/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(4, 1, figsize=(10, 10), sharex=True)
    for plan in plans:
        for ax, state, label in zip(axes, states[plan.move.name],
                                    ("Position", "Velocity", "Acceleration", "Jerk")):
            ax.plot(times, state, label=plan.move.name)
            ax.set_ylabel(label)
            ax.grid(alpha=.25)
    axes[0].legend()
    axes[-1].set_xlabel("Time (s)")
    fig.suptitle("Synchronized 7-segment jerk-limited joint profiles (simulation)")
    fig.tight_layout()
    fig.savefig(output/"trajectory.png", dpi=150)
    plt.close(fig)
    return summary

"""Run one switching surge case, or compare closing angles, and export the results."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import closing_study, load_scenario, simulate


def write_case(out: Path, r: dict) -> dict:
    columns = {"time_s": r["time_s"], "breaker_closed": r["breaker_closed"][:, 0].astype(int),
               "source_emf_a_kv": r["source_emf_kv"][:, 0], "source_current_a_ka": r["source_current_ka"][:, 0]}
    for i, phase in enumerate("abc"):
        columns[f"remote_v_{phase}_kv"] = r["load_voltage_kv"][:, i]
    for i, pair in enumerate(("ab", "bc", "ca")):
        columns[f"remote_v_{pair}_kv"] = r["phase_to_phase_voltage_kv"][:, i]
    for i, phase in enumerate("abc"):
        columns[f"remote_i_{phase}_ka"] = r["load_current_ka"][:, i]
    with (out / "wave_trace.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows([f"{v:.8g}" for v in row] for row in zip(*columns.values()))
    fig, ax = plt.subplots(figsize=(9, 4.2))
    t, unit = 1000 * r["time_s"], r["normal_peak_phase_to_ground_kv"]
    ax.plot(t, r["source_emf_kv"][:, 0], color="0.6", label="source, phase A")
    for i, phase in enumerate("ABC"):
        ax.plot(t, r["load_voltage_kv"][:, i], lw=1.8 if not i else .9, alpha=1 if not i else .6, label=f"far end, phase {phase}")
    for y in (unit, -unit):
        ax.axhline(y, color="0.4", ls="--", lw=.8)
    ax.set(xlabel="Time (ms)", ylabel="Voltage to ground (kV)", title=f"{r['scenario']}: highest {r['peak_per_unit']:.2f} times normal")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(out / "surge_plot.png", dpi=140)
    plt.close(fig)
    summary = {k: v for k, v in r.items() if not isinstance(v, np.ndarray)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def write_study(out: Path, rows: list[dict]) -> dict:
    with (out / "closing_angles.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: f"{v:.5g}" for k, v in row.items()} for row in rows)
    fig, ax = plt.subplots(figsize=(9, 4.2))
    angle = [row["closing_angle_deg"] for row in rows]
    for name in ("phase_a", "phase_b", "phase_c"):
        ax.plot(angle, [row[name] for row in rows], lw=1, alpha=.7, label=name.replace("_", " ").replace(" a", " A").replace(" b", " B").replace(" c", " C"))
    for name, label in (("highest", "highest of the three"), ("highest_with_insertion_resistor", "highest, with insertion resistor"),
                        ("highest_closing_phases_in_turn", "highest, closing phases in turn")):
        ax.plot(angle, [row[name] for row in rows], lw=2.2, ls="--" if name == "highest" else "-", label=label)
    ax.set(xlabel="Angle of phase A when the breaker closes (degrees)", ylabel="Peak at the far end (times normal)", ylim=(0.9, 2.05))
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(out / "closing_angles.png", dpi=140)
    plt.close(fig)
    return {name: {"lowest": min(r[name] for r in rows), "highest": max(r[name] for r in rows)} for name in rows[0] if name != "closing_angle_deg"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", default="output")
    parser.add_argument("--study", action="store_true", help="compare all closing angles and two ways to limit the surge")
    args = parser.parse_args()
    try:
        scenario = load_scenario(args.scenario)
        result = closing_study(scenario) if args.study else simulate(scenario)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps(write_study(out, result) if args.study else write_case(out, result), indent=2))


if __name__ == "__main__":
    main()

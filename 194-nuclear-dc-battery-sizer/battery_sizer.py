"""Educational IEEE 485-inspired duty-cycle sizing and DC-bus screen."""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class LoadStep:
    time_s: float
    delta_current_a: float
    label: str


@dataclass(frozen=True)
class BatteryConfig:
    bus_nominal_v: float = 125.0
    cell_count: int = 60
    cell_full_voltage_v: float = 2.13
    cell_min_voltage_v: float = 1.75
    discharge_duration_h: float = 8.0
    aging_factor: float = 1.25
    temperature_factor: float = 1.10
    design_margin_factor: float = 1.10
    peukert_exponent: float = 1.20
    # Highest current per rated (8 h) ampere-hour, for any duration down to an instant.
    # Peukert's law alone would allow about 21 A/Ah for one minute.
    max_rate_a_per_ah: float = 1.2
    # Resistances of a cell of the reference capacity. A larger cell has proportionally less.
    resistance_reference_ah: float = 250.0
    cell_resistance_ohm: float = 0.0004
    cell_polarization_resistance_ohm: float = 0.0002
    cold_resistance_factor: float = 1.30
    cable_resistance_ohm: float = 0.010
    polarization_tau_s: float = 12.0
    bus_capacitance_f: float = 3.0
    simulation_step_s: float = 1.0
    initial_soc: float = 1.0
    candidate_capacity_ah: tuple[float, ...] = (100, 150, 200, 250, 300, 350, 400, 450, 500, 600, 800, 1000, 1200)


def default_duty() -> tuple[LoadStep, ...]:
    h = 3600.0
    return (
        LoadStep(0.0, 25.0, "initial continuous DC load"),
        LoadStep(0.5 * h, 10.0, "valves and instrumentation online"),
        LoadStep(1.0 * h, -17.0, "startup loads shed"),
        LoadStep(1.25 * h, 45.0, "momentary valve-bank operation begins"),
        LoadStep(1.25 * h + 120.0, -45.0, "momentary valve-bank operation ends"),
        LoadStep(3.0 * h, 30.0, "breaker trip-coil sequence begins"),
        LoadStep(3.0 * h + 60.0, -30.0, "breaker trip-coil sequence ends"),
        LoadStep(4.0 * h, -4.0, "nonessential instrumentation shed"),
    )


def validate(config: BatteryConfig, steps: tuple[LoadStep, ...]) -> None:
    scalars = (
        "bus_nominal_v", "cell_full_voltage_v", "cell_min_voltage_v", "discharge_duration_h",
        "aging_factor", "temperature_factor", "design_margin_factor", "peukert_exponent",
        "max_rate_a_per_ah", "resistance_reference_ah", "cell_resistance_ohm", "cell_polarization_resistance_ohm",
        "cold_resistance_factor", "cable_resistance_ohm", "polarization_tau_s", "bus_capacitance_f",
        "simulation_step_s", "initial_soc",
    )
    if any(not math.isfinite(getattr(config, key)) for key in scalars):
        raise ValueError("all battery model parameters must be finite")
    if isinstance(config.cell_count, bool) or not isinstance(config.cell_count, int):
        raise ValueError("cell_count must be an integer")
    if config.bus_nominal_v <= 0 or config.cell_count < 1:
        raise ValueError("bus voltage and cell count must be positive")
    for name in ("aging_factor", "temperature_factor", "design_margin_factor", "peukert_exponent", "cold_resistance_factor"):
        if getattr(config, name) < 1:
            raise ValueError(f"{name} must be at least one; it may not reduce the requirement")
    if not 0 < config.cell_min_voltage_v < config.cell_full_voltage_v:
        raise ValueError("cell voltage limits are invalid")
    for name in ("max_rate_a_per_ah", "resistance_reference_ah", "polarization_tau_s", "bus_capacitance_f", "simulation_step_s"):
        if getattr(config, name) <= 0:
            raise ValueError(f"{name} must be positive")
    if config.discharge_duration_h <= 0:
        raise ValueError("discharge duration must be positive")
    if not 0 < config.initial_soc <= 1:
        raise ValueError("initial_soc must be in (0,1]")
    if config.cell_resistance_ohm < 0 or config.cell_polarization_resistance_ohm < 0 or config.cable_resistance_ohm < 0:
        raise ValueError("resistances must be nonnegative")
    if not config.candidate_capacity_ah or any(x <= 0 or not math.isfinite(x) for x in config.candidate_capacity_ah):
        raise ValueError("candidate capacities must be finite and positive")
    if tuple(sorted(config.candidate_capacity_ah)) != config.candidate_capacity_ah:
        raise ValueError("candidate capacities must be sorted ascending")
    if not steps or steps[0].time_s != 0:
        raise ValueError("duty cycle must start with a load step at t=0")
    previous = -1.0
    current = 0.0
    duration_s = config.discharge_duration_h * 3600.0
    for step in steps:
        if not math.isfinite(step.time_s) or not math.isfinite(step.delta_current_a):
            raise ValueError("load steps must be finite")
        if step.time_s < previous or step.time_s < 0 or step.time_s >= duration_s:
            raise ValueError("load step times must be ordered inside the discharge window")
        current += step.delta_current_a
        if current < 0:
            raise ValueError("cumulative DC load current cannot be negative")
        previous = step.time_s
        if abs(step.time_s / config.simulation_step_s - round(step.time_s / config.simulation_step_s)) > 1e-9:
            raise ValueError("load step times must align with simulation_step_s")
    duration_samples = duration_s / config.simulation_step_s
    if abs(duration_samples - round(duration_samples)) > 1e-9:
        raise ValueError("discharge duration must align with simulation_step_s")


def rate_capacity_factor_h(time_s: float, config: BatteryConfig) -> float:
    """Rated (8 h) ampere-hours needed per ampere held for this time, in hours.

    Peukert's law, but never less than the highest current the cell can deliver requires.
    """
    if time_s <= 0:
        return 0.0
    peukert_h = 8.0 * (time_s / 3600.0 / 8.0) ** (1.0 / config.peukert_exponent)
    return max(peukert_h, 1.0 / config.max_rate_a_per_ah)


def size_battery(config: BatteryConfig, steps: tuple[LoadStep, ...]) -> dict[str, Any]:
    validate(config, steps)
    duration_s = config.discharge_duration_h * 3600.0
    section_ends = sorted({step.time_s for step in steps[1:]} | {duration_s})
    section_results = []
    for end_s in section_ends:
        contributions = []
        for step in steps:
            if step.time_s > end_s:
                break
            factor = rate_capacity_factor_h(end_s - step.time_s, config)
            contributions.append({
                "time_s": step.time_s,
                "label": step.label,
                "delta_current_a": step.delta_current_a,
                "rate_factor_h": factor,
                "capacity_contribution_ah": step.delta_current_a * factor,
            })
        required = max(0.0, sum(item["capacity_contribution_ah"] for item in contributions))
        section_results.append({"section_end_s": end_s, "uncorrected_capacity_ah": required, "contributions": contributions})
    limiting = max(section_results, key=lambda item: item["uncorrected_capacity_ah"])
    correction = config.aging_factor * config.temperature_factor * config.design_margin_factor / config.initial_soc
    required_rated = limiting["uncorrected_capacity_ah"] * correction
    selected = next((capacity for capacity in config.candidate_capacity_ah if capacity >= required_rated), None)
    if selected is None:
        raise ValueError(f"required capacity {required_rated:.2f} Ah exceeds largest listed candidate")
    return {
        "method": "IEEE 485-inspired section/rate-factor screening with synthetic Peukert curve; not a standards calculation",
        "uncorrected_capacity_ah": limiting["uncorrected_capacity_ah"],
        "correction_factors": {
            "aging": config.aging_factor,
            "temperature": config.temperature_factor,
            "design_margin": config.design_margin_factor,
            "initial_charge": 1.0 / config.initial_soc,
            "combined": correction,
        },
        "required_rated_capacity_ah": required_rated,
        "capacity_based_candidate_ah": selected,
        "limiting_section_end_s": limiting["section_end_s"],
        "section_results": section_results,
    }


def simulate_bus(config: BatteryConfig, steps: tuple[LoadStep, ...], selected_capacity_ah: float) -> tuple[list[dict[str, float]], dict[str, Any]]:
    validate(config, steps)
    dt = config.simulation_step_s
    duration_s = config.discharge_duration_h * 3600.0
    sample_count = int(math.floor(duration_s / dt)) + 1
    time = np.arange(sample_count, dtype=float) * dt
    step_index = 0
    current = 0.0
    effective_capacity_ah = selected_capacity_ah / (config.aging_factor * config.temperature_factor)
    soc = config.initial_soc
    polarization_v = 0.0
    string_factor = (config.cell_count * config.aging_factor * config.cold_resistance_factor
                     * config.resistance_reference_ah / selected_capacity_ah)
    cell_r_total = config.cell_resistance_ohm * string_factor
    polarization_r = config.cell_polarization_resistance_ohm * string_factor
    bus_tau_s = max(config.cable_resistance_ohm * config.bus_capacitance_f, dt)
    bus_v = config.cell_count * config.cell_full_voltage_v
    rows = []
    consumed_ah = 0.0
    for sample_idx, t in enumerate(time):
        if sample_idx > 0:
            consumed_ah += current * dt / 3600.0
            soc = max(0.0, soc - current * dt / (3600.0 * effective_capacity_ah))
            polarization_target = current * polarization_r
            polarization_v += (polarization_target - polarization_v) * (1.0 - math.exp(-dt / config.polarization_tau_s))
            cell_ocv = config.cell_min_voltage_v + (config.cell_full_voltage_v - config.cell_min_voltage_v) * soc**0.45
            battery_terminal_v = config.cell_count * cell_ocv - current * cell_r_total - polarization_v
            bus_target_v = battery_terminal_v - current * config.cable_resistance_ohm
            bus_v += (bus_target_v - bus_v) * (1.0 - math.exp(-dt / bus_tau_s))
        while step_index < len(steps) and steps[step_index].time_s <= t + 1e-9:
            current += steps[step_index].delta_current_a
            step_index += 1
        cell_ocv = config.cell_min_voltage_v + (config.cell_full_voltage_v - config.cell_min_voltage_v) * soc**0.45
        battery_terminal_v = config.cell_count * cell_ocv - current * cell_r_total - polarization_v
        rows.append({
            "time_s": float(t),
            "load_current_a": float(current),
            "state_of_charge": float(soc),
            "polarization_v": float(polarization_v),
            "battery_terminal_v": float(battery_terminal_v),
            "bus_voltage_v": float(bus_v),
        })
    min_bus = min(rows, key=lambda row: row["bus_voltage_v"])
    summary = {
        "effective_end_of_life_capacity_ah": effective_capacity_ah,
        "discharged_capacity_ah": consumed_ah,
        "final_state_of_charge": soc,
        "minimum_bus_voltage_v": min_bus["bus_voltage_v"],
        "minimum_bus_voltage_time_s": min_bus["time_s"],
        "minimum_system_voltage_v": config.cell_count * config.cell_min_voltage_v,
        "nominal_system_voltage_v": config.bus_nominal_v,
        "voltage_screen_pass": bool(min_bus["bus_voltage_v"] >= config.cell_count * config.cell_min_voltage_v and soc > 0),
        "peak_load_current_a": max(row["load_current_a"] for row in rows),
        "peak_transient_bus_sag_v": max(config.cell_count * config.cell_full_voltage_v - row["bus_voltage_v"] for row in rows),
        "simulated_sample_count": len(rows),
        "limitations": [
            "Peukert rate-capacity curve is synthetic and does not replace manufacturer discharge tables",
            "SOC/OCV/polarization and internal resistance are lumped illustrative models",
            "no cell imbalance, aging distribution, charger, inverter, protection, or qualification behavior",
            "voltage screen is not IEEE 485 compliance, Class 1E qualification, or a plant design result",
        ],
    }
    return rows, summary


def run_case(config: BatteryConfig | None = None, steps: tuple[LoadStep, ...] | None = None) -> tuple[list[dict[str, float]], dict[str, Any]]:
    cfg = config or BatteryConfig()
    duty = steps or default_duty()
    sizing = size_battery(cfg, duty)
    # The capacity calculation says nothing about voltage. Take the smallest candidate that
    # has the capacity and also keeps the bus above the minimum.
    checks = []
    for capacity in (c for c in cfg.candidate_capacity_ah if c >= sizing["capacity_based_candidate_ah"]):
        rows, transient = simulate_bus(cfg, duty, capacity)
        checks.append({"capacity_ah": capacity, "minimum_bus_voltage_v": transient["minimum_bus_voltage_v"],
                       "voltage_screen_pass": transient["voltage_screen_pass"]})
        if transient["voltage_screen_pass"]:
            break
    else:
        raise ValueError(
            f"no listed candidate keeps the bus above {cfg.cell_count * cfg.cell_min_voltage_v:.1f} V; "
            f"the largest, {capacity:g} Ah, reaches {transient['minimum_bus_voltage_v']:.1f} V "
            f"(the cable alone drops {transient['peak_load_current_a'] * cfg.cable_resistance_ohm:.1f} V at peak load)")
    sizing["voltage_checks"] = checks
    sizing["selected_candidate_capacity_ah"] = capacity
    sizing["selection_set_by"] = "capacity" if len(checks) == 1 else "voltage"
    return rows, {"parameters": asdict(cfg), "load_steps": [asdict(step) for step in duty], "sizing": sizing, "transient": transient}


def write_outputs(out_dir: Path, rows: list[dict[str, float]], summary: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "transient.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    time_h = [row["time_s"] / 3600 for row in rows]
    fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    ax.plot(time_h, [row["bus_voltage_v"] for row in rows], color="#176b87", label="DC bus")
    ax.axhline(summary["transient"]["minimum_system_voltage_v"], color="#b64b3b", linestyle="--", label="minimum voltage screen")
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Bus voltage (V)")
    ax.set_title("Synthetic end-of-life battery duty-cycle voltage screen")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.savefig(out_dir / "bus_voltage.svg")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args(argv)
    try:
        rows, summary = run_case()
        write_outputs(args.out, rows, summary)
    except ValueError as exc:
        parser.error(str(exc))
    sizing = summary["sizing"]
    transient = summary["transient"]
    print(f"screened C8 requirement={sizing['required_rated_capacity_ah']:.1f} Ah; selected candidate={sizing['selected_candidate_capacity_ah']:.0f} Ah (set by {sizing['selection_set_by']})")
    print(f"minimum modeled bus voltage={transient['minimum_bus_voltage_v']:.2f} V at {transient['minimum_bus_voltage_time_s']/3600:.3f} h; screen={'PASS' if transient['voltage_screen_pass'] else 'FAIL'}")
    print(f"Wrote {args.out / 'transient.csv'}, {args.out / 'summary.json'}, {args.out / 'bus_voltage.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

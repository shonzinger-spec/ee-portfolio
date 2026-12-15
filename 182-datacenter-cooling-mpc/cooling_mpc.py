"""Reduced-order predictive cooling controller for a synthetic data center."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class Plant:
    rack_count: int = 24
    rack_peak_kw: float = 150.0
    step_minutes: float = 10.0
    inlet_limit_c: float = 27.0
    initial_inlet_c: float = 24.0
    air_coil_approach_c: float = 6.0
    recirculation_fraction: float = 0.18
    airflow_kg_s_per_rack_at_full_fan: float = 4.0
    air_heat_capacity_kj_kg_k: float = 1.006
    rack_thermal_time_constant_min: float = 12.0
    chiller_effectiveness: float = 0.48
    condenser_approach_c: float = 10.0
    economizer_approach_c: float = 4.0
    economizer_full_delta_c: float = 8.0
    chiller_min_cop: float = 1.4
    chiller_max_cop: float = 7.0
    fan_rated_kw: float = 180.0
    chilled_pump_rated_kw: float = 38.0
    economizer_pump_rated_kw: float = 24.0
    fixed_facility_kw: float = 55.0
    candidate_chilled_water_c: tuple[float, ...] = (8.0, 10.0, 12.0, 14.0, 16.0)
    candidate_fan_speed: tuple[float, ...] = (0.65, 0.8, 0.9, 1.0)
    prediction_steps: int = 4
    temperature_penalty_kw_per_c2: float = 250.0


@dataclass
class State:
    rack_inlet_c: np.ndarray


def validate(plant: Plant, hours: float, step_minutes: float) -> int:
    positive = {
        "rack_count": plant.rack_count,
        "rack_peak_kw": plant.rack_peak_kw,
        "step_minutes": step_minutes,
        "airflow_kg_s_per_rack_at_full_fan": plant.airflow_kg_s_per_rack_at_full_fan,
        "air_heat_capacity_kj_kg_k": plant.air_heat_capacity_kj_kg_k,
        "rack_thermal_time_constant_min": plant.rack_thermal_time_constant_min,
        "temperature_penalty_kw_per_c2": plant.temperature_penalty_kw_per_c2,
    }
    for name, value in positive.items():
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and > 0")
    if not isinstance(plant.rack_count, int):
        raise ValueError("rack_count must be an integer")
    if not np.isfinite(hours) or hours <= 0:
        raise ValueError("hours must be finite and > 0")
    if not np.isfinite(plant.inlet_limit_c) or plant.inlet_limit_c <= 0:
        raise ValueError("inlet_limit_c must be finite and > 0")
    if not np.isfinite(plant.initial_inlet_c):
        raise ValueError("initial_inlet_c must be finite")
    if not plant.candidate_chilled_water_c or any(not np.isfinite(t) or t <= 0 for t in plant.candidate_chilled_water_c):
        raise ValueError("candidate chilled-water temperatures must be positive")
    if not plant.candidate_fan_speed or any(not np.isfinite(f) or not 0 < f <= 1 for f in plant.candidate_fan_speed):
        raise ValueError("candidate fan speeds must be in (0, 1]")
    if plant.prediction_steps < 1:
        raise ValueError("prediction_steps must be >= 1")
    count = int(round(hours * 60.0 / step_minutes))
    if count < 2 or not np.isclose(count * step_minutes, hours * 60.0):
        raise ValueError("hours must be divisible by the simulation step_minutes")
    return count


def make_scenario(plant: Plant, hours: float = 24.0, step_minutes: float | None = None, seed: int = 7) -> dict[str, np.ndarray]:
    dt_min = plant.step_minutes if step_minutes is None else step_minutes
    count = validate(plant, hours, dt_min)
    rng = np.random.default_rng(seed)
    t_h = np.arange(count) * dt_min / 60.0
    daily = 0.65 + 0.11 * np.sin(2 * np.pi * (t_h - 9.0) / 24.0)
    pulse = np.zeros(count)
    pulse[(t_h >= 9.0) & (t_h < 12.0)] += 0.12
    pulse[(t_h >= 18.0) & (t_h < 21.0)] += 0.16
    common_load = np.clip(daily + pulse + rng.normal(0.0, 0.025, count), 0.42, 0.96)
    rack_factor = rng.uniform(0.78, 1.0, plant.rack_count)
    rack_noise = rng.normal(0.0, 0.025, (count, plant.rack_count))
    workload = np.clip(common_load[:, None] + rack_noise, 0.30, 0.98)
    rack_kw = plant.rack_peak_kw * workload * rack_factor[None, :]
    ambient_c = 18.0 + 8.0 * np.sin(2 * np.pi * (t_h - 8.0) / 24.0) + rng.normal(0.0, 0.7, count)
    ambient_c = np.clip(ambient_c, 4.0, 34.0)
    return {"time_h": t_h, "rack_kw": rack_kw, "ambient_c": ambient_c, "it_kw": rack_kw.sum(axis=1)}


def plant_step(
    state: State,
    rack_kw: np.ndarray,
    ambient_c: float,
    chilled_water_c: float,
    fan_speed: float,
    plant: Plant,
    step_minutes: float,
) -> tuple[State, dict[str, float]]:
    """Advance rack thermal states and compute cooling/facility electric power."""
    if rack_kw.shape != state.rack_inlet_c.shape or np.any(rack_kw < 0):
        raise ValueError("rack load vector must match the state and be non-negative")
    if not 0 < fan_speed <= 1 or chilled_water_c <= 0:
        raise ValueError("fan speed must be in (0, 1] and chilled water > 0 C")
    total_it_kw = float(rack_kw.sum())
    airflow = plant.airflow_kg_s_per_rack_at_full_fan * fan_speed
    rack_air_rise = rack_kw / (airflow * plant.air_heat_capacity_kj_kg_k)
    inlet_target = chilled_water_c + plant.air_coil_approach_c + plant.recirculation_fraction * rack_air_rise
    alpha = 1.0 - np.exp(-step_minutes / plant.rack_thermal_time_constant_min)
    next_inlet = state.rack_inlet_c + alpha * (inlet_target - state.rack_inlet_c)

    free_delta = chilled_water_c - (ambient_c + plant.economizer_approach_c)
    free_fraction = float(np.clip(free_delta / plant.economizer_full_delta_c, 0.0, 0.9))
    cooling_kw = total_it_kw
    chiller_load_kw = cooling_kw * (1.0 - free_fraction)
    evaporator_k = max(260.0, chilled_water_c + 273.15 - 5.0)
    condenser_k = ambient_c + 273.15 + plant.condenser_approach_c
    cop_raw = plant.chiller_effectiveness * evaporator_k / max(condenser_k - evaporator_k, 1.0)
    cop = float(np.clip(cop_raw, plant.chiller_min_cop, plant.chiller_max_cop))
    chiller_kw = chiller_load_kw / cop
    fan_kw = plant.fan_rated_kw * fan_speed**3
    chilled_pump_kw = plant.chilled_pump_rated_kw * (chiller_load_kw / max(cooling_kw, 1.0)) ** 2
    economizer_pump_kw = plant.economizer_pump_rated_kw * free_fraction**2
    cooling_electric_kw = chiller_kw + fan_kw + chilled_pump_kw + economizer_pump_kw
    facility_kw = total_it_kw + cooling_electric_kw + plant.fixed_facility_kw
    pue = facility_kw / max(total_it_kw, 1.0)
    max_inlet = float(np.max(next_inlet))
    return State(next_inlet), {
        "it_kw": total_it_kw,
        "cooling_electric_kw": cooling_electric_kw,
        "chiller_kw": chiller_kw,
        "fan_kw": fan_kw,
        "pump_kw": chilled_pump_kw + economizer_pump_kw,
        "free_cooling_fraction": free_fraction,
        "chiller_cop": cop,
        "max_rack_inlet_c": max_inlet,
        "temperature_violation_c": max(0.0, max_inlet - plant.inlet_limit_c),
        "facility_kw": facility_kw,
        "pue": pue,
    }


def _predictive_action(
    state: State,
    scenario: dict[str, np.ndarray],
    index: int,
    plant: Plant,
    step_minutes: float,
) -> tuple[float, float]:
    end = min(len(scenario["it_kw"]), index + plant.prediction_steps)
    best_cost = float("inf")
    best_action = (plant.candidate_chilled_water_c[0], plant.candidate_fan_speed[-1])
    for chilled_water_c in plant.candidate_chilled_water_c:
        for fan_speed in plant.candidate_fan_speed:
            forecast = State(state.rack_inlet_c.copy())
            cost = 0.0
            safe_horizon = True
            for k in range(index, end):
                forecast, metrics = plant_step(
                    forecast,
                    scenario["rack_kw"][k],
                    float(scenario["ambient_c"][k]),
                    chilled_water_c,
                    fan_speed,
                    plant,
                    step_minutes,
                )
                if metrics["temperature_violation_c"] > 1e-9:
                    safe_horizon = False
                    break
                cost += metrics["facility_kw"] * step_minutes / 60.0
                margin_excess = max(0.0, metrics["max_rack_inlet_c"] - (plant.inlet_limit_c - 1.0))
                cost += plant.temperature_penalty_kw_per_c2 * margin_excess**2 * step_minutes / 60.0
            if not safe_horizon:
                continue
            if cost < best_cost:
                best_cost = cost
                best_action = (chilled_water_c, fan_speed)
    return best_action


def simulate(
    plant: Plant | None = None,
    hours: float = 24.0,
    step_minutes: float | None = None,
    seed: int = 7,
    controller: str = "mpc",
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    plant = plant or Plant()
    dt_min = plant.step_minutes if step_minutes is None else step_minutes
    validate(plant, hours, dt_min)
    if controller not in {"mpc", "conservative"}:
        raise ValueError("controller must be 'mpc' or 'conservative'")
    scenario = make_scenario(plant, hours, dt_min, seed)
    state = State(np.full(plant.rack_count, plant.initial_inlet_c, dtype=float))
    rows: list[dict[str, float]] = []
    for index, (time_h, rack_kw, ambient_c) in enumerate(zip(scenario["time_h"], scenario["rack_kw"], scenario["ambient_c"])):
        if controller == "mpc":
            chilled_water_c, fan_speed = _predictive_action(state, scenario, index, plant, dt_min)
        else:
            chilled_water_c, fan_speed = 8.0, 1.0
        state, metrics = plant_step(state, rack_kw, float(ambient_c), chilled_water_c, fan_speed, plant, dt_min)
        rows.append({
            "time_h": float(time_h),
            "ambient_c": float(ambient_c),
            "chilled_water_setpoint_c": float(chilled_water_c),
            "fan_speed_pu": float(fan_speed),
            "max_rack_inlet_c": metrics["max_rack_inlet_c"],
            "it_kw": metrics["it_kw"],
            "chiller_kw": metrics["chiller_kw"],
            "fan_kw": metrics["fan_kw"],
            "pump_kw": metrics["pump_kw"],
            "free_cooling_fraction": metrics["free_cooling_fraction"],
            "chiller_cop": metrics["chiller_cop"],
            "facility_kw": metrics["facility_kw"],
            "pue": metrics["pue"],
            "temperature_violation_c": metrics["temperature_violation_c"],
        })
    dt_h = dt_min / 60.0
    it_kwh = float(sum(row["it_kw"] for row in rows) * dt_h)
    facility_kwh = float(sum(row["facility_kw"] for row in rows) * dt_h)
    summary = {
        "controller": controller,
        "steps": len(rows),
        "it_energy_kwh": it_kwh,
        "facility_energy_kwh": facility_kwh,
        "energy_weighted_pue": facility_kwh / it_kwh,
        "mean_instantaneous_pue": float(np.mean([row["pue"] for row in rows])),
        "peak_pue": float(max(row["pue"] for row in rows)),
        "max_rack_inlet_c": float(max(row["max_rack_inlet_c"] for row in rows)),
        "temperature_violation_steps": sum(row["temperature_violation_c"] > 1e-9 for row in rows),
        "cooling_energy_kwh": float(sum(row["chiller_kw"] + row["fan_kw"] + row["pump_kw"] for row in rows) * dt_h),
        "free_cooling_mean_fraction": float(np.mean([row["free_cooling_fraction"] for row in rows])),
        "plant_assumptions": asdict(plant),
    }
    return rows, summary


def compare_controllers(plant: Plant | None = None, hours: float = 24.0, step_minutes: float | None = None, seed: int = 7):
    plant = plant or Plant()
    mpc_rows, mpc_summary = simulate(plant, hours, step_minutes, seed, "mpc")
    baseline_rows, baseline_summary = simulate(plant, hours, step_minutes, seed, "conservative")
    return mpc_rows, baseline_rows, mpc_summary, baseline_summary


def write_results(output_dir: Path, rows: list[dict[str, float]], summary: dict[str, Any], baseline_summary: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "schedule.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    combined = {
        "model": "synthetic lumped rack/air/chiller/economizer screening model",
        "mpc": summary,
        "conservative_baseline": baseline_summary,
        "facility_energy_savings_vs_baseline_kwh": baseline_summary["facility_energy_kwh"] - summary["facility_energy_kwh"],
        "pue_delta_vs_baseline": summary["energy_weighted_pue"] - baseline_summary["energy_weighted_pue"],
    }
    (output_dir / "summary.json").write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
    hours = [r["time_h"] for r in rows]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True, constrained_layout=True)
    ax1.plot(hours, [r["pue"] for r in rows], label="predictive controller", color="#176b87")
    ax1.axhline(baseline_summary["energy_weighted_pue"], color="#a54c39", linestyle="--", label="baseline energy-weighted PUE")
    ax1.set_ylabel("Instantaneous PUE")
    ax1.legend(loc="upper right")
    ax1.grid(alpha=0.25)
    ax2.plot(hours, [r["max_rack_inlet_c"] for r in rows], color="#a54c39", label="maximum rack inlet")
    ax2.axhline(summary["plant_assumptions"]["inlet_limit_c"], color="#333333", linestyle=":", label="screening limit")
    ax2.set_xlabel("Simulation time (h)")
    ax2.set_ylabel("Rack inlet temperature (°C)")
    ax2.legend(loc="upper right")
    ax2.grid(alpha=0.25)
    fig.suptitle("Predictive data-center cooling — synthetic model")
    fig.savefig(output_dir / "cooling_schedule.svg")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    parser.add_argument("--hours", type=float, default=24.0)
    parser.add_argument("--step-minutes", type=float, default=None)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    try:
        rows, baseline_rows, summary, baseline = compare_controllers(
            hours=args.hours, step_minutes=args.step_minutes, seed=args.seed
        )
        write_results(args.out, rows, summary, baseline)
    except ValueError as exc:
        parser.error(str(exc))
    savings = baseline["facility_energy_kwh"] - summary["facility_energy_kwh"]
    print(
        f"MPC energy-weighted PUE={summary['energy_weighted_pue']:.4f}; "
        f"baseline={baseline['energy_weighted_pue']:.4f}; facility energy change={savings:.1f} kWh; "
        f"peak rack inlet={summary['max_rack_inlet_c']:.2f} C"
    )
    print(f"Wrote {args.out / 'schedule.csv'}, {args.out / 'summary.json'}, {args.out / 'cooling_schedule.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

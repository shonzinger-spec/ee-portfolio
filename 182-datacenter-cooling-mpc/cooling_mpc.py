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
    planning_margin_c: float = 0.3  # plan to stay this far under the limit
    setting_change_cost_kwh: float = 2.0  # keeps the controller from hunting between near-equal settings


@dataclass
class State:
    rack_inlet_c: np.ndarray


def validate(plant: Plant, hours: float, step_minutes: float) -> int:
    for name, value in vars(plant).items():
        if not np.all(np.isfinite(value)):
            raise ValueError(f"{name} must be finite")
    positive = ("rack_count", "rack_peak_kw", "airflow_kg_s_per_rack_at_full_fan", "air_heat_capacity_kj_kg_k",
                "rack_thermal_time_constant_min", "chiller_effectiveness", "economizer_full_delta_c",
                "chiller_min_cop", "fan_rated_kw", "temperature_penalty_kw_per_c2")
    for name in positive:
        if getattr(plant, name) <= 0:
            raise ValueError(f"{name} must be > 0")
    for name in ("recirculation_fraction", "chilled_pump_rated_kw", "economizer_pump_rated_kw", "fixed_facility_kw",
                 "planning_margin_c", "setting_change_cost_kwh"):
        if getattr(plant, name) < 0:
            raise ValueError(f"{name} must not be negative")
    if plant.chiller_max_cop < plant.chiller_min_cop:
        raise ValueError("chiller COP limits are reversed")
    if not np.isfinite(step_minutes) or step_minutes <= 0:
        raise ValueError("step_minutes must be finite and > 0")
    if not isinstance(plant.rack_count, int):
        raise ValueError("rack_count must be an integer")
    if not np.isfinite(hours) or hours <= 0:
        raise ValueError("hours must be finite and > 0")
    if plant.inlet_limit_c <= 0:
        raise ValueError("inlet_limit_c must be > 0")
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
    expected = np.clip(daily + pulse, 0.42, 0.96)
    common_load = np.clip(daily + pulse + rng.normal(0.0, 0.025, count), 0.42, 0.96)
    rack_factor = rng.uniform(0.78, 1.0, plant.rack_count)
    rack_noise = rng.normal(0.0, 0.025, (count, plant.rack_count))
    workload = np.clip(common_load[:, None] + rack_noise, 0.30, 0.98)
    rack_kw = plant.rack_peak_kw * workload * rack_factor[None, :]
    expected_ambient_c = 18.0 + 8.0 * np.sin(2 * np.pi * (t_h - 8.0) / 24.0)
    ambient_c = np.clip(expected_ambient_c + rng.normal(0.0, 0.7, count), 4.0, 34.0)
    return {"time_h": t_h, "rack_kw": rack_kw, "ambient_c": ambient_c, "it_kw": rack_kw.sum(axis=1),
            # What the controller is told in advance: the schedule, without the random part.
            "forecast_rack_kw": plant.rack_peak_kw * expected[:, None] * rack_factor[None, :],
            "forecast_ambient_c": expected_ambient_c}


def next_inlet_c(inlet_c, rack_kw, chilled_water_c, fan_speed, plant: Plant, step_minutes: float) -> np.ndarray:
    """Rack-inlet temperatures one step later. Water and fan settings may be arrays."""
    airflow = plant.airflow_kg_s_per_rack_at_full_fan * fan_speed
    rack_air_rise = rack_kw / (airflow * plant.air_heat_capacity_kj_kg_k)
    target = chilled_water_c + plant.air_coil_approach_c + plant.recirculation_fraction * rack_air_rise
    return inlet_c + (1.0 - np.exp(-step_minutes / plant.rack_thermal_time_constant_min)) * (target - inlet_c)


def electric_power(it_kw, ambient_c, chilled_water_c, fan_speed, plant: Plant) -> dict[str, Any]:
    """Cooling and facility power. Water and fan settings may be arrays."""
    fan_kw = plant.fan_rated_kw * fan_speed**3
    # Fan power ends up as heat in the same air, so it has to be cooled too.
    cooling_kw = it_kw + fan_kw
    free_delta = chilled_water_c - (ambient_c + plant.economizer_approach_c)
    free_fraction = np.clip(free_delta / plant.economizer_full_delta_c, 0.0, 0.9)
    chiller_share = 1.0 - free_fraction
    evaporator_k = np.maximum(260.0, chilled_water_c + 273.15 - 5.0)
    condenser_k = ambient_c + 273.15 + plant.condenser_approach_c
    cop = np.clip(plant.chiller_effectiveness * evaporator_k / np.maximum(condenser_k - evaporator_k, 1.0),
                  plant.chiller_min_cop, plant.chiller_max_cop)
    chiller_kw = cooling_kw * chiller_share / cop
    pump_kw = plant.chilled_pump_rated_kw * chiller_share**2 + plant.economizer_pump_rated_kw * free_fraction**2
    cooling_electric_kw = chiller_kw + fan_kw + pump_kw
    return {"cooling_load_kw": cooling_kw, "cooling_electric_kw": cooling_electric_kw, "chiller_kw": chiller_kw,
            "fan_kw": fan_kw, "pump_kw": pump_kw, "free_cooling_fraction": free_fraction, "chiller_cop": cop,
            "facility_kw": it_kw + cooling_electric_kw + plant.fixed_facility_kw}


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
    if rack_kw.shape != state.rack_inlet_c.shape or not np.all(rack_kw >= 0):
        raise ValueError("rack load vector must match the state and be non-negative")
    if not 0 < fan_speed <= 1 or not chilled_water_c > 0:
        raise ValueError("fan speed must be in (0, 1] and chilled water > 0 C")
    total_it_kw = float(rack_kw.sum())
    inlet = next_inlet_c(state.rack_inlet_c, rack_kw, chilled_water_c, fan_speed, plant, step_minutes)
    max_inlet = float(np.max(inlet))
    metrics = {name: float(value) for name, value in
               electric_power(total_it_kw, ambient_c, chilled_water_c, fan_speed, plant).items()}
    return State(inlet), {**metrics, "it_kw": total_it_kw, "max_rack_inlet_c": max_inlet,
                          "temperature_violation_c": max(0.0, max_inlet - plant.inlet_limit_c),
                          "pue": metrics["facility_kw"] / max(total_it_kw, 1.0)}


def _predictive_action(
    state: State,
    forecast_rack_kw: np.ndarray,
    forecast_ambient_c: np.ndarray,
    plant: Plant,
    step_minutes: float,
    current: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """Choose the setting for this step, given that another may be held for the rest of the horizon.

    The forecasts start at the current step. If no plan keeps every rack under
    the limit, the coldest water and fastest fan are used.
    """
    water, fan = (grid.ravel() for grid in np.meshgrid(sorted(plant.candidate_chilled_water_c),
                                                       sorted(plant.candidate_fan_speed), indexing="ij"))
    count = len(water)
    hours = step_minutes / 60.0

    def step_cost(k: int, hottest: np.ndarray) -> np.ndarray:
        power = electric_power(forecast_rack_kw[k].sum(), forecast_ambient_c[k], water, fan, plant)["facility_kw"]
        excess = np.maximum(0.0, hottest - (plant.inlet_limit_c - 1.0))
        cost = (power + plant.temperature_penalty_kw_per_c2 * excess**2) * hours
        return np.where(hottest > plant.inlet_limit_c - plant.planning_margin_c, np.inf, cost)

    inlet = next_inlet_c(state.rack_inlet_c, forecast_rack_kw[0], water[:, None], fan[:, None], plant, step_minutes)
    cost = step_cost(0, inlet.max(axis=1))
    inlet = np.repeat(inlet[:, None, :], count, axis=1)  # first setting x later setting x rack
    later = np.where(np.eye(count, dtype=bool), 0.0, plant.setting_change_cost_kwh)
    if current is not None:
        cost = cost + np.where((water == current[0]) & (fan == current[1]), 0.0, plant.setting_change_cost_kwh)
    for k in range(1, len(forecast_rack_kw)):
        inlet = next_inlet_c(inlet, forecast_rack_kw[k], water[None, :, None], fan[None, :, None], plant, step_minutes)
        later += step_cost(k, inlet.max(axis=2))
    total = cost + later.min(axis=1)
    best = int(np.argmin(total))
    if not np.isfinite(total[best]):
        return float(water.min()), float(fan.max())
    return float(water[best]), float(fan[best])


def simulate(
    plant: Plant | None = None,
    hours: float = 24.0,
    step_minutes: float | None = None,
    seed: int = 7,
    controller: str = "mpc",
    fixed_setting: tuple[float, float] = (8.0, 1.0),
    demand_factor: float = 1.0,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    plant = plant or Plant()
    dt_min = plant.step_minutes if step_minutes is None else step_minutes
    validate(plant, hours, dt_min)
    if controller not in {"mpc", "fixed"}:
        raise ValueError("controller must be 'mpc' or 'fixed'")
    if not np.isfinite(demand_factor) or demand_factor <= 0:
        raise ValueError("demand_factor must be finite and > 0")
    scenario = make_scenario(plant, hours, dt_min, seed)
    # Demand the schedule did not predict: 1.25 means 25% more than forecast.
    scenario["rack_kw"] = scenario["rack_kw"] * demand_factor
    correction = 1.0
    state = State(np.full(plant.rack_count, plant.initial_inlet_c, dtype=float))
    rows: list[dict[str, float]] = []
    for index, (time_h, rack_kw, ambient_c) in enumerate(zip(scenario["time_h"], scenario["rack_kw"], scenario["ambient_c"])):
        if controller == "mpc":
            # Scale the schedule by how far off it was at the last measurement.
            if index:
                correction = scenario["it_kw_measured"] / scenario["forecast_rack_kw"][index - 1].sum()
            end = index + plant.prediction_steps
            chilled_water_c, fan_speed = _predictive_action(
                state, scenario["forecast_rack_kw"][index:end] * correction,
                scenario["forecast_ambient_c"][index:end], plant, dt_min,
                (chilled_water_c, fan_speed) if index else None)
        else:
            chilled_water_c, fan_speed = fixed_setting
        scenario["it_kw_measured"] = rack_kw.sum()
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
        "setting_changes": sum((a["chilled_water_setpoint_c"], a["fan_speed_pu"]) != (b["chilled_water_setpoint_c"], b["fan_speed_pu"])
                               for a, b in zip(rows, rows[1:])),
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


def best_fixed_setting(plant: Plant, hours: float, step_minutes: float | None = None, seed: int = 7) -> tuple[float, float]:
    """Cheapest single setting that keeps every rack under the limit all day, found with hindsight."""
    results = []
    for water in plant.candidate_chilled_water_c:
        for fan in plant.candidate_fan_speed:
            summary = simulate(plant, hours, step_minutes, seed, "fixed", (water, fan))[1]
            if not summary["temperature_violation_steps"]:
                results.append((summary["facility_energy_kwh"], water, fan))
    if not results:
        raise ValueError("no fixed setting keeps every rack under the limit")
    return min(results)[1:]


def compare_controllers(plant: Plant | None = None, hours: float = 24.0, step_minutes: float | None = None, seed: int = 7):
    """Return MPC and cautious-baseline rows, then MPC, cautious, and best-fixed summaries."""
    plant = plant or Plant()
    mpc_rows, mpc_summary = simulate(plant, hours, step_minutes, seed, "mpc")
    cautious = (min(plant.candidate_chilled_water_c), max(plant.candidate_fan_speed))
    baseline_rows, baseline_summary = simulate(plant, hours, step_minutes, seed, "fixed", cautious)
    setting = best_fixed_setting(plant, hours, step_minutes, seed)
    fixed_summary = {**simulate(plant, hours, step_minutes, seed, "fixed", setting)[1], "setting": list(setting)}
    return mpc_rows, baseline_rows, mpc_summary, baseline_summary, fixed_summary


def write_results(output_dir: Path, rows: list[dict[str, float]], summary: dict[str, Any], baseline_summary: dict[str, Any],
                  fixed_summary: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "schedule.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    combined = {
        "model": "synthetic lumped rack/air/chiller/economizer screening model",
        "mpc": summary,
        "conservative_baseline": baseline_summary,
        "best_fixed_setting": fixed_summary,
        "facility_energy_savings_vs_best_fixed_kwh": fixed_summary["facility_energy_kwh"] - summary["facility_energy_kwh"],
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
        rows, _, summary, baseline, fixed = compare_controllers(
            hours=args.hours, step_minutes=args.step_minutes, seed=args.seed
        )
        write_results(args.out, rows, summary, baseline, fixed)
    except ValueError as exc:
        parser.error(str(exc))
    savings = baseline["facility_energy_kwh"] - summary["facility_energy_kwh"]
    print(
        f"MPC energy-weighted PUE={summary['energy_weighted_pue']:.4f}; "
        f"baseline={baseline['energy_weighted_pue']:.4f}; facility energy change={savings:.1f} kWh; "
        f"peak rack inlet={summary['max_rack_inlet_c']:.2f} C; "
        f"best fixed setting {fixed['setting'][0]:g} C, fan {fixed['setting'][1]:g}: "
        f"saves {baseline['facility_energy_kwh'] - fixed['facility_energy_kwh']:.1f} kWh"
    )
    print(f"Wrote {args.out / 'schedule.csv'}, {args.out / 'summary.json'}, {args.out / 'cooling_schedule.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

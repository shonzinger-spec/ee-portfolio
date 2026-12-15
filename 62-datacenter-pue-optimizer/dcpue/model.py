"""Hourly data-center cooling plant dispatch optimizer (illustrative model)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import csv
from pathlib import Path

import numpy as np


class InfeasiblePlantError(ValueError):
    """Raised when configured cooling plant cannot meet the forecast load."""


@dataclass(frozen=True)
class PlantConfig:
    chw_supply_target_c: float = 18.0
    chw_return_temp_c: float = 28.0
    hx_approach_c: float = 2.0
    tower_min_approach_c: float = 4.5
    tower_speed_approach_gain_c: float = 4.0
    econ_ua_kw_per_k: float = 80.0
    tower_cells: int = 3
    tower_cell_capacity_kw: float = 900.0
    tower_fan_kw_per_cell: float = 18.0
    chillers: int = 3
    chiller_capacity_kw: float = 700.0
    chiller_min_plr: float = 0.15
    evaporator_temp_c: float = 6.0
    condenser_approach_c: float = 8.0
    chiller_carnot_fraction: float = 0.38
    chiller_cop_min: float = 2.0
    chiller_cop_max: float = 8.0
    chw_pump_fraction: float = 0.012
    condenser_pump_fraction: float = 0.010
    economizer_pump_fraction: float = 0.004
    overhead_heat_fraction: float = 0.02
    tower_speeds: tuple[float, ...] = (0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70,
                                       0.75, 0.80, 0.85, 0.90, 0.95, 1.00)
    transition_chiller_penalty_kwh: float = 3.0
    transition_tower_penalty_kwh: float = 1.5
    transition_speed_penalty_kwh_per_01: float = 0.25

    def validate(self) -> None:
        if self.tower_cells < 1 or self.chillers < 1 or self.tower_cell_capacity_kw <= 0:
            raise ValueError("plant requires positive chiller/tower counts and ratings")
        if self.chiller_capacity_kw <= 0 or self.econ_ua_kw_per_k <= 0:
            raise ValueError("cooling capacities and UA must be positive")
        if not 0 < self.chiller_min_plr <= 1 or not 0 < self.chiller_carnot_fraction <= 1:
            raise ValueError("chiller PLR and Carnot fraction must be in (0, 1]")
        if not self.tower_speeds or any(not 0 < s <= 1 for s in self.tower_speeds):
            raise ValueError("tower speeds must be a nonempty list within (0, 1]")


def wet_bulb_stull(dry_bulb_c: float, relative_humidity_pct: float) -> float:
    """Empirical Stull 2011 wet-bulb approximation at standard sea-level pressure."""
    t, rh = float(dry_bulb_c), float(relative_humidity_pct)
    if not -20 <= t <= 50 or not 5 <= rh <= 99:
        raise ValueError("Stull approximation input outside stated range: -20..50 C, 5..99% RH")
    r = rh
    tw = (t * np.arctan(0.151977 * np.sqrt(r + 8.313659))
          + np.arctan(t + r) - np.arctan(r - 1.676331)
          + 0.00391838 * r**1.5 * np.arctan(0.023101 * r) - 4.686035)
    return float(tw)


def load_profile(path: str | Path) -> dict[str, np.ndarray]:
    required = ("time_h", "it_load_kw", "dry_bulb_c", "relative_humidity_pct")
    rows = {k: [] for k in required}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            for key in required:
                rows[key].append(float(row[key]))
    result = {k: np.asarray(v, dtype=float) for k, v in rows.items()}
    if (not len(result["time_h"]) or any(len(result[k]) != len(result["time_h"]) for k in required)
            or any(not np.all(np.isfinite(result[k])) for k in required)):
        raise ValueError("profile is empty or columns have different lengths")
    if np.any(np.diff(result["time_h"]) <= 0) or np.any(result["it_load_kw"] <= 0):
        raise ValueError("time must increase and IT load must be positive")
    result["wet_bulb_c"] = np.asarray([wet_bulb_stull(t, rh) for t, rh in
                                       zip(result["dry_bulb_c"], result["relative_humidity_pct"])])
    return result


def _chiller_cop(wet_bulb_c: float, tower_approach_c: float, plr: float,
                 plant: PlantConfig) -> float:
    tevap_k = plant.evaporator_temp_c + 273.15
    tcond_c = max(wet_bulb_c + tower_approach_c + plant.condenser_approach_c,
                  plant.evaporator_temp_c + 5.0)
    tcond_k = tcond_c + 273.15
    cop_carnot = plant.chiller_carnot_fraction * tevap_k / (tcond_k - tevap_k)
    base = float(np.clip(cop_carnot, plant.chiller_cop_min, plant.chiller_cop_max))
    # Simple part-load factor: a mild penalty toward minimum stable loading.
    part_load_factor = 0.90 + 0.10 * np.clip(plr, plant.chiller_min_plr, 1.0)
    return base * float(part_load_factor)


def enumerate_candidates(it_load_kw: float, wet_bulb_c: float,
                         plant: PlantConfig | None = None) -> list[dict]:
    """Enumerate feasible tower/economizer/chiller operating points for one hour."""
    p = plant or PlantConfig(); p.validate()
    if it_load_kw <= 0 or not np.isfinite(it_load_kw) or not np.isfinite(wet_bulb_c):
        raise ValueError("IT load must be finite and positive; wet bulb must be finite")
    heat_load = it_load_kw * (1 + p.overhead_heat_fraction)
    choices = []
    for cells in range(1, p.tower_cells + 1):
        for speed in p.tower_speeds:
            approach = p.tower_min_approach_c + p.tower_speed_approach_gain_c * (1 - speed) ** 2
            econ_capacity = cells * p.econ_ua_kw_per_k * max(
                0.0, p.chw_supply_target_c - wet_bulb_c - approach - p.hx_approach_c)
            econ_load = min(heat_load, econ_capacity)
            mechanical_load = max(0.0, heat_load - econ_load)
            for chillers in range(0, p.chillers + 1):
                if mechanical_load <= 1e-9:
                    if chillers != 0:
                        continue
                    cop = 0.0; chiller_kw = 0.0
                else:
                    if chillers == 0 or mechanical_load > chillers * p.chiller_capacity_kw:
                        continue
                    plr = mechanical_load / (chillers * p.chiller_capacity_kw)
                    cop = _chiller_cop(wet_bulb_c, approach, plr, p)
                    chiller_kw = mechanical_load / cop
                chw_pump = p.chw_pump_fraction * heat_load
                econ_pump = p.economizer_pump_fraction * econ_load if econ_load > 0 else 0.0
                condenser_pump = p.condenser_pump_fraction * (mechanical_load + chiller_kw) if chillers else 0.0
                fan_kw = cells * p.tower_fan_kw_per_cell * speed**3
                cooling_kw = chiller_kw + chw_pump + econ_pump + condenser_pump + fan_kw
                tower_heat_rejection = heat_load + chiller_kw + 0.8 * chw_pump + condenser_pump
                tower_capacity = cells * p.tower_cell_capacity_kw * speed**3
                if tower_heat_rejection > tower_capacity + 1e-9:
                    continue
                mode = ("FULL_ECONOMIZER" if mechanical_load <= 1e-9 else
                        "INTEGRATED_ECONOMIZER" if econ_load > 1e-9 else "MECHANICAL_CHILLING")
                choices.append({"mode": mode, "tower_cells": cells, "tower_speed": float(speed),
                                "tower_approach_c": float(approach), "tower_capacity_kw": float(tower_capacity),
                                "tower_heat_rejection_kw": float(tower_heat_rejection),
                                "chiller_count": chillers, "chiller_cop": float(cop),
                                "cooling_load_kw": float(heat_load), "economizer_load_kw": float(econ_load),
                                "mechanical_cooling_load_kw": float(mechanical_load),
                                "cooling_power_kw": float(cooling_kw),
                                "pue": float((it_load_kw + cooling_kw) / it_load_kw),
                                "fan_power_kw": float(fan_kw), "chiller_power_kw": float(chiller_kw),
                                "pump_power_kw": float(chw_pump + econ_pump + condenser_pump)})
    if not choices:
        raise InfeasiblePlantError(f"configured chillers/towers cannot serve {it_load_kw:.1f} kW at {wet_bulb_c:.1f} C wet bulb")
    return choices


def _transition_cost(previous: dict, current: dict, plant: PlantConfig) -> float:
    return (plant.transition_chiller_penalty_kwh * abs(previous["chiller_count"] - current["chiller_count"])
            + plant.transition_tower_penalty_kwh * abs(previous["tower_cells"] - current["tower_cells"])
            + plant.transition_speed_penalty_kwh_per_01 * abs(previous["tower_speed"] - current["tower_speed"]) / 0.1)


def optimize_profile(profile: dict[str, np.ndarray], plant: PlantConfig | None = None) -> dict:
    """Dynamic-program an hourly forecast dispatch with equipment switching penalties."""
    p = plant or PlantConfig(); p.validate()
    time = np.asarray(profile["time_h"], dtype=float)
    load = np.asarray(profile["it_load_kw"], dtype=float)
    wb = np.asarray(profile.get("wet_bulb_c"), dtype=float)
    if time.ndim != 1 or len(time) == 0 or load.shape != time.shape or wb.shape != time.shape:
        raise ValueError("profile requires aligned time_h, it_load_kw, and wet_bulb_c arrays")
    if not np.all(np.isfinite(time)) or not np.all(np.isfinite(load)) or not np.all(np.isfinite(wb)):
        raise ValueError("forecast values must all be finite")
    dt = np.diff(time)
    if len(time) > 1 and (np.any(dt <= 0) or np.max(dt) - np.min(dt) > 1e-6):
        raise ValueError("dispatch optimizer currently requires a regular forecast interval")
    interval_h = float(dt[0]) if len(dt) else 1.0
    candidates = [enumerate_candidates(load[k], wb[k], p) for k in range(len(time))]
    mechanical_plant = replace(p, chw_supply_target_c=float(np.min(wb) - 100.0))
    mechanical_only_cooling_kwh = float(sum(
        min(c["cooling_power_kw"] for c in enumerate_candidates(load[k], wb[k], mechanical_plant))
        for k in range(len(time))) * interval_h)
    cost = [np.asarray([c["cooling_power_kw"] * interval_h for c in candidates[0]])]
    back = [np.full(len(candidates[0]), -1, dtype=int)]
    for k in range(1, len(time)):
        prev_cost, prev_candidates = cost[-1], candidates[k - 1]
        curr_cost = np.full(len(candidates[k]), np.inf)
        curr_back = np.full(len(candidates[k]), -1, dtype=int)
        for j, cur in enumerate(candidates[k]):
            transition = np.asarray([_transition_cost(pr, cur, p) for pr in prev_candidates])
            totals = prev_cost + transition + cur["cooling_power_kw"] * interval_h
            i = int(np.argmin(totals)); curr_cost[j] = totals[i]; curr_back[j] = i
        cost.append(curr_cost); back.append(curr_back)
    index = int(np.argmin(cost[-1]))
    selected = [None] * len(time)
    for k in range(len(time) - 1, -1, -1):
        selected[k] = candidates[k][index]
        index = int(back[k][index]) if k else -1
    total_cooling_kwh = float(sum(x["cooling_power_kw"] * interval_h for x in selected))
    it_energy_kwh = float(np.sum(load * interval_h))
    return {"time_h": time, "it_load_kw": load, "wet_bulb_c": wb,
            "dispatch": selected, "summary": {
                "hours": int(len(time)), "it_energy_kwh": it_energy_kwh,
                "cooling_energy_kwh": total_cooling_kwh,
                "mechanical_only_cooling_energy_kwh": mechanical_only_cooling_kwh,
                "cooling_energy_savings_vs_mechanical_only_pct": 100 * (1 - total_cooling_kwh / mechanical_only_cooling_kwh)
                    if mechanical_only_cooling_kwh else 0.0,
                "facility_energy_kwh": it_energy_kwh + total_cooling_kwh,
                "average_pue": 1 + total_cooling_kwh / it_energy_kwh,
                "mode_hours": {mode: sum(x["mode"] == mode for x in selected)
                               for mode in sorted({x["mode"] for x in selected})},
                "dispatch_switches": int(sum((selected[k]["chiller_count"], selected[k]["tower_cells"])
                                               != (selected[k - 1]["chiller_count"], selected[k - 1]["tower_cells"])
                                               for k in range(1, len(selected))))}}

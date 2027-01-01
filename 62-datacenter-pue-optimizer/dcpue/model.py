"""Hourly data-center cooling plant dispatch optimizer (illustrative model)."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import csv
from pathlib import Path

import numpy as np


class InfeasiblePlantError(ValueError):
    """Raised when configured cooling plant cannot meet the forecast load."""


@dataclass(frozen=True)
class PlantConfig:
    chw_supply_c: float = 18.0
    chw_return_c: float = 28.0
    hx_approach_c: float = 2.0            # economizer heat exchanger
    tower_design_approach_c: float = 4.5  # at rated heat and full fan speed
    tower_min_approach_c: float = 1.5
    tower_max_approach_c: float = 12.0
    tower_cells: int = 3
    tower_cell_capacity_kw: float = 900.0
    tower_fan_kw_per_cell: float = 18.0
    chillers: int = 3
    chiller_capacity_kw: float = 700.0
    chiller_min_plr: float = 0.15
    evaporator_approach_c: float = 3.0    # refrigerant below the chilled-water supply
    condenser_approach_c: float = 8.0
    chiller_carnot_fraction: float = 0.38
    chiller_cop_min: float = 2.0
    chiller_cop_max: float = 8.0
    chw_pump_fraction: float = 0.012
    condenser_pump_fraction: float = 0.010
    economizer_pump_fraction: float = 0.004
    electrical_loss_fraction: float = 0.02  # lost in power conversion near the racks, and ends up as heat
    economizer_enabled: bool = True
    tower_speeds: tuple[float, ...] = (0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70,
                                       0.75, 0.80, 0.85, 0.90, 0.95, 1.00)
    transition_chiller_penalty_kwh: float = 3.0
    transition_tower_penalty_kwh: float = 1.5
    transition_speed_penalty_kwh_per_01: float = 0.25

    def validate(self) -> None:
        for field in fields(self):
            if not np.all(np.isfinite(getattr(self, field.name))):
                raise ValueError(f"{field.name} must be finite")
        for name in ("tower_cells", "chillers"):
            if getattr(self, name) < 1 or getattr(self, name) != int(getattr(self, name)):
                raise ValueError(f"{name} must be a positive whole number")
        for name in ("tower_design_approach_c", "tower_min_approach_c", "tower_cell_capacity_kw", "chiller_capacity_kw",
                     "evaporator_approach_c", "condenser_approach_c", "chiller_cop_min"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        for name in ("hx_approach_c", "tower_fan_kw_per_cell", "chw_pump_fraction", "condenser_pump_fraction",
                     "economizer_pump_fraction", "electrical_loss_fraction", "transition_chiller_penalty_kwh",
                     "transition_tower_penalty_kwh", "transition_speed_penalty_kwh_per_01"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must not be negative")
        if self.chw_return_c <= self.chw_supply_c:
            raise ValueError("chilled water must return warmer than it is supplied")
        if not self.tower_min_approach_c <= self.tower_design_approach_c <= self.tower_max_approach_c:
            raise ValueError("tower approaches must be in order: smallest, design, largest")
        if self.chiller_cop_max < self.chiller_cop_min:
            raise ValueError("chiller COP limits are reversed")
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
            if any(not row.get(key) for key in required):
                raise ValueError("profile has a missing column or value")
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


def chiller_cop(tower_water_c: float, plr: float, plant: PlantConfig) -> float:
    evaporator_k = plant.chw_supply_c - plant.evaporator_approach_c + 273.15
    condenser_k = tower_water_c + plant.condenser_approach_c + 273.15
    lift = max(condenser_k - evaporator_k, 5.0)
    base = min(max(plant.chiller_carnot_fraction * evaporator_k / lift, plant.chiller_cop_min), plant.chiller_cop_max)
    # Simple part-load factor: a mild penalty toward minimum stable loading.
    return base * (0.90 + 0.10 * plr)


def operating_point(it_load_kw: float, wet_bulb_c: float, cells: int, speed: float, chillers: int,
                    plant: PlantConfig) -> dict | None:
    """Balance one setting, or return None if it cannot carry the load.

    Tower water is warmer than the wet bulb by an approach that grows with heat
    and shrinks with airflow. The economizer cools the returning water as far
    as tower water allows, and chillers do the rest.
    """
    p = plant
    losses_kw = p.electrical_loss_fraction * it_load_kw
    heat_load = it_load_kw + losses_kw
    chw_pump = p.chw_pump_fraction * heat_load
    smallest = p.chiller_min_plr * p.chiller_capacity_kw * chillers
    if smallest > heat_load:
        return None
    rejected = heat_load
    for _ in range(200):
        approach = max(p.tower_design_approach_c * rejected / (cells * p.tower_cell_capacity_kw * speed), p.tower_min_approach_c)
        if approach > 10 * p.tower_max_approach_c:
            return None
        tower_water = wet_bulb_c + approach
        share = (p.chw_return_c - tower_water - p.hx_approach_c) / (p.chw_return_c - p.chw_supply_c)
        economizer = heat_load * min(max(share, 0.0), 1.0) if p.economizer_enabled else 0.0
        # Running chillers need at least their smallest stable load.
        mechanical = max(heat_load - economizer, smallest)
        economizer = heat_load - mechanical
        cop = chiller_kw = 0.0
        if chillers:
            plr = mechanical / (chillers * p.chiller_capacity_kw)
            cop = chiller_cop(tower_water, min(plr, 1.0), p)
            chiller_kw = mechanical / cop
        condenser_pump = p.condenser_pump_fraction * (mechanical + chiller_kw) if chillers else 0.0
        economizer_pump = p.economizer_pump_fraction * economizer
        previous, rejected = rejected, heat_load + chiller_kw + chw_pump + condenser_pump + economizer_pump
        if abs(rejected - previous) < 1e-9 * heat_load:
            break
    else:
        return None
    if approach > p.tower_max_approach_c or mechanical > chillers * p.chiller_capacity_kw + 1e-6 * heat_load:
        return None
    fan_kw = cells * p.tower_fan_kw_per_cell * speed**3
    pump_kw = chw_pump + condenser_pump + economizer_pump
    cooling_kw = chiller_kw + fan_kw + pump_kw
    mode = "MECHANICAL_CHILLING" if economizer <= 1e-9 else "INTEGRATED_ECONOMIZER" if chillers else "FULL_ECONOMIZER"
    return {"mode": mode, "tower_cells": cells, "tower_speed": float(speed), "tower_approach_c": float(approach),
            "tower_water_c": float(tower_water), "tower_heat_rejection_kw": float(rejected),
            "chiller_count": chillers, "chiller_cop": float(cop), "cooling_load_kw": float(heat_load),
            "economizer_load_kw": float(economizer), "mechanical_cooling_load_kw": float(mechanical),
            "cooling_power_kw": float(cooling_kw), "electrical_loss_kw": float(losses_kw),
            "pue": float((it_load_kw + losses_kw + cooling_kw) / it_load_kw),
            "fan_power_kw": float(fan_kw), "chiller_power_kw": float(chiller_kw), "pump_power_kw": float(pump_kw)}


def enumerate_candidates(it_load_kw: float, wet_bulb_c: float, plant: PlantConfig | None = None) -> list[dict]:
    """Every feasible combination of tower cells, fan speed and running chillers for one hour."""
    p = plant or PlantConfig()
    p.validate()
    if it_load_kw <= 0 or not np.isfinite(it_load_kw) or not np.isfinite(wet_bulb_c):
        raise ValueError("IT load must be finite and positive; wet bulb must be finite")
    points = (operating_point(it_load_kw, wet_bulb_c, cells, speed, chillers, p)
              for cells in range(1, int(p.tower_cells) + 1) for speed in p.tower_speeds
              for chillers in range(int(p.chillers) + 1))
    choices = [point for point in points if point]
    if not choices:
        raise InfeasiblePlantError(f"configured chillers/towers cannot serve {it_load_kw:.1f} kW at {wet_bulb_c:.1f} C wet bulb")
    return choices


def _transition_cost(previous: dict, current: dict, plant: PlantConfig) -> float:
    return (plant.transition_chiller_penalty_kwh * abs(previous["chiller_count"] - current["chiller_count"])
            + plant.transition_tower_penalty_kwh * abs(previous["tower_cells"] - current["tower_cells"])
            + plant.transition_speed_penalty_kwh_per_01 * abs(previous["tower_speed"] - current["tower_speed"]) / 0.1)


def switching_cost(path: list[dict], plant: PlantConfig) -> float:
    return sum(_transition_cost(a, b, plant) for a, b in zip(path, path[1:]))


def best_path(candidates: list[list[dict]], interval_h: float, plant: PlantConfig) -> list[dict]:
    """Path with the least cooling energy plus switching penalties, by dynamic programming."""
    state = lambda c: (c["chiller_count"], c["tower_cells"], c["tower_speed"] / 0.1)
    weight = np.array([plant.transition_chiller_penalty_kwh, plant.transition_tower_penalty_kwh,
                       plant.transition_speed_penalty_kwh_per_01])
    cost = np.array([c["cooling_power_kw"] * interval_h for c in candidates[0]])
    back = []
    for previous, current in zip(candidates, candidates[1:]):
        a, b = np.array([state(c) for c in previous]), np.array([state(c) for c in current])
        totals = cost[:, None] + np.abs(a[:, None, :] - b[None, :, :]) @ weight
        back.append(totals.argmin(axis=0))
        cost = totals.min(axis=0) + [c["cooling_power_kw"] * interval_h for c in current]
    index = int(np.argmin(cost))
    path = [candidates[-1][index]]
    for k in range(len(back) - 1, -1, -1):
        index = int(back[k][index])
        path.append(candidates[k][index])
    return path[::-1]


def best_fixed_tower(candidates: list[list[dict]]) -> tuple[int, float, list[dict]] | None:
    """Best single tower setting for the whole forecast; only the number of chillers changes."""
    best = None
    for cells, speed in sorted({(c["tower_cells"], c["tower_speed"]) for c in candidates[0]}):
        hours = [[c for c in hour if (c["tower_cells"], c["tower_speed"]) == (cells, speed)] for hour in candidates]
        if all(hours):
            path = [min(hour, key=lambda c: c["cooling_power_kw"]) for hour in hours]
            total = sum(c["cooling_power_kw"] for c in path)
            if best is None or total < best[0]:
                best = total, cells, speed, path
    return best and best[1:]


def optimize_profile(profile: dict[str, np.ndarray], plant: PlantConfig | None = None) -> dict:
    """Plan the whole forecast, and compare the plan with simpler ways to run the plant."""
    p = plant or PlantConfig()
    p.validate()
    time = np.asarray(profile["time_h"], dtype=float)
    load = np.asarray(profile["it_load_kw"], dtype=float)
    wb = np.asarray(profile["wet_bulb_c"], dtype=float)
    if time.ndim != 1 or len(time) == 0 or load.shape != time.shape or wb.shape != time.shape:
        raise ValueError("profile requires aligned time_h, it_load_kw, and wet_bulb_c arrays")
    if not np.all(np.isfinite(time)) or not np.all(np.isfinite(load)) or not np.all(np.isfinite(wb)):
        raise ValueError("forecast values must all be finite")
    dt = np.diff(time)
    if len(time) > 1 and (np.any(dt <= 0) or np.max(dt) - np.min(dt) > 1e-6):
        raise ValueError("dispatch optimizer currently requires a regular forecast interval")
    interval_h = float(dt[0]) if len(dt) else 1.0
    hours = list(zip(load, wb))
    candidates = [enumerate_candidates(*hour, p) for hour in hours]
    without = replace(p, economizer_enabled=False)
    plans = {"planned": best_path(candidates, interval_h, p),
             "each_hour_alone": [min(hour, key=lambda c: c["cooling_power_kw"]) for hour in candidates],
             "no_economizer": best_path([enumerate_candidates(*hour, without) for hour in hours], interval_h, p)}
    fixed = best_fixed_tower(candidates)
    if fixed:
        plans["fixed_tower"] = fixed[2]
    energy = {name: float(sum(c["cooling_power_kw"] for c in path) * interval_h) for name, path in plans.items()}
    selected = plans["planned"]
    it_energy = float(load.sum() * interval_h)
    losses = float(sum(c["electrical_loss_kw"] for c in selected) * interval_h)
    change = lambda name: 100 * (1 - energy["planned"] / energy[name])
    return {"time_h": time, "it_load_kw": load, "wet_bulb_c": wb, "dispatch": selected, "summary": {
        "hours": int(len(time)), "it_energy_kwh": it_energy, "electrical_loss_kwh": losses,
        "cooling_energy_kwh": energy["planned"], "facility_energy_kwh": it_energy + losses + energy["planned"],
        "average_pue": (it_energy + losses + energy["planned"]) / it_energy,
        "no_economizer_cooling_energy_kwh": energy["no_economizer"],
        "cooling_energy_savings_vs_no_economizer_pct": change("no_economizer"),
        "fixed_tower_setting": {"tower_cells": fixed[0], "tower_speed": fixed[1]} if fixed else None,
        "fixed_tower_cooling_energy_kwh": energy.get("fixed_tower"),
        "cooling_energy_savings_vs_fixed_tower_pct": change("fixed_tower") if fixed else None,
        "each_hour_alone_cooling_energy_kwh": energy["each_hour_alone"],
        "switching_penalty_kwh": switching_cost(selected, p),
        "each_hour_alone_switching_penalty_kwh": switching_cost(plans["each_hour_alone"], p),
        "mode_hours": {mode: sum(c["mode"] == mode for c in selected) * interval_h for mode in sorted({c["mode"] for c in selected})},
        "chiller_or_cell_changes": sum((a["chiller_count"], a["tower_cells"]) != (b["chiller_count"], b["tower_cells"])
                                       for a, b in zip(selected, selected[1:]))}}

"""Share a tram's power between a battery and an ultracapacitor, within energy and power limits."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import json
import math
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Store:
    capacity_kwh: float
    min_soc: float
    max_soc: float
    initial_soc: float
    discharge_kw: float
    charge_kw: float
    eta_discharge: float
    eta_charge: float

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or value == 0 and item.name != "min_soc":
                raise ValueError(f"{item.name} must be a positive number")
        if not self.min_soc < self.initial_soc < self.max_soc <= 1:
            raise ValueError("initial_soc must lie between min_soc and max_soc, which is at most 1")
        if max(self.eta_discharge, self.eta_charge) > 1:
            raise ValueError("eta must be at most 1")

    def feasible(self, request_kw: float, energy_kwh: float, hours: float) -> float:
        """Power at the terminals that the store can really give (+) or take (-) for this long."""
        give = min(self.discharge_kw, max(0.0, energy_kwh - self.min_soc * self.capacity_kwh) * self.eta_discharge / hours)
        take = min(self.charge_kw, max(0.0, self.max_soc * self.capacity_kwh - energy_kwh) / (self.eta_charge * hours))
        return min(max(request_kw, -take), give)

    def after(self, power_kw: float, energy_kwh: float, hours: float) -> float:
        """Energy left. Losses make it fall faster and rise more slowly."""
        return energy_kwh - hours * (power_kw / self.eta_discharge if power_kw > 0 else power_kw * self.eta_charge)


@dataclass(frozen=True)
class Config:
    dt_s: float = 1.0
    battery: Store = Store(60.0, 0.15, 0.90, 0.60, 250.0, 120.0, 0.96, 0.94)
    capacitor: Store = Store(2.0, 0.10, 0.95, 0.50, 500.0, 500.0, 0.98, 0.98)
    filter_s: float = 20.0  # the battery follows the demand with this delay
    recovery_s: float = 120.0  # time in which the battery brings the capacitor back to its resting charge
    capacitor_rest_soc: float = 0.5

    def __post_init__(self) -> None:
        for name in ("dt_s", "filter_s", "recovery_s", "capacitor_rest_soc"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a positive number")
        if self.dt_s > self.filter_s / 4:
            raise ValueError("dt_s must be at most a quarter of filter_s")
        if not self.capacitor.min_soc < self.capacitor_rest_soc < self.capacitor.max_soc:
            raise ValueError("capacitor_rest_soc must lie between the capacitor's limits")


def _check(demand_kw: np.ndarray) -> np.ndarray:
    demand = np.asarray(demand_kw, dtype=float)
    if demand.ndim != 1 or not len(demand) or not np.isfinite(demand).all():
        raise ValueError("power profile must be a non-empty finite one-dimensional array")
    return demand


def _report(demand: np.ndarray, battery_kw: np.ndarray, other_kw: np.ndarray, hours: float, config: Config) -> dict[str, float]:
    rest = demand - battery_kw - other_kw
    served = float(np.sum(np.maximum(demand, 0) - np.maximum(rest, 0)) * hours)
    throughput = float(np.sum(np.abs(battery_kw)) * hours)
    usable = config.battery.capacity_kwh * (config.battery.max_soc - config.battery.min_soc)
    return {
        "battery_peak_kw": float(np.max(np.abs(battery_kw))),
        "battery_rms_kw": float(np.sqrt(np.mean(battery_kw**2))),
        "battery_throughput_kwh": throughput,
        "battery_equivalent_full_cycles": throughput / (2 * usable),
        "traction_served_kwh": served,
        "battery_throughput_per_kwh_served": throughput / served if served > 1e-9 else None,
        "traction_unserved_kwh": float(np.sum(np.maximum(rest, 0)) * hours),
        "braking_energy_lost_kwh": float(np.sum(np.maximum(-rest, 0)) * hours),
    }


def simulate(demand_kw: np.ndarray, config: Config) -> dict:
    """Positive demand is traction, negative is braking. The same trip is also run with the battery alone."""
    demand = _check(demand_kw)
    hours, n = config.dt_s / 3600, len(demand)
    battery, capacitor = config.battery, config.capacitor
    e_battery, e_cap = battery.initial_soc * battery.capacity_kwh, capacitor.initial_soc * capacitor.capacity_kwh
    e_alone, start = e_battery, e_battery + e_cap
    trace = {k: np.zeros(n) for k in ("battery_power_kw", "cap_power_kw", "battery_only_power_kw")}
    soc = {k: np.zeros(n + 1) for k in ("battery_soc", "cap_soc", "battery_only_soc")}
    slow, weight = 0.0, 1 - math.exp(-config.dt_s / config.filter_s)
    for k in range(n + 1):
        soc["battery_soc"][k], soc["cap_soc"][k] = e_battery / battery.capacity_kwh, e_cap / capacitor.capacity_kwh
        soc["battery_only_soc"][k] = e_alone / battery.capacity_kwh
        if k == n:
            break
        p = float(demand[k])
        slow += weight * (p - slow)
        refill = (config.capacitor_rest_soc * capacitor.capacity_kwh - e_cap) * 3600 / config.recovery_s
        # The battery gets the slow part, the capacitor the rest. Whatever the capacitor cannot do goes back to the battery.
        p_cap = capacitor.feasible(p - battery.feasible(slow + refill, e_battery, hours), e_cap, hours)
        p_battery = battery.feasible(p - p_cap, e_battery, hours)
        p_alone = battery.feasible(p, e_alone, hours)
        e_battery, e_cap = battery.after(p_battery, e_battery, hours), capacitor.after(p_cap, e_cap, hours)
        e_alone = battery.after(p_alone, e_alone, hours)
        trace["battery_power_kw"][k], trace["cap_power_kw"][k], trace["battery_only_power_kw"][k] = p_battery, p_cap, p_alone
    rest = demand - trace["battery_power_kw"] - trace["cap_power_kw"]
    change = e_battery + e_cap - start
    return {"time_s": np.arange(n) * config.dt_s, "power_demand_kw": demand, **trace,
            **{k: v[:-1] for k, v in soc.items()}, **{k + "_end": v[1:] for k, v in soc.items()},
            "unserved_kw": np.maximum(rest, 0), "lost_braking_kw": np.maximum(-rest, 0),
            "hybrid": _report(demand, trace["battery_power_kw"], trace["cap_power_kw"], hours, config),
            "battery_only": _report(demand, trace["battery_only_power_kw"], np.zeros(n), hours, config),
            "stored_energy_change_kwh": change,
            "conversion_losses_kwh": -change - float(np.sum(trace["battery_power_kw"] + trace["cap_power_kw"]) * hours)}


def expand(segments: list[dict], dt_s: float) -> np.ndarray:
    """Power for every time step from a list of durations and powers."""
    pieces = []
    for s in segments:
        count = s["duration_s"] / dt_s
        if not count > 0 or abs(count - round(count)) > 1e-6:
            raise ValueError("each duration must be a multiple of dt_s")
        pieces.append(np.full(round(count), float(s["power_kw"])))
    return _check(np.concatenate(pieces) if pieces else np.array([]))


def load(path: str | Path) -> tuple[Config, list[dict]]:
    data = json.loads(Path(path).read_text())
    segments = data.pop("duty_segments")
    for name in ("battery", "capacitor"):
        if name in data:
            data[name] = Store(**data[name])
    return Config(**data), segments


def compare_sizes(config: Config, segments: list[dict], sizes_kwh=(0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0)) -> list[dict]:
    """The same trip with capacitors of different size; power grows with size, as with more cells."""
    demand, rows = expand(segments, config.dt_s), []
    for size in sizes_kwh:
        share = size / config.capacitor.capacity_kwh
        cap = replace(config.capacitor, capacity_kwh=size, discharge_kw=config.capacitor.discharge_kw * share, charge_kw=config.capacitor.charge_kw * share)
        r = simulate(demand, replace(config, capacitor=cap))["hybrid"]
        rows.append({"capacitor_kwh": size, **{k: r[k] for k in ("battery_peak_kw", "battery_rms_kw", "battery_throughput_kwh", "traction_unserved_kwh", "braking_energy_lost_kwh")}})
    return rows

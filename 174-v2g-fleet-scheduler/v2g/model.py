"""Cheapest charging schedule for a fleet, as one linear program.

Power is measured at the grid connection of each car. A car needs more energy from the grid than its battery gains, and the
battery loses more than the grid receives.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

import numpy as np
from scipy import sparse
from scipy.optimize import linprog


@dataclass(frozen=True)
class Fleet:
    capacity_kwh: np.ndarray
    initial_soc: np.ndarray
    target_soc: np.ndarray
    arrival_hour: np.ndarray
    departure_hour: np.ndarray
    charge_limit_kw: np.ndarray
    discharge_limit_kw: np.ndarray
    throughput_limit_kwh: np.ndarray  # most energy in plus out per car, to spare the battery

    def __post_init__(self) -> None:
        for f in fields(self):
            object.__setattr__(self, f.name, np.asarray(getattr(self, f.name), dtype=float))
            value = getattr(self, f.name)
            if value.ndim != 1 or not len(value) or value.shape != self.capacity_kwh.shape or not np.isfinite(value).all():
                raise ValueError(f"{f.name} must be a list of finite numbers, one per car")
            if np.any(value < 0) or f.name == "capacity_kwh" and np.any(value == 0):
                raise ValueError(f"{f.name} must not be negative")
        if np.any(self.departure_hour <= self.arrival_hour):
            raise ValueError("each car must leave after it arrives")

    @property
    def count(self) -> int:
        return len(self.capacity_kwh)


@dataclass(frozen=True)
class Config:
    dt_hours: float = 1.0
    charge_efficiency: float = 0.94
    discharge_efficiency: float = 0.94
    wear_cost_per_kwh: float = 0.01  # for every kWh in or out of a car
    import_limit_kw: float = 2500.0
    export_limit_kw: float = 1000.0
    min_soc: float = 0.10
    max_soc: float = 0.95

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{f.name} must be a number of at least 0")
        if self.dt_hours == 0:
            raise ValueError("dt_hours must be positive")
        if not (0 < self.charge_efficiency <= 1 and 0 < self.discharge_efficiency <= 1):
            raise ValueError("efficiencies must be above 0 and at most 1")
        if not self.min_soc < self.max_soc <= 1:
            raise ValueError("min_soc must be below max_soc, which is at most 1")


def _prepare(prices: np.ndarray, fleet: Fleet, c: Config) -> tuple[np.ndarray, np.ndarray]:
    """Check the inputs together and return prices and, per car and step, whether the car is connected."""
    prices = np.asarray(prices, dtype=float)
    if prices.ndim != 1 or not len(prices) or not np.isfinite(prices).all() or np.any(prices < 0):
        raise ValueError("prices must be a list of numbers of at least 0, one per time step")
    steps = []
    for name in ("arrival_hour", "departure_hour"):
        step = getattr(fleet, name) / c.dt_hours
        if np.any(np.abs(step - np.round(step)) > 1e-6) or np.any(np.round(step) > len(prices)):
            raise ValueError(f"{name} must fall on a time step within the priced period")
        steps.append(np.round(step).astype(int))
    if np.any(fleet.initial_soc < c.min_soc) or np.any(fleet.initial_soc > c.max_soc) or np.any(fleet.target_soc > c.max_soc):
        raise ValueError("initial_soc and target_soc must lie within the allowed charge range")
    k = np.arange(len(prices))
    return prices, (steps[0][:, None] <= k) & (k < steps[1][:, None])


def _account(prices: np.ndarray, charge: np.ndarray, discharge: np.ndarray, fleet: Fleet, c: Config, targets_met: np.ndarray) -> dict:
    """Money and energy of a schedule, counted the same way for every method."""
    gain = (charge * c.charge_efficiency - discharge / c.discharge_efficiency) * c.dt_hours
    energy = np.column_stack([np.zeros(fleet.count), np.cumsum(gain, axis=1)]) + (fleet.initial_soc * fleet.capacity_kwh)[:, None]
    bought, sold = float((charge @ prices).sum() * c.dt_hours), float((discharge @ prices).sum() * c.dt_hours)
    throughput = float((charge + discharge).sum() * c.dt_hours)
    return {"charge_kw": charge, "discharge_kw": discharge, "energy_kwh": energy, "grid_import_kw": charge.sum(axis=0), "grid_export_kw": discharge.sum(axis=0),
            "energy_bought_cost": bought, "energy_sold_income": sold, "throughput_kwh": throughput, "wear_cost": throughput * c.wear_cost_per_kwh,
            "total_cost": bought - sold + throughput * c.wear_cost_per_kwh, "targets_met": targets_met}


def optimize_fleet(prices_per_kwh: np.ndarray, fleet: Fleet, c: Config = Config()) -> dict | None:
    """Cheapest schedule that has every car ready in time, or None if there is none."""
    prices, connected = _prepare(prices_per_kwh, fleet, c)
    n, t = connected.shape
    dt = c.dt_hours
    # One variable per car and step for charging, then the same for discharging.
    into, out = c.charge_efficiency * dt, -dt / c.discharge_efficiency
    until = sparse.kron(sparse.eye(n), np.tril(np.ones((t, t))), format="csr")  # sum up to each step, per car
    stored = sparse.hstack([into * until, out * until], format="csr")
    capacity, start = np.repeat(fleet.capacity_kwh, t), np.repeat(fleet.initial_soc * fleet.capacity_kwh, t)
    per_car = sparse.kron(sparse.eye(n), np.ones((1, t)))
    whole = sparse.hstack([into * per_car, out * per_car])
    per_step = sparse.kron(np.ones((1, n)), sparse.eye(t))
    nothing = sparse.csr_matrix((t, n * t))
    rules = sparse.vstack([stored, -stored, -whole, dt * sparse.hstack([per_car, per_car]), sparse.hstack([per_step, nothing]), sparse.hstack([nothing, per_step])], format="csr")
    limits = np.concatenate([c.max_soc * capacity - start, start - c.min_soc * capacity, (fleet.initial_soc - fleet.target_soc) * fleet.capacity_kwh, fleet.throughput_limit_kwh,
                             np.full(t, c.import_limit_kw), np.full(t, c.export_limit_kw)])
    cost = np.concatenate([np.tile(prices + c.wear_cost_per_kwh, n), np.tile(c.wear_cost_per_kwh - prices, n)]) * dt
    most = np.concatenate([(connected * fleet.charge_limit_kw[:, None]).ravel(), (connected * fleet.discharge_limit_kw[:, None]).ravel()])
    result = linprog(cost, A_ub=rules, b_ub=limits, bounds=np.column_stack([np.zeros_like(most), most]), method="highs")
    if result.status == 2:
        return None
    if not result.success:
        raise RuntimeError(f"the solver stopped: {result.message}")
    charge, discharge = result.x.reshape(2, n, t)
    return _account(prices, charge, discharge, fleet, c, np.ones(n, dtype=bool))


def charge_at_once(prices_per_kwh: np.ndarray, fleet: Fleet, c: Config = Config()) -> dict:
    """Every car charges at full power from arrival until it has its target. When the connection is full, cars that leave first go first."""
    prices, connected = _prepare(prices_per_kwh, fleet, c)
    charge = np.zeros(connected.shape)
    need = np.maximum(0, fleet.target_soc - fleet.initial_soc) * fleet.capacity_kwh / c.charge_efficiency  # from the grid
    budget = np.minimum(need, fleet.throughput_limit_kwh)
    first = np.argsort(fleet.departure_hour, kind="stable")
    for k in range(connected.shape[1]):
        wish = np.where(connected[:, k], np.minimum(fleet.charge_limit_kw, budget / c.dt_hours), 0)[first]
        before = np.r_[0, np.cumsum(wish)[:-1]]
        charge[first, k] = np.clip(c.import_limit_kw - before, 0, wish)
        budget = budget - charge[:, k] * c.dt_hours
    met = charge.sum(axis=1) * c.dt_hours >= need - 1e-6
    return _account(prices, charge, np.zeros_like(charge), fleet, c, met)


def compare(prices_per_kwh: np.ndarray, fleet: Fleet, c: Config = Config()) -> dict[str, dict | None]:
    """Charging at once, charging at the best hours, feeding the grid as well, and the same without a higher peak than at first."""
    once = charge_at_once(prices_per_kwh, fleet, c)
    no_export = replace(fleet, discharge_limit_kw=np.zeros(fleet.count))
    same_peak = replace(c, import_limit_kw=min(c.import_limit_kw, float(once["grid_import_kw"].max())))
    return {"charge at once": once, "charge at the best hours": optimize_fleet(prices_per_kwh, no_export, c), "also feed the grid": optimize_fleet(prices_per_kwh, fleet, c),
            "feed the grid, no higher peak": optimize_fleet(prices_per_kwh, fleet, same_peak)}

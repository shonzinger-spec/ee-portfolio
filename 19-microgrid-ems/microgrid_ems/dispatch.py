"""Hourly mixed-integer microgrid dispatch using SciPy's HiGHS MILP solver."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

HOURS = 24


@dataclass(frozen=True)
class DispatchConfig:
    diesel_max_kw: float = 500.0
    diesel_min_kw: float = 50.0
    grid_import_max_kw: float = 600.0
    battery_energy_kwh: float = 250.0
    battery_power_kw: float = 100.0
    soc_min_fraction: float = 0.20
    soc_max_fraction: float = 0.90
    initial_soc_fraction: float = 0.50
    charge_efficiency: float = 0.95
    discharge_efficiency: float = 0.95
    diesel_fuel_cost_per_kwh: float = 0.31
    diesel_fixed_cost_per_hour: float = 15.0
    diesel_start_cost: float = 30.0
    battery_throughput_cost_per_kwh: float = 0.035
    unserved_energy_cost_per_kwh: float = 10000.0

    def __post_init__(self):
        if not all(np.isfinite(value) for value in vars(self).values()):
            raise ValueError("configuration values must be finite")
        if min(self.diesel_max_kw, self.grid_import_max_kw,
               self.battery_energy_kwh, self.battery_power_kw) < 0:
            raise ValueError("equipment ratings cannot be negative")
        if not 0 <= self.diesel_min_kw <= self.diesel_max_kw:
            raise ValueError("diesel minimum must be between zero and maximum")
        if not 0 <= self.soc_min_fraction < self.soc_max_fraction <= 1:
            raise ValueError("SOC bounds must satisfy 0 <= min < max <= 1")
        if not self.soc_min_fraction <= self.initial_soc_fraction <= self.soc_max_fraction:
            raise ValueError("initial SOC must lie within configured limits")
        if not 0 < self.charge_efficiency <= 1 or not 0 < self.discharge_efficiency <= 1:
            raise ValueError("battery efficiencies must lie in (0, 1]")
        if min(self.diesel_fuel_cost_per_kwh, self.diesel_fixed_cost_per_hour,
               self.diesel_start_cost, self.battery_throughput_cost_per_kwh,
               self.unserved_energy_cost_per_kwh) < 0:
            raise ValueError("cost coefficients cannot be negative")


@dataclass(frozen=True)
class DispatchInputs:
    load_kw: np.ndarray
    solar_available_kw: np.ndarray
    grid_price_per_kwh: np.ndarray

    def __post_init__(self):
        for field_name in ("load_kw", "solar_available_kw", "grid_price_per_kwh"):
            values = np.asarray(getattr(self, field_name), dtype=float)
            if values.shape != (HOURS,) or not np.all(np.isfinite(values)):
                raise ValueError(f"{field_name} must contain {HOURS} finite hourly values")
            if np.any(values < 0):
                raise ValueError(f"{field_name} cannot contain negative values")
            object.__setattr__(self, field_name, values.copy())


def example_inputs():
    """Deterministic industrial load, solar profile, and time-of-use tariff."""
    hour = np.arange(HOURS)
    load = 350.0 + 38.0 * np.sin(2 * np.pi * (hour - 7) / HOURS)
    load += 18.0 * np.sin(4 * np.pi * hour / HOURS)
    solar = 240.0 * np.maximum(0.0, np.sin(np.pi * (hour - 6) / 12.0))
    price = np.full(HOURS, 0.115)
    price[(hour >= 7) & (hour < 10)] = 0.19
    price[(hour >= 16) & (hour < 21)] = 0.48
    price[(hour >= 21) | (hour < 6)] = 0.085
    return DispatchInputs(np.maximum(load, 0.0), solar, price)


def _layout():
    names = ("diesel_kw", "grid_kw", "charge_kw", "discharge_kw",
             "curtail_kw", "unserved_kw", "soc_kwh", "diesel_on",
             "diesel_start", "charge_on", "discharge_on")
    sizes = {name: (HOURS + 1 if name == "soc_kwh" else HOURS) for name in names}
    starts = {}
    cursor = 0
    for name in names:
        starts[name] = slice(cursor, cursor + sizes[name])
        cursor += sizes[name]
    return starts, cursor


def solve_dispatch(inputs=None, config=DispatchConfig()):
    """Minimize daily energy/fuel/startup/degradation/unserved-load costs.

    Decision intervals are one hour. SOC variables describe interval boundaries;
    for each hour, E[t+1] = E[t] + eta_c*P_charge - P_discharge/eta_d.
    No grid export is modeled. A high-cost load-shed variable keeps the MILP
    feasible when all available supply is insufficient, while exposing the gap.
    """
    if inputs is None:
        inputs = example_inputs()
    indices, variable_count = _layout()
    objective = np.zeros(variable_count)
    lower = np.zeros(variable_count)
    upper = np.full(variable_count, np.inf)
    integrality = np.zeros(variable_count, dtype=np.uint8)

    diesel = indices["diesel_kw"]
    grid = indices["grid_kw"]
    charge = indices["charge_kw"]
    discharge = indices["discharge_kw"]
    curtail = indices["curtail_kw"]
    unserved = indices["unserved_kw"]
    soc = indices["soc_kwh"]
    diesel_on = indices["diesel_on"]
    diesel_start = indices["diesel_start"]
    charge_on = indices["charge_on"]
    discharge_on = indices["discharge_on"]

    upper[diesel] = config.diesel_max_kw
    upper[grid] = config.grid_import_max_kw
    upper[charge] = config.battery_power_kw
    upper[discharge] = config.battery_power_kw
    upper[curtail] = inputs.solar_available_kw
    upper[unserved] = inputs.load_kw
    lower[soc] = config.soc_min_fraction * config.battery_energy_kwh
    upper[soc] = config.soc_max_fraction * config.battery_energy_kwh
    lower[soc.start] = upper[soc.start] = (
        config.initial_soc_fraction * config.battery_energy_kwh)
    lower[soc.stop - 1] = upper[soc.stop - 1] = (
        config.initial_soc_fraction * config.battery_energy_kwh)
    for binary in (diesel_on, diesel_start, charge_on, discharge_on):
        upper[binary] = 1.0
        integrality[binary] = 1

    objective[diesel] = config.diesel_fuel_cost_per_kwh
    objective[grid] = inputs.grid_price_per_kwh
    objective[charge] = config.battery_throughput_cost_per_kwh
    objective[discharge] = config.battery_throughput_cost_per_kwh
    objective[unserved] = config.unserved_energy_cost_per_kwh
    objective[diesel_on] = config.diesel_fixed_cost_per_hour
    objective[diesel_start] = config.diesel_start_cost

    row_indices = []
    column_indices = []
    coefficients = []
    row_lower = []
    row_upper = []

    def add_constraint(terms, lower_bound=-np.inf, upper_bound=np.inf):
        row = len(row_lower)
        for column, coefficient in terms.items():
            if coefficient != 0.0:
                row_indices.append(row)
                column_indices.append(column)
                coefficients.append(coefficient)
        row_lower.append(lower_bound)
        row_upper.append(upper_bound)

    for hour in range(HOURS):
        # Supply + shed + solar available = load + charging + curtailment.
        add_constraint({diesel.start + hour: 1.0, grid.start + hour: 1.0,
                        discharge.start + hour: 1.0, unserved.start + hour: 1.0,
                        charge.start + hour: -1.0, curtail.start + hour: -1.0},
                       inputs.load_kw[hour] - inputs.solar_available_kw[hour],
                       inputs.load_kw[hour] - inputs.solar_available_kw[hour])
        # Diesel minimum stable output and maximum rating when online.
        add_constraint({diesel.start + hour: 1.0, diesel_on.start + hour:
                        -config.diesel_max_kw}, upper_bound=0.0)
        add_constraint({diesel.start + hour: 1.0, diesel_on.start + hour:
                        -config.diesel_min_kw}, lower_bound=0.0)
        # Startup indicator is on whenever unit changes from off to on.
        start_terms = {diesel_start.start + hour: 1.0,
                       diesel_on.start + hour: -1.0}
        if hour > 0:
            start_terms[diesel_on.start + hour - 1] = 1.0
        add_constraint(start_terms, lower_bound=0.0)
        # Charge and discharge are mutually exclusive in each interval.
        add_constraint({charge.start + hour: 1.0,
                        charge_on.start + hour: -config.battery_power_kw}, upper_bound=0.0)
        add_constraint({discharge.start + hour: 1.0,
                        discharge_on.start + hour: -config.battery_power_kw}, upper_bound=0.0)
        add_constraint({charge_on.start + hour: 1.0,
                        discharge_on.start + hour: 1.0}, upper_bound=1.0)
        # State of charge is energy at each interval boundary, in kWh.
        add_constraint({soc.start + hour + 1: 1.0, soc.start + hour: -1.0,
                        charge.start + hour: -config.charge_efficiency,
                        discharge.start + hour: 1.0 / config.discharge_efficiency},
                       0.0, 0.0)

    matrix = coo_matrix((coefficients, (row_indices, column_indices)),
                        shape=(len(row_lower), variable_count)).tocsc()
    result = milp(objective, integrality=integrality, bounds=Bounds(lower, upper),
                  constraints=LinearConstraint(matrix, np.asarray(row_lower),
                                               np.asarray(row_upper)),
                  options={"presolve": True, "mip_rel_gap": 0.0})
    if not result.success or result.x is None:
        raise RuntimeError(f"MILP solve failed (status={result.status}): {result.message}")
    values = result.x
    dispatch = {name: values[interval].copy() for name, interval in indices.items()}
    dispatch["hour"] = np.arange(HOURS)
    dispatch["solar_used_kw"] = inputs.solar_available_kw - dispatch["curtail_kw"]
    dispatch["objective_cost"] = float(result.fun)
    dispatch["solver_message"] = result.message
    return dispatch

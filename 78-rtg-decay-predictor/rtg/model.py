from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

AVOGADRO = 6.02214076e23
PU238_MOLAR_MASS_G_MOL = 238.0496
SECONDS_PER_YEAR = 365.25 * 86400.0
CI_PER_BQ = 1 / 3.7e10
JOULES_PER_MEV = 1.602176634e-13


@dataclass(frozen=True)
class Config:
    fuel_mass_kg: float = 4.0
    pu238_half_life_years: float = 87.7
    decay_energy_mev: float = 5.593
    mission_years: float = 50.0
    sample_interval_years: float = 0.1
    initial_electrical_power_w: float = 120.0
    cold_junction_temperature_k: float = 180.0
    initial_delta_temperature_k: float = 600.0
    thermocouple_pairs: int = 128
    seebeck_v_per_k: float = 200e-6
    seebeck_drift_per_year: float = 0.0008
    seebeck_temp_coeff_per_k: float = -2.0e-4
    resistance_drift_per_year: float = 0.0015
    resistance_temp_coeff_per_k: float = 5.0e-4
    resistance_reference_temperature_k: float = 400.0

    def validate(self) -> None:
        for item in fields(self):
            if not math.isfinite(getattr(self, item.name)):
                raise ValueError(f"{item.name} must be a finite number")
        for name in ("fuel_mass_kg", "pu238_half_life_years", "decay_energy_mev", "mission_years",
                     "sample_interval_years", "initial_electrical_power_w", "initial_delta_temperature_k",
                     "cold_junction_temperature_k", "thermocouple_pairs", "seebeck_v_per_k"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        for name in ("seebeck_drift_per_year", "resistance_drift_per_year"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must not be negative: parts do not improve with age")
        if self.thermocouple_pairs != int(self.thermocouple_pairs):
            raise ValueError("thermocouple_pairs must be a whole number")
        if self.mission_years / self.sample_interval_years > 1_000_000:
            raise ValueError("requested sample count is too large")
        for delta_t in (0.0, self.initial_delta_temperature_k):
            if min(_material_factors(delta_t, self)) <= 0:
                raise ValueError("temperature coefficients make a material property zero or negative")
        if self.thermal_conductance_w_per_k <= 0:
            raise ValueError("initial electrical power is more than this temperature difference can produce from the fuel")

    @property
    def decay_constant_per_year(self) -> float:
        return math.log(2) / self.pu238_half_life_years

    @property
    def decay_constant_per_second(self) -> float:
        return self.decay_constant_per_year / SECONDS_PER_YEAR

    @property
    def initial_activity_bq(self) -> float:
        atoms = self.fuel_mass_kg * 1000 / PU238_MOLAR_MASS_G_MOL * AVOGADRO
        return self.decay_constant_per_second * atoms

    @property
    def initial_thermal_power_w(self) -> float:
        """Every decay releases the same energy, so heat follows activity."""
        return self.initial_activity_bq * self.decay_energy_mev * JOULES_PER_MEV

    @property
    def thermal_power_w_per_g(self) -> float:
        return self.initial_thermal_power_w / (self.fuel_mass_kg * 1000)

    @property
    def initial_open_circuit_voltage_v(self) -> float:
        return (self.thermocouple_pairs * self.seebeck_v_per_k * self.initial_delta_temperature_k
                * _material_factors(self.initial_delta_temperature_k, self)[0])

    @property
    def initial_internal_resistance_ohm(self) -> float:
        """Resistance that gives the stated electrical power at the start."""
        return self.initial_open_circuit_voltage_v**2 / (4 * self.initial_electrical_power_w)

    @property
    def thermal_conductance_w_per_k(self) -> float:
        """Heat that leaks through the thermocouples per kelvin, set by the starting point."""
        carried = _heat_carried_by_current_w(self.initial_delta_temperature_k, self.initial_electrical_power_w, self)
        return (self.initial_thermal_power_w - carried) / self.initial_delta_temperature_k


def _material_factors(delta_t: float, cfg: Config) -> tuple[float, float]:
    """Seebeck coefficient and resistance relative to the reference temperature."""
    offset = cfg.cold_junction_temperature_k + delta_t / 2 - cfg.resistance_reference_temperature_k
    return 1 + cfg.seebeck_temp_coeff_per_k * offset, 1 + cfg.resistance_temp_coeff_per_k * offset


def _heat_carried_by_current_w(delta_t: float, electrical_w: float, cfg: Config) -> float:
    """Peltier heat S*I*Th taken from the hot side, less half of the resistive heat returned to it.

    With a matched load the open-circuit voltage times the current is twice the
    output, and the internal resistive heat equals the output.
    """
    hot_t = cfg.cold_junction_temperature_k + delta_t
    return 2 * electrical_w * hot_t / delta_t - electrical_w / 2


def _electrical(delta_t: float, year: float, cfg: Config) -> tuple[float, float, float, float]:
    """Seebeck coefficient, resistance, open-circuit voltage and matched-load power."""
    seebeck_factor, resistance_factor = _material_factors(delta_t, cfg)
    seebeck = cfg.seebeck_v_per_k * math.exp(-cfg.seebeck_drift_per_year * year) * seebeck_factor
    resistance = (cfg.initial_internal_resistance_ohm * math.exp(cfg.resistance_drift_per_year * year)
                  * resistance_factor / _material_factors(cfg.initial_delta_temperature_k, cfg)[1])
    voltage = cfg.thermocouple_pairs * seebeck * delta_t
    return seebeck, resistance, voltage, voltage**2 / (4 * resistance)


def _solve_delta_t(thermal_w: float, year: float, conductance: float, cfg: Config) -> float:
    """Temperature difference at which the heat leaving the hot side equals the fuel heat."""
    low, high = 0.0, cfg.initial_delta_temperature_k * 1.5
    for _ in range(80):
        middle = (low + high) / 2
        power = _electrical(middle, year, cfg)[3]
        if conductance * middle + _heat_carried_by_current_w(middle, power, cfg) < thermal_w:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def state_at_year(year: float, cfg: Config) -> dict[str, float]:
    cfg.validate()
    if not math.isfinite(year) or year < 0:
        raise ValueError("mission year must be finite and nonnegative")
    decay_fraction = math.exp(-cfg.decay_constant_per_year * year)
    thermal_w = cfg.initial_thermal_power_w * decay_fraction
    delta_t = _solve_delta_t(thermal_w, year, cfg.thermal_conductance_w_per_k, cfg)
    seebeck, resistance, open_circuit_v, max_power_w = _electrical(delta_t, year, cfg)
    cold_t = cfg.cold_junction_temperature_k
    hot_t = cold_t + delta_t
    activity_bq = cfg.initial_activity_bq * decay_fraction
    return {
        "year": year,
        "activity_bq": activity_bq,
        "activity_ci": activity_bq * CI_PER_BQ,
        "heat_fraction": decay_fraction,
        "thermal_power_w": thermal_w,
        "hot_junction_k": hot_t,
        "cold_junction_k": cold_t,
        "delta_temperature_k": delta_t,
        "seebeck_v_per_k": seebeck,
        "seebeck_fraction": seebeck / (cfg.seebeck_v_per_k * _material_factors(cfg.initial_delta_temperature_k, cfg)[0]),
        "internal_resistance_ohm": resistance,
        "open_circuit_voltage_v": open_circuit_v,
        "electrical_power_w": max_power_w,
        "electrical_power_fraction": max_power_w / cfg.initial_electrical_power_w,
        "conversion_efficiency": max_power_w / thermal_w,
        "carnot_limit": delta_t / hot_t,
        "waste_heat_w": thermal_w - max_power_w,
    }


def simulate(cfg: Config = Config()) -> tuple[list[dict[str, float]], dict[str, float]]:
    cfg.validate()
    fresh = replace(cfg, seebeck_drift_per_year=0.0, resistance_drift_per_year=0.0)
    count = math.ceil(cfg.mission_years / cfg.sample_interval_years - 1e-9)
    rows = []
    for i in range(count + 1):
        year = min(i * cfg.sample_interval_years, cfg.mission_years) if i < count else cfg.mission_years
        row = state_at_year(year, cfg)
        row["electrical_fraction_without_aging"] = state_at_year(year, fresh)["electrical_power_fraction"]
        rows.append(row)
    final = rows[-1]
    summary = {
        "initial_activity_bq": rows[0]["activity_bq"],
        "initial_thermal_power_w": rows[0]["thermal_power_w"],
        "fuel_heat_w_per_g": cfg.thermal_power_w_per_g,
        "initial_electrical_power_w": rows[0]["electrical_power_w"],
        "final_activity_bq": final["activity_bq"],
        "final_thermal_power_w": final["thermal_power_w"],
        "final_heat_fraction": final["heat_fraction"],
        "final_electrical_power_w": final["electrical_power_w"],
        "final_electrical_power_fraction": final["electrical_power_fraction"],
        "final_electrical_fraction_without_aging": final["electrical_fraction_without_aging"],
        "final_seebeck_fraction": final["seebeck_fraction"],
        "initial_conversion_efficiency": rows[0]["conversion_efficiency"],
        "final_conversion_efficiency": final["conversion_efficiency"],
        "half_life_years": cfg.pu238_half_life_years,
        "sample_count": len(rows),
    }
    return rows, summary

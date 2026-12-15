from __future__ import annotations

from dataclasses import dataclass
import math

AVOGADRO = 6.02214076e23
PU238_MOLAR_MASS_G_MOL = 238.0496
SECONDS_PER_YEAR = 365.25 * 86400.0
CI_PER_BQ = 1 / 3.7e10


@dataclass(frozen=True)
class Config:
    fuel_mass_kg: float = 4.0
    pu238_half_life_years: float = 87.7
    thermal_power_w_per_g: float = 0.56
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
        for name in ("fuel_mass_kg", "pu238_half_life_years", "thermal_power_w_per_g", "mission_years",
                     "sample_interval_years", "initial_electrical_power_w", "initial_delta_temperature_k",
                     "thermocouple_pairs", "seebeck_v_per_k"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.mission_years / self.sample_interval_years > 1_000_000:
            raise ValueError("requested sample count is too large")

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
        return self.fuel_mass_kg * 1000 * self.thermal_power_w_per_g

    @property
    def initial_open_circuit_voltage_v(self) -> float:
        mean_t = self.cold_junction_temperature_k + self.initial_delta_temperature_k / 2
        s = self.seebeck_v_per_k * (1 + self.seebeck_temp_coeff_per_k *
                                    (mean_t - self.resistance_reference_temperature_k))
        return self.thermocouple_pairs * max(0.0, s) * self.initial_delta_temperature_k

    @property
    def initial_internal_resistance_ohm(self) -> float:
        mean_t = self.cold_junction_temperature_k + self.initial_delta_temperature_k / 2
        temperature_factor = max(0.1, 1 + self.resistance_temp_coeff_per_k *
                                 (mean_t - self.resistance_reference_temperature_k))
        return self.initial_open_circuit_voltage_v**2 / (4 * self.initial_electrical_power_w * temperature_factor)


def state_at_year(year: float, cfg: Config) -> dict[str, float]:
    cfg.validate()
    if year < 0:
        raise ValueError("mission year must be nonnegative")
    decay_fraction = math.exp(-cfg.decay_constant_per_year * year)
    thermal_w = cfg.initial_thermal_power_w * decay_fraction
    # Reduced thermal-resistance network: ΔT² scales with heat throughput so
    # ideal matched-load electrical power scales linearly with isotope heat.
    delta_t = cfg.initial_delta_temperature_k * math.sqrt(decay_fraction)
    cold_t = cfg.cold_junction_temperature_k
    hot_t = cold_t + delta_t
    mean_t = (cold_t + hot_t) / 2
    aging_factor = math.exp(-cfg.seebeck_drift_per_year * year)
    seebeck = cfg.seebeck_v_per_k * aging_factor * (1 + cfg.seebeck_temp_coeff_per_k * (mean_t - cfg.resistance_reference_temperature_k))
    seebeck = max(0.0, seebeck)
    resistance_factor = math.exp(cfg.resistance_drift_per_year * year)
    resistance_factor *= max(0.1, 1 + cfg.resistance_temp_coeff_per_k * (mean_t - cfg.resistance_reference_temperature_k))
    resistance = cfg.initial_internal_resistance_ohm * resistance_factor
    open_circuit_v = cfg.thermocouple_pairs * seebeck * delta_t
    max_power_w = open_circuit_v**2 / (4 * resistance)
    activity_bq = cfg.initial_activity_bq * decay_fraction
    efficiency = max_power_w / thermal_w if thermal_w else 0.0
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
        "seebeck_fraction": seebeck / cfg.seebeck_v_per_k,
        "internal_resistance_ohm": resistance,
        "open_circuit_voltage_v": open_circuit_v,
        "electrical_power_w": max_power_w,
        "electrical_power_fraction": max_power_w / cfg.initial_electrical_power_w,
        "conversion_efficiency": efficiency,
        "waste_heat_w": max(0.0, thermal_w - max_power_w),
    }


def simulate(cfg: Config = Config()) -> tuple[list[dict[str, float]], dict[str, float]]:
    cfg.validate()
    count = round(cfg.mission_years / cfg.sample_interval_years)
    rows = [state_at_year(i * cfg.sample_interval_years, cfg) for i in range(count + 1)]
    rows[-1] = state_at_year(cfg.mission_years, cfg)
    final = rows[-1]
    summary = {
        "initial_activity_bq": rows[0]["activity_bq"],
        "initial_thermal_power_w": rows[0]["thermal_power_w"],
        "initial_electrical_power_w": rows[0]["electrical_power_w"],
        "final_activity_bq": final["activity_bq"],
        "final_thermal_power_w": final["thermal_power_w"],
        "final_electrical_power_w": final["electrical_power_w"],
        "final_electrical_power_fraction": final["electrical_power_fraction"],
        "final_seebeck_fraction": final["seebeck_fraction"],
        "final_conversion_efficiency": final["conversion_efficiency"],
        "half_life_years": cfg.pu238_half_life_years,
        "sample_count": len(rows),
    }
    return rows, summary

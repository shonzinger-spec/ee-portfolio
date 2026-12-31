from __future__ import annotations

from dataclasses import dataclass
import math
import random


SOLAR_CONSTANT_W_M2 = 1361.0
SECONDS_PER_DAY = 86400.0
SECONDS_PER_YEAR = 365.25 * SECONDS_PER_DAY


@dataclass(frozen=True)
class Config:
    duration_days: float = 365.0
    dt_s: float = 300.0
    orbit_period_s: float = 95.0 * 60.0
    sunlit_s: float = 60.0 * 60.0
    initial_distance_au: float = 1.0
    final_distance_au: float = 1.5
    panel_isc_a: float = 40.0
    panel_voc_v: float = 120.0
    diode_voltage_v: float = 3.2
    voltage_temp_coeff_per_c: float = -0.0030
    panel_area_m2: float = 16.0
    initial_degradation: float = 0.02
    aging_rate_per_year: float = 0.015
    radiation_rate_per_year_at_1au: float = 0.005
    orientation_amplitude_rad: float = 0.45
    tracking: str = "estimator"  # or "perturb" for plain perturb-and-observe
    p_and_o_step_v: float = 1.0
    mppt_initial_voltage_v: float = 100.0
    health_check_s: float = 86400.0
    health_check_readings: int = 16  # averaged into one value
    irradiance_sensor_gain: float = 1.0     # 1.01 reads 1% high
    temperature_sensor_bias_c: float = 0.0  # added to the true temperature
    current_noise_sigma_a: float = 0.02
    power_noise_sigma_w: float = 15.0
    seed: int = 74026

    def validate(self) -> None:
        if not all(math.isfinite(v) for v in vars(self).values() if not isinstance(v, str)):
            raise ValueError("every setting must be a finite number")
        if self.tracking not in ("estimator", "perturb"):
            raise ValueError("tracking must be estimator or perturb")
        if self.current_noise_sigma_a < 0 or self.power_noise_sigma_w < 0:
            raise ValueError("noise levels must be nonnegative")
        if self.health_check_readings != int(self.health_check_readings) or self.health_check_readings < 1:
            raise ValueError("health_check_readings must be a positive whole number")
        for name in ("duration_days", "dt_s", "orbit_period_s", "sunlit_s", "initial_distance_au",
                     "final_distance_au", "panel_isc_a", "panel_voc_v", "diode_voltage_v", "panel_area_m2",
                     "aging_rate_per_year", "radiation_rate_per_year_at_1au", "p_and_o_step_v",
                     "mppt_initial_voltage_v", "health_check_s", "irradiance_sensor_gain"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.sunlit_s >= self.orbit_period_s or not 0 <= self.initial_degradation < 1:
            raise ValueError("invalid eclipse interval or initial degradation")
        if not 0 < self.final_distance_au < 100 or not 0 < self.initial_distance_au < 100:
            raise ValueError("heliocentric distances must be within a supported positive range")
        if not math.isclose(round(self.duration_days * SECONDS_PER_DAY / self.dt_s) * self.dt_s,
                            self.duration_days * SECONDS_PER_DAY, abs_tol=1e-6):
            raise ValueError("duration must be an integer multiple of dt")


@dataclass(frozen=True)
class Sample:
    time_days: float
    distance_au: float
    eclipse: bool
    irradiance_w_m2: float
    true_degradation: float
    estimated_degradation: float
    true_mpp_voltage_v: float
    estimated_mpp_voltage_v: float | None  # None in the dark
    operating_voltage_v: float
    power_w: float
    true_mpp_power_w: float
    mppt_voltage_error_v: float | None


def environment(time_s: float, cfg: Config) -> tuple[float, bool, float, float]:
    days = time_s / SECONDS_PER_DAY
    progress = min(1.0, days / cfg.duration_days)
    distance = cfg.initial_distance_au + progress * (cfg.final_distance_au - cfg.initial_distance_au)
    orbit_phase = time_s % cfg.orbit_period_s
    in_eclipse = orbit_phase >= cfg.sunlit_s
    rotation = cfg.orientation_amplitude_rad * math.sin(2 * math.pi * days / 3.0)
    incidence = max(0.0, math.cos(rotation))
    irradiance = solar_irradiance_w_m2(distance, incidence, in_eclipse)
    return irradiance, in_eclipse, distance, rotation


def solar_irradiance_w_m2(distance_au: float, incidence_cosine: float, in_eclipse: bool) -> float:
    if distance_au <= 0 or not 0 <= incidence_cosine <= 1:
        raise ValueError("distance must be positive and incidence cosine in [0, 1]")
    return 0.0 if in_eclipse else SOLAR_CONSTANT_W_M2 * incidence_cosine / distance_au**2


def isc_for_area_a(cfg: Config) -> float:
    # The 40 A reference is for the nominal 16 m^2 equivalent array.
    return cfg.panel_isc_a * cfg.panel_area_m2 / 16.0


def panel_current_a(voltage_v: float, irradiance_w_m2: float, degradation: float,
                    temperature_c: float, cfg: Config) -> float:
    if irradiance_w_m2 <= 1e-9 or voltage_v < 0:
        return 0.0
    g = irradiance_w_m2 / SOLAR_CONSTANT_W_M2
    temp_scale = 1 + cfg.voltage_temp_coeff_per_c * (temperature_c - 25.0)
    a = cfg.diode_voltage_v * max(0.5, (temperature_c + 273.15) / 298.15)
    iph = isc_for_area_a(cfg) * g * max(0.0, 1.0 - degradation)
    voc = cfg.panel_voc_v * temp_scale + a * math.log(max(g * (1.0 - degradation), 1e-9))
    if voc <= 0 or voltage_v >= voc:
        return 0.0
    exponent_voc = min(80.0, voc / a)
    exponent_v = min(80.0, voltage_v / a)
    i0 = iph / max(math.expm1(exponent_voc), 1e-30)
    return max(0.0, iph - i0 * math.expm1(exponent_v))


def panel_voltage_limit(irradiance_w_m2: float, degradation: float, temperature_c: float, cfg: Config) -> float:
    if irradiance_w_m2 <= 1e-9:
        return 0.0
    g = irradiance_w_m2 / SOLAR_CONSTANT_W_M2
    a = cfg.diode_voltage_v * max(0.5, (temperature_c + 273.15) / 298.15)
    return max(0.0, cfg.panel_voc_v * (1 + cfg.voltage_temp_coeff_per_c * (temperature_c - 25))
               + a * math.log(max(g * (1 - degradation), 1e-9)))


def panel_power_w(voltage_v: float, irradiance_w_m2: float, degradation: float,
                  temperature_c: float, cfg: Config) -> float:
    return voltage_v * panel_current_a(voltage_v, irradiance_w_m2, degradation, temperature_c, cfg)


def find_mpp(irradiance_w_m2: float, degradation: float, temperature_c: float, cfg: Config) -> tuple[float, float]:
    """Exact peak of the single-diode curve.

    dP/dV = 0 gives u + ln(1 + u) = Voc/a with u = V/a, solved by Newton's method.
    """
    voc = panel_voltage_limit(irradiance_w_m2, degradation, temperature_c, cfg)
    if voc <= 0:
        return 0.0, 0.0
    a = cfg.diode_voltage_v * max(0.5, (temperature_c + 273.15) / 298.15)
    ratio = voc / a
    u = 0.9 * ratio
    for _ in range(6):
        u -= (u + math.log1p(u) - ratio) / (1 + 1 / (1 + u))
    voltage = max(0.0, u * a)
    return voltage, panel_power_w(voltage, irradiance_w_m2, degradation, temperature_c, cfg)


def scalar_kalman_update(x: float, covariance: float, innovation: float, sensitivity: float,
                         measurement_variance: float) -> tuple[float, float]:
    gain = covariance * sensitivity / (sensitivity ** 2 * covariance + measurement_variance)
    return x + gain * innovation, max(1e-12, (1 - gain * sensitivity) * covariance)


class Estimator:
    """Works only from sensor readings and its own panel model.

    Filter 1 tracks lost current (degradation) from a brief reading at half the
    open-circuit voltage, where current hardly depends on temperature.
    Filter 2 tracks a voltage correction: the gap between the peak-power voltage
    the panel model predicts and where the measured power slope is zero.
    """

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.degradation, self.degradation_var = 0.0, 0.25
        self.offset_v, self.offset_var = 0.0, 25.0

    def model_mpp_v(self, irradiance: float, temperature: float) -> float:
        return find_mpp(irradiance, self.degradation, temperature, self.cfg)[0]

    def mpp_v(self, irradiance: float, temperature: float) -> float:
        limit = panel_voltage_limit(irradiance, self.degradation, temperature, self.cfg)
        return min(max(0.0, self.model_mpp_v(irradiance, temperature) + self.offset_v), max(0.0, limit - 0.5))

    def check_health(self, voltage: float, current: float, irradiance: float, temperature: float, elapsed_s: float) -> None:
        def model(d: float) -> float:
            return panel_current_a(voltage, irradiance, d, temperature, self.cfg)
        eps = 1e-5
        slope = (model(self.degradation + eps) - model(self.degradation - eps)) / (2 * eps)
        self.degradation_var += 1e-7 * elapsed_s / SECONDS_PER_DAY
        noise = max(self.cfg.current_noise_sigma_a ** 2 / self.cfg.health_check_readings, 1e-6)
        self.degradation, self.degradation_var = scalar_kalman_update(
            self.degradation, self.degradation_var, current - model(self.degradation), slope, noise)
        self.degradation = min(0.8, max(0.0, self.degradation))

    def observe_slope(self, first: tuple[float, float], second: tuple[float, float], irradiance: float,
                      temperature: float, elapsed_s: float) -> None:
        """Two (voltage, power) readings a small step apart under the same light."""
        step = second[0] - first[0]
        if abs(step) < 0.5:
            return
        middle = 0.5 * (first[0] + second[0])
        slope = (second[1] - first[1]) / step
        peak = self.model_mpp_v(irradiance, temperature)

        def model(offset: float) -> float:  # panel curve shifted along the voltage axis
            def power(v: float) -> float:
                return panel_power_w(max(0.0, v - offset), irradiance, self.degradation, temperature, self.cfg)
            return (power(middle + 0.5) - power(middle - 0.5))
        sensitivity = (model(self.offset_v + 0.1) - model(self.offset_v - 0.1)) / 0.2
        self.offset_var += 1e-3 * elapsed_s / SECONDS_PER_DAY
        noise = (self.cfg.power_noise_sigma_w ** 2 + (peak * self.cfg.current_noise_sigma_a) ** 2 + 1.0) * 2 / step ** 2
        self.offset_v, self.offset_var = scalar_kalman_update(
            self.offset_v, self.offset_var, slope - model(self.offset_v), sensitivity, noise)


def simulate(cfg: Config = Config(), sample_every_steps: int = 288) -> tuple[list[Sample], dict[str, float]]:
    cfg.validate()
    if sample_every_steps < 1:
        raise ValueError("sample_every_steps must be positive")
    rng = random.Random(cfg.seed)
    steps = round(cfg.duration_days * SECONDS_PER_DAY / cfg.dt_s)
    true_deg = cfg.initial_degradation
    estimator = Estimator(cfg)
    operating_v = cfg.mppt_initial_voltage_v
    previous: tuple[float, float] | None = None  # last (voltage, power) near the peak in this pass of sunlight
    previous_t = last_check_t = 0.0
    next_check_t = 0.0
    direction = 1.0
    collected_j = available_j = squared_error = 0.0
    lit_steps = 0
    worst_error = 0.0
    samples: list[Sample] = []
    for n in range(steps + 1):
        t = n * cfg.dt_s
        irradiance, eclipse, distance, _ = environment(t, cfg)
        panel_temp = 10.0 if eclipse else 25.0 + 25.0 * min(1.0, irradiance / SOLAR_CONSTANT_W_M2)
        lit = irradiance > 0.10 * SOLAR_CONSTANT_W_M2
        true_vmp, true_pmax = find_mpp(irradiance, true_deg, panel_temp, cfg)
        estimate: float | None = None
        measured_power = 0.0
        if lit:
            seen_light = irradiance * cfg.irradiance_sensor_gain
            seen_temp = panel_temp + cfg.temperature_sensor_bias_c
            checking = cfg.tracking == "estimator" and t >= next_check_t
            if checking:
                operating_v = 0.5 * panel_voltage_limit(seen_light, estimator.degradation, seen_temp, cfg)
            elif cfg.tracking == "estimator":
                operating_v = max(0.0, estimator.mpp_v(seen_light, seen_temp) + direction * cfg.p_and_o_step_v)
                direction = -direction

            # The panel and its sensors.
            true_current = panel_current_a(operating_v, irradiance, true_deg, panel_temp, cfg)
            noise = cfg.current_noise_sigma_a / (math.sqrt(cfg.health_check_readings) if checking else 1.0)
            measured_current = max(0.0, true_current + rng.gauss(0, noise))
            measured_power = max(0.0, operating_v * measured_current + rng.gauss(0, cfg.power_noise_sigma_w))
            applied_v = operating_v

            if checking:
                estimator.check_health(operating_v, measured_current, seen_light, seen_temp, t - last_check_t)
                last_check_t, next_check_t = t, t + cfg.health_check_s
                previous = None
            elif cfg.tracking == "estimator":
                if previous is not None:
                    estimator.observe_slope(previous, (operating_v, measured_power), seen_light, seen_temp, t - previous_t)
                previous, previous_t = (operating_v, measured_power), t
            else:
                if previous is not None and measured_power < previous[1]:  # the last step lost power
                    direction = -direction
                if measured_current < 5 * cfg.current_noise_sigma_a:
                    direction = -1.0  # above the open-circuit voltage: no current, so back down
                previous = (operating_v, measured_power)
                operating_v = max(0.0, operating_v + direction * cfg.p_and_o_step_v)

            estimate = estimator.mpp_v(seen_light, seen_temp) if cfg.tracking == "estimator" else operating_v
            error = abs(estimate - true_vmp)
            collected_j += applied_v * true_current * cfg.dt_s
            available_j += true_pmax * cfg.dt_s
            lit_steps += 1
            squared_error += error ** 2
            if t >= SECONDS_PER_DAY:
                worst_error = max(worst_error, error)
        else:
            previous = None  # readings either side of an eclipse are not comparable
            applied_v = 0.0
        if n % sample_every_steps == 0 or n == steps:
            samples.append(Sample(t / SECONDS_PER_DAY, distance, eclipse, irradiance, true_deg, estimator.degradation,
                                  true_vmp, estimate, applied_v, measured_power, true_pmax,
                                  None if estimate is None else abs(estimate - true_vmp)))
        if n < steps:
            true_deg = min(0.95, true_deg + (cfg.aging_rate_per_year + cfg.radiation_rate_per_year_at_1au / max(distance**2, 0.01)) * cfg.dt_s / SECONDS_PER_YEAR)
    summary = {
        "samples": len(samples),
        "steps": steps,
        "initial_degradation": cfg.initial_degradation,
        "final_true_degradation": true_deg,
        "final_estimated_degradation": estimator.degradation,
        "final_degradation_abs_error": abs(estimator.degradation - true_deg),
        "mpp_voltage_rms_error_v": math.sqrt(squared_error / lit_steps) if lit_steps else math.nan,
        "max_mpp_voltage_error_after_day_1_v": worst_error,
        "energy_captured_fraction": collected_j / available_j if available_j else math.nan,
        "final_distance_au": cfg.final_distance_au,
        "sunlit_fraction": cfg.sunlit_s / cfg.orbit_period_s,
    }
    return samples, summary

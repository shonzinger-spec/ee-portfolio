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
    p_and_o_step_v: float = 1.0
    mppt_initial_voltage_v: float = 100.0
    current_noise_sigma_a: float = 0.02
    power_noise_sigma_w: float = 15.0
    seed: int = 74026

    def validate(self) -> None:
        for name in ("duration_days", "dt_s", "orbit_period_s", "sunlit_s", "initial_distance_au",
                     "final_distance_au", "panel_isc_a", "panel_voc_v", "diode_voltage_v", "panel_area_m2",
                     "aging_rate_per_year", "radiation_rate_per_year_at_1au", "p_and_o_step_v"):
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
    estimated_mpp_voltage_v: float
    operating_voltage_v: float
    power_w: float
    true_mpp_power_w: float
    mppt_voltage_error_v: float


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


def find_mpp(irradiance_w_m2: float, degradation: float, temperature_c: float,
             cfg: Config, points: int = 160) -> tuple[float, float]:
    voc = panel_voltage_limit(irradiance_w_m2, degradation, temperature_c, cfg)
    if voc <= 0:
        return 0.0, 0.0
    best_v, best_p = 0.0, -1.0
    for i in range(points + 1):
        v = voc * i / points
        p = panel_power_w(v, irradiance_w_m2, degradation, temperature_c, cfg)
        if p > best_p:
            best_v, best_p = v, p
    return best_v, best_p


def scalar_ekf_update(x: float, covariance: float, measurement: float, model, derivative,
                      process_variance: float, measurement_variance: float,
                      lower: float, upper: float) -> tuple[float, float]:
    p = covariance + process_variance
    h = derivative(x)
    innovation = measurement - model(x)
    gain = p * h / (h * h * p + measurement_variance)
    estimate = min(upper, max(lower, x + gain * innovation))
    return estimate, max(1e-12, (1 - gain * h) * p)


def simulate(cfg: Config = Config(), sample_every_steps: int = 288) -> tuple[list[Sample], dict[str, float]]:
    cfg.validate()
    if sample_every_steps < 1:
        raise ValueError("sample_every_steps must be positive")
    rng = random.Random(cfg.seed)
    steps = round(cfg.duration_days * SECONDS_PER_DAY / cfg.dt_s)
    true_deg = cfg.initial_degradation
    degradation_hat = 0.0
    degradation_cov = 0.01
    vmp_hat = cfg.mppt_initial_voltage_v
    vmp_cov = 100.0
    operating_v = cfg.mppt_initial_voltage_v
    previous_power = None
    previous_voltage = None
    direction = 1.0
    samples: list[Sample] = []
    for n in range(steps + 1):
        t = n * cfg.dt_s
        irradiance, eclipse, distance, _ = environment(t, cfg)
        panel_temp = 25.0 + (25.0 * min(1.0, irradiance / SOLAR_CONSTANT_W_M2) if not eclipse else -15.0)
        voc_hat = panel_voltage_limit(irradiance, degradation_hat, panel_temp, cfg)
        if irradiance > 1e-6:
            operating_v = min(max(0.0, operating_v), max(0.0, panel_voltage_limit(irradiance, true_deg, panel_temp, cfg) - 0.5))
        true_current = panel_current_a(operating_v, irradiance, true_deg, panel_temp, cfg)
        measured_current = max(0.0, true_current + rng.gauss(0, cfg.current_noise_sigma_a)) if irradiance > 0 else 0.0
        measured_power = max(0.0, operating_v * measured_current + rng.gauss(0, cfg.power_noise_sigma_w)) if irradiance > 0 else 0.0

        # Outer scalar EKF estimates slow degradation from measured array current.
        if irradiance > 0.10 * SOLAR_CONSTANT_W_M2 and operating_v < voc_hat:
            def current_model(d: float) -> float:
                return panel_current_a(operating_v, irradiance, d, panel_temp, cfg)
            eps = 1e-5
            derivative = (current_model(min(0.95, degradation_hat + eps)) -
                          current_model(max(0.0, degradation_hat - eps))) / (2 * eps)
            degradation_hat, degradation_cov = scalar_ekf_update(
                degradation_hat, degradation_cov, measured_current, current_model, lambda _d: derivative,
                process_variance=2e-8 * cfg.dt_s / 300.0,
                measurement_variance=max(cfg.current_noise_sigma_a**2, 1e-6), lower=0.0, upper=0.8)

        # Inner scalar EKF tracks the peak-power voltage from nonlinear power observations.
        if irradiance > 0.10 * SOLAR_CONSTANT_W_M2 and voc_hat > 1:
            vmp_model = 0.90 * voc_hat
            vmp_pred = 0.8 * vmp_hat + 0.2 * vmp_model
            pmax_est = isc_for_area_a(cfg) * (irradiance / SOLAR_CONSTANT_W_M2) * (1 - degradation_hat) * voc_hat * 0.78
            curvature_shape = lambda vm: pmax_est * (operating_v / max(vm, 1e-3)) * math.exp(1 - operating_v / max(vm, 1e-3))
            def p_derivative(vm: float) -> float:
                ratio = operating_v / max(vm, 1e-3)
                return curvature_shape(vm) * (ratio - 1) / max(vm, 1e-3)
            vmp_hat, vmp_cov = scalar_ekf_update(vmp_pred, vmp_cov, measured_power, curvature_shape,
                                                  p_derivative, process_variance=0.25,
                                                  measurement_variance=max(cfg.power_noise_sigma_w**2, 1.0),
                                                  lower=0.0, upper=max(voc_hat, 1.0))

        true_vmp, true_pmax = find_mpp(irradiance, true_deg, panel_temp, cfg)
        if irradiance > 0.10 * SOLAR_CONSTANT_W_M2 and true_vmp > 0:
            if previous_power is not None and previous_voltage is not None:
                delta_v = operating_v - previous_voltage
                delta_p = measured_power - previous_power
                if delta_p * delta_v < 0:
                    direction *= -1.0
            # P&O perturbs the operating point; EKF remains an independent MPP-voltage estimate.
            operating_v = min(max(0.0, operating_v + direction * cfg.p_and_o_step_v), max(0.0, voc_hat - 0.5))
            previous_power, previous_voltage = measured_power, operating_v - direction * cfg.p_and_o_step_v
        if n % sample_every_steps == 0 or n == steps:
            samples.append(Sample(t / SECONDS_PER_DAY, distance, eclipse, irradiance, true_deg, degradation_hat,
                                  true_vmp, vmp_hat, operating_v, measured_power, true_pmax,
                                  abs(vmp_hat - true_vmp) if true_vmp > 0 else 0.0))
        if n < steps:
            true_deg = min(0.95, true_deg + (cfg.aging_rate_per_year + cfg.radiation_rate_per_year_at_1au / max(distance**2, 0.01)) * cfg.dt_s / SECONDS_PER_YEAR)
    summary = {
        "samples": len(samples),
        "steps": steps,
        "initial_degradation": cfg.initial_degradation,
        "final_true_degradation": true_deg,
        "final_estimated_degradation": degradation_hat,
        "final_degradation_abs_error": abs(degradation_hat - true_deg),
        "max_sampled_mpp_voltage_error_v": max(s.mppt_voltage_error_v for s in samples),
        "final_distance_au": cfg.final_distance_au,
        "sunlit_fraction": cfg.sunlit_s / cfg.orbit_period_s,
    }
    return samples, summary

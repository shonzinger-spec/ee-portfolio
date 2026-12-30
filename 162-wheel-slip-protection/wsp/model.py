"""Single axle wheel/vehicle dynamics with a sampled torque cap."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Surface:
    name: str
    start_s: float
    end_s: float
    mu_peak: float
    slip_at_peak: float
    sliding_fraction: float = 0.20

    def validate(self) -> None:
        if not self.name or not all(math.isfinite(v) for v in (self.start_s, self.end_s, self.mu_peak, self.slip_at_peak)):
            raise ValueError("surface fields must be finite and named")
        if self.start_s < 0 or self.end_s <= self.start_s or self.mu_peak <= 0 or self.slip_at_peak <= 0:
            raise ValueError("surface interval, peak adhesion and peak slip must be positive")
        if not 0 <= self.sliding_fraction < 1:
            raise ValueError("sliding_fraction must lie in [0, 1)")


@dataclass(frozen=True)
class Config:
    dt_s: float = 0.001
    duration_s: float = 8.0
    wheel_radius_m: float = 0.46
    wheel_inertia_kg_m2: float = 120.0
    equivalent_vehicle_mass_kg: float = 10_000.0
    axle_normal_load_n: float = 90_000.0
    requested_torque_nm: float = 12_000.0
    torque_ramp_s: float = 0.25
    torque_fall_rate_nm_s: float = 1_500_000.0
    actuator_fall_rate_nm_s: float = 2_000_000.0
    actuator_rise_rate_nm_s: float = 60_000.0
    recovery_rate_nm_s: float = 5_000.0
    # After a cut, resume at this fraction of the torque that caused the slip.
    resume_fraction: float = 0.75
    minimum_torque_fraction: float = 0.025
    slip_trigger: float = 0.04
    slip_release: float = 0.02
    slip_speed_trigger_m_s: float = 0.5
    confirm_samples: int = 1
    release_samples: int = 20
    sensor_resolution_m_s: float = 0.002
    sensor_filter_tau_s: float = 0.001
    slip_speed_floor_m_s: float = 1.0
    slip_alarm: float = 0.10
    surfaces: tuple[Surface, ...] = (
        Surface("dry", 0.0, 2.0, 0.32, 0.018),
        Surface("wet", 2.0, 4.0, 0.18, 0.025),
        Surface("leaf", 4.0, 6.0, 0.09, 0.055),
        Surface("ice", 6.0, 8.0, 0.045, 0.075),
    )

    def validate(self) -> None:
        positive = (self.dt_s, self.duration_s, self.wheel_radius_m, self.wheel_inertia_kg_m2,
                    self.equivalent_vehicle_mass_kg, self.axle_normal_load_n, self.requested_torque_nm,
                    self.torque_ramp_s, self.torque_fall_rate_nm_s, self.actuator_fall_rate_nm_s,
                    self.actuator_rise_rate_nm_s, self.slip_trigger, self.slip_speed_trigger_m_s,
                    self.recovery_rate_nm_s, self.sensor_resolution_m_s, self.sensor_filter_tau_s,
                    self.slip_speed_floor_m_s, self.slip_alarm)
        if not all(math.isfinite(v) and v > 0 for v in positive):
            raise ValueError("physical parameters, rates, and thresholds must be finite and positive")
        if not 0 <= self.slip_release < self.slip_trigger:
            raise ValueError("slip trigger must exceed the non-negative release threshold")
        if not 0 < self.minimum_torque_fraction <= 1:
            raise ValueError("minimum_torque_fraction must lie in (0, 1]")
        if not 0 < self.resume_fraction < 1:
            raise ValueError("resume_fraction must lie in (0, 1)")
        for count in (self.confirm_samples, self.release_samples):
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise ValueError("confirm and release sample counts must be positive integers")
        steps = self.duration_s / self.dt_s
        if abs(steps - round(steps)) > 1e-9:
            raise ValueError("duration_s must be an integer multiple of dt_s")
        if not self.surfaces:
            raise ValueError("at least one surface interval is required")
        ordered = sorted(self.surfaces, key=lambda surface: surface.start_s)
        for surface in ordered:
            surface.validate()
        for a, b in zip(ordered, ordered[1:]):
            if not math.isclose(a.end_s, b.start_s, abs_tol=1e-10):
                raise ValueError("surface intervals must be contiguous without overlap")
        if ordered[0].start_s != 0 or not math.isclose(ordered[-1].end_s, self.duration_s, abs_tol=1e-10):
            raise ValueError("surface intervals must cover the full simulation duration")


@dataclass
class Run:
    time_s: np.ndarray
    surface: np.ndarray
    vehicle_speed_m_s: np.ndarray
    wheel_speed_rad_s: np.ndarray
    measured_vehicle_speed_m_s: np.ndarray
    measured_wheel_rim_speed_m_s: np.ndarray
    slip_ratio: np.ndarray
    measured_slip_ratio: np.ndarray
    adhesion_mu: np.ndarray
    requested_torque_nm: np.ndarray
    applied_torque_nm: np.ndarray
    torque_cap_nm: np.ndarray
    controlled: bool


def adhesion_coefficient(slip_ratio: float, surface: Surface) -> float:
    """Stylized single-peak adhesion-creep relation, parameterized per surface."""
    surface.validate()
    return _adhesion(max(float(slip_ratio), 0.0), surface)


def _adhesion(slip_ratio: float, surface: Surface) -> float:
    x = slip_ratio / surface.slip_at_peak
    peak_shape = x * math.exp(max(-50.0, 1.0 - x))
    if x <= 1.0:
        shape = peak_shape
    else:
        shape = surface.sliding_fraction + (1.0 - surface.sliding_fraction) * peak_shape
    return surface.mu_peak * shape


def _step_plant(vehicle: float, omega: float, torque: float, surface: Surface, config: Config) -> tuple[float, float]:
    """Advance wheel and vehicle by one control sample.

    The rail force depends on slip alone and acts in the direction that reduces it, so a wheel
    whose torque has been cut slows down and grips again. Near zero slip that force is very
    stiff, so the sample is divided until the slip error shrinks by at most 40% per step.
    """
    radius, load = config.wheel_radius_m, config.axle_normal_load_n
    stiffness = (surface.mu_peak * math.e / surface.slip_at_peak * load / config.slip_speed_floor_m_s
                 * (radius**2 / config.wheel_inertia_kg_m2 + 1 / config.equivalent_vehicle_mass_kg))
    parts = max(1, math.ceil(config.dt_s * stiffness / 0.4))
    h = config.dt_s / parts
    for _ in range(parts):
        creep = (radius * omega - vehicle) / max(vehicle, config.slip_speed_floor_m_s)
        force = math.copysign(_adhesion(abs(creep), surface) * load, creep)
        vehicle += h * force / config.equivalent_vehicle_mass_kg
        omega += h * (torque - force * radius) / config.wheel_inertia_kg_m2
    return vehicle, omega


def _quantize(speed: float, resolution: float) -> float:
    return round(max(speed, 0.0) / resolution) * resolution


def run(config: Config, *, controlled: bool) -> Run:
    config.validate()
    steps = int(round(config.duration_s / config.dt_s))
    time = np.arange(steps + 1, dtype=np.float64) * config.dt_s
    schedule = sorted(config.surfaces, key=lambda surface: surface.start_s)
    surfaces = np.empty(steps + 1, dtype=object)
    vehicle = np.zeros(steps + 1)
    omega = np.zeros(steps + 1)
    v_sensor = np.zeros(steps + 1)
    wheel_sensor = np.zeros(steps + 1)
    slip = np.zeros(steps + 1)
    slip_meas = np.zeros(steps + 1)
    mu_hist = np.zeros(steps + 1)
    torque_request = np.zeros(steps + 1)
    torque_applied = np.zeros(steps + 1)
    torque_cap = np.full(steps + 1, config.requested_torque_nm)
    filtered_vehicle = 0.0
    filtered_wheel = 0.0
    cap = config.requested_torque_nm
    motor_torque = 0.0
    high_count = low_count = 0
    limiting = False
    torque_at_slip = config.requested_torque_nm
    filter_alpha = config.dt_s / (config.sensor_filter_tau_s + config.dt_s)
    surface_idx = 0

    for k in range(steps):
        t = time[k]
        while surface_idx < len(schedule)-1 and t >= schedule[surface_idx].end_s - 1e-9:
            surface_idx += 1
        surface = schedule[surface_idx]
        surfaces[k] = surface.name
        raw_v = _quantize(vehicle[k], config.sensor_resolution_m_s)
        raw_w = _quantize(config.wheel_radius_m * omega[k], config.sensor_resolution_m_s)
        filtered_vehicle += filter_alpha * (raw_v - filtered_vehicle)
        filtered_wheel += filter_alpha * (raw_w - filtered_wheel)
        sensed_slip_speed = filtered_wheel - filtered_vehicle
        sensed_slip = max(sensed_slip_speed, 0.0) / max(filtered_vehicle, config.slip_speed_floor_m_s)
        slip_speed = config.wheel_radius_m * omega[k] - vehicle[k]
        slip_ratio = max(slip_speed, 0.0) / max(vehicle[k], config.slip_speed_floor_m_s)
        requested = config.requested_torque_nm * min(1.0, (t + config.dt_s) / config.torque_ramp_s)

        if controlled:
            if sensed_slip > config.slip_trigger or sensed_slip_speed > config.slip_speed_trigger_m_s:
                high_count += 1
                low_count = 0
                if high_count >= config.confirm_samples and not limiting:
                    limiting = True
                    torque_at_slip = motor_torque
            elif sensed_slip < config.slip_release and sensed_slip_speed < config.slip_speed_trigger_m_s * 0.5:
                low_count += 1
                high_count = 0
                if low_count >= config.release_samples and limiting:
                    limiting = False
                    # The torque that caused the slip marks the available grip.
                    cap = max(cap, config.resume_fraction * torque_at_slip)
            else:
                high_count = max(high_count - 1, 0)
                low_count = 0
            if limiting:
                floor = config.requested_torque_nm * config.minimum_torque_fraction
                cap = max(floor, min(cap, motor_torque) - config.torque_fall_rate_nm_s * config.dt_s)
            else:
                cap = min(config.requested_torque_nm, cap + config.recovery_rate_nm_s * config.dt_s)
        else:
            cap = config.requested_torque_nm
        target_torque = min(requested, cap)
        motor_torque += float(np.clip(target_torque - motor_torque,
                                      -config.actuator_fall_rate_nm_s * config.dt_s,
                                      config.actuator_rise_rate_nm_s * config.dt_s))
        mu = adhesion_coefficient(slip_ratio, surface)
        vehicle[k+1], omega[k+1] = _step_plant(vehicle[k], omega[k], motor_torque, surface, config)

        slip[k] = slip_ratio
        slip_meas[k] = sensed_slip
        mu_hist[k] = mu
        torque_request[k] = requested
        torque_applied[k] = motor_torque
        torque_cap[k] = cap
        v_sensor[k] = filtered_vehicle
        wheel_sensor[k] = filtered_wheel
    surfaces[-1] = schedule[-1].name
    torque_request[-1], torque_applied[-1], torque_cap[-1] = requested, motor_torque, cap
    v_sensor[-1], wheel_sensor[-1], slip_meas[-1] = filtered_vehicle, filtered_wheel, sensed_slip
    mu_hist[-1] = mu
    slip[-1] = max(config.wheel_radius_m*omega[-1] - vehicle[-1], 0.0) / max(vehicle[-1], config.slip_speed_floor_m_s)
    return Run(time, surfaces, vehicle, omega, v_sensor, wheel_sensor, slip, slip_meas, mu_hist,
               torque_request, torque_applied, torque_cap, controlled)


def best_speed_gain(surface: Surface, config: Config) -> float:
    """Speed gained over the interval at peak adhesion, or at full requested torque if that is less."""
    force = min(surface.mu_peak * config.axle_normal_load_n, config.requested_torque_nm / config.wheel_radius_m)
    mass = config.equivalent_vehicle_mass_kg + config.wheel_inertia_kg_m2 / config.wheel_radius_m**2 * (
        force < surface.mu_peak * config.axle_normal_load_n)
    return force / mass * (surface.end_s - surface.start_s)


def _condition_metrics(run_result: Run, config: Config) -> dict[str, dict[str, float]]:
    result = {}
    for surface in config.surfaces:
        mask = (run_result.time_s >= surface.start_s - 1e-9) & (run_result.time_s < surface.end_s - 1e-9)
        if not np.any(mask):
            continue
        result[surface.name] = {
            "peak_slip_ratio": float(np.max(run_result.slip_ratio[mask])),
            "time_above_alarm_s": float(np.count_nonzero(run_result.slip_ratio[mask] > config.slip_alarm) * config.dt_s),
            "mean_traction_torque_nm": float(np.mean(run_result.applied_torque_nm[mask])),
            "vehicle_speed_gain_m_s": (gain := float(run_result.vehicle_speed_m_s[np.flatnonzero(mask)[-1] + 1]
                                                     - run_result.vehicle_speed_m_s[np.flatnonzero(mask)[0]])),
            "share_of_best_speed_gain": gain / best_speed_gain(surface, config),
        }
    return result


def compare(config: Config, fixed: Run, controlled: Run) -> dict:
    return {
        "model": "single_axle_longitudinal_wheel_rail_adhesion_screening_simulation",
        "claim_boundary": "Synthetic traction-only reduced-order model; no braking WSP, train dynamics, calibration, or rail-safety claim.",
        "surface_metrics_fixed_torque": _condition_metrics(fixed, config),
        "surface_metrics_controlled": _condition_metrics(controlled, config),
        "overall_peak_slip_fixed": float(np.max(fixed.slip_ratio)),
        "overall_peak_slip_controlled": float(np.max(controlled.slip_ratio)),
        "overall_time_above_alarm_fixed_s": float(np.count_nonzero(fixed.slip_ratio > config.slip_alarm) * config.dt_s),
        "overall_time_above_alarm_controlled_s": float(np.count_nonzero(controlled.slip_ratio > config.slip_alarm) * config.dt_s),
        "final_vehicle_speed_fixed_m_s": float(fixed.vehicle_speed_m_s[-1]),
        "final_vehicle_speed_controlled_m_s": float(controlled.vehicle_speed_m_s[-1]),
        "torque_cap_active_samples": int(np.count_nonzero(controlled.torque_cap_nm < controlled.requested_torque_nm)),
        "condition_assumptions": [surface.__dict__ for surface in config.surfaces],
        "controller": {"slip_trigger": config.slip_trigger, "slip_release": config.slip_release,
                       "confirm_samples": config.confirm_samples, "release_samples": config.release_samples,
                       "slip_speed_trigger_m_s": config.slip_speed_trigger_m_s,
                       "resume_fraction": config.resume_fraction,
                       "minimum_torque_fraction": config.minimum_torque_fraction,
                       "sensor_resolution_m_s": config.sensor_resolution_m_s,
                       "sensor_filter_tau_s": config.sensor_filter_tau_s},
    }

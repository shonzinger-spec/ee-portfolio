"""Positive-sequence average LCC link model with power feedback control."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class LinkConfig:
    frequency_hz: float
    nominal_line_voltage_kv: float
    transformer_secondary_ratio: float
    line_resistance_ohm: float
    smoothing_inductance_h: float
    commutation_drop_kv: float
    inverter_extinction_deg: float
    rectifier_alpha_min_deg: float
    rectifier_alpha_max_deg: float
    target_power_mw: float
    kp_rad_per_pu: float
    ki_rad_per_pu_s: float
    initial_current_ka: float
    filter_s: float
    dt_s: float
    duration_s: float

    def __post_init__(self) -> None:
        numeric = [self.frequency_hz, self.nominal_line_voltage_kv, self.transformer_secondary_ratio, self.line_resistance_ohm,
                   self.smoothing_inductance_h, self.commutation_drop_kv,
                   self.inverter_extinction_deg, self.rectifier_alpha_min_deg,
                   self.rectifier_alpha_max_deg, self.target_power_mw,
                   self.kp_rad_per_pu, self.ki_rad_per_pu_s,
                   self.initial_current_ka, self.filter_s, self.dt_s, self.duration_s]
        if not np.isfinite(numeric).all():
            raise ValueError("all link settings must be finite")
        if min(self.frequency_hz, self.nominal_line_voltage_kv, self.transformer_secondary_ratio, self.line_resistance_ohm,
               self.smoothing_inductance_h, self.target_power_mw, self.initial_current_ka,
               self.filter_s, self.dt_s, self.duration_s) <= 0:
            raise ValueError("frequency, ratings, dynamics, target, time step, and duration must be positive")
        if self.transformer_secondary_ratio > 1:
            raise ValueError("transformer secondary ratio must be in (0, 1]")
        if self.rectifier_alpha_min_deg <= 0 or self.rectifier_alpha_max_deg >= 90:
            raise ValueError("rectifier alpha bounds must be inside (0, 90) degrees")
        if self.rectifier_alpha_min_deg >= self.rectifier_alpha_max_deg:
            raise ValueError("rectifier alpha bounds are reversed")
        if not self.rectifier_alpha_min_deg < self.inverter_extinction_deg < 90:
            raise ValueError("inverter extinction angle must be between 0 and 90 degrees")
        if self.kp_rad_per_pu < 0 or self.ki_rad_per_pu_s < 0:
            raise ValueError("PI gains must be nonnegative")
        if self.dt_s > self.smoothing_inductance_h / self.line_resistance_ohm:
            raise ValueError("time step is too large for stable forward-Euler link-current integration")


@dataclass(frozen=True)
class Scenario:
    name: str
    phase_angle_disturbance_deg: float
    disturbance_start_s: float
    config: LinkConfig

    def __post_init__(self) -> None:
        if not np.isfinite([self.phase_angle_disturbance_deg, self.disturbance_start_s]).all():
            raise ValueError("scenario values must be finite")
        if not 0 <= self.phase_angle_disturbance_deg <= 35:
            raise ValueError("phase-angle disturbance must be in [0, 35] degrees")
        if not 0 < self.disturbance_start_s < self.config.duration_s:
            raise ValueError("disturbance must occur during the simulation")


def positive_sequence_voltage(line_voltage_kv: float, phase_angle_imbalance_deg: float) -> tuple[complex, float]:
    """Return positive-sequence phase voltage and negative-sequence ratio.

    Phase B and C are displaced by equal/opposite portions of the configured
    disturbance. This is a synthetic unbalanced set, not an AC network solution.
    """
    if line_voltage_kv <= 0 or not np.isfinite([line_voltage_kv, phase_angle_imbalance_deg]).all():
        raise ValueError("line voltage must be positive and inputs finite")
    d = phase_angle_imbalance_deg
    phase = np.deg2rad(np.array([0.0, -120.0 + d, 120.0 - d]))
    phase_v = line_voltage_kv / np.sqrt(3) * np.exp(1j * phase)
    a = np.exp(2j * np.pi / 3)
    v1 = (phase_v[0] + a * phase_v[1] + a**2 * phase_v[2]) / 3
    v2 = (phase_v[0] + a**2 * phase_v[1] + a * phase_v[2]) / 3
    return complex(v1), float(abs(v2) / max(abs(v1), 1e-12))


def firing_schedule(alpha_deg: float, frequency_hz: float, cycles: int = 1) -> list[dict[str, float | int | str]]:
    """Create an ideal interleaved two-bridge, 12-pulse firing event table.

    Each six-pulse bridge fires every 60 electrical degrees. The second bridge
    is offset by 30 degrees, giving 12 events per AC cycle.
    """
    if not 0 < alpha_deg < 90 or frequency_hz <= 0 or cycles < 1:
        raise ValueError("alpha/frequency must be positive and cycles >= 1")
    events = []
    period = 1 / frequency_hz
    for pulse in range(cycles * 12):
        delay_deg = alpha_deg + 30.0 * pulse
        events.append({"cycle": int(delay_deg // 360.0),
                       "bridge": "bridge_a" if pulse % 2 == 0 else "bridge_b",
                       "valve": (pulse // 2) % 6,
                       "electrical_deg": delay_deg % 360.0,
                       "time_s": delay_deg / 360.0 * period})
    return events


def simulate(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    n = int(np.floor(cfg.duration_s / cfg.dt_s)) + 1
    t = np.arange(n) * cfg.dt_s
    alpha_min, alpha_max = np.deg2rad([cfg.rectifier_alpha_min_deg, cfg.rectifier_alpha_max_deg])
    alpha_base = np.deg2rad(20.0)
    alpha = alpha_base
    integral = 0.0
    current = cfg.initial_current_ka
    power_filtered = 0.0
    kconv = 1.35  # average six-pulse bridge coefficient; two series bridges are represented by 2*kconv

    rec_v1 = np.empty(n, dtype=complex)
    inv_v1 = np.empty(n, dtype=complex)
    neg_seq = np.empty(n)
    alpha_trace = np.empty(n)
    current_trace = np.empty(n)
    power_trace = np.empty(n)
    rectifier_vdc = np.empty(n)
    inverter_vdc = np.empty(n)
    angle_trace = np.zeros(n)

    for k, now in enumerate(t):
        angle_deg = scenario.phase_angle_disturbance_deg if now >= scenario.disturbance_start_s else 0.0
        angle_trace[k] = angle_deg
        rec_v1[k], neg_seq[k] = positive_sequence_voltage(cfg.nominal_line_voltage_kv, angle_deg)
        inv_v1[k], _ = positive_sequence_voltage(cfg.nominal_line_voltage_kv, 0.0)
        # Effective line-line voltage is sqrt(3) times positive-sequence phase magnitude.
        v_rec_ll = cfg.transformer_secondary_ratio * np.sqrt(3) * abs(rec_v1[k])
        v_inv_ll = cfg.transformer_secondary_ratio * np.sqrt(3) * abs(inv_v1[k])
        # Two 6-pulse bridges in series; fixed commutation drop is a synthetic average.
        v_rect = 2 * kconv * v_rec_ll * np.cos(alpha) - cfg.commutation_drop_kv
        v_inverter = 2 * kconv * v_inv_ll * np.cos(np.deg2rad(cfg.inverter_extinction_deg))
        p_mw = v_rect * current  # kV * kA = MW
        alpha_trace[k] = np.rad2deg(alpha)
        current_trace[k] = current
        power_trace[k] = p_mw
        rectifier_vdc[k] = v_rect
        inverter_vdc[k] = v_inverter
        if k == n - 1:
            break
        error_pu = (cfg.target_power_mw - power_filtered) / cfg.target_power_mw
        candidate_integral = integral + error_pu * cfg.dt_s
        candidate_alpha = alpha_base - cfg.kp_rad_per_pu * error_pu - cfg.ki_rad_per_pu_s * candidate_integral
        drives_further_into_saturation = ((candidate_alpha < alpha_min and error_pu > 0)
                                          or (candidate_alpha > alpha_max and error_pu < 0))
        if not drives_further_into_saturation:
            integral = candidate_integral
        # Positive power error reduces alpha and raises rectifier DC voltage.
        alpha = float(np.clip(alpha_base - cfg.kp_rad_per_pu * error_pu
                              - cfg.ki_rad_per_pu_s * integral, alpha_min, alpha_max))
        current_dot = (v_rect - v_inverter - cfg.line_resistance_ohm * current) / cfg.smoothing_inductance_h
        current = max(0.0, current + cfg.dt_s * current_dot)
        power_filtered += cfg.dt_s / cfg.filter_s * (p_mw - power_filtered)

    events = firing_schedule(float(alpha_trace[-1]), cfg.frequency_hz, cycles=2)
    pre_mask = (t >= max(0, scenario.disturbance_start_s - 0.2)) & (t < scenario.disturbance_start_s)
    post_mask = t >= min(cfg.duration_s, scenario.disturbance_start_s + 0.4)
    return {
        "scenario": scenario.name,
        "target_power_mw": cfg.target_power_mw,
        "disturbance_deg": scenario.phase_angle_disturbance_deg,
        "disturbance_start_s": scenario.disturbance_start_s,
        "pre_disturbance_mean_power_mw": float(np.mean(power_trace[pre_mask])) if pre_mask.any() else None,
        "post_disturbance_mean_power_mw": float(np.mean(power_trace[post_mask])) if post_mask.any() else None,
        "steady_state_power_error_pct": float((np.mean(power_trace[post_mask]) / cfg.target_power_mw - 1) * 100)
            if post_mask.any() else None,
        "max_negative_sequence_ratio_pct": float(np.max(neg_seq) * 100),
        "min_dc_current_ka": float(np.min(current_trace)),
        "max_dc_current_ka": float(np.max(current_trace)),
        "alpha_min_deg": float(np.min(alpha_trace)),
        "alpha_max_deg": float(np.max(alpha_trace)),
        "firing_events_per_cycle": 12,
        "firing_schedule_first_two_cycles": events,
        "time_s": t,
        "power_mw": power_trace,
        "alpha_deg": alpha_trace,
        "current_ka": current_trace,
        "rectifier_vdc_kv": rectifier_vdc,
        "inverter_vdc_kv": inverter_vdc,
        "negative_sequence_ratio": neg_seq,
        "phase_angle_disturbance_deg": angle_trace,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    cfg = LinkConfig(**{key: value for key, value in data["link"].items()})
    return Scenario(str(data["name"]), float(data["phase_angle_disturbance_deg"]),
                    float(data["disturbance_start_s"]), cfg)

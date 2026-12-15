"""Bergeron traveling-wave simulation with breaker closing-angle control."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class LineConfig:
    nominal_voltage_kv_ll_rms: float
    frequency_hz: float
    length_km: float
    propagation_speed_km_s: float
    surge_impedance_ohm: float
    source_resistance_ohm: float
    load_resistance_ohm: float | None
    dt_s: float
    duration_s: float
    close_time_s: float

    def __post_init__(self) -> None:
        numeric = [self.nominal_voltage_kv_ll_rms, self.frequency_hz, self.length_km,
                   self.propagation_speed_km_s, self.surge_impedance_ohm,
                   self.source_resistance_ohm, self.dt_s, self.duration_s, self.close_time_s]
        if not np.isfinite(numeric).all():
            raise ValueError("line configuration must be finite")
        if min(self.nominal_voltage_kv_ll_rms, self.frequency_hz, self.length_km,
               self.propagation_speed_km_s, self.surge_impedance_ohm,
               self.source_resistance_ohm, self.dt_s, self.duration_s) <= 0:
            raise ValueError("ratings, dimensions, impedances, time step, and duration must be positive")
        if self.load_resistance_ohm is not None and (not np.isfinite(self.load_resistance_ohm)
                                                     or self.load_resistance_ohm <= 0):
            raise ValueError("load resistance must be positive or null for an open end")
        if not 0 <= self.close_time_s < self.duration_s:
            raise ValueError("breaker close time must lie inside the record")
        if not np.isclose(self.close_time_s / self.dt_s,
                          round(self.close_time_s / self.dt_s), atol=1e-9):
            raise ValueError("breaker close time must align to the simulation time step")
        ratio = self.one_way_delay_s / self.dt_s
        if not np.isclose(ratio, round(ratio), atol=1e-9):
            raise ValueError("time step must divide the one-way line travel time exactly")

    @property
    def one_way_delay_s(self) -> float:
        return self.length_km / self.propagation_speed_km_s

    @property
    def delay_samples(self) -> int:
        return int(round(self.one_way_delay_s / self.dt_s))

    @property
    def close_sample(self) -> int:
        return int(round(self.close_time_s / self.dt_s))


@dataclass(frozen=True)
class Scenario:
    name: str
    closing_angle_deg: float
    config: LineConfig

    def __post_init__(self) -> None:
        if not np.isfinite(self.closing_angle_deg) or not 0 <= self.closing_angle_deg < 360:
            raise ValueError("closing angle must be in [0, 360) degrees")


def bergeron_reflection_coefficients(zc_ohm: float, source_ohm: float,
                                     load_ohm: float | None) -> tuple[float, float]:
    """Return source and remote voltage-wave reflection coefficients."""
    if min(zc_ohm, source_ohm) <= 0 or (load_ohm is not None and load_ohm <= 0):
        raise ValueError("impedances must be positive")
    gamma_source = (source_ohm - zc_ohm) / (source_ohm + zc_ohm)
    gamma_load = 1.0 if load_ohm is None else (load_ohm - zc_ohm) / (load_ohm + zc_ohm)
    return gamma_source, gamma_load


def simulate(scenario: Scenario) -> dict[str, Any]:
    """Propagate three uncoupled phase waves with Bergeron delay-line histories."""
    cfg = scenario.config
    t = np.arange(int(np.floor(cfg.duration_s / cfg.dt_s)) + 1) * cfg.dt_s
    n = len(t)
    d = cfg.delay_samples
    vpeak_kv = cfg.nominal_voltage_kv_ll_rms * np.sqrt(2 / 3)
    omega = 2 * np.pi * cfg.frequency_hz
    phase_shifts = np.deg2rad([0.0, -120.0, 120.0])
    gamma_s, gamma_l = bergeron_reflection_coefficients(
        cfg.surge_impedance_ohm, cfg.source_resistance_ohm, cfg.load_resistance_ohm)
    launch = cfg.surge_impedance_ohm / (cfg.source_resistance_ohm + cfg.surge_impedance_ohm)

    source_v = np.zeros((n, 3))
    source_i = np.zeros((n, 3))
    incident = np.zeros((n, 3))
    reflected_source = np.zeros((n, 3))
    incident_load = np.zeros((n, 3))
    reflected_load = np.zeros((n, 3))
    load_v = np.zeros((n, 3))
    load_i = np.zeros((n, 3))
    close = np.zeros(n, dtype=bool)
    close_angle_phase = np.deg2rad(scenario.closing_angle_deg) + phase_shifts
    phase_offset = close_angle_phase - omega * cfg.close_time_s

    for k, now in enumerate(t):
        close[k] = k >= cfg.close_sample
        if k >= d:
            incident_load[k] = incident[k - d]
        reflected_load[k] = gamma_l * incident_load[k]
        if k >= d:
            reflected_source[k] = reflected_load[k - d]
        if close[k]:
            source_v[k] = vpeak_kv * np.sin(omega * now + phase_offset)
            incident[k] = launch * source_v[k] + gamma_s * reflected_source[k]
        else:
            incident[k] = 0.0
        source_i[k] = (incident[k] - reflected_source[k]) / cfg.surge_impedance_ohm
        load_v[k] = incident_load[k] + reflected_load[k]
        load_i[k] = (incident_load[k] - reflected_load[k]) / cfg.surge_impedance_ohm

    phase_to_phase = np.stack([load_v[:, 0] - load_v[:, 1],
                               load_v[:, 1] - load_v[:, 2],
                               load_v[:, 2] - load_v[:, 0]], axis=1)
    close_i = cfg.close_sample
    front_i = min(close_i + d, n - 1)
    first_front = float(np.max(np.abs(load_v[front_i])))
    first_front_phase_a = float(abs(load_v[front_i, 0]))
    return {
        "scenario": scenario.name,
        "nominal_voltage_kv_ll_rms": cfg.nominal_voltage_kv_ll_rms,
        "closing_angle_deg_phase_a": scenario.closing_angle_deg,
        "breaker_close_time_s": cfg.close_sample * cfg.dt_s,
        "line_length_km": cfg.length_km,
        "one_way_delay_s": cfg.one_way_delay_s,
        "delay_samples": d,
        "time_step_s": cfg.dt_s,
        "surge_impedance_ohm": cfg.surge_impedance_ohm,
        "source_reflection_coefficient": gamma_s,
        "load_reflection_coefficient": gamma_l,
        "first_arrival_peak_phase_to_ground_kv": first_front,
        "first_arrival_phase_a_kv": first_front_phase_a,
        "peak_phase_to_ground_kv": float(np.max(np.abs(load_v))),
        "peak_line_to_line_kv": float(np.max(np.abs(phase_to_phase))),
        "first_arrival_time_s": float(t[front_i]),
        "time_s": t,
        "breaker_closed": close,
        "source_emf_kv": source_v,
        "source_current_ka": source_i,
        "load_voltage_kv": load_v,
        "load_current_ka": load_i,
        "phase_to_phase_voltage_kv": phase_to_phase,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    cfg = LineConfig(**data["line"])
    return Scenario(str(data["name"]), float(data["closing_angle_deg"]), cfg)

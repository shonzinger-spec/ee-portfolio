"""Average two-terminal LCC link: current control at the sending end, current takeover at the receiving end."""

from __future__ import annotations

from dataclasses import dataclass, fields
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

BRIDGES = 2  # two six-pulse bridges in series make a 12-pulse converter
K_BRIDGE = 3 * math.sqrt(2) / math.pi  # average DC voltage of a six-pulse bridge per volt of line voltage


@dataclass(frozen=True)
class LinkConfig:
    frequency_hz: float = 60.0
    nominal_line_voltage_kv: float = 500.0
    transformer_secondary_ratio: float = 0.4
    line_resistance_ohm: float = 2.0
    smoothing_inductance_h: float = 0.5
    commutation_reactance_ohm: float = 6.0  # per bridge; the voltage drop grows with the current
    inverter_gamma_min_deg: float = 20.0  # time the inverter's valves need to recover
    inverter_gamma_max_deg: float = 80.0
    rectifier_alpha_min_deg: float = 5.0
    rectifier_alpha_max_deg: float = 80.0
    target_power_mw: float = 1800.0  # at the sending end
    max_current_ka: float = 4.3
    current_margin: float = 0.1  # the receiving end takes over once current falls this far below the order
    low_voltage_limit: float = 0.7  # below this share of normal DC voltage, the current order is reduced in proportion
    kp_rad_per_ka: float = 0.2
    ki_rad_per_ka_s: float = 4.0
    filter_s: float = 0.04
    dt_s: float = 0.0005
    duration_s: float = 4.0

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{item.name} must be a finite number")
            if value <= 0 and item.name not in ("commutation_reactance_ohm", "ki_rad_per_ka_s", "low_voltage_limit") or value < 0:
                raise ValueError(f"{item.name} must be positive")
        if self.transformer_secondary_ratio > 1:
            raise ValueError("transformer_secondary_ratio must be at most 1")
        for low, high in ((self.rectifier_alpha_min_deg, self.rectifier_alpha_max_deg), (self.inverter_gamma_min_deg, self.inverter_gamma_max_deg)):
            if not low < high < 90:
                raise ValueError("angle limits must rise and stay below 90 degrees")
        if self.current_margin >= 0.5 or self.low_voltage_limit >= 1:
            raise ValueError("current_margin must be below 0.5 and low_voltage_limit below 1")
        if self.dt_s > min(0.1 * self.filter_s, 0.005):
            raise ValueError("dt_s is too large for the control loops")
        operating_point(self)

    @property
    def drop_ohm(self) -> float:
        """Commutation drop of both bridges, in kV per kA."""
        return BRIDGES * 3 / math.pi * self.commutation_reactance_ohm

    def no_load_kv(self, voltage_share: float = 1.0) -> float:
        """DC voltage at zero angle and zero current."""
        return BRIDGES * K_BRIDGE * self.nominal_line_voltage_kv * self.transformer_secondary_ratio * voltage_share


@dataclass(frozen=True)
class Scenario:
    name: str
    phase_angle_disturbance_deg: float
    disturbance_start_s: float
    config: LinkConfig
    disturbance_end_s: float | None = None  # None: it lasts until the end

    def __post_init__(self) -> None:
        if not math.isfinite(self.phase_angle_disturbance_deg) or not 0 <= self.phase_angle_disturbance_deg <= 60:
            raise ValueError("phase-angle disturbance must be in [0, 60] degrees")
        end = self.config.duration_s if self.disturbance_end_s is None else self.disturbance_end_s
        if not 0 < self.disturbance_start_s < end <= self.config.duration_s:
            raise ValueError("disturbance must start and end, in this order, during the simulation")


def sequence_shares(phase_angle_skew_deg: float) -> tuple[float, float]:
    """Positive and negative sequence voltage as shares of normal, with phases B and C moved towards phase A."""
    phase = np.deg2rad([0.0, -120.0 + phase_angle_skew_deg, 120.0 - phase_angle_skew_deg])
    turn = np.exp(2j * np.pi / 3)
    v = np.exp(1j * phase)
    return float(abs(v[0] + turn * v[1] + turn**2 * v[2]) / 3), float(abs(v[0] + turn**2 * v[1] + turn * v[2]) / 3)


def operating_point(cfg: LinkConfig) -> tuple[float, float, float]:
    """Settled current (kA), rectifier angle (rad) and rectifier voltage (kV) at the power order, before any disturbance."""
    inverter = cfg.no_load_kv() * math.cos(math.radians(cfg.inverter_gamma_min_deg))
    slope = cfg.line_resistance_ohm - cfg.drop_ohm  # the inverter's voltage falls with current, the line's drop grows
    # power = current * (inverter + slope * current)
    root = inverter**2 + 4 * slope * cfg.target_power_mw
    if root < 0:
        raise ValueError("the link cannot carry target_power_mw")
    current = 2 * cfg.target_power_mw / (inverter + math.sqrt(root))
    voltage = inverter + slope * current
    cosine = (voltage + cfg.drop_ohm * current) / cfg.no_load_kv()
    if current > cfg.max_current_ka or cosine > math.cos(math.radians(cfg.rectifier_alpha_min_deg)):
        raise ValueError("the link cannot carry target_power_mw within its limits")
    if cosine < math.cos(math.radians(cfg.rectifier_alpha_max_deg)):
        raise ValueError("the rectifier cannot lower its voltage enough")
    return current, math.acos(cosine), voltage


def firing_schedule(alpha_deg: float, frequency_hz: float, cycles: int = 1) -> list[dict[str, float | int | str]]:
    """Ideal firing times of two six-pulse bridges, 30 degrees apart: twelve events per cycle."""
    if not 0 < alpha_deg < 90 or not frequency_hz > 0 or cycles < 1:
        raise ValueError("alpha/frequency must be positive and cycles >= 1")
    events = []
    for pulse in range(cycles * 12):
        angle = alpha_deg + 30.0 * pulse
        events.append({"cycle": int(angle // 360), "bridge": "bridge_b" if pulse % 2 else "bridge_a", "valve": pulse // 2 % 6 + 1,
                       "electrical_deg": angle % 360, "time_s": angle / 360 / frequency_hz})
    return events


class _Regulator:
    """PI controller whose integral stays within the output limits, so that it lets go at once."""

    def __init__(self, kp: float, ki: float, low: float, high: float, start: float):
        self.kp, self.ki, self.low, self.high, self.integral = kp, ki, low, high, start

    def step(self, error: float, dt: float) -> float:
        self.integral = min(max(self.integral + self.ki * error * dt, self.low), self.high)
        return min(max(self.kp * error + self.integral, self.low), self.high)


def simulate(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    n = int(round(cfg.duration_s / cfg.dt_s)) + 1
    start = round(scenario.disturbance_start_s / cfg.dt_s)
    end = n if scenario.disturbance_end_s is None else round(scenario.disturbance_end_s / cfg.dt_s)
    current, alpha, normal_voltage = operating_point(cfg)
    gamma_min = math.radians(cfg.inverter_gamma_min_deg)
    gamma = gamma_min
    rectifier = _Regulator(cfg.kp_rad_per_ka, cfg.ki_rad_per_ka_s, math.radians(cfg.rectifier_alpha_min_deg),
                           math.radians(cfg.rectifier_alpha_max_deg), alpha)
    inverter = _Regulator(cfg.kp_rad_per_ka, cfg.ki_rad_per_ka_s, gamma_min, math.radians(cfg.inverter_gamma_max_deg), gamma_min)
    shares = {False: (1.0, 0.0), True: sequence_shares(scenario.phase_angle_disturbance_deg)}
    voltage_filtered = normal_voltage
    names = ("power_mw", "received_mw", "alpha_deg", "gamma_deg", "current_ka", "current_order_ka", "rectifier_vdc_kv", "inverter_vdc_kv",
             "negative_sequence_pct", "phase_angle_disturbance_deg")
    trace = {name: np.empty(n) for name in names}

    for k in range(n):
        disturbed = start <= k < end
        positive, negative = shares[disturbed]
        v_rect = cfg.no_load_kv(positive) * math.cos(alpha) - cfg.drop_ohm * current
        v_inv = cfg.no_load_kv() * math.cos(gamma) - cfg.drop_ohm * current
        # The order follows the power order, within the current limit and a lower limit when the voltage has collapsed.
        order = min(cfg.target_power_mw / max(voltage_filtered, 1e-6), cfg.max_current_ka)
        if cfg.low_voltage_limit:
            order *= min(1.0, max(voltage_filtered, 0.0) / (cfg.low_voltage_limit * normal_voltage))
        row = (v_rect * current, v_inv * current, math.degrees(alpha), math.degrees(gamma), current, order, v_rect, v_inv,
               100 * negative / positive, scenario.phase_angle_disturbance_deg if disturbed else 0.0)
        for name, value in zip(names, row):
            trace[name][k] = value
        # Too little current: the rectifier raises its voltage. If that is not enough, the inverter lowers its own.
        alpha = rectifier.step(current - order, cfg.dt_s)
        gamma = inverter.step((1 - cfg.current_margin) * order - current, cfg.dt_s)
        slope = (v_rect - v_inv - cfg.line_resistance_ohm * current) / cfg.smoothing_inductance_h
        current = max(0.0, current + cfg.dt_s * slope)
        voltage_filtered += cfg.dt_s / cfg.filter_s * (v_rect - voltage_filtered)

    def mean(name: str, last: int) -> float:
        """Average over the last quarter second before this sample."""
        return float(np.mean(trace[name][max(0, last - round(0.25 / cfg.dt_s)):last]))

    def settled_after(first: int, last: int) -> float | None:
        """Time until the power stays within 2% of its final value in this stretch."""
        power = trace["power_mw"][first:last]
        outside = np.flatnonzero(np.abs(power - power[-1]) > 0.02 * cfg.target_power_mw)
        if not len(outside):
            return 0.0
        return float((outside[-1] + 1) * cfg.dt_s) if outside[-1] + 1 < 0.9 * len(power) else None

    stop = min(end, n)
    gamma_during = mean("gamma_deg", stop)
    _, negative = shares[True]
    # An unbalanced supply puts a ripple at twice the line frequency on the DC side. It is estimated, not simulated.
    ripple_kv = cfg.no_load_kv() * negative
    return {
        "scenario": scenario.name,
        "target_power_mw": cfg.target_power_mw,
        "disturbance_deg": scenario.phase_angle_disturbance_deg,
        "disturbance_start_s": scenario.disturbance_start_s,
        "disturbance_end_s": scenario.disturbance_end_s,
        "usable_voltage_during_pct": 100 * shares[True][0],
        "max_negative_sequence_pct": float(np.max(trace["negative_sequence_pct"])),
        "power_before_mw": mean("power_mw", start),
        "power_during_mw": mean("power_mw", stop),
        "power_lowest_mw": float(np.min(trace["power_mw"])),
        "power_at_end_mw": mean("power_mw", n),
        "received_during_mw": mean("received_mw", stop),
        "settling_after_start_s": settled_after(start, stop),
        "settling_after_end_s": settled_after(end, n) if end < n else None,
        "receiving_end_controls_current": gamma_during > cfg.inverter_gamma_min_deg + 0.01,
        "min_dc_current_ka": float(np.min(trace["current_ka"])),
        "max_dc_current_ka": float(np.max(trace["current_ka"])),
        "alpha_min_deg": float(np.min(trace["alpha_deg"])),
        "gamma_max_deg": float(np.max(trace["gamma_deg"])),
        "ripple_voltage_during_kv": ripple_kv,
        "ripple_current_during_ka": ripple_kv / (4 * math.pi * cfg.frequency_hz * cfg.smoothing_inductance_h),
        "firing_events_per_cycle": 12,
        "firing_schedule_first_two_cycles": firing_schedule(float(trace["alpha_deg"][-1]), cfg.frequency_hz, cycles=2),
        "time_s": np.arange(n) * cfg.dt_s,
        **trace,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    unknown = set(data) - {"name", "phase_angle_disturbance_deg", "disturbance_start_s", "disturbance_end_s", "link"}
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    end = data.get("disturbance_end_s")
    return Scenario(str(data["name"]), float(data["phase_angle_disturbance_deg"]), float(data["disturbance_start_s"]),
                    LinkConfig(**data.get("link", {})), None if end is None else float(end))

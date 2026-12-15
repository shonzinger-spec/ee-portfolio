"""Transparent, configurable longitudinal and regen-brake blend model."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import csv

import numpy as np

MPH_TO_MPS = 0.44704
G = 9.80665


@dataclass(frozen=True)
class Vehicle:
    mass_kg: float = 1900.0
    rotational_mass_fraction: float = 0.04
    drag_coefficient: float = 0.27
    frontal_area_m2: float = 2.25
    rolling_coefficient: float = 0.010
    air_density_kg_m3: float = 1.225
    wheel_radius_m: float = 0.34
    gear_ratio: float = 9.0
    motor_max_regen_torque_nm: float = 260.0
    battery_capacity_kwh: float = 75.0
    battery_charge_limit_kw: float = 120.0
    initial_soc: float = 0.50
    # Illustrative efficiency map axes and values, not manufacturer data.
    map_speed_rpm: tuple[float, ...] = (0.0, 1500.0, 4000.0, 8000.0, 12000.0)
    map_torque_nm: tuple[float, ...] = (0.0, 40.0, 100.0, 180.0, 260.0)
    regen_efficiency: tuple[tuple[float, ...], ...] = (
        (0.0, 0.68, 0.76, 0.78, 0.74),
        (0.0, 0.78, 0.86, 0.89, 0.85),
        (0.0, 0.82, 0.90, 0.92, 0.88),
        (0.0, 0.80, 0.88, 0.90, 0.85),
        (0.0, 0.74, 0.82, 0.84, 0.78),
    )

    def validate(self) -> None:
        positive = (self.mass_kg, self.wheel_radius_m, self.gear_ratio,
                    self.battery_capacity_kwh, self.air_density_kg_m3)
        if any(x <= 0 for x in positive):
            raise ValueError("mass, dimensions, gearing, capacity, and air density must be positive")
        if not 0 <= self.initial_soc <= 1:
            raise ValueError("initial_soc must be within [0, 1]")
        if self.motor_max_regen_torque_nm < 0 or self.battery_charge_limit_kw < 0:
            raise ValueError("regen torque and charge-power limits cannot be negative")
        if (self.rotational_mass_fraction < 0 or self.drag_coefficient < 0
                or self.frontal_area_m2 < 0 or self.rolling_coefficient < 0):
            raise ValueError("rotational mass fraction and road-load coefficients cannot be negative")
        if len(self.regen_efficiency) != len(self.map_speed_rpm) or any(
            len(row) != len(self.map_torque_nm) for row in self.regen_efficiency
        ):
            raise ValueError("efficiency-map shape does not match its axes")
        values = np.asarray(self.regen_efficiency)
        speed_axis, torque_axis = np.asarray(self.map_speed_rpm), np.asarray(self.map_torque_nm)
        if (not np.all(np.isfinite(speed_axis)) or not np.all(np.diff(speed_axis) > 0)
                or not np.all(np.isfinite(torque_axis)) or not np.all(np.diff(torque_axis) > 0)):
            raise ValueError("efficiency-map axes must be finite and strictly increasing")
        if not np.all(np.isfinite(values)) or np.any(values < 0) or np.any(values > 1):
            raise ValueError("efficiency values must be within [0, 1]")


def load_cycle(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Read EPA-style tab/comma-delimited time (s) and target speed (mph)."""
    times, mph = [], []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.reader(f, delimiter="\t"):
            if len(row) < 2:
                continue
            try:
                t, v = float(row[0]), float(row[1])
            except (ValueError, IndexError):
                continue
            times.append(t)
            mph.append(v)
    t = np.asarray(times, dtype=float)
    speed = np.asarray(mph, dtype=float) * MPH_TO_MPS
    if len(t) < 2 or np.any(np.diff(t) <= 0) or np.any(speed < 0):
        raise ValueError("cycle requires at least two increasing time samples and nonnegative speeds")
    return t, speed


def _efficiency(speed_rpm: float, torque_nm: float, vehicle: Vehicle) -> float:
    """Bilinear interpolation over speed x torque map, clamped to map bounds."""
    sx, tx = np.asarray(vehicle.map_speed_rpm), np.asarray(vehicle.map_torque_nm)
    grid = np.asarray(vehicle.regen_efficiency)
    s = float(np.clip(speed_rpm, sx[0], sx[-1]))
    q = float(np.clip(torque_nm, tx[0], tx[-1]))
    i = min(max(np.searchsorted(sx, s, side="right") - 1, 0), len(sx) - 2)
    j = min(max(np.searchsorted(tx, q, side="right") - 1, 0), len(tx) - 2)
    fs = (s - sx[i]) / (sx[i + 1] - sx[i])
    ft = (q - tx[j]) / (tx[j + 1] - tx[j])
    a = grid[i, j] * (1 - ft) + grid[i, j + 1] * ft
    b = grid[i + 1, j] * (1 - ft) + grid[i + 1, j + 1] * ft
    return float(a * (1 - fs) + b * fs)


def simulate(time_s: np.ndarray, speed_mps: np.ndarray, vehicle: Vehicle | None = None) -> dict:
    """Replay a prescribed speed profile and account for braking energy each step.

    Wheel demand is (effective mass * acceleration + aero + rolling force) * speed.
    Braking is the negative part of this demand. Regen is capped by motor torque,
    map efficiency, battery charge power and SOC taper; friction supplies the rest.
    This estimates energy flow; it is not a closed-loop cycle-tracking simulation.
    """
    vcfg = vehicle or Vehicle()
    vcfg.validate()
    t, v = np.asarray(time_s, dtype=float), np.asarray(speed_mps, dtype=float)
    if t.ndim != 1 or v.ndim != 1 or len(t) != len(v) or len(t) < 2:
        raise ValueError("time and speed must be equal-length one-dimensional arrays")
    dt = np.diff(t)
    if np.any(dt <= 0) or np.any(v < 0) or not np.all(np.isfinite(t)) or not np.all(np.isfinite(v)):
        raise ValueError("finite samples, increasing time, and nonnegative speed are required")
    step_t = t[1:]
    step_v = 0.5 * (v[:-1] + v[1:])
    accel = np.diff(v) / dt
    m_eff = vcfg.mass_kg * (1 + vcfg.rotational_mass_fraction)
    drag = 0.5 * vcfg.air_density_kg_m3 * vcfg.drag_coefficient * vcfg.frontal_area_m2 * step_v**2
    rolling = np.where(step_v > 0, vcfg.rolling_coefficient * vcfg.mass_kg * G, 0.0)
    wheel_force = m_eff * accel + drag + rolling
    wheel_power = wheel_force * step_v
    brake_mech = np.maximum(-wheel_power, 0.0)

    soc = np.empty(len(dt) + 1, dtype=float)
    soc[0] = vcfg.initial_soc
    regen_mech = np.zeros(len(dt)); regen_dc = np.zeros(len(dt)); friction = np.zeros(len(dt))
    torque_cap = np.zeros(len(dt)); charge_cap = np.zeros(len(dt)); eta = np.zeros(len(dt))
    for k, h in enumerate(dt):
        rpm = step_v[k] / vcfg.wheel_radius_m * vcfg.gear_ratio * 60 / (2 * np.pi)
        omega = rpm * 2 * np.pi / 60
        req_torque = brake_mech[k] / max(omega, 1e-9)
        torque_cap[k] = min(vcfg.motor_max_regen_torque_nm, req_torque)
        eta[k] = _efficiency(rpm, torque_cap[k], vcfg) if torque_cap[k] > 0 else 0.0
        motor_mech_cap = torque_cap[k] * omega
        soc_factor = float(np.clip((0.98 - soc[k]) / 0.08, 0.0, 1.0))
        charge_cap[k] = vcfg.battery_charge_limit_kw * 1000 * soc_factor
        soc_headroom_w = max(0.0, 0.98 - soc[k]) * vcfg.battery_capacity_kwh * 3.6e6 / h
        regen_dc[k] = min(motor_mech_cap * eta[k], charge_cap[k], soc_headroom_w)
        regen_mech[k] = min(regen_dc[k] / eta[k] if eta[k] > 0 else 0.0, brake_mech[k])
        regen_dc[k] = regen_mech[k] * eta[k]
        friction[k] = max(0.0, brake_mech[k] - regen_mech[k])
        if friction[k] < 1e-9:  # suppress subtraction round-off at full regen
            friction[k] = 0.0
        soc[k + 1] = min(1.0, soc[k] + regen_dc[k] * h / (vcfg.battery_capacity_kwh * 3.6e6))

    integrate = lambda p: float(np.sum(p * dt))
    gross_brake_j = integrate(brake_mech)
    recovered_j = integrate(regen_dc)
    return {
        "time_s": step_t, "speed_mps": step_v, "acceleration_mps2": accel,
        "wheel_power_w": wheel_power, "braking_mechanical_w": brake_mech,
        "regen_mechanical_w": regen_mech, "regen_dc_w": regen_dc,
        "friction_brake_w": friction, "regen_torque_nm": torque_cap,
        "wheel_brake_torque_nm": np.divide(brake_mech, step_v / vcfg.wheel_radius_m,
            out=np.zeros_like(brake_mech), where=step_v > 0),
        "regen_wheel_torque_nm": np.divide(regen_mech, step_v / vcfg.wheel_radius_m,
            out=np.zeros_like(regen_mech), where=step_v > 0),
        "friction_brake_torque_nm": np.divide(friction, step_v / vcfg.wheel_radius_m,
            out=np.zeros_like(friction), where=step_v > 0),
        "battery_charge_limit_w": charge_cap, "regen_efficiency": eta,
        "soc": soc[1:], "summary": {
            "duration_s": float(t[-1] - t[0]),
            "distance_km": float(np.sum(step_v * dt) / 1000),
            "gross_braking_energy_kwh": gross_brake_j / 3.6e6,
            "regen_mechanical_energy_kwh": integrate(regen_mech) / 3.6e6,
            "recovered_battery_energy_kwh": recovered_j / 3.6e6,
            "friction_brake_energy_kwh": integrate(friction) / 3.6e6,
            "recovery_ratio_pct": 100 * recovered_j / gross_brake_j if gross_brake_j else 0.0,
            "initial_soc": float(soc[0]), "final_soc": float(soc[-1]),
            "peak_regen_dc_kw": float(np.max(regen_dc) / 1000),
            "vehicle_assumptions": asdict(vcfg),
        },
    }

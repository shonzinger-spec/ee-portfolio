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
    motor_max_regen_power_kw: float = 150.0
    driveline_efficiency: float = 0.97
    # Regeneration fades out between these speeds; friction brakes make the final stop.
    regen_full_above_kph: float = 12.0
    regen_none_below_kph: float = 5.0
    traction_efficiency: float = 0.88  # battery to wheels
    accessory_power_kw: float = 0.4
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
        if not all(np.isfinite(v) for v in vars(self).values() if not isinstance(v, tuple)):
            raise ValueError("every vehicle setting must be a finite number")
        if not (0 < self.driveline_efficiency <= 1 and 0 < self.traction_efficiency <= 1):
            raise ValueError("driveline and traction efficiency must be in (0, 1]")
        if self.motor_max_regen_power_kw < 0 or self.accessory_power_kw < 0:
            raise ValueError("motor power and accessory load cannot be negative")
        if not 0 <= self.regen_none_below_kph < self.regen_full_above_kph:
            raise ValueError("regeneration must fade out below the speed where it is full")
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


def _torque_for_power(limit_w: float, omega: float, most_nm: float, vehicle: Vehicle) -> float:
    """Largest torque up to most_nm whose DC output stays within limit_w."""
    rpm = omega * 60 / (2 * np.pi)

    def dc(torque: float) -> float:
        return torque * omega * _efficiency(rpm, torque, vehicle)
    if dc(most_nm) <= limit_w:
        return most_nm
    low, high = 0.0, most_nm
    for _ in range(50):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if dc(middle) <= limit_w else (low, middle)
    return low


def simulate(time_s: np.ndarray, speed_mps: np.ndarray, vehicle: Vehicle | None = None) -> dict:
    """Replay a prescribed speed profile and account for energy in each interval.

    Wheel demand is (effective mass * acceleration + aero + rolling force) * speed.
    Its negative part is braking. Regeneration takes what the speed fade, motor
    torque, motor power, battery charge power and state of charge allow; friction
    supplies the rest. Its positive part, plus accessories, drains the battery.
    Each result describes the interval that ends at its time.
    """
    vcfg = vehicle or Vehicle()
    vcfg.validate()
    t, v = np.asarray(time_s, dtype=float), np.asarray(speed_mps, dtype=float)
    if t.ndim != 1 or v.ndim != 1 or len(t) != len(v) or len(t) < 2:
        raise ValueError("time and speed must be equal-length one-dimensional arrays")
    dt = np.diff(t)
    if np.any(dt <= 0) or np.any(v < 0) or not np.all(np.isfinite(t)) or not np.all(np.isfinite(v)):
        raise ValueError("finite samples, increasing time, and nonnegative speed are required")
    step_v = 0.5 * (v[:-1] + v[1:])
    accel = np.diff(v) / dt
    m_eff = vcfg.mass_kg * (1 + vcfg.rotational_mass_fraction)
    drag = 0.5 * vcfg.air_density_kg_m3 * vcfg.drag_coefficient * vcfg.frontal_area_m2 * step_v**2
    rolling = np.where(step_v > 0, vcfg.rolling_coefficient * vcfg.mass_kg * G, 0.0)
    wheel_power = (m_eff * accel + drag + rolling) * step_v
    brake_mech = np.maximum(-wheel_power, 0.0)
    drawn = np.maximum(wheel_power, 0.0) / vcfg.traction_efficiency + vcfg.accessory_power_kw * 1000
    fade = np.clip((step_v * 3.6 - vcfg.regen_none_below_kph)
                   / (vcfg.regen_full_above_kph - vcfg.regen_none_below_kph), 0.0, 1.0)

    capacity_j = vcfg.battery_capacity_kwh * 3.6e6
    count = len(dt)
    soc = np.empty(count + 1)
    soc[0] = vcfg.initial_soc
    regen_mech, regen_dc, torque, charge_cap, eta = (np.zeros(count) for _ in range(5))
    for k, h in enumerate(dt):
        taper = float(np.clip((0.98 - soc[k]) / 0.08, 0.0, 1.0))
        headroom_w = max(0.0, 0.98 - soc[k]) * capacity_j / h
        charge_cap[k] = min(vcfg.battery_charge_limit_kw * 1000 * taper, headroom_w)
        omega = step_v[k] / vcfg.wheel_radius_m * vcfg.gear_ratio
        if brake_mech[k] > 0 and fade[k] > 0:
            most = min(fade[k] * brake_mech[k] * vcfg.driveline_efficiency / omega,
                       vcfg.motor_max_regen_torque_nm, vcfg.motor_max_regen_power_kw * 1000 / omega)
            torque[k] = _torque_for_power(charge_cap[k], omega, most, vcfg)
            eta[k] = _efficiency(omega * 60 / (2 * np.pi), torque[k], vcfg)
            regen_mech[k] = min(torque[k] * omega / vcfg.driveline_efficiency, brake_mech[k])
            regen_dc[k] = torque[k] * omega * eta[k]
        soc[k + 1] = soc[k] + (regen_dc[k] - drawn[k]) * h / capacity_j
        if soc[k + 1] < 0:
            raise ValueError(f"the battery is empty at {t[k + 1]:.0f} s")
    friction = brake_mech - regen_mech
    friction[friction < 1e-9] = 0.0  # suppress subtraction round-off

    def kwh(power: np.ndarray) -> float:
        return float(np.sum(power * dt)) / 3.6e6

    def wheel_torque(power: np.ndarray) -> np.ndarray:
        return np.divide(power * vcfg.wheel_radius_m, step_v, out=np.zeros_like(power), where=step_v > 0)

    gross, recovered, used = kwh(brake_mech), kwh(regen_dc), kwh(drawn)
    distance_km = float(np.sum(step_v * dt) / 1000)
    return {
        "time_s": t[1:], "speed_mps": step_v, "acceleration_mps2": accel,
        "wheel_power_w": wheel_power, "braking_mechanical_w": brake_mech,
        "regen_mechanical_w": regen_mech, "regen_dc_w": regen_dc,
        "friction_brake_w": friction, "battery_drawn_w": drawn, "regen_torque_nm": torque,
        "wheel_brake_torque_nm": wheel_torque(brake_mech),
        "regen_wheel_torque_nm": wheel_torque(regen_mech),
        "friction_brake_torque_nm": wheel_torque(friction),
        "battery_charge_limit_w": charge_cap, "regen_efficiency": eta,
        "soc": soc[1:], "summary": {
            "duration_s": float(t[-1] - t[0]),
            "distance_km": distance_km,
            "gross_braking_energy_kwh": gross,
            "regen_mechanical_energy_kwh": kwh(regen_mech),
            "recovered_battery_energy_kwh": recovered,
            "friction_brake_energy_kwh": kwh(friction),
            "recovery_ratio_pct": 100 * recovered / gross if gross else 0.0,
            "battery_energy_drawn_kwh": used,
            "net_battery_energy_kwh": used - recovered,
            "energy_saved_by_regen_pct": 100 * recovered / used if used else 0.0,
            "net_consumption_wh_per_km": 1000 * (used - recovered) / distance_km if distance_km else 0.0,
            "initial_soc": float(soc[0]), "final_soc": float(soc[-1]),
            "peak_regen_dc_kw": float(np.max(regen_dc) / 1000),
            "vehicle_assumptions": asdict(vcfg),
        },
    }

"""Doubly fed induction generator with stator-flux-oriented control.

All electrical quantities are complex numbers in a frame that turns with the grid. Their size is the peak value of one phase.
Rotor quantities are referred to the stator. Power and reactive power count positive when they leave the machine.
"""

from __future__ import annotations

import cmath
from dataclasses import dataclass, fields
import json
import math
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Config:
    dt_s: float = 2e-4  # the controller runs once per step; the rotor voltage is held in between
    frequency_hz: float = 50.0
    grid_line_voltage_v: float = 690.0
    rs_ohm: float = 0.0026
    rr_ohm: float = 0.0029
    lm_h: float = 0.0025
    stator_leakage_h: float = 87e-6
    rotor_leakage_h: float = 87e-6
    pole_pairs: int = 2
    inertia_kg_m2: float = 800.0  # turbine and generator, seen at the generator shaft
    rated_power_w: float = 2e6
    rotor_current_limit_a: float = 3000.0
    rotor_voltage_limit_v: float = 225.0
    current_bandwidth_rad_s: float = 400.0
    power_integral_per_s: float = 30.0
    radius_m: float = 40.0
    air_density: float = 1.225
    gearbox_ratio: float = 80.0

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{f.name} must be a positive number")
        if not isinstance(self.pole_pairs, int):
            raise ValueError("pole_pairs must be a whole number")
        if self.dt_s * max(self.grid_rad_s, self.current_bandwidth_rad_s) > 0.2:
            raise ValueError("dt_s is too long for the grid frequency or the current controller")

    @property
    def grid_rad_s(self) -> float:
        return 2 * math.pi * self.frequency_hz

    @property
    def stator_h(self) -> float:
        return self.lm_h + self.stator_leakage_h

    @property
    def rotor_h(self) -> float:
        return self.lm_h + self.rotor_leakage_h

    @property
    def leakage_h(self) -> float:
        """Inductance that the rotor converter sees while the stator flux is fixed."""
        return self.rotor_h - self.lm_h**2 / self.stator_h

    @property
    def grid_peak_v(self) -> float:
        return self.grid_line_voltage_v * math.sqrt(2 / 3)


@dataclass(frozen=True)
class Segment:
    duration_s: float
    wind_m_s: float
    reactive_ref_var: float = 0.0
    power_cap_w: float | None = None  # set by the grid operator; None means as much as the wind gives

    def __post_init__(self) -> None:
        cap = 0.0 if self.power_cap_w is None else self.power_cap_w
        for value in (self.duration_s, self.wind_m_s, self.reactive_ref_var, cap):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("segment values must be numbers")
        if self.duration_s <= 0 or self.wind_m_s < 0 or cap < 0:
            raise ValueError("segments need a positive duration, and wind and power cap of at least 0")


def load(path: str | Path) -> tuple[Config, list[Segment]]:
    raw = json.loads(Path(path).read_text())
    segments = [Segment(**s) for s in raw.pop("segments")]
    return Config(**raw), segments


def currents(psi_s: complex, psi_r: complex, c: Config) -> tuple[complex, complex]:
    det = c.stator_h * c.rotor_h - c.lm_h**2
    return (c.rotor_h * psi_s - c.lm_h * psi_r) / det, (c.stator_h * psi_r - c.lm_h * psi_s) / det


def power_coefficient(tip_speed_ratio: float) -> float:
    """Share of the wind's power taken by the blades, at fixed blade angle."""
    if tip_speed_ratio <= 0:
        return 0.0
    inverse = 1 / tip_speed_ratio - 0.035
    return max(0.0, 0.22 * (116 * inverse - 5) * math.exp(-12.5 * inverse))


# Top of the curve above: with u = 1/ratio - 0.035 the derivative is zero at 116 = 12.5 (116 u - 5).
BEST_TIP_SPEED_RATIO = 1 / ((116 / 12.5 + 5) / 116 + 0.035)


def turbine_power(wind_m_s: float, speed_rad_s: float, c: Config) -> float:
    """Shaft power. Above rated power the blades are assumed to turn away just enough."""
    if wind_m_s <= 0:
        return 0.0
    ratio = c.radius_m * speed_rad_s / (c.gearbox_ratio * wind_m_s)
    return min(c.rated_power_w, 0.5 * c.air_density * math.pi * c.radius_m**2 * power_coefficient(ratio) * wind_m_s**3)


def requested_power(speed_rad_s: float, c: Config) -> float:
    """Power that would hold the turbine at its best speed. At the wrong speed it lets the rotor speed up or slow down."""
    wind = c.radius_m * speed_rad_s / (c.gearbox_ratio * BEST_TIP_SPEED_RATIO)
    return turbine_power(wind, speed_rad_s, c)


def best_speed(wind_m_s: float, c: Config) -> float:
    return BEST_TIP_SPEED_RATIO * wind_m_s * c.gearbox_ratio / c.radius_m


def torque(psi_s: complex, i_s: complex, c: Config) -> float:
    """Positive when it drives the shaft; negative while generating."""
    return 1.5 * c.pole_pairs * (psi_s.conjugate() * i_s).imag


class Plant:
    """Machine and shaft. The rotor voltage and the wind stay constant during a step."""

    def __init__(self, c: Config, psi_s: complex, psi_r: complex, speed: float) -> None:
        self.c, self.psi_s, self.psi_r, self.speed = c, psi_s, psi_r, speed

    def rates(self, psi_s: complex, psi_r: complex, speed: float, v_r: complex, wind: float) -> tuple[complex, complex, float]:
        c = self.c
        i_s, i_r = currents(psi_s, psi_r, c)
        w = c.grid_rad_s
        drive = turbine_power(wind, speed, c) / speed
        return (c.grid_peak_v - c.rs_ohm * i_s - 1j * w * psi_s, v_r - c.rr_ohm * i_r - 1j * (w - c.pole_pairs * speed) * psi_r,
                (drive + torque(psi_s, i_s, c)) / c.inertia_kg_m2)

    def step(self, v_r: complex, wind: float) -> None:
        """Fourth-order Runge-Kutta. A simple Euler step would make the stator flux swing grow without end."""
        h, x = self.c.dt_s, (self.psi_s, self.psi_r, self.speed)
        a = self.rates(*x, v_r, wind)
        b = self.rates(*(u + h / 2 * r for u, r in zip(x, a)), v_r, wind)
        c = self.rates(*(u + h / 2 * r for u, r in zip(x, b)), v_r, wind)
        d = self.rates(*(u + h * r for u, r in zip(x, c)), v_r, wind)
        self.psi_s, self.psi_r, self.speed = (u + h / 6 * (p + 2 * q + 2 * r + s) for u, p, q, r, s in zip(x, a, b, c, d))


def limited(value: complex, limit: float) -> complex:
    size = abs(value)
    return value if size <= limit else value * (limit / size)


class Controller:
    """Power loops set the rotor current, a faster loop makes the rotor current follow."""

    def __init__(self, c: Config) -> None:
        self.c = c
        self.trim_p = self.trim_q = 0.0  # slow corrections of active and reactive power
        self.integral = 0j  # of the current loop, in the flux frame

    def __call__(self, psi_s: complex, psi_r: complex, speed: float, p_ref: float, q_ref: float, p: float, q: float) -> tuple[complex, complex, complex]:
        """Return rotor voltage (grid frame), and rotor current and its target (flux frame)."""
        c, turn = self.c, cmath.exp(-1j * cmath.phase(psi_s))
        flux, i_r = abs(psi_s), currents(psi_s, psi_r, c)[1] * turn
        per_amp = 1.5 * c.grid_peak_v * c.lm_h / c.stator_h
        # The stator carries the share (synchronous speed / speed) of the total; the rotor converter carries the rest.
        stator_p = (p_ref + self.trim_p) * c.grid_rad_s / (c.pole_pairs * speed)
        wanted = complex(flux / c.lm_h + (q_ref + self.trim_q) / per_amp, stator_p / per_amp)
        target = limited(wanted, c.rotor_current_limit_a)
        error = target - i_r
        slip = c.grid_rad_s - c.pole_pairs * speed
        v_wanted = c.leakage_h * c.current_bandwidth_rad_s * error + self.integral + 1j * slip * psi_r * turn
        v = limited(v_wanted, c.rotor_voltage_limit_v)
        # At a limit the integrals wait.
        if v == v_wanted:
            self.integral += c.rr_ohm * c.current_bandwidth_rad_s * error * c.dt_s
            if target == wanted:
                self.trim_p += c.power_integral_per_s * (p_ref - p) * c.dt_s
                self.trim_q += c.power_integral_per_s * (q_ref - q) * c.dt_s
        return v / turn, i_r, target


NAMES = ("wind_m_s", "p_ref_w", "p_export_w", "q_ref_var", "q_export_var", "p_stator_w", "p_rotor_w", "turbine_power_w", "copper_loss_w", "speed_rad_s", "torque_nm",
         "flux_wb", "ir_d_a", "ir_q_a", "ir_d_ref_a", "ir_q_ref_a", "vr_mag_v")


def simulate(segments: list[Segment], c: Config = Config(), initial_speed_rad_s: float | None = None) -> dict[str, np.ndarray]:
    """Start in balance with the grid and no rotor current, at the best speed for the first wind."""
    if not segments:
        raise ValueError("at least one segment is required")
    counts = [round(s.duration_s / c.dt_s) for s in segments]
    if any(n < 1 or abs(n * c.dt_s - s.duration_s) > 1e-6 * c.dt_s * max(n, 1) for n, s in zip(counts, segments)):
        raise ValueError("each duration must be a multiple of dt_s")
    speed = best_speed(segments[0].wind_m_s, c) if initial_speed_rad_s is None else initial_speed_rad_s
    if not math.isfinite(speed) or not 0.6 <= speed * c.pole_pairs / c.grid_rad_s <= 1.4:
        raise ValueError("the first speed must be within 40 % of synchronous speed")
    i_s = c.grid_peak_v / complex(c.rs_ohm, c.grid_rad_s * c.stator_h)
    plant, control = Plant(c, c.stator_h * i_s, c.lm_h * i_s, speed), Controller(c)
    rows = []
    for s, n in zip(segments, counts):
        cap = c.rated_power_w if s.power_cap_w is None else min(s.power_cap_w, c.rated_power_w)
        v_r = None
        for _ in range(n):
            i_s, i_r = currents(plant.psi_s, plant.psi_r, c)
            held = rows[-1][-1] if rows else 0j
            stator = -1.5 * c.grid_peak_v * i_s.conjugate()
            rotor = -1.5 * (held * i_r.conjugate()).real
            p_ref = min(requested_power(plant.speed, c), cap)
            v_r, i_dq, target = control(plant.psi_s, plant.psi_r, plant.speed, p_ref, s.reactive_ref_var, stator.real + rotor, stator.imag)
            rotor = -1.5 * (v_r * i_r.conjugate()).real
            rows.append((s.wind_m_s, p_ref, stator.real + rotor, s.reactive_ref_var, stator.imag, stator.real, rotor, turbine_power(s.wind_m_s, plant.speed, c),
                         1.5 * (c.rs_ohm * abs(i_s) ** 2 + c.rr_ohm * abs(i_r) ** 2), plant.speed, torque(plant.psi_s, i_s, c), abs(plant.psi_s),
                         i_dq.real, i_dq.imag, target.real, target.imag, abs(v_r), v_r))
            plant.step(v_r, s.wind_m_s)
            if not 0.5 < plant.speed * c.pole_pairs / c.grid_rad_s < 1.5:
                raise ValueError("the shaft left the speed range of the generator")
    table = np.array([r[:-1] for r in rows])
    return {"time_s": np.arange(len(rows)) * c.dt_s, **{name: table[:, k] for k, name in enumerate(NAMES)}}

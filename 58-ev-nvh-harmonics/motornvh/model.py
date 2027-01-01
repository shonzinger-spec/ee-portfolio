"""Torque ripple from 6th/12th-order forces, and its cancellation with q-axis current."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import math

import numpy as np

ORDERS = (6, 12)


@dataclass(frozen=True)
class MotorConfig:
    electrical_frequency_hz: float = 30.0
    control_rate_hz: float = 6000.0
    plant_steps_per_control: int = 10
    duration_s: float = 0.5
    q_current_mean_a: float = 45.0
    q_current_ripple_a: float = 4.0
    q_current_ripple_hz: float = 2.0
    q_current_limit_a: float = 65.0
    torque_constant_nm_per_a: float = 0.08
    torque_saturation_nm_per_a3: float = 2e-6  # torque = kt i - k3 i^3
    force_harmonic_6_n_per_a2: float = 0.0040
    force_harmonic_12_n_per_a2: float = 0.0018
    force_saturation_current_a: float = 90.0
    effective_force_radius_m: float = 0.08
    phase_6_rad: float = 0.35
    phase_12_rad: float = -0.70
    current_loop_tau_s: float = 0.00035
    torsional_inertia_kg_m2: float = 0.12
    mount_natural_hz: float = 280.0
    mount_damping_ratio: float = 0.08
    mount_radius_m: float = 0.22

    def validate(self) -> None:
        for field in fields(self):
            if not math.isfinite(getattr(self, field.name)):
                raise ValueError(f"{field.name} must be finite")
        for name in ("electrical_frequency_hz", "control_rate_hz", "duration_s", "torque_constant_nm_per_a",
                     "force_saturation_current_a", "effective_force_radius_m", "torsional_inertia_kg_m2",
                     "mount_natural_hz", "current_loop_tau_s", "mount_radius_m", "q_current_limit_a"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if min(self.torque_saturation_nm_per_a3, self.force_harmonic_6_n_per_a2, self.force_harmonic_12_n_per_a2) < 0:
            raise ValueError("saturation and force coefficients must not be negative")
        if self.control_rate_hz < 120 * self.electrical_frequency_hz:
            raise ValueError("control rate must give at least 10 samples per 12th-order cycle")
        if self.plant_steps_per_control < 1 or self.plant_steps_per_control != int(self.plant_steps_per_control):
            raise ValueError("plant_steps_per_control must be a positive whole number")
        if not 0 < self.mount_damping_ratio < 1:
            raise ValueError("mount damping ratio must be in (0, 1)")
        if self.q_current_limit_a <= abs(self.q_current_mean_a) + abs(self.q_current_ripple_a):
            raise ValueError("current limit must exceed the largest requested q-axis current")
        if self.torque_constant_nm_per_a <= 3 * self.torque_saturation_nm_per_a3 * self.q_current_limit_a**2:
            raise ValueError("torque must keep rising with current up to the current limit")


@dataclass(frozen=True)
class ControllerError:
    """How far the controller's knowledge is from the motor. All zero means perfect knowledge."""
    angle_deg: float = 0.0       # rotor angle reading, electrical degrees
    amplitude: float = 0.0       # 0.2 means the force harmonics are believed 20% too large
    current_loop_tau: float = 0.0  # 0.2 means the current loop is believed 20% slower

    def validate(self) -> None:
        if not all(math.isfinite(v) for v in (self.angle_deg, self.amplitude, self.current_loop_tau)):
            raise ValueError("controller errors must be finite")
        if min(self.amplitude, self.current_loop_tau) <= -1:
            raise ValueError("relative controller errors must be above -1")


def torque_from_current(iq, cfg: MotorConfig):
    return cfg.torque_constant_nm_per_a * iq - cfg.torque_saturation_nm_per_a3 * iq**3


def ripple_amplitudes(iq, cfg: MotorConfig):
    """Torque ripple size at orders 6 and 12 for a q-axis current."""
    share = iq**2 / (1.0 + (iq / cfg.force_saturation_current_a) ** 2) * cfg.effective_force_radius_m
    return cfg.force_harmonic_6_n_per_a2 * share, cfg.force_harmonic_12_n_per_a2 * share


def ripple_torque(iq, theta, cfg: MotorConfig):
    sixth, twelfth = ripple_amplitudes(iq, cfg)
    return sixth * np.sin(6 * theta + cfg.phase_6_rad) + twelfth * np.sin(12 * theta + cfg.phase_12_rad)


def current_path_response(frequency_hz: float, cfg: MotorConfig) -> complex:
    """From a calculated command to real current: one control period of delay, the hold, and the current loop."""
    period = 1 / cfg.control_rate_hz
    s = 2j * np.pi * frequency_hz
    hold = (1 - np.exp(-s * period)) / (s * period)
    return complex(np.exp(-s * period) * hold / (1 + s * cfg.current_loop_tau_s))


def cancelling_current(iq, cfg: MotorConfig) -> np.ndarray:
    """Complex order-6 and order-12 currents that leave no torque at those orders.

    The injected current also changes the force it has to cancel, so the
    amplitudes are corrected until nothing is left at either order.
    """
    iq = np.atleast_1d(np.asarray(iq, dtype=float))[:, None]
    theta = np.arange(64) * 2 * np.pi / (6 * 64)
    waves = np.exp(1j * np.outer(ORDERS, theta))
    slope = cfg.torque_constant_nm_per_a - 3 * cfg.torque_saturation_nm_per_a3 * iq**2
    current = np.zeros((len(iq), 2), dtype=complex)
    for _ in range(40):
        total = iq + (current @ waves).real
        left = ripple_torque(total, theta, cfg) + torque_from_current(total, cfg) - torque_from_current(iq, cfg)
        current = current - 2 * (left @ waves.conj().T) / len(theta) / slope
    return current


def injection_command(iq, theta, cfg: MotorConfig) -> np.ndarray:
    """Commands for both orders, advanced and enlarged to offset the current path."""
    low, high = float(np.min(iq)), float(np.max(iq))
    grid = np.linspace(low, high, 9) if high > low else np.array([low])
    table = cancelling_current(grid, cfg)
    commands = []
    for k, order in enumerate(ORDERS):
        size = np.interp(iq, grid, table[:, k].real) + 1j * np.interp(iq, grid, table[:, k].imag)
        path = current_path_response(order * cfg.electrical_frequency_hz, cfg)
        commands.append((size / path * np.exp(1j * order * theta)).real)
    return np.array(commands)


def mount_acceleration(torque_nm: np.ndarray, dt: float, cfg: MotorConfig) -> np.ndarray:
    """Acceleration at the mount radius, exact for torque that changes linearly within each step."""
    wn = 2 * np.pi * cfg.mount_natural_hz
    # States: angle, angular speed, torque/J, and its slope.
    a = np.zeros((4, 4))
    a[0, 1], a[1, 0], a[1, 1], a[1, 2], a[2, 3] = 1.0, -wn**2, -2 * cfg.mount_damping_ratio * wn, 1.0, 1.0
    halvings = max(0, int(np.ceil(np.log2(max(np.abs(a * dt).sum(axis=1).max(), 1e-9)))) + 6)
    step = np.eye(4) + sum(np.linalg.matrix_power(a * dt / 2**halvings, k) / math.factorial(k) for k in range(1, 9))
    step = np.linalg.matrix_power(step, 2**halvings)
    drive = np.asarray(torque_nm) / cfg.torsional_inertia_kg_m2
    slope = np.diff(drive, append=drive[-1]) / dt
    result = np.empty_like(drive)
    angle = speed = 0.0
    for k in range(len(drive)):
        result[k] = drive[k] + a[1, 0] * angle + a[1, 1] * speed
        angle, speed = (step[:2] @ (angle, speed, drive[k], slope[k])).tolist()
    return result * cfg.mount_radius_m


def spectrum_amplitude(signal: np.ndarray, sample_rate: float, frequency_hz: float) -> float:
    """Amplitude at one frequency over the largest whole number of its cycles at the end of the record."""
    cycles = math.floor(len(signal) * frequency_hz / sample_rate + 1e-9)
    if cycles < 1:
        raise ValueError("record is shorter than one cycle")
    x = signal[-int(round(cycles * sample_rate / frequency_hz)):]
    return float(2 * abs(np.mean((x - x.mean()) * np.exp(-2j * np.pi * frequency_hz * np.arange(len(x)) / sample_rate))))


def simulate(cfg: MotorConfig | None = None, feedforward: bool = True, error: ControllerError | None = None) -> dict:
    """Run the motor with or without injection. Traces are returned at the control rate."""
    c, e = cfg or MotorConfig(), error or ControllerError()
    c.validate()
    e.validate()
    sub = int(c.plant_steps_per_control)
    updates = int(round(c.duration_s * c.control_rate_hz))
    if updates < 20:
        raise ValueError("duration is too short")
    dt = 1 / (c.control_rate_hz * sub)
    t = np.arange(updates * sub) * dt
    theta = 2 * np.pi * c.electrical_frequency_hz * t
    request = c.q_current_mean_a + c.q_current_ripple_a * np.sin(2 * np.pi * c.q_current_ripple_hz * t)
    command = np.zeros((2, updates))
    if feedforward:
        believed = replace(c, force_harmonic_6_n_per_a2=c.force_harmonic_6_n_per_a2 * (1 + e.amplitude),
                           force_harmonic_12_n_per_a2=c.force_harmonic_12_n_per_a2 * (1 + e.amplitude),
                           current_loop_tau_s=c.current_loop_tau_s * (1 + e.current_loop_tau))
        now = slice(None, None, sub)
        # A command calculated in one control period acts in the next one.
        command[:, 1:] = injection_command(request[now], theta[now] + np.radians(e.angle_deg), believed)[:, :-1]
        # Keep the total within the limit in both directions, shrinking both orders alike.
        total = command.sum(axis=0)
        room = np.where(total > 0, c.q_current_limit_a - request[now], c.q_current_limit_a + request[now])
        command *= np.minimum(1.0, room / np.maximum(np.abs(total), 1e-12))
    held = np.repeat(command, sub, axis=1)
    current = np.zeros_like(held)
    keep = math.exp(-dt / c.current_loop_tau_s)
    for k in range(1, held.shape[1]):
        current[:, k] = held[:, k - 1] + keep * (current[:, k - 1] - held[:, k - 1])
    actual = request + current.sum(axis=0)
    # The force ripple follows the real current, injection included.
    residual = ripple_torque(actual, theta, c) + torque_from_current(actual, c) - torque_from_current(request, c)
    acceleration = mount_acceleration(residual, dt, c)
    settled = len(t) // 5
    rms = lambda x: float(np.sqrt(np.mean((x[settled:] - np.mean(x[settled:])) ** 2)))
    metrics = {
        "torque_ripple_rms_nm": rms(residual),
        "mount_acceleration_rms_m_s2": rms(acceleration),
        "torque_harmonic_6_nm": spectrum_amplitude(residual[settled:], 1 / dt, 6 * c.electrical_frequency_hz),
        "torque_harmonic_12_nm": spectrum_amplitude(residual[settled:], 1 / dt, 12 * c.electrical_frequency_hz),
        "average_torque_change_nm": float(np.mean(residual[settled:])),
        "peak_injection_a": float(np.max(np.abs(current.sum(axis=0)))),
        "peak_total_q_current_a": float(np.max(np.abs(actual))),
    }
    at = slice(None, None, sub)
    return {"time_s": t[at], "theta_e_rad": theta[at], "iq_base_a": request[at], "injection_6_a": current[0, at],
            "injection_12_a": current[1, at], "torque_ripple_nm": residual[at],
            "mount_acceleration_m_s2": acceleration[at], "metrics": metrics, "config": c}


def reductions(baseline: dict, compensated: dict) -> dict[str, float]:
    change = lambda name: 100 * (1 - compensated["metrics"][name] / baseline["metrics"][name]) if baseline["metrics"][name] else 0.0
    return {"torque_ripple_reduction_pct": change("torque_ripple_rms_nm"),
            "vibration_proxy_reduction_pct": change("mount_acceleration_rms_m_s2")}


def compare(cfg: MotorConfig | None = None, error: ControllerError | None = None) -> dict:
    baseline, compensated = simulate(cfg, False), simulate(cfg, True, error)
    return {"baseline": baseline, "compensated": compensated, "reductions": reductions(baseline, compensated)}


SENSITIVITY_CASES = (
    ("perfect knowledge", ControllerError()),
    ("rotor angle off by 1 degree", ControllerError(angle_deg=1)),
    ("rotor angle off by 2 degrees", ControllerError(angle_deg=2)),
    ("rotor angle off by 5 degrees", ControllerError(angle_deg=5)),
    ("rotor angle off by 10 degrees", ControllerError(angle_deg=10)),
    ("force believed 20% too large", ControllerError(amplitude=0.2)),
    ("force believed 20% too small", ControllerError(amplitude=-0.2)),
    ("current loop believed 30% too slow", ControllerError(current_loop_tau=0.3)),
)


def sensitivity(cfg: MotorConfig | None = None) -> list[dict]:
    """Reductions when the controller's knowledge is wrong."""
    baseline = simulate(cfg, False)
    return [{"case": name, **reductions(baseline, simulate(cfg, True, error))} for name, error in SENSITIVITY_CASES]

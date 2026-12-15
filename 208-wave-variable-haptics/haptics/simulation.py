"""A small power-wave bilateral teleoperation simulation."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
import math

import numpy as np


class DelayLine:
    """Fixed sample delay initialized with zeros; delay=0 passes through."""

    def __init__(self, samples: int):
        if samples < 0:
            raise ValueError("delay samples must be nonnegative")
        self.samples = samples
        self._queue: deque[float] = deque([0.0] * samples)

    def transmit(self, value: float) -> float:
        if self.samples == 0:
            return float(value)
        self._queue.append(float(value))
        return self._queue.popleft()

    def stored_wave_energy(self, dt: float) -> float:
        return 0.5 * dt * sum(value * value for value in self._queue)


@dataclass(frozen=True)
class Config:
    dt: float = 0.0005
    duration: float = 4.0
    delay_s: float = 0.08
    b: float = 18.0
    master_mass: float = 0.35
    slave_mass: float = 0.50
    master_damping: float = 1.8
    slave_damping: float = 2.5
    wall_stiffness: float = 450.0
    wall_damping: float = 3.0
    hand_force_n: float = 2.5
    hand_frequency_hz: float = 0.7
    contact_plane_m: float = 0.035

    def validate(self) -> None:
        if self.dt <= 0 or self.duration <= 0 or self.delay_s < 0:
            raise ValueError("dt/duration must be positive and delay nonnegative")
        if min(self.b, self.master_mass, self.slave_mass, self.wall_stiffness) <= 0:
            raise ValueError("wave impedance, masses, and wall stiffness must be positive")
        if min(self.master_damping, self.slave_damping, self.wall_damping) < 0:
            raise ValueError("damping values must be nonnegative")


def wave_transform(force: float, velocity: float, impedance: float) -> tuple[float, float]:
    """Return (incoming, outgoing) waves for a force/velocity port."""
    if impedance <= 0:
        raise ValueError("impedance must be positive")
    scale = math.sqrt(2.0 * impedance)
    return ((force + impedance * velocity) / scale,
            (force - impedance * velocity) / scale)


def run(config: Config, mode: str = "wave") -> dict[str, np.ndarray | dict]:
    """Run wave channel or direct delayed force reflection."""
    config.validate()
    if mode not in {"wave", "direct"}:
        raise ValueError("mode must be 'wave' or 'direct'")
    if mode == "wave" and config.delay_s < 0.010:
        raise ValueError("wave mode requires at least 10 ms one-way delay at this sample rate; shorter delays were numerically poor in this explicit sampled model")
    n = int(math.floor(config.duration / config.dt)) + 1
    time = np.arange(n, dtype=float) * config.dt
    delay_samples = max(1, int(round(config.delay_s / config.dt)))
    effective_delay = delay_samples * config.dt
    tx_m, tx_s = DelayLine(delay_samples), DelayLine(delay_samples)
    tx_force, tx_position = DelayLine(delay_samples), DelayLine(delay_samples)
    xm = np.zeros(n); xs = np.zeros(n); vm = np.zeros(n); vs = np.zeros(n)
    fm = np.zeros(n); fs = np.zeros(n); hand = np.zeros(n); wall = np.zeros(n)
    energy_mech = np.zeros(n); energy_channel = np.zeros(n)
    source_work = np.zeros(n); dissipation = np.zeros(n); energy_residual = np.zeros(n)
    sqrt_2b = math.sqrt(2.0 * config.b)
    a_m = a_s = 0.0

    for k in range(n - 1):
        hand[k] = config.hand_force_n * math.sin(2 * math.pi * config.hand_frequency_hz * time[k])
        penetration = max(0.0, xs[k] - config.contact_plane_m)
        wall[k] = config.wall_stiffness * penetration + (
            config.wall_damping * vs[k] if penetration > 0 and vs[k] > 0 else 0.0)
        if mode == "wave":
            fm[k] = sqrt_2b * a_m - config.b * vm[k]
            fs[k] = -sqrt_2b * a_s - config.b * vs[k]
            c_m = a_m - sqrt_2b * vm[k]
            c_s = a_s + sqrt_2b * vs[k]
            # Receive old channel waves first; outgoing waves enter the FIFOs below.
            next_a_s = tx_m.transmit(c_m)
            next_a_m = tx_s.transmit(c_s)
            a_m, a_s = next_a_m, next_a_s
        else:
            delayed_wall = tx_force.transmit(wall[k])
            delayed_xm = tx_position.transmit(xm[k])
            fm[k] = -delayed_wall
            fs[k] = 0.8 * (delayed_xm - xs[k]) - 0.5 * vs[k]

        am = (hand[k] + fm[k] - config.master_damping * vm[k]) / config.master_mass
        ass = (fs[k] - wall[k] - config.slave_damping * vs[k]) / config.slave_mass
        vm[k + 1] = vm[k] + config.dt * am
        vs[k + 1] = vs[k] + config.dt * ass
        xm[k + 1] = xm[k] + config.dt * vm[k + 1]
        xs[k + 1] = xs[k] + config.dt * vs[k + 1]
        source_work[k + 1] = source_work[k] + config.dt * hand[k] * (vm[k] + vm[k + 1]) / 2
        d_wall = config.dt * config.wall_damping * max(vs[k], 0.0) ** 2 if penetration > 0 else 0.0
        dissipation[k + 1] = dissipation[k] + config.dt * (
            config.master_damping * vm[k] ** 2 + config.slave_damping * vs[k] ** 2) + d_wall
        energy_mech[k + 1] = (0.5 * config.master_mass * vm[k + 1] ** 2
                              + 0.5 * config.slave_mass * vs[k + 1] ** 2
                              + 0.5 * config.wall_stiffness * max(0.0, xs[k + 1] - config.contact_plane_m) ** 2)
        if mode == "wave":
            energy_channel[k + 1] = tx_m.stored_wave_energy(config.dt) + tx_s.stored_wave_energy(config.dt)
        energy_residual[k + 1] = (source_work[k + 1] - dissipation[k + 1]
                                  - energy_mech[k + 1] - energy_channel[k + 1])

    hand[-1] = config.hand_force_n * math.sin(2 * math.pi * config.hand_frequency_hz * time[-1])
    penetration = max(0.0, xs[-1] - config.contact_plane_m)
    wall[-1] = config.wall_stiffness * penetration + (
        config.wall_damping * vs[-1] if penetration > 0 and vs[-1] > 0 else 0.0)
    summary = {
        "mode": mode, "config": asdict(config), "delay_samples": delay_samples,
        "effective_delay_s": effective_delay,
        "peak_master_position_m": float(np.max(np.abs(xm))),
        "peak_slave_position_m": float(np.max(np.abs(xs))),
        "peak_contact_force_n": float(np.max(wall)),
        "peak_speed_m_s": float(max(np.max(np.abs(vm)), np.max(np.abs(vs)))),
        "final_mechanical_energy_j": float(energy_mech[-1]),
        "final_channel_energy_j": float(energy_channel[-1]),
        "final_source_work_j": float(source_work[-1]),
        "final_dissipated_energy_j": float(dissipation[-1]),
        "final_energy_residual_j": float(energy_residual[-1]) if mode == "wave" else None,
        "max_abs_energy_residual_j": float(np.max(np.abs(energy_residual))) if mode == "wave" else None,
        "energy_balance_applicable": mode == "wave",
        "finite": bool(np.isfinite(np.column_stack((xm, xs, vm, vs, fm, fs, wall))).all()),
    }
    return {"time": time, "master_position": xm, "slave_position": xs,
            "master_velocity": vm, "slave_velocity": vs, "master_force": fm,
            "slave_force": fs, "hand_force": hand, "contact_force": wall,
            "mechanical_energy": energy_mech, "channel_energy": energy_channel,
            "source_work": source_work, "dissipated_energy": dissipation,
            "energy_residual": energy_residual, "summary": summary}

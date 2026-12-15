from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class JointMove:
    name: str
    start_position: float
    target_position: float
    max_velocity: float
    max_acceleration: float
    max_jerk: float

    def validate(self) -> None:
        values = (self.start_position, self.target_position, self.max_velocity,
                  self.max_acceleration, self.max_jerk)
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"{self.name}: values must be finite")
        if min(self.max_velocity, self.max_acceleration, self.max_jerk) <= 0:
            raise ValueError(f"{self.name}: velocity, acceleration, and jerk limits must be positive")
        if not self.name:
            raise ValueError("joint name must not be empty")


@dataclass(frozen=True)
class Plan:
    move: JointMove
    segment_durations_s: tuple[float, ...]
    segment_jerks: tuple[float, ...]
    time_scale: float = 1.0

    @property
    def duration_s(self) -> float:
        return sum(self.segment_durations_s)

    def sample(self, times_s: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Sample exact constant-jerk segments; boundaries are right-continuous."""
        t = np.asarray(times_s, dtype=float)
        if np.any(~np.isfinite(t)) or np.any(t < 0) or np.any(t > self.duration_s + 1e-10):
            raise ValueError("sample times must be finite and lie within the trajectory")
        position = np.empty_like(t)
        velocity = np.empty_like(t)
        acceleration = np.empty_like(t)
        jerk_out = np.empty_like(t)
        boundaries = np.cumsum((0.0,) + self.segment_durations_s)
        direction = math.copysign(1.0, self.move.target_position-self.move.start_position) if self.move.target_position != self.move.start_position else 1.0
        for index, query in np.ndenumerate(t):
            x, v, a = self.move.start_position, 0.0, 0.0
            remaining = float(query)
            for seg, (duration, normalized_jerk) in enumerate(zip(self.segment_durations_s, self.segment_jerks)):
                step = min(remaining, duration)
                j = (direction * self.move.max_jerk * normalized_jerk
                     / self.time_scale**3)
                x += v*step + 0.5*a*step**2 + j*step**3/6.0
                v += a*step + 0.5*j*step**2
                a += j*step
                remaining -= step
                if remaining <= 1e-14:
                    break
            phase = int(np.searchsorted(boundaries[1:], query, side="right"))
            j_out = 0.0 if phase >= len(self.segment_jerks) else (
                direction * self.move.max_jerk * self.segment_jerks[phase]
                / self.time_scale**3)
            position[index], velocity[index], acceleration[index], jerk_out[index] = x, v, a, j_out
        return position, velocity, acceleration, jerk_out


def _accel_phase(peak_velocity: float, max_acceleration: float,
                 max_jerk: float) -> tuple[float, float, float]:
    """Return (jerk-ramp duration, constant-accel duration, peak acceleration)."""
    t_j_limit = max_acceleration / max_jerk
    t_j = min(t_j_limit, math.sqrt(peak_velocity / max_jerk))
    peak_acceleration = max_jerk * t_j
    t_a = max(0.0, peak_velocity / peak_acceleration - t_j)
    return t_j, t_a, peak_acceleration


def _minimum_distance_for_peak(peak_velocity: float, acceleration: float,
                               jerk: float) -> tuple[float, float, float, float]:
    t_j, t_a, peak_acceleration = _accel_phase(peak_velocity, acceleration, jerk)
    t_accel = 2.0*t_j + t_a
    return peak_velocity*t_accel, t_j, t_a, peak_acceleration


def plan_joint(move: JointMove, synchronization_duration_s: float | None = None) -> Plan:
    """Plan a symmetric rest-to-rest move with up to seven constant-jerk segments.

    Per-joint minimum-time profiles use a monotone bisection for the peak velocity;
    a requested shared duration only time-stretches the trajectory and therefore
    remains within all kinematic limits.
    """
    move.validate()
    distance = abs(move.target_position-move.start_position)
    if distance == 0:
        base = Plan(move, (0.0,)*7, (0.0,)*7)
    else:
        distance_at_vmax, *_ = _minimum_distance_for_peak(
            move.max_velocity, move.max_acceleration, move.max_jerk)
        if distance >= distance_at_vmax:
            peak_velocity = move.max_velocity
            _, t_j, t_a, _ = _minimum_distance_for_peak(
                peak_velocity, move.max_acceleration, move.max_jerk)
            t_cruise = (distance-distance_at_vmax)/peak_velocity
        else:
            lo, hi = 0.0, move.max_velocity
            for _ in range(120):
                mid = (lo+hi)/2.0
                req, *_ = _minimum_distance_for_peak(mid, move.max_acceleration, move.max_jerk)
                if req < distance:
                    lo = mid
                else:
                    hi = mid
            peak_velocity = (lo+hi)/2.0
            _, t_j, t_a, _ = _minimum_distance_for_peak(
                peak_velocity, move.max_acceleration, move.max_jerk)
            t_cruise = max(0.0, (distance-_minimum_distance_for_peak(
                peak_velocity, move.max_acceleration, move.max_jerk)[0])/peak_velocity)
        base = Plan(move, (t_j, t_a, t_j, t_cruise, t_j, t_a, t_j),
                    (1.0, 0.0, -1.0, 0.0, -1.0, 0.0, 1.0))
    if synchronization_duration_s is None:
        return base
    if not math.isfinite(synchronization_duration_s) or synchronization_duration_s < base.duration_s:
        raise ValueError("synchronization duration must be finite and at least the minimum profile duration")
    if base.duration_s == 0:
        return Plan(move, (0.0, 0.0, 0.0, synchronization_duration_s, 0.0, 0.0, 0.0),
                    (0.0,)*7)
    factor = synchronization_duration_s/base.duration_s if base.duration_s else 1.0
    return Plan(move, tuple(x*factor for x in base.segment_durations_s),
                base.segment_jerks, factor)


def plan_synchronized(moves: list[JointMove]) -> tuple[list[Plan], float]:
    """Time-stretch independent joint profiles to a common end time."""
    if not moves:
        raise ValueError("at least one joint is required")
    minimum = [plan_joint(move) for move in moves]
    duration = max(plan.duration_s for plan in minimum)
    return [plan_joint(move, duration) for move in moves], duration

"""Deterministic free-fall / impact / posture / immobility state machine."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
import math
from typing import Any

import numpy as np

G = 9.80665


class State(str, Enum):
    MONITOR = "MONITOR"
    FREE_FALL = "FREE_FALL"
    IMPACT = "IMPACT"
    POST_IMPACT = "POST_IMPACT"
    ALARM = "ALARM"


@dataclass(frozen=True)
class DetectorConfig:
    sample_rate_hz: float = 50.0
    duration_s: float = 12.0
    event_start_s: float = 2.0
    freefall_g: float = 0.6
    freefall_min_s: float = 0.08
    impact_g: float = 2.5
    jerk_g_s: float = 60.0
    impact_window_s: float = 1.0        # impact must follow the start of the fall within this
    post_impact_window_s: float = 20.0  # stillness must be complete within this after impact
    orientation_change_deg: float = 45.0
    immobile_gyro_dps: float = 20.0
    immobile_window_s: float = 0.4
    immobile_hold_s: float = 1.5
    variance_limit_g: float = 0.04
    still_fraction: float = 0.9         # share of the hold time that must be still
    upright_deg: float = 30.0           # back within this of the earlier posture...
    upright_hold_s: float = 3.0         # ...for this long means the wearer got up
    sensor_loss_s: float = 0.5
    noise_g: float = 0.015
    random_seed: int = 40

    def validate(self):
        for key, val in asdict(self).items():
            if key == "random_seed":
                if not isinstance(val, int) or val < 0:
                    raise ValueError("random_seed must be a nonnegative integer")
                continue
            if not math.isfinite(val) or val <= 0:
                raise ValueError(f"{key} must be positive and finite")
        if self.still_fraction > 1 or not self.upright_deg < self.orientation_change_deg < 180:
            raise ValueError("still fraction must not exceed one and posture angles must be in order")
        if self.immobile_hold_s >= self.post_impact_window_s:
            raise ValueError("the stillness hold must fit inside the post-impact window")
        if self.event_start_s < 1 or self.event_start_s + 2.5 > self.duration_s:
            raise ValueError("event must leave a baseline and at least 2.5 seconds afterward")


def generate_scenario(kind: str, config: DetectorConfig = DetectorConfig()) -> dict[str, np.ndarray]:
    config.validate()
    if kind not in {"fall", "near_fall", "sit_down", "walking", "device_drop"}:
        raise ValueError(f"unknown scenario: {kind}")
    dt = 1 / config.sample_rate_hz
    time = np.arange(0, config.duration_s, dt)
    rng = np.random.default_rng(config.random_seed)
    acc = np.zeros((len(time), 3)); acc[:, 2] = G
    gyro = np.zeros((len(time), 3))
    if kind == "walking":
        acc[:, 0] = 0.25 * G * np.sin(2 * np.pi * 1.8 * time)
        acc[:, 1] = 0.15 * G * np.sin(2 * np.pi * 1.8 * time + 0.8)
        acc[:, 2] = G + 0.22 * G * np.sin(2 * np.pi * 1.8 * time)
        gyro[:, 1] = 12 * np.sin(2 * np.pi * 1.8 * time)
    elif kind == "sit_down":
        impact_index = int((config.event_start_s + 0.35) * config.sample_rate_hz)
        acc[impact_index, 2] = 2.3 * G
        gyro[impact_index, 0] = 120
    else:
        freefall_end = config.event_start_s + 0.18
        impact_time = freefall_end + 0.02
        ff = (time >= config.event_start_s) & (time < freefall_end)
        acc[ff] = np.array([0.02, 0.01, 0.18 * G])
        impact_index = int(impact_time * config.sample_rate_hz)
        acc[impact_index] = np.array([0.1 * G, 0.0, 3.5 * G])
        gyro[impact_index] = np.array([180, 60, 0])
        angle = math.radians(25 if kind == "near_fall" else 70)
        post = time >= impact_time + 0.04
        acc[post] = np.array([math.sin(angle) * G, 0, math.cos(angle) * G])
        if kind == "device_drop":
            # A dropped wearable can satisfy the same simple inertial features.
            pass
        if kind == "near_fall":
            # Brief recovery motion breaks the immobility condition.
            move = (time >= impact_time + 0.5) & (time < impact_time + 1.0)
            gyro[move, 1] = 45
            acc[move, 0] += 0.25 * G
    acc += rng.normal(0, config.noise_g * G, acc.shape)
    gyro += rng.normal(0, 1.5, gyro.shape)
    return {"time_s": time, "acc_m_s2": acc, "gyro_dps": gyro, "scenario": np.array([kind] * len(time))}


def _angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(math.acos(float(np.clip(
        np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12), -1, 1))))


def classify(data: dict[str, np.ndarray], config: DetectorConfig = DetectorConfig()) -> dict[str, Any]:
    """Run the state machine. A missing sensor reading is passed as NaN.

    The posture reference is the average acceleration over the second that ends 0.2 s before
    the fall begins, so it follows whatever the wearer was doing just before.
    """
    config.validate()
    acc = np.array(data["acc_m_s2"], dtype=float)
    gyro = np.array(data["gyro_dps"], dtype=float)
    time = np.asarray(data["time_s"], dtype=float)
    if acc.shape != (len(time), 3) or gyro.shape != acc.shape or len(time) < 2:
        raise ValueError("expected equally sized time and 3-axis sensor arrays")
    steps = np.diff(time)
    dt = float(np.median(steps))
    if not np.isfinite(time).all() or dt <= 0 or np.max(np.abs(steps - dt)) > 0.5 * dt:
        raise ValueError("samples must be evenly spaced; pass lost samples as NaN")

    def samples(seconds: float) -> int:
        return max(1, int(math.ceil(seconds / dt - 1e-6)))

    missing = ~(np.isfinite(acc).all(axis=1) & np.isfinite(gyro).all(axis=1))
    for idx in np.flatnonzero(missing):  # hold the last reading; it is never counted as evidence
        acc[idx] = acc[idx - 1] if idx else [0.0, 0.0, G]
        gyro[idx] = gyro[idx - 1] if idx else 0.0
    magnitude_g = np.linalg.norm(acc, axis=1) / G
    # Jerk over at least 20 ms, so that the threshold means the same at higher sample rates.
    lag = samples(0.02)
    jerk_g_s = np.zeros(len(time))
    jerk_g_s[lag:] = np.linalg.norm(acc[lag:] - acc[:-lag], axis=1) / G / (lag * dt)
    gyro_mag = np.linalg.norm(gyro, axis=1)

    states = np.full(len(time), State.MONITOR.value, dtype=object)
    sensor_fault = np.zeros(len(time), dtype=bool)
    state = State.MONITOR
    low_g = upright = lost = 0
    reference = None
    fall_index = impact_index = None
    impact_time = None
    window = max(2, samples(config.immobile_window_s))
    hold = samples(config.immobile_hold_s)
    still = np.zeros(len(time), dtype=bool)
    for idx in range(len(time)):
        lost = lost + 1 if missing[idx] else 0
        sensor_fault[idx] = lost >= samples(config.sensor_loss_s)
        if state == State.ALARM:
            states[idx] = state.value
            continue
        if state == State.MONITOR and not missing[idx]:
            low_g = low_g + 1 if magnitude_g[idx] < config.freefall_g else 0
            if low_g >= samples(config.freefall_min_s):
                fall_index = idx - low_g + 1
                end = fall_index - samples(0.2)
                before = np.arange(max(0, end - samples(1.0)), max(0, end))
                before = before[~missing[before]]
                if len(before) >= samples(0.25):
                    reference = np.mean(acc[before], axis=0)
                    state = State.FREE_FALL
        elif state == State.FREE_FALL:
            if not missing[idx] and (magnitude_g[idx] >= config.impact_g or jerk_g_s[idx] >= config.jerk_g_s):
                state = State.IMPACT
                impact_time, impact_index = time[idx], idx
                upright = 0
                still[:] = False
            elif idx - fall_index >= samples(config.impact_window_s):
                state, low_g = State.MONITOR, 0
        elif state == State.IMPACT:
            state = State.POST_IMPACT
        elif state == State.POST_IMPACT:
            recent = slice(max(impact_index + 1, idx - window + 1), idx + 1)
            angle = _angle_deg(np.mean(acc[recent], axis=0), reference)
            still[idx] = (not missing[idx] and angle >= config.orientation_change_deg and
                          gyro_mag[idx] <= config.immobile_gyro_dps and
                          float(np.var(magnitude_g[recent])) <= config.variance_limit_g**2)
            upright = upright + 1 if angle <= config.upright_deg else 0
            considered = slice(idx - hold + 1, idx + 1)
            if idx - hold >= impact_index and np.mean(still[considered]) >= config.still_fraction:
                state = State.ALARM
            elif upright >= samples(config.upright_hold_s) or idx - impact_index >= samples(config.post_impact_window_s):
                state, low_g = State.MONITOR, 0
        states[idx] = state.value
    alarm_indices = np.flatnonzero(states == State.ALARM.value)
    return {"state": states, "magnitude_g": magnitude_g, "jerk_g_s": jerk_g_s,
            "alarm": bool(alarm_indices.size),
            "alarm_time_s": float(time[alarm_indices[0]]) if alarm_indices.size else None,
            "impact_time_s": float(impact_time) if impact_time is not None else None,
            "impact_index": impact_index, "sensor_fault": sensor_fault, "config": asdict(config)}

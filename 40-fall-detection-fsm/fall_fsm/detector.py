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
    jerk_g_s: float = 20.0
    orientation_change_deg: float = 45.0
    immobile_gyro_dps: float = 20.0
    immobile_window_s: float = 0.4
    immobile_hold_s: float = 1.5
    variance_limit_g: float = 0.04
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


def classify(data: dict[str, np.ndarray], config: DetectorConfig = DetectorConfig()) -> dict[str, Any]:
    config.validate()
    acc = data["acc_m_s2"]
    gyro = data["gyro_dps"]
    time = data["time_s"]
    if acc.shape != (len(time), 3) or gyro.shape != acc.shape or len(time) < 2:
        raise ValueError("expected equally sized time and 3-axis sensor arrays")
    dt = float(np.median(np.diff(time)))
    magnitude_g = np.linalg.norm(acc, axis=1) / G
    jerk_g_s = np.r_[0, np.linalg.norm(np.diff(acc, axis=0), axis=1) / G / dt]
    gyro_mag = np.linalg.norm(gyro, axis=1)
    baseline_count = max(1, int(config.sample_rate_hz))
    reference = np.mean(acc[:baseline_count], axis=0)
    ref_norm = max(np.linalg.norm(reference), 1e-9)
    states = np.full(len(time), State.MONITOR.value, dtype=object)
    state = State.MONITOR
    freefall_samples = 0
    immobile_samples = 0
    impact_time = None
    impact_index = None
    variance_samples = max(2, int(config.immobile_window_s * config.sample_rate_hz))
    for idx in range(len(time)):
        if state == State.ALARM:
            states[idx] = state.value
            continue
        if state == State.MONITOR:
            freefall_samples = freefall_samples + 1 if magnitude_g[idx] < config.freefall_g else 0
            if freefall_samples * dt >= config.freefall_min_s:
                state = State.FREE_FALL
        elif state == State.FREE_FALL:
            if magnitude_g[idx] >= config.impact_g or jerk_g_s[idx] >= config.jerk_g_s:
                state = State.IMPACT
                impact_time = time[idx]
                impact_index = idx
                immobile_samples = 0
        elif state == State.IMPACT:
            state = State.POST_IMPACT
        elif state == State.POST_IMPACT:
            orientation = math.degrees(math.acos(float(np.clip(np.dot(acc[idx], reference) /
                    (np.linalg.norm(acc[idx]) * ref_norm + 1e-12), -1, 1))))
            start = max(0, idx - variance_samples + 1)
            quiet_variance = float(np.var(magnitude_g[start:idx + 1]))
            immobile = (orientation >= config.orientation_change_deg and
                        gyro_mag[idx] <= config.immobile_gyro_dps and
                        quiet_variance <= config.variance_limit_g**2)
            immobile_samples = immobile_samples + 1 if immobile else 0
            if immobile_samples * dt >= config.immobile_hold_s:
                state = State.ALARM
        states[idx] = state.value
    alarm_indices = np.flatnonzero(states == State.ALARM.value)
    return {"state": states, "magnitude_g": magnitude_g, "jerk_g_s": jerk_g_s,
            "alarm": bool(alarm_indices.size),
            "alarm_time_s": float(time[alarm_indices[0]]) if alarm_indices.size else None,
            "impact_time_s": float(impact_time) if impact_time is not None else None,
            "impact_index": impact_index, "config": asdict(config)}

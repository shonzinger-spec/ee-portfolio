"""Coherent integrate-and-dump I/Q demodulation and baseline anomaly scoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any

import numpy as np


@dataclass(frozen=True)
class DetectorConfig:
    carrier_hz: float = 1_000_000.0
    sample_rate_hz: float = 8_000_000.0
    duration_s: float = 0.16
    bubble_start_s: float | None = 0.09
    bubble_duration_s: float = 0.01
    bubble_amplitude_ratio: float = 0.08
    bubble_phase_rad: float = 0.65
    noise_std: float = 0.02
    ambient_offset: float = 0.05
    baseline_s: float = 0.04
    z_threshold: float = 6.0
    min_consecutive: int = 2
    random_seed: int = 24038

    def validate(self) -> None:
        if not all(math.isfinite(v) and v > 0 for v in (self.carrier_hz, self.sample_rate_hz,
                self.duration_s, self.bubble_duration_s, self.noise_std, self.baseline_s,
                self.z_threshold)):
            raise ValueError("frequencies, durations, noise and threshold must be positive and finite")
        samples_per_cycle = self.sample_rate_hz / self.carrier_hz
        if not math.isclose(samples_per_cycle, round(samples_per_cycle), rel_tol=0, abs_tol=1e-9):
            raise ValueError("sample_rate_hz / carrier_hz must be an integer for coherent block demodulation")
        if samples_per_cycle < 4 or self.duration_s <= self.baseline_s:
            raise ValueError("at least four samples per cycle and a post-baseline interval are required")
        if not 0 < self.bubble_amplitude_ratio <= 1 or not 0 < self.baseline_s < self.duration_s:
            raise ValueError("bubble amplitude ratio and baseline interval are out of range")
        if self.min_consecutive < 1:
            raise ValueError("min_consecutive must be at least one")
        if self.bubble_start_s is not None and (self.bubble_start_s < self.baseline_s or
                self.bubble_start_s + self.bubble_duration_s > self.duration_s):
            raise ValueError("bubble interval must be after baseline and inside the record")


def generate_signal(config: DetectorConfig = DetectorConfig()) -> tuple[np.ndarray, np.ndarray]:
    """Generate noisy CW carrier; bubble is modeled as attenuation and phase step."""
    config.validate()
    samples_per_cycle = int(round(config.sample_rate_hz / config.carrier_hz))
    sample_count = int(config.duration_s * config.sample_rate_hz)
    if sample_count > 5_000_000:
        raise ValueError("signal exceeds five million samples")
    rng = np.random.default_rng(config.random_seed)
    time = np.arange(sample_count, dtype=np.float64) / config.sample_rate_hz
    amplitude = np.ones(sample_count)
    phase = np.zeros(sample_count)
    if config.bubble_start_s is not None:
        mask = (time >= config.bubble_start_s) & (time < config.bubble_start_s + config.bubble_duration_s)
        amplitude[mask] = config.bubble_amplitude_ratio
        phase[mask] = config.bubble_phase_rad
    carrier_phase = 2 * np.pi * config.carrier_hz * time + phase
    received = amplitude * np.cos(carrier_phase) + config.ambient_offset
    received += rng.normal(0.0, config.noise_std, sample_count)
    return time, received


def iq_demodulate(signal: np.ndarray, config: DetectorConfig = DetectorConfig()) -> dict[str, np.ndarray]:
    """Coherently mix against local sin/cos and average each integer carrier cycle."""
    config.validate()
    n = int(round(config.sample_rate_hz / config.carrier_hz))
    trimmed = np.asarray(signal, dtype=np.float64)[:len(signal) // n * n]
    blocks = trimmed.reshape(-1, n)
    phase_ref = 2 * np.pi * np.arange(n) / n
    i = 2 * np.mean(blocks * np.cos(phase_ref), axis=1)
    q = -2 * np.mean(blocks * np.sin(phase_ref), axis=1)
    envelope = np.hypot(i, q)
    phase = np.arctan2(q, i)
    time = np.arange(len(i)) * n / config.sample_rate_hz
    return {"time_s": time, "i": i, "q": q, "amplitude": envelope, "phase_rad": phase}


def _robust_sigma(values: np.ndarray, floor: float) -> float:
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    return max(1.4826 * mad, floor)


def detect(features: dict[str, np.ndarray], config: DetectorConfig = DetectorConfig()) -> dict[str, Any]:
    baseline = features["time_s"] < config.baseline_s
    if np.count_nonzero(baseline) < 10:
        raise ValueError("baseline interval must contain at least ten demodulated samples")
    base_amp = float(np.median(features["amplitude"][baseline]))
    base_phase = float(np.angle(np.mean(np.exp(1j * features["phase_rad"][baseline]))))
    amp_sigma = _robust_sigma(features["amplitude"][baseline], 0.002)
    phase_delta = np.angle(np.exp(1j * (features["phase_rad"] - base_phase)))
    phase_sigma = _robust_sigma(np.angle(np.exp(1j * (features["phase_rad"][baseline] - base_phase))), 0.01)
    amp_score = (base_amp - features["amplitude"]) / amp_sigma
    phase_score = np.abs(phase_delta) / phase_sigma
    score = np.maximum(amp_score, phase_score)
    raw_alarm = (score >= config.z_threshold) & ~baseline
    confirmed = np.zeros(raw_alarm.shape, dtype=bool)
    run = 0
    for idx, active in enumerate(raw_alarm):
        run = run + 1 if active else 0
        if run >= config.min_consecutive:
            confirmed[idx - config.min_consecutive + 1:idx + 1] = True
    alarm_indices = np.flatnonzero(confirmed)
    return {"baseline_amplitude": base_amp, "baseline_phase_rad": base_phase,
            "amplitude_sigma": amp_sigma, "phase_sigma_rad": phase_sigma,
            "amplitude_z": amp_score, "phase_z": phase_score, "score": score,
            "alarm": confirmed, "first_alarm_s": float(features["time_s"][alarm_indices[0]]) if alarm_indices.size else None,
            "config": asdict(config)}


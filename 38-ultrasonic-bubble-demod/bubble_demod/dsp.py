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
    # Decisions use I/Q averaged over this block, and need this many blocks in a row.
    decision_block_s: float = 0.0001
    min_consecutive: int = 5
    # Smallest changes treated as real, however quiet the baseline is.
    min_amplitude_drop: float = 0.05   # fraction of the reference
    min_phase_change_rad: float = 0.10
    # Amplitude measured with the line known to be full of fluid. Without it, air or a dead
    # sensor at start-up would be learned as normal.
    fluid_amplitude: float = 1.0
    fluid_amplitude_tolerance: float = 0.30
    # The reference follows slow drift with this time constant while nothing is suspected.
    reference_tau_s: float = 0.05
    random_seed: int = 24038

    def validate(self) -> None:
        if not all(math.isfinite(v) and v > 0 for v in (self.carrier_hz, self.sample_rate_hz,
                self.duration_s, self.bubble_duration_s, self.noise_std, self.baseline_s,
                self.z_threshold, self.decision_block_s, self.min_amplitude_drop, self.min_phase_change_rad,
                self.fluid_amplitude, self.fluid_amplitude_tolerance, self.reference_tau_s)):
            raise ValueError("frequencies, durations, noise and threshold must be positive and finite")
        samples_per_cycle = self.sample_rate_hz / self.carrier_hz
        if not math.isclose(samples_per_cycle, round(samples_per_cycle), rel_tol=0, abs_tol=1e-9):
            raise ValueError("sample_rate_hz / carrier_hz must be an integer for coherent block demodulation")
        if samples_per_cycle < 4 or self.duration_s <= self.baseline_s:
            raise ValueError("at least four samples per cycle and a post-baseline interval are required")
        if not 0 < self.bubble_amplitude_ratio <= 1 or not 0 < self.baseline_s < self.duration_s:
            raise ValueError("bubble amplitude ratio and baseline interval are out of range")
        if isinstance(self.min_consecutive, bool) or not isinstance(self.min_consecutive, int) or self.min_consecutive < 1:
            raise ValueError("min_consecutive must be an integer of at least one")
        if not self.min_amplitude_drop < self.fluid_amplitude_tolerance < 1:
            raise ValueError("amplitude limits require minimum drop < fluid tolerance < 1")
        if self.decision_block_s * 10 > self.baseline_s or self.decision_block_s * self.carrier_hz < 1:
            raise ValueError("a decision block must hold a carrier cycle and the baseline ten blocks")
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


def _robust_sigma(values: np.ndarray) -> float:
    return 1.4826 * float(np.median(np.abs(values - np.median(values))))


def _wrap(angle):
    return np.angle(np.exp(1j * np.asarray(angle)))


def detect(features: dict[str, np.ndarray], config: DetectorConfig = DetectorConfig()) -> dict[str, Any]:
    """Compare block-averaged amplitude and phase with a fluid reference.

    `alarm` is on while air is suspected or the signal is unusable. It changes only when the
    deciding block has been received, so reported times are the times an alarm would sound.
    `cause` is 0 none, 1 change from the reference, 2 amplitude outside the fluid range,
    3 readings missing.
    """
    config.validate()
    cycles = max(1, int(round(config.decision_block_s * config.carrier_hz)))
    count = len(features["i"]) // cycles
    base_blocks = int(round(config.baseline_s * config.carrier_hz / cycles))
    if count <= base_blocks or base_blocks < 10:
        raise ValueError("record must hold at least ten baseline blocks and one more")
    iq = np.asarray(features["i"]) + 1j * np.asarray(features["q"])
    blocks = iq[:count * cycles].reshape(count, cycles)
    usable = np.isfinite(blocks)
    present = usable.mean(axis=1) >= 0.5
    mean = np.where(usable, blocks, 0).sum(axis=1) / np.maximum(usable.sum(axis=1), 1)
    amplitude, phase = np.abs(mean), np.angle(mean)

    base = present[:base_blocks]
    low = config.fluid_amplitude * (1 - config.fluid_amplitude_tolerance)
    high = config.fluid_amplitude * (1 + config.fluid_amplitude_tolerance)
    if np.count_nonzero(base) >= 0.5 * base_blocks:
        ref_amp = float(np.median(amplitude[:base_blocks][base]))
        ref_phase = float(np.angle(np.mean(np.exp(1j * phase[:base_blocks][base]))))
        amp_sigma = _robust_sigma(amplitude[:base_blocks][base])
        phase_sigma = _robust_sigma(_wrap(phase[:base_blocks][base] - ref_phase))
        reference_ok = low <= ref_amp <= high
    else:
        ref_amp, ref_phase, amp_sigma, phase_sigma = config.fluid_amplitude, 0.0, 0.0, 0.0
        reference_ok = False
    if not reference_ok:
        # Fall back to the measured fluid level. Phase has no absolute reference.
        ref_amp, amp_sigma = config.fluid_amplitude, 0.0
    start_amp, start_phase = ref_amp, ref_phase
    amp_limit = max(config.z_threshold * amp_sigma, config.min_amplitude_drop * ref_amp)
    phase_limit = max(config.z_threshold * phase_sigma, config.min_phase_change_rad)

    follow = 1 - math.exp(-cycles / config.carrier_hz / config.reference_tau_s)
    score = np.zeros(count)
    cause = np.zeros(count, dtype=np.int8)
    alarm = np.zeros(count, dtype=bool)
    run = quiet = 0
    for k in range(count):
        if not present[k]:
            cause[k] = 3
        else:
            amp_part = (ref_amp - amplitude[k]) / amp_limit
            phase_part = abs(float(_wrap(phase[k] - ref_phase))) / phase_limit if reference_ok else 0.0
            score[k] = max(amp_part, phase_part)
            if not low <= amplitude[k] <= high:
                cause[k] = 2
            elif score[k] >= 1 and k >= base_blocks:
                cause[k] = 1
            elif score[k] < 0.5 and k >= base_blocks:
                ref_amp += follow * (amplitude[k] - ref_amp)
                ref_phase += follow * float(_wrap(phase[k] - ref_phase))
        run, quiet = (run + 1, 0) if cause[k] else (0, quiet + 1)
        alarm[k] = run >= config.min_consecutive or (k > 0 and alarm[k - 1] and quiet < config.min_consecutive)

    def spread(values):
        # A block's result is known only once the block has ended.
        shifted = np.concatenate([values[:1] * 0, values])
        return np.repeat(shifted, cycles)[:len(iq)] if len(iq) <= (count + 1) * cycles else None
    alarm_blocks = np.flatnonzero(alarm)
    first = float((alarm_blocks[0] + 1) * cycles / config.carrier_hz) if alarm_blocks.size else None
    return {"baseline_amplitude": start_amp, "baseline_phase_rad": start_phase, "reference_ok": reference_ok,
            "amplitude_sigma": amp_sigma, "phase_sigma_rad": phase_sigma,
            "score": spread(score), "alarm": spread(alarm), "cause": spread(cause), "first_alarm_s": first,
            "first_cause": int(cause[alarm_blocks[0]]) if alarm_blocks.size else 0,
            "alarm_s": float(alarm.sum() * cycles / config.carrier_hz), "config": asdict(config)}

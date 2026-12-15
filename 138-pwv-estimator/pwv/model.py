"""Pulse detection and upsampled foot timing for generated two-site waveforms."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    sample_rate_hz: float
    duration_s: float
    heart_rate_bpm: float
    path_length_m: float
    transit_time_s: float
    waveform_noise_sd: float
    baseline_wander_amplitude: float
    timing_jitter_sd_s: float
    upsample_factor: int
    rng_seed: int

    def __post_init__(self) -> None:
        values = [self.sample_rate_hz, self.duration_s, self.heart_rate_bpm,
                  self.path_length_m, self.transit_time_s, self.waveform_noise_sd,
                  self.baseline_wander_amplitude, self.timing_jitter_sd_s]
        if not np.isfinite(values).all():
            raise ValueError("configuration values must be finite")
        if min(self.sample_rate_hz, self.duration_s, self.heart_rate_bpm,
               self.path_length_m, self.transit_time_s, self.upsample_factor) <= 0:
            raise ValueError("rates, durations, distance, transit time, and upsample factor must be positive")
        if min(self.waveform_noise_sd, self.baseline_wander_amplitude,
               self.timing_jitter_sd_s) < 0:
            raise ValueError("noise and jitter values must be nonnegative")
        if self.upsample_factor > 128:
            raise ValueError("upsample factor is capped at 128")
        if self.heart_rate_bpm >= 220 or self.heart_rate_bpm < 30:
            raise ValueError("synthetic heart rate must be in [30, 220) bpm")


@dataclass(frozen=True)
class Scenario:
    name: str
    config: Config


def generate_waveforms(cfg: Config) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(cfg.rng_seed)
    count = int(round(cfg.sample_rate_hz * cfg.duration_s))
    t = np.arange(count) / cfg.sample_rate_hz
    period = 60.0 / cfg.heart_rate_bpm
    proximal_times: list[float] = []
    distal_times: list[float] = []
    beat = 0
    while beat * period + .5 < cfg.duration_s:
        foot = .5 + beat * period + rng.normal(0.0, cfg.timing_jitter_sd_s)
        proximal_times.append(foot)
        distal_times.append(foot + cfg.transit_time_s)
        beat += 1
    carotid = np.zeros(count)
    ppg = np.zeros(count)
    for foot in proximal_times:
        u = t - foot
        active = u >= 0
        ua = u[active]
        carotid[active] += 1.00 * (1.0 - np.exp(-ua/.022)) * np.exp(-ua/.20)
        carotid[active] += .10 * (1.0 - np.exp(-ua/.045)) * np.exp(-np.maximum(ua-.28, 0)/.22) * (ua >= .28)
    for foot in distal_times:
        u = t - foot
        active = u >= 0
        ua = u[active]
        ppg[active] += .82 * (1.0 - np.exp(-ua/.050)) * np.exp(-ua/.29)
        ppg[active] += .16 * (1.0 - np.exp(-ua/.080)) * np.exp(-np.maximum(ua-.30, 0)/.25) * (ua >= .30)
    carotid += cfg.baseline_wander_amplitude * np.sin(2*np.pi*.13*t + .4)
    ppg += .7 * cfg.baseline_wander_amplitude * np.sin(2*np.pi*.10*t + 1.1)
    carotid += rng.normal(0, cfg.waveform_noise_sd, count)
    ppg += rng.normal(0, cfg.waveform_noise_sd, count)
    return {"time_s": t, "carotid": carotid, "ppg": ppg,
            "proximal_truth_s": np.asarray(proximal_times),
            "distal_truth_s": np.asarray(distal_times)}


def _cubic(p0: float, p1: float, p2: float, p3: float, f: float) -> float:
    return .5 * ((2*p1) + (-p0+p2)*f + (2*p0-5*p1+4*p2-p3)*f*f
                 + (-p0+3*p1-3*p2+p3)*f*f*f)


def upsampled_zero_crossing(signal: np.ndarray, crossing_index: int,
                            threshold: float, factor: int) -> float:
    """Find a rising `signal-threshold` zero crossing with local cubic upsampling."""
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all():
        raise ValueError("signal must be a finite vector")
    if not 1 <= crossing_index < len(x) - 2 or factor < 1:
        raise ValueError("crossing needs two neighboring samples and a positive factor")
    if not (x[crossing_index-1] <= threshold and x[crossing_index] > threshold):
        raise ValueError("index does not bracket a rising threshold crossing")
    previous = x[crossing_index - 1] - threshold
    for step in range(1, factor + 1):
        frac = step / factor
        value = _cubic(x[crossing_index-2], x[crossing_index-1],
                       x[crossing_index], x[crossing_index+1], frac) - threshold
        if previous <= 0.0 < value:
            subfrac = -previous / (value - previous) if value != previous else 0.0
            return float(crossing_index - 1 + (step - 1 + subfrac) / factor)
        previous = value
    # If cubic curvature shifts the bracket, linear interpolation remains bounded.
    y0 = x[crossing_index-1] - threshold
    y1 = x[crossing_index] - threshold
    return float(crossing_index - 1 + (-y0 / (y1-y0)))


def detect_peaks(signal: np.ndarray, sample_rate_hz: float) -> np.ndarray:
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError("peak detector expects a finite vector")
    median = float(np.median(x))
    spread = float(np.quantile(x, .98) - median)
    threshold = median + .24 * spread
    candidates = np.flatnonzero((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:])
                                & (x[1:-1] > threshold)) + 1
    refractory = max(1, int(round(sample_rate_hz * .45)))
    peaks: list[int] = []
    for idx in candidates:
        if not peaks or idx - peaks[-1] >= refractory:
            peaks.append(int(idx))
        elif x[idx] > x[peaks[-1]]:
            peaks[-1] = int(idx)
    return np.asarray(peaks, dtype=int)


def detect_feet(signal: np.ndarray, sample_rate_hz: float,
                upsample_factor: int = 16) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(signal, dtype=float)
    peaks = detect_peaks(x, sample_rate_hz)
    feet: list[float] = []
    for peak in peaks:
        before = max(0, int(peak - .45 * sample_rate_hz))
        baseline_end = max(before + 1, int(peak - .12 * sample_rate_hz))
        baseline = float(np.quantile(x[before:baseline_end], .15))
        amplitude = float(x[peak] - baseline)
        if amplitude <= 0:
            continue
        threshold = baseline + .10 * amplitude
        # Keep the foot search in the local upstroke neighborhood; older beats
        # and baseline wander must not be accepted as this pulse's onset.
        search_start = max(2, int(peak - .12 * sample_rate_hz))
        crossing = None
        for idx in range(search_start, int(peak) + 1):
            if x[idx-1] <= threshold < x[idx]:
                crossing = idx
                break
        if crossing is not None:
            sub = upsampled_zero_crossing(x, crossing, threshold, upsample_factor)
            feet.append(sub / sample_rate_hz)
    return np.asarray(feet), peaks


def pair_pulses(proximal: np.ndarray, distal: np.ndarray,
                max_transit_s: float = .5) -> np.ndarray:
    used: set[int] = set()
    delays: list[float] = []
    for p in proximal:
        candidates = [(float(d-p), j) for j, d in enumerate(distal)
                      if j not in used and 0 < float(d-p) <= max_transit_s]
        if candidates:
            delay, j = min(candidates, key=lambda pair: pair[0])
            used.add(j)
            delays.append(delay)
    return np.asarray(delays)


def _linear_foot_times(signal: np.ndarray, sample_rate_hz: float) -> np.ndarray:
    peaks = detect_peaks(signal, sample_rate_hz)
    feet = []
    for peak in peaks:
        before = max(0, int(peak - .45 * sample_rate_hz))
        end = max(before + 1, int(peak - .12 * sample_rate_hz))
        baseline = float(np.quantile(signal[before:end], .15))
        threshold = baseline + .1 * float(signal[peak]-baseline)
        start = max(2, int(peak-.12*sample_rate_hz))
        for idx in range(start, int(peak)+1):
            if signal[idx-1] <= threshold < signal[idx]:
                frac = (threshold-signal[idx-1])/(signal[idx]-signal[idx-1])
                feet.append((idx-1+frac)/sample_rate_hz)
                break
    return np.asarray(feet)


def causal_moving_average(signal: np.ndarray, taps: int = 7) -> np.ndarray:
    """Bounded FIR noise reduction; no future samples are used."""
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all() or taps < 1:
        raise ValueError("moving-average input must be a finite vector with positive taps")
    return np.convolve(x, np.ones(taps, dtype=float)/taps, mode="full")[:len(x)]


def analyze(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    signals = generate_waveforms(cfg)
    carotid_conditioned = causal_moving_average(signals["carotid"])
    ppg_conditioned = causal_moving_average(signals["ppg"])
    prox_feet, prox_peaks = detect_feet(carotid_conditioned, cfg.sample_rate_hz, cfg.upsample_factor)
    distal_feet, distal_peaks = detect_feet(ppg_conditioned, cfg.sample_rate_hz, cfg.upsample_factor)
    transit = pair_pulses(prox_feet, distal_feet)
    true_transit = cfg.transit_time_s
    pwv = cfg.path_length_m / transit if len(transit) else np.array([])
    truth_count = min(len(signals["proximal_truth_s"]), len(signals["distal_truth_s"]))
    linear_delay = pair_pulses(_linear_foot_times(carotid_conditioned, cfg.sample_rate_hz),
                               _linear_foot_times(ppg_conditioned, cfg.sample_rate_hz))
    return {
        "scenario": scenario.name,
        "sample_rate_hz": cfg.sample_rate_hz,
        "upsample_factor": cfg.upsample_factor,
        "upsampled_time_resolution_us": 1e6/(cfg.sample_rate_hz*cfg.upsample_factor),
        "synthetic_path_length_m": cfg.path_length_m,
        "truth_transit_time_s": true_transit,
        "proximal_peak_count": len(prox_peaks),
        "distal_peak_count": len(distal_peaks),
        "matched_pulse_count": len(transit),
        "truth_beat_count": truth_count,
        "mean_transit_time_s": float(np.mean(transit)) if len(transit) else None,
        "transit_bias_ms": float((np.mean(transit)-true_transit)*1000) if len(transit) else None,
        "transit_rmse_ms": float(np.sqrt(np.mean((transit-true_transit)**2))*1000) if len(transit) else None,
        "mean_synthetic_velocity_m_s": float(np.mean(pwv)) if len(pwv) else None,
        "linear_sample_transit_rmse_ms": float(np.sqrt(np.mean((linear_delay-true_transit)**2))*1000)
            if len(linear_delay) else None,
        "time_s": signals["time_s"],
        "carotid": signals["carotid"],
        "ppg": signals["ppg"],
        "carotid_conditioned": carotid_conditioned,
        "ppg_conditioned": ppg_conditioned,
        "proximal_truth_s": signals["proximal_truth_s"],
        "distal_truth_s": signals["distal_truth_s"],
        "proximal_feet_s": prox_feet,
        "distal_feet_s": distal_feet,
        "transit_times_s": transit,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    return Scenario(str(data["name"]), Config(**data["config"]))

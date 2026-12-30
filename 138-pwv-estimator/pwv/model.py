"""Pulse detection and upsampled foot timing for generated two-site waveforms."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


HEART_RATE_RANGE_BPM = (30.0, 150.0)
MAX_TRANSIT_S = 0.5
MIN_PERIODICITY = 0.5  # normalized autocorrelation one beat apart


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
        if self.upsample_factor != int(self.upsample_factor) or self.upsample_factor > 128:
            raise ValueError("upsample factor must be a whole number up to 128")
        if self.sample_rate_hz < 200:
            raise ValueError("sample rate must be at least 200 Hz")
        if not HEART_RATE_RANGE_BPM[0] <= self.heart_rate_bpm <= HEART_RATE_RANGE_BPM[1]:
            raise ValueError("synthetic heart rate must be 30 to 150 bpm; faster pulses overlap")
        if self.duration_s < 4 * 60 / self.heart_rate_bpm:
            raise ValueError("record must hold at least four beats")
        # Two repeating signals cannot show whether the delay is d or d plus a whole beat.
        if self.transit_time_s > max_transit_s(60 / self.heart_rate_bpm):
            raise ValueError("transit time must be at most 0.5 s and 0.9 of a beat")


def max_transit_s(beat_period_s: float) -> float:
    """Longest delay that can be matched without risking the next beat."""
    return min(MAX_TRANSIT_S, 0.9 * beat_period_s)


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


def beat_period(signal: np.ndarray, sample_rate_hz: float) -> float | None:
    """Beat period from the signal's own repetition, or None if it does not repeat."""
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError("beat period needs a finite vector")
    x = x - x.mean()
    n = len(x)
    spectrum = np.fft.rfft(x, 2 * n)
    correlation = np.fft.irfft(spectrum * np.conj(spectrum))[:n] / np.arange(n, 0, -1)
    if correlation[0] <= 0:
        return None
    correlation = correlation / correlation[0]
    # Look a little past both rate limits so an out-of-range rate is recognized.
    first = max(1, int(sample_rate_hz * 0.25))
    last = min(n // 2, int(sample_rate_hz * 60 / HEART_RATE_RANGE_BPM[0] * 1.05))
    part = correlation[first:last]
    peaks = np.flatnonzero((part[1:-1] >= part[:-2]) & (part[1:-1] > part[2:])) + 1
    if not len(peaks) or part[peaks].max() < MIN_PERIODICITY:
        return None
    # Two or three beats apart also match well: take the shortest strong repetition.
    lag = first + peaks[part[peaks] >= 0.85 * part[peaks].max()][0]
    period = float(lag / sample_rate_hz)
    return period if period >= 0.97 * 60 / HEART_RATE_RANGE_BPM[1] else None


def detect_peaks(signal: np.ndarray, sample_rate_hz: float, period_s: float) -> np.ndarray:
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError("peak detector expects a finite vector")
    median = float(np.median(x))
    spread = float(np.quantile(x, .98) - median)
    threshold = median + .24 * spread
    candidates = np.flatnonzero((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:])
                                & (x[1:-1] > threshold)) + 1
    refractory = .6 * period_s * sample_rate_hz
    peaks: list[int] = []
    for idx in candidates:
        if not peaks or idx - peaks[-1] >= refractory:
            peaks.append(int(idx))
        elif x[idx] > x[peaks[-1]]:
            peaks[-1] = int(idx)
    return np.asarray(peaks, dtype=int)


def detect_feet(signal: np.ndarray, sample_rate_hz: float, period_s: float,
                upsample_factor: int = 16) -> tuple[np.ndarray, np.ndarray]:
    """Foot times in seconds; an upsample factor of 1 is plain linear interpolation."""
    x = np.asarray(signal, dtype=float)
    peaks = detect_peaks(x, sample_rate_hz, period_s)
    feet: list[float] = []
    for peak in peaks:
        before = max(0, int(peak - .6 * period_s * sample_rate_hz))
        upstroke = int(peak - .12 * sample_rate_hz)
        baseline = float(np.quantile(x[before:max(before + 1, upstroke)], .15))
        threshold = baseline + .10 * float(x[peak] - baseline)
        # Walk back from the peak. Starting from the baseline instead lets a
        # noise spike before the pulse pass for its foot.
        for idx in range(int(peak), max(2, upstroke) - 1, -1):
            if idx < len(x) - 2 and x[idx-1] <= threshold < x[idx]:
                feet.append(upsampled_zero_crossing(x, idx, threshold, upsample_factor) / sample_rate_hz)
                break
    return np.asarray(feet), peaks


def pair_pulses(proximal: np.ndarray, distal: np.ndarray, max_delay_s: float) -> np.ndarray:
    """Delay from each proximal foot to the first distal foot within the limit."""
    delays = []
    for p in proximal:
        later = distal[(distal > p) & (distal <= p + max_delay_s)] if len(distal) else distal
        if len(later):
            delays.append(float(later[0] - p))
    return np.asarray(delays)


def causal_moving_average(signal: np.ndarray, taps: int = 7) -> np.ndarray:
    """Bounded FIR noise reduction; no future samples are used."""
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all() or taps < 1:
        raise ValueError("moving-average input must be a finite vector with positive taps")
    return np.convolve(x, np.ones(taps, dtype=float)/taps, mode="full")[:len(x)]


def estimate(proximal: np.ndarray, distal: np.ndarray, sample_rate_hz: float,
             upsample_factor: int = 16) -> dict[str, Any]:
    """Estimate transit times from two recordings alone; no truth value is passed in."""
    taps = max(1, int(round(.014 * sample_rate_hz)))
    a, b = causal_moving_average(proximal, taps), causal_moving_average(distal, taps)
    periods = beat_period(a, sample_rate_hz), beat_period(b, sample_rate_hz)
    none = np.array([])
    result = {"proximal_conditioned": a, "distal_conditioned": b, "beat_period_s": None,
              "proximal_feet_s": none, "distal_feet_s": none,
              "proximal_peaks": none, "distal_peaks": none, "transit_times_s": none}
    # Both sites must repeat, and at the same rate.
    if None in periods or abs(periods[0] - periods[1]) > .1 * periods[0]:
        return result
    period = periods[0]
    prox_feet, prox_peaks = detect_feet(a, sample_rate_hz, period, upsample_factor)
    dist_feet, dist_peaks = detect_feet(b, sample_rate_hz, period, upsample_factor)
    return {**result, "beat_period_s": period, "proximal_feet_s": prox_feet, "distal_feet_s": dist_feet,
            "proximal_peaks": prox_peaks, "distal_peaks": dist_peaks,
            "transit_times_s": pair_pulses(prox_feet, dist_feet, max_transit_s(period) + .03)}


def analyze(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    signals = generate_waveforms(cfg)
    found = estimate(signals["carotid"], signals["ppg"], cfg.sample_rate_hz, cfg.upsample_factor)
    linear = estimate(signals["carotid"], signals["ppg"], cfg.sample_rate_hz, 1)["transit_times_s"]
    transit = found["transit_times_s"]
    # The configured delay is used only below, to score the estimate.
    true_transit = cfg.transit_time_s

    def rmse_ms(delays: np.ndarray) -> float | None:
        return float(np.sqrt(np.mean((delays-true_transit)**2))*1000) if len(delays) else None

    # A beat counts only if its distal upstroke starts inside the record.
    truth_count = int(np.sum(signals["distal_truth_s"] + .05 < cfg.duration_s))
    return {
        "scenario": scenario.name,
        "sample_rate_hz": cfg.sample_rate_hz,
        "upsample_factor": cfg.upsample_factor,
        "upsampled_time_resolution_us": 1e6/(cfg.sample_rate_hz*cfg.upsample_factor),
        "synthetic_path_length_m": cfg.path_length_m,
        "truth_transit_time_s": true_transit,
        "beat_period_s": found["beat_period_s"],
        "proximal_peak_count": len(found["proximal_peaks"]),
        "distal_peak_count": len(found["distal_peaks"]),
        "matched_pulse_count": len(transit),
        "truth_beat_count": truth_count,
        "mean_transit_time_s": float(np.mean(transit)) if len(transit) else None,
        "transit_bias_ms": float((np.mean(transit)-true_transit)*1000) if len(transit) else None,
        "transit_rmse_ms": rmse_ms(transit),
        "synthetic_velocity_m_s": float(cfg.path_length_m / np.mean(transit)) if len(transit) else None,
        "linear_sample_transit_rmse_ms": rmse_ms(linear),
        "time_s": signals["time_s"],
        "carotid": signals["carotid"],
        "ppg": signals["ppg"],
        "carotid_conditioned": found["proximal_conditioned"],
        "ppg_conditioned": found["distal_conditioned"],
        "proximal_truth_s": signals["proximal_truth_s"],
        "distal_truth_s": signals["distal_truth_s"],
        "proximal_feet_s": found["proximal_feet_s"],
        "distal_feet_s": found["distal_feet_s"],
        "transit_times_s": transit,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    return Scenario(str(data["name"]), Config(**data["config"]))

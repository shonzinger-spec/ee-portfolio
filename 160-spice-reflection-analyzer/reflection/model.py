"""Single-reference-plane reflection processing for transient SPICE data."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from scipy.signal import hilbert


@dataclass(frozen=True)
class Waveform:
    time_s: np.ndarray
    voltage_v: np.ndarray
    current_a: np.ndarray  # positive into the DUT at the reference plane

    def validate(self) -> None:
        if self.time_s.ndim != 1 or len(self.time_s) < 5:
            raise ValueError("waveform must contain at least five one-dimensional samples")
        if self.voltage_v.shape != self.time_s.shape or self.current_a.shape != self.time_s.shape:
            raise ValueError("time, voltage and current arrays must have matching lengths")
        if not all(np.isfinite(v).all() for v in (self.time_s, self.voltage_v, self.current_a)):
            raise ValueError("waveform arrays must be finite")
        if np.any(np.diff(self.time_s) <= 0):
            raise ValueError("time values must be strictly increasing")


def resample_uniform(waveform: Waveform, *, max_samples: int = 2_000_000) -> Waveform:
    """Linearly resample adaptive SPICE time steps using their median interval."""
    waveform.validate()
    dt = float(np.median(np.diff(waveform.time_s)))
    count = int(math.floor((waveform.time_s[-1] - waveform.time_s[0]) / dt)) + 1
    if count > max_samples:
        raise ValueError("resampled waveform exceeds max_samples")
    t = waveform.time_s[0] + np.arange(count) * dt
    return Waveform(t, np.interp(t, waveform.time_s, waveform.voltage_v),
                    np.interp(t, waveform.time_s, waveform.current_a))


def port_waves(waveform: Waveform, z0_ohm: float) -> tuple[np.ndarray, np.ndarray]:
    """Decompose V/I at a real reference impedance into incident/reflected voltage waves."""
    waveform.validate()
    if not math.isfinite(z0_ohm) or z0_ohm <= 0:
        raise ValueError("z0_ohm must be finite and positive")
    incident = 0.5 * (waveform.voltage_v + z0_ohm * waveform.current_a)
    reflected = 0.5 * (waveform.voltage_v - z0_ohm * waveform.current_a)
    return incident, reflected


def rolling_gamma(incident_v: np.ndarray, reflected_v: np.ndarray, window_samples: int,
                  min_incident_rms_v: float) -> np.ndarray:
    """Local complex least-squares ratio of analytic reflected and incident waves."""
    if window_samples < 5 or window_samples % 2 != 1 or window_samples > len(incident_v):
        raise ValueError("window_samples must be odd, at least 5, and no longer than the waveform")
    if not math.isfinite(min_incident_rms_v) or min_incident_rms_v < 0:
        raise ValueError("min_incident_rms_v must be finite and non-negative")
    inc_a = hilbert(incident_v)
    ref_a = hilbert(reflected_v)
    kernel = np.ones(window_samples, dtype=np.float64)
    cross = np.convolve(ref_a * np.conjugate(inc_a), kernel, mode="same")
    energy = np.convolve(np.abs(inc_a) ** 2, kernel, mode="same")
    gamma = np.full(len(incident_v), np.nan + 1j*np.nan, dtype=np.complex128)
    valid = energy / window_samples >= min_incident_rms_v ** 2
    gamma[valid] = cross[valid] / energy[valid]
    return gamma


def find_violations(time_s: np.ndarray, vswr: np.ndarray, threshold: float) -> list[dict[str, float | str | int]]:
    if not math.isfinite(threshold) or threshold <= 1:
        raise ValueError("VSWR threshold must be finite and greater than one")
    violation = np.isfinite(vswr) & (vswr > threshold) | np.isinf(vswr)
    indices = np.flatnonzero(violation)
    if not len(indices):
        return []
    groups = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
    intervals = []
    for group in groups:
        values = vswr[group]
        peak = "infinite" if np.isinf(values).any() else float(np.max(values))
        intervals.append({"start_s": float(time_s[group[0]]), "end_s": float(time_s[group[-1]]),
                          "sample_count": int(len(group)), "max_vswr": peak})
    return intervals


def analyze(waveform: Waveform, z0_ohm: float = 50.0, window_samples: int = 51,
            vswr_limit: float = 2.0, min_incident_rms_v: float = 1e-3) -> dict:
    uniform = resample_uniform(waveform)
    incident, reflected = port_waves(uniform, z0_ohm)
    gamma = rolling_gamma(incident, reflected, window_samples, min_incident_rms_v)
    magnitude = np.abs(gamma)
    vswr = np.full_like(magnitude, np.nan)
    sub_unity = np.isfinite(magnitude) & (magnitude < 1)
    vswr[sub_unity] = (1 + magnitude[sub_unity]) / (1 - magnitude[sub_unity])
    vswr[np.isfinite(magnitude) & (magnitude >= 1)] = np.inf
    violations = find_violations(uniform.time_s, vswr, vswr_limit)
    return {"time_s": uniform.time_s, "incident_v": incident, "reflected_v": reflected,
            "gamma": gamma, "gamma_abs": magnitude, "vswr": vswr, "violations": violations,
            "z0_ohm": z0_ohm, "window_samples": window_samples, "vswr_limit": vswr_limit,
            "sample_interval_s": float(np.median(np.diff(uniform.time_s)))}

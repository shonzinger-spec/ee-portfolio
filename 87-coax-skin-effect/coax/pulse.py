"""Transient pulse propagation through the cable (frequency domain).

The cable is linear and time-invariant, so a pulse is propagated by
multiplying its spectrum by H(f) = exp(-gamma(f) * l) and inverse
transforming.  Rise time is measured 10-90%.
"""

from __future__ import annotations

import math

import numpy as np

from .line import Cable


def gaussian_pulse(n: int, fs_hz: float, t0_s: float, sigma_s: float):
    """Gaussian pulse sampled at fs over n points (centered at t0)."""
    t = np.arange(n) / fs_hz
    return np.exp(-0.5 * ((t - t0_s) / sigma_s) ** 2), t


def rise_time_10_90(y: np.ndarray, fs_hz: float) -> float:
    """10-90% rise time [s] of a step-like pulse edge."""
    y = np.asarray(y, dtype=float)
    lo, hi = float(y.min()), float(y.max())
    span = hi - lo
    if span <= 0:
        return float("nan")
    i10 = int(np.argmax(y >= lo + 0.1 * span))
    i90 = int(np.argmax(y >= lo + 0.9 * span))
    return (i90 - i10) / fs_hz


def propagate(y_in: np.ndarray, fs_hz: float, cable: Cable,
              length_m: float) -> np.ndarray:
    """Propagate a sampled pulse through `length_m` of cable."""
    n = len(y_in)
    freqs = np.fft.rfftfreq(n, d=1.0 / fs_hz)
    spec = np.fft.rfft(y_in)
    h = np.array([cable.H(f, length_m) if f > 0 else 1.0 + 0j
                  for f in freqs])
    # DC: no propagation effect on the mean beyond the real DC gain (~1)
    h[0] = 1.0 + 0j
    return np.fft.irfft(spec * h, n=n)

"""Synthetic 115 V AC variable-frequency bus waveforms.

All waveforms are deterministic sums of sinusoids plus optional noise
(a fixed-seed-free, formulaic 'switching noise': a sum of high-frequency
spikes and hash), DC offset, and non-linear-load harmonics.
"""

from __future__ import annotations

import math

import numpy as np

VRMS_NOM = 115.0


def clean_wave(f0: float, fs: float, n: int, vrms: float = VRMS_NOM,
               dc: float = 0.0) -> np.ndarray:
    t = np.arange(n) / fs
    return math.sqrt(2) * vrms * np.sin(2 * math.pi * f0 * t) + dc


def switching_noise(fs: float, n: int) -> np.ndarray:
    """Deterministic generator switching noise: hash of sines + spikes."""
    t = np.arange(n) / fs
    noise = 0.8 * np.sin(2 * np.pi * 13.7e3 * t + 0.3) \
        + 0.5 * np.sin(2 * np.pi * 31.1e3 * t + 1.1) \
        + 0.3 * np.sin(2 * np.pi * 47.3e3 * t + 2.2)
    # sparse switching spikes
    idx = (np.arange(n) * 2654435761) % 977 < 3
    noise = noise + idx * 6.0 * np.sin(2 * np.pi * 89e3 * t)
    return noise - np.mean(noise)      # switching noise is zero-mean


def noisy_wave(f0: float, fs: float, n: int, vrms: float = VRMS_NOM,
               dc: float = 0.0, harmonics: dict | None = None,
               with_noise: bool = True) -> np.ndarray:
    """Bus wave + DC + harmonic distortion (pct of fundamental) + noise."""
    w = clean_wave(f0, fs, n, vrms, dc)
    t = np.arange(n) / fs
    for k, pct in (harmonics or {}).items():
        w = w + math.sqrt(2) * vrms * (pct / 100.0) * \
            np.sin(2 * math.pi * k * f0 * t + 0.4 * k)
    if with_noise:
        w = w + switching_noise(fs, n)
    return w


def vrms(x: np.ndarray) -> float:
    """True RMS of a sampled waveform (AC+DC)."""
    return float(np.sqrt(np.mean(np.square(x))))

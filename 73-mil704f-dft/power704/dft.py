"""High-resolution DFT measurement.

- spectrum(): Hann-windowed, zero-padded rFFT (pad factor 16).
- estimate_frequency(): parabolic interpolation on the log-magnitude
  peak around the fundamental -> sub-bin frequency accuracy.
- harmonic_amplitudes(): Goertzel-style projection at k*f0 for
  k = 1..N_HARMONICS, amplitude in Vrms.
- thd(): sqrt(sum_{k>=2} Vk^2) / V1.
"""

from __future__ import annotations

import math

import numpy as np

PAD = 16
N_HARMONICS = 20


def spectrum(x: np.ndarray, fs: float, pad: int = PAD):
    n = len(x)
    w = np.hanning(n)
    nfft = int(2 ** math.ceil(math.log2(n * pad)))
    X = np.fft.rfft(x * w, n=nfft)
    mag = math.sqrt(2.0) * np.abs(X) / np.sum(w)   # sinusoid Vrms
    freqs = np.fft.rfftfreq(nfft, 1.0 / fs)
    return freqs, mag


def dc_component(x: np.ndarray) -> float:
    """DC content via the Hann-windowed bin 0 (fundamental leakage into
    DC is suppressed by the window, unlike a plain mean)."""
    w = np.hanning(len(x))
    return float(np.dot(x, w) / np.sum(w))


def estimate_frequency(x: np.ndarray, fs: float, f_lo: float = 300.0,
                       f_hi: float = 900.0) -> float:
    freqs, mag = spectrum(x, fs)
    band = (freqs >= f_lo) & (freqs <= f_hi)
    fb, mb = freqs[band], mag[band]
    k = int(np.argmax(mb))
    if k == 0 or k >= len(mb) - 1:
        return float(fb[k])
    # parabolic interpolation on log magnitude
    y0, y1, y2 = np.log(mb[k - 1] + 1e-30), np.log(mb[k] + 1e-30), \
        np.log(mb[k + 1] + 1e-30)
    denom = (y0 - 2 * y1 + y2)
    delta = 0.5 * (y0 - y2) / denom if denom != 0 else 0.0
    df = fb[1] - fb[0]
    return float(fb[k] + delta * df)


def harmonic_amplitudes(x: np.ndarray, fs: float, f0: float,
                        n_harmonics: int = N_HARMONICS) -> np.ndarray:
    """Vrms amplitude of harmonics k = 1..n_harmonics at k*f0 (direct
    DFT projection, rectangular window over the sample)."""
    n = len(x)
    t = np.arange(n) / fs
    w = np.hanning(n)                   # window kills fundamental leakage
    out = np.zeros(n_harmonics)
    for k in range(1, n_harmonics + 1):
        c = np.exp(-2j * np.pi * k * f0 * t)
        out[k - 1] = math.sqrt(2.0) * abs(np.dot(x * w, c)) / np.sum(w)
    return out                           # Vrms per harmonic


def thd(x: np.ndarray, fs: float, f0: float) -> float:
    v = harmonic_amplitudes(x, fs, f0)
    return float(math.sqrt(np.sum(v[1:] ** 2)) / v[0]) if v[0] > 0 else 0.0

from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from .signal import ACTIVE_EACH_SIDE

GUARD_BINS = 8
SEGMENT_BLOCKS = 4


@dataclass(frozen=True)
class SpectralMetrics:
    lower_aclr_db: float
    upper_aclr_db: float
    worst_aclr_db: float
    evm_percent: float
    papr_db: float
    output_power_db: float


def power_spectrum(signal: np.ndarray, fft_size: int = 256) -> tuple[np.ndarray, np.ndarray]:
    """Average spectrum of overlapping windowed pieces, as a spectrum analyzer measures it.

    Pieces are not lined up with the OFDM blocks, so leakage from block edges counts.
    """
    x = np.asarray(signal, dtype=np.complex128)
    if fft_size < 2:
        raise ValueError("invalid spectrum size")
    length = SEGMENT_BLOCKS * fft_size
    if x.ndim != 1 or len(x) < length:
        raise ValueError("signal is too short to measure its spectrum")
    if not np.all(np.isfinite(x)):
        raise ValueError("signal contains missing values")
    turn = 2 * np.pi * np.arange(length) / length
    window = 0.35875 - 0.48829*np.cos(turn) + 0.14128*np.cos(2*turn) - 0.01168*np.cos(3*turn)
    pieces = [np.abs(np.fft.fft(x[i:i+length] * window)) ** 2 for i in range(0, len(x)-length+1, length//2)]
    return np.fft.fftfreq(length), np.mean(pieces, axis=0) / (length * np.sum(window**2))


def channel_edges(fft_size: int = 256) -> tuple[float, float, float]:
    """Edge of the channel, and the start and end of the neighbouring one, in cycles per sample."""
    return ((ACTIVE_EACH_SIDE + 2) / fft_size, (ACTIVE_EACH_SIDE + GUARD_BINS) / fft_size,
            (3*ACTIVE_EACH_SIDE + GUARD_BINS) / fft_size)


def measure(signal: np.ndarray, reference: np.ndarray, fft_size: int = 256) -> SpectralMetrics:
    x = np.asarray(signal, dtype=np.complex128)
    ref = np.asarray(reference, dtype=np.complex128)
    if x.shape != ref.shape:
        raise ValueError("signal and reference must have the same length")
    freq, psd = power_spectrum(x, fft_size)
    edge, start, end = channel_edges(fft_size)
    main = float(np.sum(psd[np.abs(freq) <= edge]))
    lower = float(np.sum(psd[(freq >= -end) & (freq <= -start)]))
    upper = float(np.sum(psd[(freq >= start) & (freq <= end)]))
    if main <= 0:
        raise ValueError("there is no signal in the channel")
    lower_db, upper_db = (10*math.log10(max(side / main, 1e-30)) for side in (lower, upper))
    middle = slice(8, None)  # the amplifier's memory fills during the first samples
    gain = np.vdot(ref[middle], x[middle]) / np.vdot(ref[middle], ref[middle]).real
    wanted = gain * ref[middle]
    evm = 100*math.sqrt(float(np.mean(np.abs(x[middle] - wanted)**2) / np.mean(np.abs(wanted)**2)))
    power = np.abs(x) ** 2
    return SpectralMetrics(lower_db, upper_db, max(lower_db, upper_db), evm,
                           10*math.log10(float(power.max() / power.mean())), 10*math.log10(float(power.mean())))

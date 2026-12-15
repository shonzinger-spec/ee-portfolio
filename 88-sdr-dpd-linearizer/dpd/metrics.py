from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class SpectralMetrics:
    main_channel_power: float
    lower_adjacent_power: float
    upper_adjacent_power: float
    lower_aclr_db: float
    upper_aclr_db: float
    worst_aclr_db: float
    evm_percent: float
    papr_db: float


def measure(signal: np.ndarray, reference: np.ndarray, occupied_edge: float | None = None,
            fft_size: int = 256, cyclic_prefix: int = 32) -> SpectralMetrics:
    x = np.asarray(signal, dtype=np.complex128)
    ref = np.asarray(reference, dtype=np.complex128)
    if fft_size < 2 or cyclic_prefix < 0:
        raise ValueError("invalid OFDM measurement settings")
    if occupied_edge is None:
        occupied_edge = 30 / fft_size
    if (x.shape != ref.shape or fft_size < 2 or cyclic_prefix < 0
            or not math.isfinite(occupied_edge) or not 0 < occupied_edge < 0.5):
        raise ValueError("signal/reference dimensions and OFDM measurement settings must be valid")
    freq, psd = power_spectrum(x, fft_size, cyclic_prefix)
    main = np.abs(freq) <= occupied_edge
    lower = (freq >= -2*occupied_edge) & (freq < -occupied_edge)
    upper = (freq > occupied_edge) & (freq <= 2*occupied_edge)
    main_power = float(np.sum(psd[main]))
    lower_power = float(np.sum(psd[lower]))
    upper_power = float(np.sum(psd[upper]))
    tiny = 1e-300
    lower_db = 10*np.log10(max(lower_power, tiny)/max(main_power, tiny))
    upper_db = 10*np.log10(max(upper_power, tiny)/max(main_power, tiny))
    valid = slice(8, None)
    target = ref[valid]
    observed = x[valid]
    gain = np.vdot(target, observed) / max(float(np.vdot(target, target).real), tiny)
    error = observed - gain * target
    evm = 100*np.sqrt(float(np.mean(np.abs(error)**2)) / max(float(np.mean(np.abs(gain*target)**2)), tiny))
    papr = 10*np.log10(float(np.max(np.abs(x)**2)) / max(float(np.mean(np.abs(x)**2)), tiny))
    return SpectralMetrics(main_power, lower_power, upper_power, float(lower_db), float(upper_db),
                           float(max(lower_db, upper_db)), float(evm), float(papr))


def power_spectrum(signal: np.ndarray, fft_size: int = 256, cyclic_prefix: int = 32) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(signal, dtype=np.complex128)
    if fft_size < 2 or cyclic_prefix < 0:
        raise ValueError("invalid OFDM spectrum settings")
    symbol_length = fft_size + cyclic_prefix
    spectra = []
    for start in range(0, len(x)-symbol_length+1, symbol_length):
        useful = x[start+cyclic_prefix:start+symbol_length]
        spectra.append(np.abs(np.fft.fft(useful, n=fft_size)) ** 2)
    if not spectra:
        raise ValueError("signal does not contain one complete OFDM symbol")
    return np.fft.fftfreq(fft_size), np.mean(spectra, axis=0)

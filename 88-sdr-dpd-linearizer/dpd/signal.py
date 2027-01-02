from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

ACTIVE_EACH_SIDE = 30


@dataclass(frozen=True)
class OFDMConfig:
    fft_size: int = 256
    cyclic_prefix: int = 32
    symbols: int = 48
    seed: int = 88026
    drive_rms: float = 0.25

    def validate(self) -> None:
        if self.fft_size < 256 or self.fft_size & (self.fft_size - 1):
            raise ValueError("OFDM FFT size must be a power of two >= 256")
        if (not math.isfinite(self.drive_rms) or not 0 <= self.cyclic_prefix < self.fft_size
                or self.symbols < 8 or self.drive_rms <= 0):
            raise ValueError("invalid cyclic prefix, symbol count, or drive RMS")


def channel_filter(fft_size: int) -> np.ndarray:
    """Low-pass filter that passes the used tones and removes the spill of block edges."""
    taps = 3 * fft_size // 4 + 1
    cutoff = (ACTIVE_EACH_SIDE + 3.5) / fft_size
    n = np.arange(taps) - (taps - 1) / 2
    response = np.sinc(2 * cutoff * n) * np.kaiser(taps, 8.0)
    return response / response.sum()


def generate_ofdm(cfg: OFDMConfig = OFDMConfig()) -> np.ndarray:
    """Random QPSK blocks, filtered so that the signal itself leaks almost nothing."""
    cfg.validate()
    rng = np.random.default_rng(cfg.seed)
    active = np.concatenate((np.arange(1, ACTIVE_EACH_SIDE + 1), np.arange(cfg.fft_size - ACTIVE_EACH_SIDE, cfg.fft_size)))
    # QPSK data on symmetric active subcarriers; DC and edge guard tones stay zero.
    symbols = (rng.choice((-1.0, 1.0), (cfg.symbols, len(active))) +
               1j * rng.choice((-1.0, 1.0), (cfg.symbols, len(active)))) / np.sqrt(2.0)
    frames = np.zeros((cfg.symbols, cfg.fft_size), dtype=np.complex128)
    frames[:, active] = symbols
    time_symbols = np.fft.ifft(frames, axis=1) * np.sqrt(cfg.fft_size)
    if cfg.cyclic_prefix:
        time_symbols = np.concatenate((time_symbols[:, -cfg.cyclic_prefix:], time_symbols), axis=1)
    waveform = np.convolve(time_symbols.reshape(-1), channel_filter(cfg.fft_size), "same")
    return waveform / np.sqrt(np.mean(np.abs(waveform) ** 2)) * cfg.drive_rms

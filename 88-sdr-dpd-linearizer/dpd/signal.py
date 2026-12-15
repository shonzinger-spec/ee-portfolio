from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class OFDMConfig:
    fft_size: int = 256
    cyclic_prefix: int = 32
    symbols: int = 32
    seed: int = 88026
    drive_rms: float = 0.35

    def validate(self) -> None:
        if self.fft_size < 128 or self.fft_size & (self.fft_size - 1):
            raise ValueError("OFDM FFT size must be a power of two >= 128")
        if (not math.isfinite(self.drive_rms) or not 0 <= self.cyclic_prefix < self.fft_size
                or self.symbols < 2 or self.drive_rms <= 0):
            raise ValueError("invalid cyclic prefix, symbol count, or drive RMS")


def generate_ofdm(cfg: OFDMConfig = OFDMConfig()) -> np.ndarray:
    cfg.validate()
    rng = np.random.default_rng(cfg.seed)
    half = cfg.fft_size // 2
    active = np.concatenate((np.arange(1, half - 97), np.arange(half + 98, cfg.fft_size)))
    # QPSK data on symmetric active subcarriers; DC and edge guard tones stay zero.
    symbols = (rng.choice((-1.0, 1.0), (cfg.symbols, len(active))) +
               1j * rng.choice((-1.0, 1.0), (cfg.symbols, len(active)))) / np.sqrt(2.0)
    frames = np.zeros((cfg.symbols, cfg.fft_size), dtype=np.complex128)
    frames[:, active] = symbols
    time_symbols = np.fft.ifft(frames, axis=1) * np.sqrt(cfg.fft_size)
    if cfg.cyclic_prefix:
        time_symbols = np.concatenate((time_symbols[:, -cfg.cyclic_prefix:], time_symbols), axis=1)
    waveform = time_symbols.reshape(-1)
    waveform = waveform / np.sqrt(np.mean(np.abs(waveform) ** 2)) * cfg.drive_rms
    return waveform

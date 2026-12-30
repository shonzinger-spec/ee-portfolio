"""Synthetic audio-to-abstract-channel-event pipeline for teaching DSP."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    sample_rate_hz: int = 16_000
    frame_length: int = 256
    hop_length: int = 128
    channels: int = 12
    selected_channels: int = 6
    min_frequency_hz: float = 250.0
    max_frequency_hz: float = 7_500.0
    level_reference: float = 0.25  # band RMS that maps to level 1
    compression_k: float = 40.0
    noise_floor: float = 0.005  # band RMS below which a band counts as silent
    event_slot_s: float = 50e-6

    def __post_init__(self) -> None:
        counts = (self.sample_rate_hz, self.frame_length, self.hop_length, self.channels, self.selected_channels)
        if any(isinstance(v, bool) or not isinstance(v, int) for v in counts):
            raise ValueError("sample rate, lengths, and channel counts must be whole numbers")
        vals = (self.min_frequency_hz, self.max_frequency_hz, self.level_reference,
                self.compression_k, self.noise_floor, self.event_slot_s)
        if not np.isfinite(vals).all():
            raise ValueError("configuration values must be finite")
        if self.sample_rate_hz < 2_000 or self.frame_length < 16 or self.hop_length < 1:
            raise ValueError("sample rate, frame length, and hop length are too small")
        if self.frame_length > 8192 or self.hop_length > self.frame_length:
            raise ValueError("frame must be <=8192 samples and hop cannot exceed frame")
        if not 1 <= self.selected_channels <= self.channels <= 64:
            raise ValueError("require 1 <= selected channels <= channels <= 64")
        if not 0 < self.min_frequency_hz < self.max_frequency_hz < self.sample_rate_hz / 2:
            raise ValueError("frequency range must lie below Nyquist")
        if self.level_reference <= 0 or self.compression_k <= 0 or self.noise_floor < 0:
            raise ValueError("level reference and compression must be positive; floor nonnegative")
        if self.event_slot_s <= 0 or self.selected_channels * self.event_slot_s >= self.hop_length / self.sample_rate_hz:
            raise ValueError("selected abstract events must fit within one frame hop")
        silent = [i for i, bins in enumerate(_band_bins(self)) if not bins.any()]
        if silent:
            raise ValueError(f"no FFT bin falls in band {silent}: use fewer channels or a longer frame")


@dataclass(frozen=True)
class Scenario:
    name: str
    sample_rate_hz: int
    signal: np.ndarray
    config: Config


def synthetic_audio(sample_rate_hz: int = 16_000, duration_s: float = 1.2,
                    seed: int = 21, noise_sd: float = 0.003) -> np.ndarray:
    """Generate a reproducible modulated-tone signal; it is not speech."""
    if sample_rate_hz < 2_000 or not np.isfinite([duration_s, noise_sd]).all() \
            or duration_s <= 0 or noise_sd < 0:
        raise ValueError("invalid synthetic audio parameters")
    t = np.arange(round(sample_rate_hz * duration_s), dtype=float) / sample_rate_hz
    rng = np.random.default_rng(seed)
    slow = .5 + .5 * np.sin(2 * np.pi * 3.0 * t)
    fast = .5 + .5 * np.sin(2 * np.pi * 5.0 * t + .7)
    signal = .34 * slow * np.sin(2 * np.pi * 430 * t)
    signal += .22 * fast * np.sin(2 * np.pi * 1_850 * t + .2)
    signal += .15 * (.5 + .5*np.sin(2*np.pi*1.5*t)) * np.sin(2*np.pi*4_600*t)
    signal += rng.normal(0.0, noise_sd, len(t))
    return signal.astype(float)


def _edges(cfg: Config) -> np.ndarray:
    centers = np.geomspace(cfg.min_frequency_hz, cfg.max_frequency_hz, cfg.channels)
    edges = np.empty(cfg.channels + 1)
    edges[0], edges[-1] = cfg.min_frequency_hz, cfg.max_frequency_hz
    edges[1:-1] = np.sqrt(centers[:-1] * centers[1:])
    return edges


def _band_bins(cfg: Config) -> list[np.ndarray]:
    """FFT bins belonging to each band; every bin in range belongs to exactly one."""
    freqs = np.fft.rfftfreq(cfg.frame_length, 1 / cfg.sample_rate_hz)
    edges = _edges(cfg)
    bands = [(freqs >= low) & (freqs < high) for low, high in zip(edges[:-1], edges[1:])]
    bands[-1] |= freqs == edges[-1]
    return bands


def process_audio(signal: np.ndarray, cfg: Config = Config()) -> dict[str, Any]:
    """Analyze full causal frames and emit abstract channel events only."""
    x = np.asarray(signal, dtype=float)
    if x.ndim != 1 or len(x) < cfg.frame_length or not np.isfinite(x).all():
        raise ValueError("audio must be a finite mono vector at least one frame long")
    if np.max(np.abs(x)) > 1.0:
        raise ValueError("normalized synthetic audio must have peak magnitude <= 1")
    window = np.hanning(cfg.frame_length)
    # One-sided scaling: a band's envelope is the RMS value of the sound inside it.
    scale = 2 / (cfg.frame_length * float(np.sum(window ** 2)))
    bands = _band_bins(cfg)
    edges = _edges(cfg)
    frame_starts = np.arange(0, len(x) - cfg.frame_length + 1, cfg.hop_length)
    envelopes = np.zeros((len(frame_starts), cfg.channels), dtype=float)
    selected = np.full((len(frame_starts), cfg.selected_channels), -1, dtype=int)
    levels = np.zeros_like(selected, dtype=float)
    event_rows: list[tuple[float, int, float, int]] = []

    for frame_i, start in enumerate(frame_starts):
        frame = x[start:start + cfg.frame_length]
        power = scale * np.abs(np.fft.rfft(frame * window)) ** 2
        # Add the power across the band. Averaging it would understate the wide, high bands.
        envelopes[frame_i] = [np.sqrt(power[bins].sum()) for bins in bands]

        eligible = np.flatnonzero(envelopes[frame_i] > cfg.noise_floor)
        ranked = sorted(eligible.tolist(), key=lambda i: (-envelopes[frame_i, i], i))
        chosen = sorted(ranked[:cfg.selected_channels])
        frame_end_s = (int(start) + cfg.frame_length) / cfg.sample_rate_hz
        for slot, channel in enumerate(chosen):
            env = envelopes[frame_i, channel]
            level = np.log1p(cfg.compression_k * env) / np.log1p(cfg.compression_k * cfg.level_reference)
            level = float(np.clip(level, 0.0, 1.0))
            selected[frame_i, slot] = channel
            levels[frame_i, slot] = level
            event_time = frame_end_s + slot * cfg.event_slot_s
            event_rows.append((event_time, channel, level, frame_i))

    events = np.asarray(event_rows, dtype=float).reshape((-1, 4))
    centers = np.sqrt(edges[:-1] * edges[1:])
    return {
        "sample_rate_hz": cfg.sample_rate_hz,
        "frame_length_samples": cfg.frame_length,
        "hop_length_samples": cfg.hop_length,
        "frame_count": len(frame_starts),
        "channel_count": cfg.channels,
        "selected_per_frame_max": cfg.selected_channels,
        "channel_center_frequencies_hz": centers,
        "frame_end_times_s": (frame_starts + cfg.frame_length) / cfg.sample_rate_hz,
        "envelopes": envelopes,
        "selected_channels": selected,
        "selected_levels_abstract_0_to_1": levels,
        "events": events,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    cfg = Config(**data.get("config", {}))
    audio = synthetic_audio(sample_rate_hz=cfg.sample_rate_hz, **data.get("audio", {}))
    return Scenario(str(data["name"]), cfg.sample_rate_hz, audio, cfg)


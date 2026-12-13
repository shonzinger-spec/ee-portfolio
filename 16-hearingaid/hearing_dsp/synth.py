"""Synthetic acoustic scenes for the hearing-aid compressor: speech-shaped
noise, tone bursts, impulses, and a whisper / shout / impulse programme.

Level calibration (synthetic, design shape): 0 dBFS amplitude <-> 100 dB SPL at
the aid microphone. A "whisper" sits at 45 dB SPL (-55 dBFS), normal speech
around 65 dB SPL (-35 dBFS), a "shout" at 95 dB SPL (-5 dBFS) and a door-slam
impulse peaks at 98 dB SPL (-2 dBFS). Nothing here models a real ear, room or
aid; the shapes just give the compressor something speech-like to chew on.

Speech-shaped noise: white noise through a one-pole low-pass at 800 Hz (the
long-term-average speech spectrum is broadband but falls roughly 5-6 dB/octave
above ~1 kHz), then amplitude-modulated at a 4 Hz syllabic rate. The exact
spectrum is irrelevant to the checks - the checks use band levels measured
through the same bank they validate - but the tilt keeps the high bands from
dominating the demo scenes.
"""

from __future__ import annotations

import numpy as np
from scipy import signal as sp_signal

FS_HZ = 16000.0
FULL_SCALE_AMPLITUDE = 1.0
DBFS_TO_DB_SPL = 100.0          # 0 dBFS <-> 100 dB SPL (synthetic calibration)
SPEECH_LP_HZ = 800.0            # one-pole tilt of the speech-shaped noise
SYLLABIC_RATE_HZ = 4.0          # speech syllabic rate for the AM


def amplitude_for_dbfs(level_dbfs: float) -> float:
    """Linear peak amplitude of a full-band sine at level_dbfs."""
    return 10.0 ** (float(level_dbfs) / 20.0)


def dbfs_for_db_spl(level_db_spl: float) -> float:
    """Level in dBFS for a sound level in dB SPL under the synthetic mapping."""
    return float(level_db_spl) - DBFS_TO_DB_SPL


def speech_shaped_noise(duration_s: float, fs_hz: float, rng: np.random.Generator,
                        level_db_spl: float, syllabic_am: bool = True) -> np.ndarray:
    """Band-limited, syllabically modulated noise at `level_db_spl` (rms).

    The rms level (not the peak) is set to the target: speech levels are quoted
    as rms. With syllabic_am the 4 Hz envelope swings +/- ~4 dB around it.
    """
    n = int(round(duration_s * fs_hz))
    if n < 16:
        raise ValueError(f"scene needs at least 16 samples, got {n}")
    noise = rng.standard_normal(n)
    # one-pole low-pass at SPEECH_LP_HZ: the spectral tilt (bilinear-matched)
    a_lp = one_pole_lp_coeff(SPEECH_LP_HZ, fs_hz)
    y = sp_signal.lfilter([1.0 - a_lp], [1.0, -a_lp], noise)
    if syllabic_am:
        t = np.arange(n) / fs_hz
        depth = 0.37                                   # +/- ~3.7 dB swing
        am = 1.0 + depth * np.sin(2.0 * np.pi * SYLLABIC_RATE_HZ * t + 1.3)
        y = y * am
    y = y / np.sqrt(np.mean(y * y))                    # unit rms
    return y * amplitude_for_dbfs(dbfs_for_db_spl(level_db_spl))


def one_pole_lp_coeff(fc_hz: float, fs_hz: float) -> float:
    """Analog-matched one-pole low-pass coefficient a of y[n]=x[n]+a*y[n-1]...

    y[n] = (1-a) x[n] + a y[n-1] with a = exp(-2 pi fc / fs) (impulse-invariant
    match of the -3 dB corner to first order).
    """
    fc_hz = float(fc_hz)
    fs_hz = float(fs_hz)
    if not 0.0 < fc_hz < 0.5 * fs_hz:
        raise ValueError(f"corner {fc_hz:g} Hz outside (0, Nyquist)")
    return float(np.exp(-2.0 * np.pi * fc_hz / fs_hz))


def tone_burst(fs_hz: float, f_hz: float, level_dbfs: float,
               on_s: float, off_s: float, ramp_ms: float = 5.0) -> np.ndarray:
    """IEC 60118-0-style stimulus: a tone burst of `on_s` at f_hz followed by
    `off_s` of silence, with half-Hann ramps so the onset does not ring the
    analysers. Level is the steady-state peak amplitude in dBFS."""
    on_n = int(round(on_s * fs_hz))
    off_n = int(round(off_s * fs_hz))
    ramp_n = int(round(ramp_ms * 1e-3 * fs_hz))
    t = np.arange(on_n) / fs_hz
    amp = amplitude_for_dbfs(level_dbfs)
    burst = amp * np.sin(2.0 * np.pi * f_hz * t)
    if 0 < 2 * ramp_n < on_n:
        ramp = 0.5 * (1.0 - np.cos(np.pi * np.arange(ramp_n) / ramp_n))
        burst[:ramp_n] *= ramp
        burst[-ramp_n:] *= ramp[::-1]
    return np.concatenate([burst, np.zeros(off_n)])


def wide_burst(fs_hz: float, level_dbfs: float, duration_ms: float,
               rng: np.random.Generator) -> np.ndarray:
    """Broadband transient (door slam): 1/f-tilted noise, Hann-windowed to
    `duration_ms`, peak amplitude = level_dbfs. Followed by a short quiet tail
    so the release can be observed."""
    dur_n = max(8, int(round(duration_ms * 1e-3 * fs_hz)))
    noise = rng.standard_normal(dur_n)
    a_lp = one_pole_lp_coeff(1200.0, fs_hz)            # slam energy mostly < 1.2 kHz
    body = sp_signal.lfilter([1.0 - a_lp], [1.0, -a_lp], noise)
    body *= np.hanning(dur_n)
    body = body / np.max(np.abs(body)) * amplitude_for_dbfs(level_dbfs)
    tail_n = int(round(0.35 * fs_hz))
    return np.concatenate([body, np.zeros(tail_n)])


def single_impulse(fs_hz: float, level_dbfs: float) -> np.ndarray:
    """One-sample impulse at level_dbfs (worst-case transient)."""
    if not -20.0 <= level_dbfs <= 0.0:
        raise ValueError(f"impulse level must lie in [-20, 0] dBFS, got "
                         f"{level_dbfs:g}")
    x = np.zeros(int(round(0.35 * fs_hz)))
    x[100] = amplitude_for_dbfs(level_dbfs)
    return x


def make_programme(fs_hz: float, rng: np.random.Generator) -> np.ndarray:
    """The demo scene, one mono stream:

      0.0 - 3.5 s   whisper  45 dB SPL (speech-shaped, syllabic AM)
      3.5 - 7.0 s   shout    95 dB SPL (speech-shaped, syllabic AM)
      7.0 - 8.0 s   quiet    40 dB SPL (shows the post-shout release)
      8.0 - ...     door slam (wide burst, 98 dB SPL peak) + 0.35 s tail

    Returns the concatenated mono programme as one 1-D array (segment bounds
    for plots: whisper 0 - 3.5 s, shout 3.5 - 7.0 s, quiet 7.0 - 8.0 s, slam
    8.0 s onward).
    """
    parts = []
    parts.append(speech_shaped_noise(3.5, fs_hz, rng, 45.0))
    parts.append(speech_shaped_noise(3.5, fs_hz, rng, 95.0))
    parts.append(speech_shaped_noise(1.0, fs_hz, rng, 40.0))
    parts.append(wide_burst(fs_hz, dbfs_for_db_spl(98.0), 25.0, rng))
    return np.concatenate(parts)

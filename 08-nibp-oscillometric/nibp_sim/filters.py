"""Digital filters for the cuff-pressure signal chain.

The raw cuff pressure is a slow deflation ramp with the heartbeat's micro-oscillations on top.
The oscillations occupy roughly the heart-rate band (40-200 bpm fundamental = 0.67-3.3 Hz);
respiration sits at 0.2-0.33 Hz and sensor noise spreads over the whole band up to Nyquist.

Extraction runs in two steps. First a robust local baseline is removed: the median over a
BASELINE_MEDIAN_WIN_S window tracks the inflation ramp, the deflation ramp and the corner
between phases exactly (a median of a linear ramp is its centre value), so the residual keeps
the oscillations and sheds the slow phases without the long ringing a linear high-pass would
suffer at the inflate/deflate corners:

    B(t)  = medianfilter(P_sensor, window BASELINE_MEDIAN_WIN_S)                (11)
    AC(t) = bandpass(P_sensor(t) - B(t)),  0.5-8.0 Hz, order 4, SOS, filtfilt   (12)

The oscillation envelope is the magnitude of the analytic signal (Hilbert transform),

    A_raw(t) = |AC(t) + i * Hilbert(AC(t))|                                     (13)

low-pass smoothed at ENV_SMOOTH_HZ to remove the beat-to-beat ripple of the analytic
magnitude. A robust motion mask flags samples whose AC is far above what the pulse can
produce - either an absolute burst level (no physiological oscillation reaches it) or a
spike many times the local level (transients on a quiet baseline):

    mask(t) = |AC(t)| > MOTION_ABS_MMHG  or  |AC(t)| > MOTION_RATIO * medianfilter(|AC|, 0.8 s),
    dilated by MOTION_DILATE_S                                              (14)
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage, signal

BP_BAND_HZ = (0.5, 8.0)         # pulse band edges (equation 12)
BP_ORDER = 4
BASELINE_MEDIAN_WIN_S = 1.0     # robust baseline window (equation 11)
ENV_SMOOTH_HZ = 0.7             # envelope low-pass (removes analytic-magnitude ripple)
ENV_SMOOTH_ORDER = 2
MOTION_ABS_MMHG = 5.0           # absolute AC burst level: above any physiological oscillation
MOTION_RATIO = 8.0              # |AC| over local median that marks a motion spike
MOTION_SPIKE_MIN_MMHG = 1.0     # spike rule also needs this absolute level (the tail beats of
                                # a clean deflation decay to near zero and must not fire)
MOTION_MEDIAN_WIN_S = 0.8       # local-median window for the motion scale
MOTION_CLOSE_S = 1.0            # gaps between artefact samples shorter than this are closed
MOTION_DILATE_S = 3.0           # mask dilation: also covers the envelope low-pass spread


def design_bandpass(fs_hz: float):
    """Butterworth SOS band-pass for equation (12); raises ValueError for unusable rates."""
    if fs_hz <= 2.0 * BP_BAND_HZ[1]:
        raise ValueError(f"sample rate must exceed {2 * BP_BAND_HZ[1]:.0f} Hz for the band-pass")
    return signal.butter(BP_ORDER, BP_BAND_HZ, btype="bandpass", fs=fs_hz, output="sos")


def bandpass_response_db(sos, freqs_hz, fs_hz: float) -> np.ndarray:
    """Magnitude response of the band-pass in dB at the given frequencies."""
    _, response = signal.sosfreqz(sos, worN=np.asarray(freqs_hz, dtype=float), fs=fs_hz)
    return 20.0 * np.log10(np.maximum(np.abs(response), 1e-12))


def baseline_median_mmhg(pressure_mmhg: np.ndarray, fs_hz: float) -> np.ndarray:
    """Robust local baseline B(t), equation (11) (tracks ramps and corners, rejects spikes)."""
    pressure_mmhg = np.asarray(pressure_mmhg, dtype=float)
    if pressure_mmhg.ndim != 1 or pressure_mmhg.size < 12:
        raise ValueError("baseline needs a 1-D signal of at least 12 samples")
    win = max(int(round(BASELINE_MEDIAN_WIN_S * fs_hz)) // 2 * 2 + 1, 3)
    return ndimage.median_filter(pressure_mmhg, size=win, mode="nearest")


def bandpass_mmhg(residual_mmhg: np.ndarray, fs_hz: float) -> np.ndarray:
    """Zero-phase band-pass of the baseline-removed cuff pressure, equation (12)."""
    residual_mmhg = np.asarray(residual_mmhg, dtype=float)
    if residual_mmhg.ndim != 1 or residual_mmhg.size < 12:
        raise ValueError("band-pass needs a 1-D signal of at least 12 samples")
    return signal.sosfiltfilt(design_bandpass(fs_hz), residual_mmhg)


def hilbert_envelope_mmhg(ac_mmhg: np.ndarray) -> np.ndarray:
    """Magnitude of the analytic signal, equation (12)."""
    return np.abs(signal.hilbert(np.asarray(ac_mmhg, dtype=float)))


def smooth_envelope_mmhg(envelope_mmhg: np.ndarray, fs_hz: float,
                         cutoff_hz: float = ENV_SMOOTH_HZ) -> np.ndarray:
    """Zero-phase low-pass of the envelope; raises ValueError for a cutoff at or above Nyquist."""
    if not 0.0 < cutoff_hz < fs_hz / 2.0:
        raise ValueError("envelope smoothing cutoff must be between 0 and Nyquist")
    sos = signal.butter(ENV_SMOOTH_ORDER, cutoff_hz, btype="lowpass", fs=fs_hz, output="sos")
    smoothed = signal.sosfiltfilt(sos, np.asarray(envelope_mmhg, dtype=float))
    return np.clip(smoothed, 0.0, None)


def oscillation_envelope_mmhg(pressure_mmhg: np.ndarray, fs_hz: float) -> np.ndarray:
    """Full chain of equations (11)-(13): median baseline, band-pass, Hilbert, smoothing."""
    residual = np.asarray(pressure_mmhg, dtype=float) - baseline_median_mmhg(pressure_mmhg, fs_hz)
    return smooth_envelope_mmhg(hilbert_envelope_mmhg(bandpass_mmhg(residual, fs_hz)), fs_hz)


def ac_signal_mmhg(pressure_mmhg: np.ndarray, fs_hz: float) -> np.ndarray:
    """The AC component only, equations (11)-(12) (used by the beat and motion detectors)."""
    residual = np.asarray(pressure_mmhg, dtype=float) - baseline_median_mmhg(pressure_mmhg, fs_hz)
    return bandpass_mmhg(residual, fs_hz)


def motion_mask(ac_mmhg: np.ndarray, fs_hz: float) -> np.ndarray:
    """Boolean motion-artefact mask, equation (14); True where the sample is unusable.

    A burst's interior dips below the thresholds at every zero crossing of its tones, so the
    raw mask is closed over MOTION_CLOSE_S (bridging those dips into one solid episode) and
    dilated by MOTION_DILATE_S before use.
    """
    ac_mmhg = np.asarray(ac_mmhg, dtype=float)
    abs_ac = np.abs(ac_mmhg)
    win = max(int(round(MOTION_MEDIAN_WIN_S * fs_hz)) // 2 * 2 + 1, 3)
    scale = ndimage.median_filter(abs_ac, size=win)
    raw = (abs_ac > MOTION_ABS_MMHG) | ((abs_ac > MOTION_RATIO * np.maximum(scale, 1e-6))
                                        & (abs_ac > MOTION_SPIKE_MIN_MMHG))
    if not raw.any():
        return raw
    close = int(round(MOTION_CLOSE_S * fs_hz))
    dilate = int(round(MOTION_DILATE_S * fs_hz))
    if close > 1:
        raw = ndimage.binary_closing(raw, structure=np.ones(close))
    if dilate > 0:
        raw = ndimage.binary_dilation(raw, structure=np.ones(dilate))
    return raw

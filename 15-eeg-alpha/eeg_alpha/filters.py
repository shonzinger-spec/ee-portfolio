"""The causal IIR filter network: alpha band-pass, theta band-pass, EOG/drift
low-passes, mains notches, and the mains detector.

Causality. Every filter here runs with scipy.signal.sosfilt (one pass, forward
time only) - never filtfilt, which needs the future and would break the real-time
contract. The streaming engine (analyze.py) feeds blocks of block_s seconds and
carries the SOS state vectors zi between blocks; filtering a recording blockwise
with carried state is arithmetically identical to one batch sosfilt call (the
difference equation depends only on the state and the new sample), which the S02
check asserts sample-for-sample.

Alpha band-pass. A Butterworth band-pass designed from the N = BANDPASS_ORDER
low-pass prototype at ALPHA_BAND_HZ = (8, 12) Hz. The prototype has magnitude

    |H_P(p)|^2 = 1 / (1 + |p|^(2N))                                            (12)

and the standard low-pass -> band-pass transformation p -> (s^2 + w0^2)/(s x BW)
with centre w0 = sqrt(w_lo w_hi) and bandwidth BW = w_hi - w_lo doubles every
prototype pole, giving the 2N-pole band-pass whose magnitude is

    |H(f)|^2 = 1 / (1 + [ (f^2 - f0^2) / (f x BW) ]^(2N))                      (13)

(scipy.signal.butter returns it as 2N = 16 poles in second-order sections).
Far from the band the roll-off is 2N x 3 = 6N dB/octave per side (24 dB/octave
for N = 8); near the corners the band transformation is steeper still - the
S01 check pins the measured corner values (~-3 dB at 8 and 12 Hz, ~-50 dB at
6.5 Hz, ~-39 dB at 13.9 Hz). The transient cost of that selectivity is the
group delay

    tau_g(f) = -d phi(f) / d(2 pi f)                                           (14)

(summed over the cascade sections), ~0.40 s at the 10 Hz centre - the first
term of the latency budget (realtime.py equation 17).

Mains notches. Second-order iirnotch sections at 50 and 60 Hz (Q = NOTCH_Q) in
front of the band-pass; they exist to keep mains out of the passband transients.
The mains DETECTOR (equation 15) runs on the raw signal first, so the operator
learns the recording had mains on it even though the notch then removes it.
It compares the power AT the line with the power in LOCAL flanking bands,
because EEG spectra fall like 1/f and a global background median would bias
the ratio: the flank bands sit close enough to the line to share its 1/f level,

    R_line = max P(f_line +/- 1 Hz) / median P(f_line +/- 2..6 Hz, both sides) (15)

over a Welch periodogram of the last MAINS_WINDOW_S of raw signal (0.25 Hz
bins). A quiet channel sits near 1; a mains tone rides tens of dB above its
flanks. POWERLINE when R_line > threshold.
"""

from __future__ import annotations

import numpy as np
from scipy import signal

# --- alpha isolation (equations 12-13) ---
ALPHA_BAND_HZ = (8.0, 12.0)       # inside the IFCN alpha band (8-13), 1 Hz guards
BANDPASS_ORDER = 8                # 2N = 16 poles; N x 6 = 24 dB/octave per side
THETA_BAND_HZ = (4.0, 7.5)        # drowsiness watch band, below the alpha edge
THETA_ORDER = 4

# --- auxiliary causal filters ---
BLINK_LP_HZ = 4.0                 # EOG envelope low-pass (blinks are < ~4 Hz)
BLINK_LP_ORDER = 2
DRIFT_LP_HZ = 0.5                 # impedance-drift look: sub-0.5 Hz wander
DRIFT_LP_ORDER = 2
NOTCH_FREQS_HZ = (50.0, 60.0)     # both mains standards
NOTCH_Q = 30.0

# --- mains detector (equation 15) ---
MAINS_LINE_FREQS_HZ = (50.0, 60.0)
MAINS_GUARD_HZ = 1.0              # line bins: f_line +/- this
MAINS_FLANK_HZ = (2.0, 6.0)       # flank bands: f_line +/- this range, both sides
MAINS_WINDOW_S = 4.0


def design_alpha_sos(fs_hz: float) -> np.ndarray:
    """Order-8 Butterworth band-pass 8-12 Hz as SOS (equations 12-13)."""
    if fs_hz <= 2.0 * ALPHA_BAND_HZ[1]:
        raise ValueError("sample rate must exceed twice the alpha band edge")
    if not 0.0 < ALPHA_BAND_HZ[0] < ALPHA_BAND_HZ[1] < fs_hz / 2.0:
        raise ValueError("alpha band must satisfy 0 < 8 < 12 < Nyquist")
    return signal.butter(BANDPASS_ORDER, list(ALPHA_BAND_HZ), btype="bandpass",
                         fs=fs_hz, output="sos")


def design_theta_sos(fs_hz: float) -> np.ndarray:
    """Order-4 Butterworth band-pass 4-7.5 Hz as SOS (drowsiness watch band)."""
    if fs_hz <= 2.0 * THETA_BAND_HZ[1]:
        raise ValueError("sample rate must exceed twice the theta band edge")
    return signal.butter(THETA_ORDER, list(THETA_BAND_HZ), btype="bandpass",
                         fs=fs_hz, output="sos")


def design_lowpass_sos(cutoff_hz: float, order: int, fs_hz: float) -> np.ndarray:
    """Causal low-pass SOS (EOG envelope and impedance-drift looks)."""
    if not 0.0 < cutoff_hz < fs_hz / 2.0:
        raise ValueError("cutoff must lie between 0 and Nyquist")
    return signal.butter(order, cutoff_hz, btype="lowpass", fs=fs_hz, output="sos")


def design_blink_lp_sos(fs_hz: float) -> np.ndarray:
    """Causal 4 Hz low-pass for the frontal (EOG) envelope."""
    return design_lowpass_sos(BLINK_LP_HZ, BLINK_LP_ORDER, fs_hz)


def design_drift_lp_sos(fs_hz: float) -> np.ndarray:
    """Causal 0.5 Hz low-pass for the impedance-drift (impedance proxy) look."""
    return design_lowpass_sos(DRIFT_LP_HZ, DRIFT_LP_ORDER, fs_hz)


def design_notch_sos(fs_hz: float, freqs_hz: tuple[float, ...] = NOTCH_FREQS_HZ
                     ) -> np.ndarray:
    """Causal second-order mains notches as one stacked SOS."""
    sections = []
    for f in freqs_hz:
        if not 0.0 < f < fs_hz / 2.0:
            raise ValueError("notch frequency must lie between 0 and Nyquist")
        b, a = signal.iirnotch(f, NOTCH_Q, fs=fs_hz)
        sections.append(signal.tf2sos(b, a))
    return np.vstack(sections)


def apply_causal(sos: np.ndarray, x_uv: np.ndarray, zi: np.ndarray | None = None
                 ) -> tuple[np.ndarray, np.ndarray]:
    """One causal SOS pass (sosfilt). x (n,) or (n, channels); zi the carried
    state, shape (n_sections, 2) for 1-D or (n_sections, channels, 2) for 2-D.
    Returns (y, zi_next); zi=None starts from the zero state."""
    x_uv = np.asarray(x_uv, dtype=float)
    if zi is None:
        return signal.sosfilt(sos, x_uv, axis=0), None
    return signal.sosfilt(sos, x_uv, axis=0, zi=zi)


def initial_state(sos: np.ndarray, n_channels: int) -> np.ndarray:
    """Zero initial state for a 2-D stream: (n_sections, channels, 2)."""
    return np.zeros((sos.shape[0], n_channels, 2))


def response_db(sos: np.ndarray, freqs_hz: np.ndarray, fs_hz: float) -> np.ndarray:
    """Magnitude response of an SOS chain in dB at the given frequencies."""
    _, response = signal.sosfreqz(np.atleast_2d(sos), worN=np.asarray(freqs_hz, float),
                                  fs=fs_hz)
    return 20.0 * np.log10(np.maximum(np.abs(response), 1e-12))


def group_delay_s(sos: np.ndarray, freqs_hz: np.ndarray, fs_hz: float) -> np.ndarray:
    """Equation (14): group delay of the SOS cascade in seconds.

    The cascade's group delay is the sum of the per-section group delays; each
    section is evaluated from its (b, a) form. scipy.signal.group_delay returns
    delay in SAMPLES, converted here with 1/fs. Raises ValueError above Nyquist.
    """
    freqs_hz = np.atleast_1d(np.asarray(freqs_hz, dtype=float))
    if np.any(freqs_hz <= 0.0) or np.any(freqs_hz >= fs_hz / 2.0):
        raise ValueError("group delay needs frequencies strictly inside (0, Nyquist)")
    total = np.zeros(freqs_hz.shape)
    for section in np.atleast_2d(sos):
        b, a = section[:3], section[3:]
        _, gd = signal.group_delay((b / a[0], a / a[0]), w=freqs_hz, fs=fs_hz)
        total += gd
    return total / fs_hz


def rolloff_db_per_octave(sos: np.ndarray, f_inside_hz: float, f_outside_hz: float,
                          fs_hz: float) -> float:
    """Attenuation between two frequencies in dB per octave (equation 13).

    f_inside sits nearer the passband, f_outside further into the stopband; the
    return is positive when the response falls (the usual roll-off figure).
    """
    if not 0.0 < f_inside_hz < f_outside_hz < fs_hz / 2.0:
        raise ValueError("need 0 < f_inside < f_outside < Nyquist")
    levels = response_db(sos, np.array([f_inside_hz, f_outside_hz]), fs_hz)
    return float((levels[0] - levels[1]) / np.log2(f_outside_hz / f_inside_hz))


def mains_line_ratio(x_raw_uv: np.ndarray, fs_hz: float,
                     line_freqs_hz: tuple[float, ...] = MAINS_LINE_FREQS_HZ) -> float:
    """Equation (15): local line-to-flank power ratio of the raw signal.

    Welch periodogram of the provided window (the engine keeps the last
    MAINS_WINDOW_S); for each line frequency the ratio is the MEDIAN line-bin
    power (f_line +/- MAINS_GUARD_HZ) over the MEDIAN flank-bin power
    (f_line +/- MAINS_FLANK_HZ on both sides). Medians on both sides keep the
    estimator robust to single-bin noise; the flanks sit close enough to the
    line to share its 1/f level, so a quiet channel sits near 1 and a mains
    tone rides far above. Returns the largest ratio over the requested lines.
    """
    x_raw_uv = np.asarray(x_raw_uv, dtype=float)
    if x_raw_uv.ndim != 1 or x_raw_uv.size < int(2.0 * fs_hz):
        raise ValueError("mains detector needs >= 2 s of 1-D raw signal")
    nperseg = min(x_raw_uv.size, int(round(MAINS_WINDOW_S * fs_hz / 2.0)))
    freqs, psd = signal.welch(x_raw_uv, fs=fs_hz, nperseg=nperseg)
    ratio = 0.0
    for f_line in line_freqs_hz:
        line_bins = ((freqs >= f_line - MAINS_GUARD_HZ)
                     & (freqs <= f_line + MAINS_GUARD_HZ))
        flank_bins = (((freqs >= f_line - MAINS_FLANK_HZ[1])
                       & (freqs <= f_line - MAINS_FLANK_HZ[0]))
                      | ((freqs >= f_line + MAINS_FLANK_HZ[0])
                         & (freqs <= f_line + MAINS_FLANK_HZ[1])))
        if not line_bins.any() or flank_bins.sum() < 4:
            raise ValueError("line or flank bins missing; sample rate too low?")
        flank_level = float(np.median(psd[flank_bins]))
        line_level = float(np.median(psd[line_bins]))
        if flank_level <= 0.0:
            raise ValueError("flank power is zero; cannot normalise")
        ratio = max(ratio, line_level / flank_level)
    return ratio

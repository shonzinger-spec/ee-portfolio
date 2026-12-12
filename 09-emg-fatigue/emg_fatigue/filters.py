"""Preprocessing filters and the artefact mask for the surface-EMG channels.

Preprocessing chain (SENIAM-style band, zero phase, SOS):

    x_hp(t)   = highpass_20Hz(x_raw)                     4th-order Butterworth          (17)
    x_hp_n(t) = x_hp(t) - notch_50Hz(x_hp) - notch_60Hz(x_hp),  Q = 30, 2nd-order       (18)
    x_pre(t)  = lowpass_450Hz(x_hp_n)                    4th-order Butterworth          (19)

all applied with filtfilt (zero phase). The powerline notches exist so mains interference
cannot corrupt the spectral moments; the interference is still DETECTED on the pre-notch
spectrum so the operator learns the recording had mains on it (analyze.py).

Artefact mask (per sample, on the preprocessed signal):

    raw(t) = |x_pre(t)| > ARTEFACT_ABS_UV
             or (|x_pre(t)| > ARTEFACT_RATIO * medianfilter(|x_pre|, 0.3 s)
                 and |x_pre(t)| > ARTEFACT_FLOOR_UV)                             (20)

closed over MOTION_CLOSE_S (burst interiors dip at every zero crossing) and dilated by
MOTION_DILATE_S (spread into the STFT windows that overlap the burst). The absolute branch
is what a detached electrode's rail-to-rail swinging hits; the relative branch catches taps
on a quiet baseline.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage, signal

# --- preprocessing chain (equations 17-19) ---
EMG_HP_HZ = 20.0                 # SENIAM-style high-pass: movement/baseline out, MUAPs in
EMG_LP_HZ = 450.0                # anti-alias / tissue band edge
FILTER_ORDER = 4
NOTCH_FREQS_HZ = (50.0, 60.0, 100.0, 120.0)   # both mains standards + 2nd harmonics
NOTCH_Q = 30.0
DRIFT_LP_HZ = 2.0                # detachment look: sub-Hz drift survives this, EMG does not

# --- artefact mask (equation 20) ---
ARTEFACT_ABS_UV = 1500.0         # no physiological surface EMG reaches this
ARTEFACT_RATIO = 8.0             # sample over local median |x| that marks a transient
ARTEFACT_FLOOR_UV = 12.0         # relative rule needs this absolute level (noise must not fire)
ARTEFACT_MEDIAN_WIN_S = 0.3
MOTION_CLOSE_S = 0.2
MOTION_DILATE_S = 0.5

# --- channel-quality gate (equations 27-28, applied in analyze.py) ---
DETACH_PP_UV = 2500.0            # sub-Hz drift peak-to-peak of a lost-contact electrode
DETACH_RAIL_FRAC = 0.005         # share of rail-clipped samples that means saturation
DETACH_RMS_RATIO = 8.0           # preprocessed RMS over the array median = drift residue
DROPOUT_RMS_UV = 4.0             # preprocessed RMS below this = disconnected electrode
ECG_SUPPRESS_S = 0.08            # half-width of the QRS neighbourhood protected from the
                                 # relative artefact rule when ECG crosstalk is detected


def design_hp(fs_hz: float):
    """High-pass SOS for equation (17); raises ValueError for unusable rates."""
    if fs_hz <= 2.0 * EMG_HP_HZ:
        raise ValueError(f"sample rate must exceed {2 * EMG_HP_HZ:.0f} Hz for the high-pass")
    return signal.butter(FILTER_ORDER, EMG_HP_HZ, btype="highpass", fs=fs_hz, output="sos")


def design_lp(fs_hz: float):
    """Low-pass SOS for equation (19)."""
    if fs_hz <= 2.0 * EMG_LP_HZ:
        raise ValueError(f"sample rate must exceed {2 * EMG_LP_HZ:.0f} Hz for the low-pass")
    return signal.butter(FILTER_ORDER, EMG_LP_HZ, btype="lowpass", fs=fs_hz, output="sos")


def _notch_sos(freq_hz: float, fs_hz: float):
    """Second-order notch at one mains frequency as a one-section SOS, equation (18)."""
    if not 0.0 < freq_hz < fs_hz / 2.0:
        raise ValueError("notch frequency must lie between 0 and Nyquist")
    b, a = signal.iirnotch(freq_hz, NOTCH_Q, fs=fs_hz)
    return signal.tf2sos(b, a)


def response_db(sos, freqs_hz: np.ndarray, fs_hz: float) -> np.ndarray:
    """Magnitude response of an SOS chain in dB at the given frequencies."""
    _, response = signal.sosfreqz(np.atleast_2d(sos), worN=np.asarray(freqs_hz, float), fs=fs_hz)
    return 20.0 * np.log10(np.maximum(np.abs(response), 1e-12))


def highpass_uv(x_uv: np.ndarray, fs_hz: float) -> np.ndarray:
    """Equation (17): zero-phase 20 Hz high-pass."""
    x_uv = np.asarray(x_uv, dtype=float)
    if x_uv.ndim != 1 or x_uv.size < 12:
        raise ValueError("high-pass needs a 1-D signal of at least 12 samples")
    return signal.sosfiltfilt(design_hp(fs_hz), x_uv)


def notch_uv(x_uv: np.ndarray, fs_hz: float, freqs_hz: tuple[float, ...] = NOTCH_FREQS_HZ) -> np.ndarray:
    """Equation (18): zero-phase mains notches at every requested frequency."""
    x_uv = np.asarray(x_uv, dtype=float)
    if x_uv.ndim != 1 or x_uv.size < 12:
        raise ValueError("notch needs a 1-D signal of at least 12 samples")
    out = x_uv
    for f in freqs_hz:
        out = signal.sosfiltfilt(_notch_sos(f, fs_hz), out)
    return out


def lowpass_uv(x_uv: np.ndarray, fs_hz: float) -> np.ndarray:
    """Equation (19): zero-phase 450 Hz low-pass."""
    x_uv = np.asarray(x_uv, dtype=float)
    if x_uv.ndim != 1 or x_uv.size < 12:
        raise ValueError("low-pass needs a 1-D signal of at least 12 samples")
    return signal.sosfiltfilt(design_lp(fs_hz), x_uv)


def preprocess_channel_uv(x_uv: np.ndarray, fs_hz: float,
                          notch: bool = True) -> np.ndarray:
    """Full chain, equations (17)-(19). `notch=False` exposes the raw mains content.

    The flag exists for the powerline detector (which runs on the pre-notch signal) and for
    the negative gate's line-filter mutant; normal analysis always notches.
    """
    x_uv = np.asarray(x_uv, dtype=float)
    filtered = highpass_uv(x_uv, fs_hz)
    if notch:
        filtered = notch_uv(filtered, fs_hz)
    return lowpass_uv(filtered, fs_hz)


def artefact_mask(x_pre_uv: np.ndarray, fs_hz: float,
                  suppress_samples: np.ndarray | None = None) -> np.ndarray:
    """Boolean artefact mask, equation (20); True where the sample is unusable.

    suppress_samples marks sample indices whose transients are explained by something
    other than motion - the regular QRS train of ECG crosstalk. There the RELATIVE rule
    is switched off (a regular, physiological-rate transient is not an artefact); the
    absolute rule stays armed so a genuine burst during ECG interference is still masked.
    """
    x_pre_uv = np.asarray(x_pre_uv, dtype=float)
    abs_x = np.abs(x_pre_uv)
    win = max(int(round(ARTEFACT_MEDIAN_WIN_S * fs_hz)) // 2 * 2 + 1, 3)
    scale = ndimage.median_filter(abs_x, size=win)
    relative = (abs_x > ARTEFACT_RATIO * np.maximum(scale, 1e-6)) & (abs_x > ARTEFACT_FLOOR_UV)
    if suppress_samples is not None and suppress_samples.size:
        guard = max(int(round(ECG_SUPPRESS_S * fs_hz)), 1)
        protected = np.zeros(x_pre_uv.shape, dtype=bool)
        for p in np.asarray(suppress_samples, dtype=int):
            protected[max(p - guard, 0):p + guard + 1] = True
        relative &= ~protected
    raw = (abs_x > ARTEFACT_ABS_UV) | relative
    if not raw.any():
        return raw
    close = max(int(round(MOTION_CLOSE_S * fs_hz)), 1)
    dilate = max(int(round(MOTION_DILATE_S * fs_hz)), 1)
    if close > 1:
        raw = ndimage.binary_closing(raw, structure=np.ones(close))
    if dilate > 1:
        raw = ndimage.binary_dilation(raw, structure=np.ones(dilate))
    return raw


def drift_pp_uv(x_raw_uv: np.ndarray, fs_hz: float) -> float:
    """Peak-to-peak of the raw channel below DRIFT_LP_HZ: the detachment signature.

    A detached electrode wanders over millivolts at sub-Hz frequencies (and clips at the
    rails); every physiological signal and every in-band artefact vanishes in a 2 Hz
    low-pass, so a large value here means lost skin contact, not muscle activity.
    """
    x_raw_uv = np.asarray(x_raw_uv, dtype=float)
    if x_raw_uv.size < 12:
        raise ValueError("drift check needs at least 12 samples")
    sos = signal.butter(FILTER_ORDER, DRIFT_LP_HZ, btype="lowpass", fs=fs_hz, output="sos")
    slow = signal.sosfiltfilt(sos, x_raw_uv)
    return float(np.max(slow) - np.min(slow))


def rail_fraction(x_raw_uv: np.ndarray, full_scale_uv: float) -> float:
    """Share of samples pinned at the amplifier rails (a detached electrode saturates)."""
    x_raw_uv = np.asarray(x_raw_uv, dtype=float)
    if full_scale_uv <= 0:
        raise ValueError("full scale must be positive")
    limit = 0.98 * full_scale_uv
    return float(np.mean(np.abs(x_raw_uv) >= limit))

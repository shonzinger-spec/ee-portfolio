"""Deterministic synthetic ECG generator; not clinical or patient data."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class EcgRecord:
    time_s: np.ndarray
    voltage_mv: np.ndarray
    r_peaks_sample: np.ndarray
    sampling_hz: float


def generate_ecg(duration_s: float = 20.0, sampling_hz: float = 250.0,
                 heart_rate_bpm: float = 72.0, seed: int = 1,
                 mains_hz: float = 60.0, noise_scale: float = 1.0) -> EcgRecord:
    """Create ECG-like QRS complexes plus P/T waves, baseline, EMG and mains noise."""
    if duration_s <= 0 or sampling_hz <= 0 or not 30 <= heart_rate_bpm <= 220:
        raise ValueError("duration, sampling rate, or heart rate outside supported bounds")
    if mains_hz not in (50.0, 60.0) or noise_scale < 0:
        raise ValueError("mains_hz must be 50 or 60 and noise_scale nonnegative")
    rng = np.random.default_rng(seed)
    n = int(round(duration_s * sampling_hz))
    time_s = np.arange(n, dtype=float) / sampling_hz
    rr_s = 60.0 / heart_rate_bpm
    peaks = np.arange(int(0.6 * sampling_hz), n, int(round(rr_s * sampling_hz)), dtype=int)
    ecg = np.zeros(n, dtype=float)
    # Gaussian components approximate P, QRS, and T morphology, centered on each R.
    for r in peaks:
        for offset_s, amp_mv, width_s in ((-0.20, 0.12, .045), (-.025, -.18, .010),
                                           (0.0, 1.0, .012), (.030, -.25, .012),
                                           (.28, .30, .085)):
            center = r + int(round(offset_s * sampling_hz))
            radius = max(2, int(round(4 * width_s * sampling_hz)))
            lo, hi = max(0, center-radius), min(n, center+radius+1)
            t = (np.arange(lo, hi) - center) / sampling_hz
            ecg[lo:hi] += amp_mv * np.exp(-0.5 * (t / width_s) ** 2)
    baseline = .18 * np.sin(2*np.pi*.25*time_s)
    mains = .025 * np.sin(2*np.pi*mains_hz*time_s + .4)
    emg = rng.normal(0, .025, n) + .012*np.sin(2*np.pi*37*time_s + rng.uniform(0, 2*np.pi))
    return EcgRecord(time_s, ecg + baseline + mains + noise_scale*emg, peaks, sampling_hz)

"""Causal Pan-Tompkins-style detector with adaptive dual thresholds."""
from dataclasses import dataclass
import numpy as np
from scipy.signal import butter, sosfilt


@dataclass(frozen=True)
class DetectorConfig:
    low_hz: float = 5.0
    high_hz: float = 18.0
    integration_ms: float = 120.0
    refractory_ms: float = 200.0
    threshold_fraction: float = .25


@dataclass(frozen=True)
class DetectionResult:
    r_peaks_sample: np.ndarray
    integrated_signal: np.ndarray
    threshold_trace: np.ndarray


def _causal_pan_tompkins_features(ecg_mv: np.ndarray, sampling_hz: float, cfg: DetectorConfig) -> np.ndarray:
    nyquist = sampling_hz / 2
    if not 0 < cfg.low_hz < cfg.high_hz < nyquist:
        raise ValueError("band edges must lie below Nyquist")
    sos = butter(2, [cfg.low_hz/nyquist, cfg.high_hz/nyquist], btype="bandpass", output="sos")
    band = sosfilt(sos, np.asarray(ecg_mv, dtype=float))
    # Five-point derivative, squared energy, then causal moving-window integration.
    derivative = np.convolve(band, np.array([-1., -2., 0., 2., 1.]) * sampling_hz/8,
                             mode="full")[:len(band)]
    energy = derivative * derivative
    window_n = max(1, int(round(cfg.integration_ms * sampling_hz / 1000)))
    integrated = np.convolve(energy, np.ones(window_n)/window_n, mode="full")[:len(energy)]
    return integrated


def detect_qrs(ecg_mv: np.ndarray, sampling_hz: float, config: DetectorConfig = DetectorConfig()) -> DetectionResult:
    """Detect QRS complexes online; each threshold uses only current/past feature samples."""
    x = np.asarray(ecg_mv, dtype=float)
    if x.ndim != 1 or len(x) < int(sampling_hz) or not np.all(np.isfinite(x)):
        raise ValueError("ECG must be a finite 1-D signal at least one second long")
    feature = _causal_pan_tompkins_features(x, sampling_hz, config)
    refractory_n = max(1, int(round(config.refractory_ms * sampling_hz / 1000)))
    signal_level = float(np.percentile(feature[:max(1, int(sampling_hz))], 90))
    noise_level = float(np.median(feature[:max(1, int(sampling_hz))]))
    threshold = np.zeros(len(feature))
    peaks = []
    last_peak = -refractory_n
    local_peak = 0.0
    local_peak_index = 0
    for i, value in enumerate(feature):
        # A short causal peak tracker; candidates are confirmed when the feature falls.
        if value >= local_peak:
            local_peak, local_peak_index = float(value), i
        elif local_peak > 0:
            th = noise_level + config.threshold_fraction*(signal_level-noise_level)
            if local_peak > th and local_peak_index-last_peak >= refractory_n:
                # Filtering, differentiation, and integration delay the energy peak.
                # Refine its timestamp to the largest positive ECG deflection in a
                # bounded past-only search interval (the QRS waveform's R peak).
                search_start = max(0, local_peak_index - int(.16 * sampling_hz))
                search_end = min(len(x), local_peak_index + 1)
                refined = search_start + int(np.argmax(x[search_start:search_end]))
                peaks.append(refined)
                signal_level = .125*local_peak + .875*signal_level
                last_peak = local_peak_index
            else:
                noise_level = .125*local_peak + .875*noise_level
            local_peak = 0.0
        threshold[i] = noise_level + config.threshold_fraction*(signal_level-noise_level)
    return DetectionResult(np.asarray(peaks, dtype=int), feature, threshold)

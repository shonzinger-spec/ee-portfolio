"""Pan-Tompkins-style detector with adaptive thresholds and search-back.

Decisions are causal after a start-up buffer: the first `learning_ms` of signal sets the
initial signal and noise levels, so beats inside it are only reported once it has filled.
`DetectionResult.decision_sample` gives the sample at which each beat became known.
"""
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
    learning_ms: float = 1000.0
    # Search-back: after a gap of `searchback_rr` average intervals, accept the largest
    # rejected peak above `searchback_fraction` of the normal threshold.
    searchback_rr: float = 1.66
    searchback_fraction: float = .30
    # Smallest integrated energy treated as a QRS, (mV/s)^2. A 1 mV synthetic QRS gives
    # about 530 and the feature scales with amplitude squared, so 10 is about 0.14 mV.
    min_feature: float = 10.0


@dataclass(frozen=True)
class DetectionResult:
    r_peaks_sample: np.ndarray
    integrated_signal: np.ndarray
    threshold_trace: np.ndarray
    decision_sample: np.ndarray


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
    """Detect QRS complexes; after the start-up buffer each decision uses only past samples."""
    x = np.asarray(ecg_mv, dtype=float)
    learning_n = max(1, int(round(config.learning_ms * sampling_hz / 1000)))
    if x.ndim != 1 or len(x) < max(learning_n, int(sampling_hz)) or not np.all(np.isfinite(x)):
        raise ValueError("ECG must be a finite 1-D signal at least one second and one learning period long")
    feature = _causal_pan_tompkins_features(x, sampling_hz, config)
    refractory_n = max(1, int(round(config.refractory_ms * sampling_hz / 1000)))
    search_n = int(.16 * sampling_hz)
    signal_level = float(np.percentile(feature[:learning_n], 90))
    noise_level = float(np.median(feature[:learning_n]))
    threshold = np.zeros(len(feature))
    peaks, decisions, intervals = [], [], []
    rejected = []                       # (feature value, index) since the last beat
    last_peak = -refractory_n
    local_peak = 0.0
    local_peak_index = 0

    def current_threshold():
        return max(config.min_feature, noise_level + config.threshold_fraction*(signal_level-noise_level))

    def accept(index, now):
        # Filtering, differentiation, and integration delay the energy peak. Refine its
        # timestamp to the largest positive ECG deflection in a bounded past-only search.
        nonlocal last_peak, rejected
        start = max(0, index - search_n)
        peaks.append(start + int(np.argmax(x[start:index + 1])))
        decisions.append(max(now, learning_n - 1))
        if len(peaks) > 1:
            intervals.append(index - last_peak)
            del intervals[:-8]
        last_peak = index
        rejected = [item for item in rejected if item[1] >= index + refractory_n]

    for i, value in enumerate(feature):
        # A short causal peak tracker; candidates are confirmed when the feature falls.
        if value >= local_peak:
            local_peak, local_peak_index = float(value), i
        elif local_peak > 0:
            clear = local_peak_index-last_peak >= refractory_n
            if local_peak > current_threshold() and clear:
                signal_level = .125*local_peak + .875*signal_level
                accept(local_peak_index, i)
            else:
                if clear:
                    rejected.append((local_peak, local_peak_index))
                noise_level = .125*local_peak + .875*noise_level
            local_peak = 0.0
        if rejected and intervals and i-last_peak > config.searchback_rr*np.mean(intervals):
            best, index = max(rejected)
            if best > max(config.min_feature, config.searchback_fraction*current_threshold()):
                signal_level = .25*best + .75*signal_level
                accept(index, i)
        threshold[i] = current_threshold()
    return DetectionResult(np.asarray(peaks, dtype=int), feature, threshold, np.asarray(decisions, dtype=int))

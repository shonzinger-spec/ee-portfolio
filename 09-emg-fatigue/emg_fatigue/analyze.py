"""The fatigue analyzer: channel quality, spectral tracking, robust fits and the verdict.

Pipeline per recording (equation numbers continue from the other modules):

  1. mains detection on the PRE-notch high-passed signal (the operator must learn the
     recording had mains on it, even though the notches then remove it):

        R_line = mean P(50 or 60 +/- guard) / median P(background 30-45, 66-90 Hz)     (26)

     POWERLINE when R_line > POWERLINE_RATIO.
  2. preprocessing (filters equations 17-19) and the artefact mask (equation 20) per
     channel; a window is excluded when more than WIN_ARTEFACT_FRAC of its samples are
     masked. ARTEFACT when the median excluded fraction over channels exceeds
     ARTEFACT_FLAG_FRAC; the verdict is withheld above ARTEFACT_MAX_FRAC. On a channel
     whose transients form a detected QRS train (step 4) the mask's relative rule is
     disarmed over the QRS neighbourhood, so ECG crosstalk is not counted as motion.
  3. channel-quality gate on the raw and preprocessed channels:

        detached:    sub-Hz drift peak-to-peak > DETACH_PP_UV  (filters.drift_pp_uv)   (27)
                     or preprocessed RMS > DETACH_RMS_RATIO x array median
        dropped out: preprocessed RMS < DROPOUT_RMS_UV                                 (28)

     The drift signature separates a lost-contact electrode (millivolts of sub-Hz
     wander, rail clipping) from everything physiological or transient: a QRS train or
     a tap burst has a large broadband peak-to-peak but almost no sub-Hz drift, so
     neither is misread as detachment. DETACHMENT / CHANNEL_DROPOUT flags; unusable
     channels leave the consensus.
  4. ECG crosstalk detection on usable channels: QRS-like transients (prominence > 8x the
     local level, ECG_PROMINENCE_RATIO) arriving with a regular 0.5-1.5 s interval ->
     ECG_CROSSTALK.
  5. noise floor from the out-of-MUAP-band tail (410-490 Hz, where only white noise
     remains) and in-band signal power:

        SNR_dB = 10 log10((P_20-400 - P_noise) / P_noise)                              (29)

     LOW_SNR below SNR_FLAG_DB; verdict withheld below SNR_MIN_DB.
  6. per-channel STFT (spectral equations 21-24), Theil-Sen trend of MNF and MDF over the
     usable windows (metrics equation 25), and the fatigue index of the channel

        FI_c = -(dMNF/dt) / MNF(0)                                                     (30)

     the normalized negative slope in 1/s - the fractional rate at which the spectral
     first moment is falling, which is the fractional rate at which conduction velocity
     is falling (the exact proportionality of synth equation 14).
  7. consensus across the high-density array:

        FI = median_c FI_c,  agreement = share of channels with |FI_c - FI| <= tol|FI| (31)

     LOW_AGREEMENT (verdict withheld) when fewer than MIN_AGREE_FRAC of the usable
     channels stay within AGREE_TOL_FRAC of the median.
  8. amplitude marker: Theil-Sen slope of ln(RMS) per window, median across channels.
  9. force supervision: the monitor knows the protocol target (%MVC); sustained force
     below 85 % of target for >= EXHAUST_MIN_S means the contraction failed ->
     TASK_EXHAUSTED, verdict withheld.
  10. verdict. The engine never invents readings: the fatigue index is shown only when the
     recording is long enough, enough channels are usable, artefact and SNR are inside
     their limits and the channels agree. Withheld verdicts are NaN with the flags set.
     When a calibration is supplied, the shown value is

        FI_est = a * FI + b                                                            (32)

     with (a, b) least-squares-fitted on a tuning cohort against planted ground truth
     (calibrate class); the raw array-median index is always reported alongside.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntFlag

import numpy as np
from scipy import ndimage, signal

from . import filters, metrics, spectral
from .spectral import SpectralConfig

# --- verdict thresholds (all tuned on design seeds 8090-8099, never on reported cohorts) ---
MIN_DURATION_S = 8.0            # below this no spectral trend is estimable
MIN_WINDOWS = 8                 # per-channel windows needed for a Theil-Sen trend
MIN_CHANNELS = 3                # usable channels needed for an array consensus
WIN_ARTEFACT_FRAC = 0.5         # window excluded when more than this share is masked
ARTEFACT_FLAG_FRAC = 0.02       # median excluded share that raises the ARTEFACT flag
ARTEFACT_MAX_FRAC = 0.30        # median excluded share that withholds the verdict
AGREE_TOL_FRAC = 0.35           # channel index within this fraction of the median = agreeing
MIN_AGREE_FRAC = 0.60           # share of agreeing channels the verdict requires
POWERLINE_RATIO = 6.0           # equation (26) threshold for the POWERLINE flag
POWERLINE_GUARD_HZ = 1.5
POWERLINE_BACKGROUND_HZ = ((30.0, 45.0), (66.0, 90.0))
ECG_PROMINENCE_RATIO = 8.0      # transient prominence over the local level that counts
ECG_ISI_RANGE_S = (0.5, 1.5)    # plausible QRS intervals
ECG_ISI_REGULARITY = 0.30       # MAD/median of intervals must stay inside this
ECG_AMP_REGULARITY = 0.50       # MAD/median of transient amplitudes must stay inside this
ECG_MIN_SPIKES = 6
SNR_NOISE_BAND_HZ = (410.0, 490.0)   # above the MUAP band: white noise floor only
SNR_FLAG_DB = 22.0              # raise LOW_SNR below this
SNR_MIN_DB = 12.0               # withhold the verdict below this
FORCE_SAG_FRAC = 0.85           # force under this share of target ...
FORCE_SAG_MIN_S = 3.0           # ... for at least this long means task failure
EXHAUST_CHECK_MIN_S = 6.0       # exhaustion test needs at least this much recording


class Status(IntFlag):
    """Recording status flags (bitmask; several can be set at once)."""

    OK = 0
    POWERLINE = 1
    ARTEFACT = 2
    ECG_CROSSTALK = 4
    DETACHMENT = 8
    CHANNEL_DROPOUT = 16
    LOW_SNR = 32
    LOW_AGREEMENT = 64
    TOO_SHORT = 128
    TASK_EXHAUSTED = 256
    NO_FINDING = 512


@dataclass(frozen=True)
class AnalysisConfig:
    """Analyzer settings and thresholds; validated on construction."""

    fs_hz: float = 1000.0
    spectral: SpectralConfig = field(default_factory=SpectralConfig)
    min_duration_s: float = MIN_DURATION_S
    min_windows: int = MIN_WINDOWS
    min_channels: int = MIN_CHANNELS
    win_artefact_frac: float = WIN_ARTEFACT_FRAC
    artefact_flag_frac: float = ARTEFACT_FLAG_FRAC
    artefact_max_frac: float = ARTEFACT_MAX_FRAC
    agree_tol_frac: float = AGREE_TOL_FRAC
    min_agree_frac: float = MIN_AGREE_FRAC
    powerline_ratio: float = POWERLINE_RATIO
    snr_flag_db: float = SNR_FLAG_DB
    snr_min_db: float = SNR_MIN_DB
    notch: bool = True

    def __post_init__(self):
        if not 200.0 <= self.fs_hz <= 5000.0:
            raise ValueError("sample rate outside 200-5000 Hz")
        if self.min_duration_s <= 0 or self.min_windows < 2 or self.min_channels < 1:
            raise ValueError("minimum duration/windows/channels must be positive")
        if not 0.0 < self.win_artefact_frac <= 1.0:
            raise ValueError("window artefact fraction outside (0, 1]")
        if not 0.0 <= self.artefact_flag_frac <= self.artefact_max_frac <= 1.0:
            raise ValueError("artefact fractions must satisfy 0 <= flag <= max <= 1")
        if not 0.0 < self.agree_tol_frac <= 2.0 or not 0.0 < self.min_agree_frac <= 1.0:
            raise ValueError("agreement thresholds outside their ranges")
        if self.powerline_ratio <= 1.0:
            raise ValueError("powerline ratio must exceed 1")
        if not 0.0 < self.snr_min_db < self.snr_flag_db < 60.0:
            raise ValueError("SNR thresholds must satisfy 0 < min < flag < 60 dB")
        if self.fs_hz <= 2.0 * spectral.BAND_HI_HZ:
            raise ValueError("sample rate must exceed twice the band edge")


@dataclass
class EmgResult:
    """One fatigue analysis: verdict (NaN = withheld), flags, per-channel diagnostics."""

    fatigue_index_per_s: float = float("nan")   # calibrated estimate, equation (32)
    raw_fatigue_index_per_s: float = float("nan")  # array-median index, equation (31)
    mnf_slope_hz_per_s: float = float("nan")
    mdf_slope_hz_per_s: float = float("nan")
    mnf0_hz: float = float("nan")               # array-median initial MNF
    mdf0_hz: float = float("nan")
    rms_slope_per_s: float = float("nan")       # amplitude trend (ln RMS, secondary marker)
    status: Status = Status.OK
    n_windows: int = 0
    n_usable_channels: int = 0
    agreement_frac: float = float("nan")
    excluded_fraction: float = 0.0              # median artefact-excluded share
    snr_db: float = float("nan")
    duration_s: float = 0.0
    channel_index_per_s: np.ndarray = field(default_factory=lambda: np.empty(0))
    channel_usable: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=bool))
    channel_rms_uv: np.ndarray = field(default_factory=lambda: np.empty(0))

    @property
    def has_verdict(self) -> bool:
        return bool(np.isfinite(self.fatigue_index_per_s))


@dataclass(frozen=True)
class FatigueCalibration:
    """Linear calibration of the raw index onto planted ground truth, equation (32).

    Fitted on a tuning cohort only (least squares); the held-out cohort never touches it.
    """

    slope: float
    intercept: float

    def __post_init__(self):
        if not np.isfinite(self.slope) or not np.isfinite(self.intercept):
            raise ValueError("calibration coefficients must be finite")
        if self.slope <= 0.0:
            raise ValueError("calibration slope must be positive (fatigue lowers MNF)")

    def estimate(self, raw_index: float) -> float:
        return float(self.slope * raw_index + self.intercept)

    @staticmethod
    def fit(raw_indices: np.ndarray, planted: np.ndarray) -> "FatigueCalibration":
        raw_indices = np.asarray(raw_indices, dtype=float)
        planted = np.asarray(planted, dtype=float)
        keep = np.isfinite(raw_indices) & np.isfinite(planted)
        if keep.sum() < 5:
            raise ValueError("calibration needs at least five finite pairs")
        slope, intercept = np.polyfit(raw_indices[keep], planted[keep], 1)
        return FatigueCalibration(float(slope), float(intercept))


def _welch_psd(x_uv: np.ndarray, fs_hz: float, nperseg: int = 1024):
    """Welch PSD of one channel (detector input, equations 26 and 29)."""
    freqs, psd = signal.welch(np.asarray(x_uv, dtype=float), fs=fs_hz,
                              window="hann", nperseg=nperseg, noverlap=nperseg // 2)
    return freqs, psd


def line_ratio(psd: np.ndarray, freqs_hz: np.ndarray,
               cfg: AnalysisConfig) -> tuple[float, float]:
    """Equation (26): (best line ratio, line frequency) over both mains candidates."""
    best_ratio, best_freq = 0.0, float("nan")
    for f in filters.NOTCH_FREQS_HZ:
        if f >= freqs_hz[-1]:
            continue
        ratio = spectral.band_power_ratio(psd, freqs_hz, f, POWERLINE_GUARD_HZ,
                                          list(POWERLINE_BACKGROUND_HZ))
        if ratio > best_ratio:
            best_ratio, best_freq = ratio, f
    return best_ratio, best_freq


def qrs_peaks(x_pre_uv: np.ndarray, fs_hz: float) -> np.ndarray:
    """Sample indices of QRS-like transients: prominent isolated spikes (step 4)."""
    abs_x = np.abs(np.asarray(x_pre_uv, dtype=float))
    scale = ndimage.median_filter(abs_x, size=max(int(0.3 * fs_hz) // 2 * 2 + 1, 3))
    peaks, _ = signal.find_peaks(abs_x, distance=int(0.25 * fs_hz),
                                 prominence=ECG_PROMINENCE_RATIO * np.maximum(scale, 1e-6))
    return peaks


def is_ecg_train(peaks: np.ndarray, fs_hz: float, x_pre_uv: np.ndarray) -> bool:
    """True when the transient train looks like ECG: cardiac-rate, regular, uniform.

    Three tests at once - the intervals sit in the heart-rate range, they are regular
    (MAD/median small) and the transient amplitudes are uniform (MAD/median small).
    Stochastic EMG peaks fail the regularity; motion taps fail the rate and regularity.
    """
    if peaks.size < ECG_MIN_SPIKES:
        return False
    intervals = np.diff(peaks) / fs_hz
    median_isi = float(np.median(intervals))
    if not ECG_ISI_RANGE_S[0] <= median_isi <= ECG_ISI_RANGE_S[1]:
        return False
    isi_mad = float(np.median(np.abs(intervals - median_isi)))
    if isi_mad / median_isi > ECG_ISI_REGULARITY:
        return False
    amplitudes = np.abs(np.asarray(x_pre_uv, dtype=float))[peaks]
    amp_mad = float(np.median(np.abs(amplitudes - np.median(amplitudes))))
    return amp_mad / max(float(np.median(amplitudes)), 1e-9) <= ECG_AMP_REGULARITY


def detect_ecg(x_pre_uv: np.ndarray, fs_hz: float) -> bool:
    """Step 4: ECG crosstalk when the QRS-like transient train is cardiac-rate and regular."""
    return is_ecg_train(qrs_peaks(x_pre_uv, fs_hz), fs_hz, x_pre_uv)


def estimate_snr_db(x_pre_uv: np.ndarray, fs_hz: float) -> float:
    """Equation (29): in-band signal power over the out-of-band noise floor."""
    freqs, psd = _welch_psd(x_pre_uv, fs_hz)
    band = (freqs >= spectral.BAND_LO_HZ) & (freqs <= spectral.BAND_HI_HZ)
    noise_band = ((freqs >= SNR_NOISE_BAND_HZ[0]) & (freqs <= SNR_NOISE_BAND_HZ[1]))
    if not band.any() or not noise_band.any():
        return float("nan")
    noise_density = float(np.median(psd[noise_band]))
    if noise_density <= 0:
        return float("inf")
    signal_power = float(np.sum(psd[band])) - noise_density * float(np.sum(np.diff(freqs[band])))
    noise_power = noise_density * float(np.sum(np.diff(freqs[band])))
    if noise_power <= 0 or signal_power <= 0:
        return float("-inf")
    return 10.0 * float(np.log10(signal_power / noise_power))


def _windows_from_mask(mask: np.ndarray, times: np.ndarray, fs_hz: float,
                       window_s: float, cfg: AnalysisConfig) -> np.ndarray:
    """Boolean per-window usability from the artefact mask (step 2)."""
    nper = int(round(window_s * fs_hz))
    usable = np.ones(times.size, dtype=bool)
    for m, t in enumerate(times):
        i0 = int(round(t * fs_hz - nper / 2))
        i1 = i0 + nper
        i0, i1 = max(i0, 0), min(i1, mask.size)
        if i1 > i0 and float(np.mean(mask[i0:i1])) > cfg.win_artefact_frac:
            usable[m] = False
    return usable


def _force_sagged(force_frac: np.ndarray, target_frac: float, fs_hz: float) -> bool:
    """Step 9: sustained force collapse against the protocol target."""
    below = force_frac < FORCE_SAG_FRAC * target_frac
    if not below.any():
        return False
    # longest run of consecutive True samples
    runs = np.diff(np.concatenate(([0], below.view(np.int8), [0])))
    starts = np.flatnonzero(runs == 1)
    ends = np.flatnonzero(runs == -1)
    longest = float(np.max(ends - starts)) / fs_hz if starts.size else 0.0
    return longest >= FORCE_SAG_MIN_S


def analyze_fatigue(recording, config: AnalysisConfig | None = None,
                    calibration: FatigueCalibration | None = None) -> EmgResult:
    """Analyze one Recording into an EmgResult (steps 1-10 in the module docstring)."""
    config = config or AnalysisConfig(fs_hz=recording.fs_hz)
    if abs(config.fs_hz - recording.fs_hz) > 1e-9:
        raise ValueError("config fs_hz must match the recording's sample rate")
    result = EmgResult(duration_s=recording.duration_s)
    data = np.asarray(recording.data_uv, dtype=float)
    n_ch = recording.n_channels
    # sub-Hz drift peak-to-peak per channel: large only for a lost-contact electrode
    # (equation 27's detachment signature; physiological signals and in-band artefacts
    # vanish in the 2 Hz low-pass, filters.drift_pp_uv)
    drift_pp = np.array([filters.drift_pp_uv(data[ch], recording.fs_hz) for ch in range(n_ch)])

    # step 1: mains detection on the pre-notch signal (channels that still look alive)
    alive = drift_pp <= filters.DETACH_PP_UV
    detect_ch = np.flatnonzero(alive) if alive.any() else np.arange(n_ch)
    line_ratio_max = 0.0
    for ch in detect_ch:
        x_hp = filters.highpass_uv(data[ch], recording.fs_hz)
        freqs, psd = _welch_psd(x_hp, recording.fs_hz)
        ratio, _f_line = line_ratio(psd, freqs, config)
        line_ratio_max = max(line_ratio_max, ratio)
    if line_ratio_max > config.powerline_ratio:
        result.status |= Status.POWERLINE

    # step 0: duration gate
    if recording.duration_s < config.min_duration_s:
        result.status |= Status.TOO_SHORT
        return result

    # steps 2-5: per-channel quality and detectors
    preprocessed = []
    artefact_masks = []
    usable = np.ones(n_ch, dtype=bool)
    excluded_reason = np.zeros(n_ch, dtype=int)   # 1 = detached (equation 27), 2 = dropped out
    ecg_like = np.zeros(n_ch, dtype=bool)
    rms_uv = np.zeros(n_ch)
    excluded_frac = np.zeros(n_ch)
    snr_db = np.full(n_ch, np.nan)
    for ch in range(n_ch):
        raw = data[ch]
        x_pre = filters.preprocess_channel_uv(raw, recording.fs_hz, notch=config.notch)
        preprocessed.append(x_pre)
        rms_uv[ch] = float(np.sqrt(np.mean(x_pre ** 2)))
        qrs = qrs_peaks(x_pre, recording.fs_hz)
        ecg_like[ch] = is_ecg_train(qrs, recording.fs_hz, x_pre)
        # the relative artefact rule is disarmed on a detected QRS train (a regular,
        # physiological-rate transient is not motion); the absolute rule stays armed
        mask = filters.artefact_mask(x_pre, recording.fs_hz,
                                     suppress_samples=qrs if ecg_like[ch] else None)
        artefact_masks.append(mask)
        excluded_frac[ch] = float(np.mean(mask))
        snr_db[ch] = estimate_snr_db(x_pre, recording.fs_hz)
        if drift_pp[ch] > filters.DETACH_PP_UV or rms_uv[ch] < filters.DROPOUT_RMS_UV:
            usable[ch] = False
            excluded_reason[ch] = 1 if drift_pp[ch] > filters.DETACH_PP_UV else 2
    array_rms_median = float(np.median(rms_uv[usable])) if usable.any() else 0.0
    if array_rms_median > 0:
        for ch in range(n_ch):
            if usable[ch] and (rms_uv[ch] > filters.DETACH_RMS_RATIO * array_rms_median
                               or rms_uv[ch] < filters.DROPOUT_RMS_UV):
                usable[ch] = False
                excluded_reason[ch] = (1 if rms_uv[ch] > filters.DETACH_RMS_RATIO * array_rms_median
                                       else 2)
    if np.any(excluded_reason):
        if np.any(excluded_reason == 1):
            result.status |= Status.DETACHMENT
        if np.any(excluded_reason == 2):
            result.status |= Status.CHANNEL_DROPOUT
    result.channel_rms_uv = rms_uv

    usable_ch = np.flatnonzero(usable)
    if usable_ch.size < config.min_channels:
        result.n_usable_channels = int(usable_ch.size)
        result.channel_usable = usable
        result.excluded_fraction = float(np.median(excluded_frac))
        return result

    # step 4: ECG crosstalk on usable channels (detection ran during preprocessing,
    # where it also disarms the relative artefact rule on the QRS train)
    if any(ecg_like[ch] for ch in usable_ch):
        result.status |= Status.ECG_CROSSTALK

    # step 5: SNR gate
    snr_median = float(np.median(snr_db[usable_ch]))
    result.snr_db = snr_median
    if np.isfinite(snr_median):
        if snr_median < config.snr_min_db:
            result.status |= Status.LOW_SNR
            result.n_usable_channels = int(usable_ch.size)
            result.channel_usable = usable
            result.excluded_fraction = float(np.median(excluded_frac[usable_ch]))
            return result
        if snr_median < config.snr_flag_db:
            result.status |= Status.LOW_SNR

    # step 9: force supervision (needs enough recording to mean anything)
    if (recording.duration_s >= EXHAUST_CHECK_MIN_S
            and _force_sagged(np.asarray(recording.force_frac, dtype=float),
                              float(recording.target_frac), recording.fs_hz)):
        result.status |= Status.TASK_EXHAUSTED
        result.n_usable_channels = int(usable_ch.size)
        result.channel_usable = usable
        result.excluded_fraction = float(np.median(excluded_frac[usable_ch]))
        return result

    # step 2 continued: artefact accounting on usable channels
    art_frac_usable = float(np.median(excluded_frac[usable_ch]))
    result.excluded_fraction = art_frac_usable
    if art_frac_usable > config.artefact_flag_frac:
        result.status |= Status.ARTEFACT
    if art_frac_usable > config.artefact_max_frac:
        result.n_usable_channels = int(usable_ch.size)
        result.channel_usable = usable
        return result

    # step 6: per-channel spectral trends
    spec_cfg = config.spectral
    idx_per_ch = np.full(n_ch, np.nan)
    mnf_slopes, mdf_slopes, mnf0s, mdf0s = [], [], [], []
    rms_slopes = []
    n_windows_total = 0
    for ch in usable_ch:
        x_pre = preprocessed[ch]
        times, mnf, mdf = spectral.window_mnf_mdf(x_pre, recording.fs_hz, spec_cfg)
        win_mask = _windows_from_mask(artefact_masks[ch], times, recording.fs_hz,
                                      spec_cfg.window_s, config)
        t_use, mnf_use, mdf_use = times[win_mask], mnf[win_mask], mdf[win_mask]
        if t_use.size < config.min_windows:
            idx_per_ch[ch] = np.nan
            continue
        n_windows_total = max(n_windows_total, int(t_use.size))
        slope_mnf, intercept_mnf = metrics.theil_sen_slope(t_use, mnf_use)
        slope_mdf, intercept_mdf = metrics.theil_sen_slope(t_use, mdf_use)
        if intercept_mnf <= 0:
            idx_per_ch[ch] = np.nan
            continue
        idx_per_ch[ch] = -slope_mnf / intercept_mnf
        mnf_slopes.append(slope_mnf)
        mdf_slopes.append(slope_mdf)
        mnf0s.append(intercept_mnf)
        mdf0s.append(intercept_mdf)
        _, rms = spectral.window_rms_uv(x_pre, recording.fs_hz, spec_cfg)
        rms_keep = win_mask[:rms.size] if rms.size == times.size else np.ones(rms.size, bool)
        if rms[rms_keep].size >= config.min_windows and float(np.median(rms[rms_keep])) > 0:
            slope_ln, _ = metrics.theil_sen_slope(t_use, np.log(np.maximum(rms[rms_keep], 1e-9)))
            rms_slopes.append(slope_ln)
    have_idx = np.isfinite(idx_per_ch)
    result.n_windows = n_windows_total
    result.channel_index_per_s = idx_per_ch
    result.channel_usable = usable
    result.n_usable_channels = int(np.sum(have_idx))

    if have_idx.sum() < config.min_channels:
        result.status |= Status.NO_FINDING
        return result

    # step 7: array consensus and agreement
    raw_index = float(np.median(idx_per_ch[have_idx]))
    within = np.abs(idx_per_ch[have_idx] - raw_index) <= config.agree_tol_frac * abs(raw_index)
    agreement = float(np.mean(within))
    result.agreement_frac = agreement
    result.raw_fatigue_index_per_s = raw_index
    result.mnf_slope_hz_per_s = float(np.median(mnf_slopes))
    result.mdf_slope_hz_per_s = float(np.median(mdf_slopes))
    result.mnf0_hz = float(np.median(mnf0s))
    result.mdf0_hz = float(np.median(mdf0s))
    if agreement < config.min_agree_frac:
        result.status |= Status.LOW_AGREEMENT
        return result
    if raw_index <= 0.0:
        # fatigue means the spectral moments DRIFT DOWN; a flat or rising spectrum is
        # no fatigue finding (the engine never invents one)
        result.status |= Status.NO_FINDING
        return result

    # step 8: amplitude marker
    if rms_slopes:
        result.rms_slope_per_s = float(np.median(rms_slopes))

    # step 10: verdict
    result.fatigue_index_per_s = (calibration.estimate(raw_index)
                                  if calibration is not None else raw_index)
    return result

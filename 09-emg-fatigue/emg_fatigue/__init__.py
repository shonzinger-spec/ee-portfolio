"""Surface-EMG muscle-fatigue monitor (synthetic high-density recordings).

A sustained isometric contraction is simulated on a motor-unit pool whose action
potentials propagate with a conduction velocity that falls as fatigue accumulates - the
mechanism behind the classic downward drift of the spectrum's mean and median frequency
(MNF/MDF). The analyzer tracks MNF/MDF per channel with an STFT, fits robust trends,
fuses the high-density array into a calibrated fatigue index and withholds the verdict
whenever the recording cannot support one. Everything is simulation: no hardware was
built, no human data was recorded and nothing here is a clinical or regulatory claim.
"""

from .analyze import (
    AnalysisConfig, EmgResult, FatigueCalibration, Status, analyze_fatigue, detect_ecg,
    estimate_snr_db, is_ecg_train, line_ratio, qrs_peaks,
)
from .filters import (
    ARTEFACT_ABS_UV, ARTEFACT_FLOOR_UV, ARTEFACT_RATIO, DETACH_PP_UV, DROPOUT_RMS_UV,
    EMG_HP_HZ, EMG_LP_HZ, NOTCH_FREQS_HZ, artefact_mask, design_hp, design_lp, highpass_uv,
    lowpass_uv, notch_uv, preprocess_channel_uv, response_db,
)
from .metrics import (
    bonferroni_alpha, error_bands, linear_fit, mean_finite, one_sample_t, rms_finite,
    sd_finite, spearman_rho, theil_sen_slope,
)
from .physiology import (
    FATIGUE_BETA, LAMBDA_REF_40_PER_S, Subject, conduction_velocity_m_s, fatigue_at,
    firing_rates_hz, mvc_force_norm, run_servo, sample_subject, solve_drive,
    total_force_norm, validate_subject,
)
from .spectral import (
    BAND_HI_HZ, BAND_LO_HZ, SpectralConfig, spectral_moments, stft_psd, window_mnf_mdf,
    window_rms_uv,
)
from .synth import (
    DURATION_S, Faults, FS_HZ, N_CHANNELS, Recording, SimConfig, SimulationResult,
    band_kernel_stats, channel_kernels, muap_spatial_profiles, run_contraction,
)

__all__ = [
    "ARTEFACT_ABS_UV", "ARTEFACT_FLOOR_UV", "ARTEFACT_RATIO", "AnalysisConfig", "BAND_HI_HZ",
    "BAND_LO_HZ", "DETACH_PP_UV", "DROPOUT_RMS_UV", "DURATION_S", "EMG_HP_HZ", "EMG_LP_HZ",
    "EmgResult", "FATIGUE_BETA", "FS_HZ", "Faults", "FatigueCalibration", "LAMBDA_REF_40_PER_S",
    "detect_ecg", "estimate_snr_db", "is_ecg_train", "qrs_peaks",
    "band_kernel_stats", "N_CHANNELS", "NOTCH_FREQS_HZ", "Recording", "SimConfig",
    "SimulationResult",
    "SpectralConfig", "Status", "Subject", "analyze_fatigue", "artefact_mask",
    "bonferroni_alpha", "channel_kernels", "conduction_velocity_m_s", "design_hp", "design_lp",
    "error_bands", "fatigue_at", "firing_rates_hz", "highpass_uv", "linear_fit", "line_ratio",
    "lowpass_uv", "mean_finite", "muap_spatial_profiles", "mvc_force_norm", "notch_uv",
    "one_sample_t", "preprocess_channel_uv", "response_db", "rms_finite", "run_contraction",
    "run_servo", "sample_subject", "sd_finite", "spearman_rho", "spectral_moments", "stft_psd",
    "solve_drive", "theil_sen_slope", "total_force_norm", "validate_subject",
    "window_mnf_mdf", "window_rms_uv",
]

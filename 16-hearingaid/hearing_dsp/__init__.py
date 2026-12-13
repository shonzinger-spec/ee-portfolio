"""Multi-band dynamic range compression pipeline for digital hearing aids
(simulation only).

A mono stream is partitioned by a Linkwitz-Riley (2nd-order Butterworth)
crossover tree whose band power sum is exactly flat, compressed per band with
look-ahead envelope detectors (attack/release one-pole time constants, soft
knee, ratio slopes, reduction ceiling) under NAL-R style prescriptive gains,
and protected by a broadband look-ahead output limiter. Every detectable
condition ends in a status flag or a raised error, never in silently wrong
audio. Everything is synthetic: no hardware was built, no compliance with
IEC 60118 / ANSI S3.22 or any other standard is claimed - the standards shape
the measurements only.
"""

from .compression import (
    ENV_DB_HI, ENV_DB_LO, ENV_DB_STEP, NALR_K_DB, NALR_K_FREQS_HZ,
    NALR_REF_FREQS_HZ, GainComputer, OutputLimiter, gain_reduction_db,
    knee_ceiling_level_db, nal_r_target_gain_db, nalr_k_db, validate_law_params,
)
from .crossovers import (
    BAND_EDGE_FREQS_HZ, CROSSOVER_ORDER, band_center_freqs_hz,
    band_group_delay_s, band_power_sum_deviation, band_response_db,
    design_band_sections, design_edge_pair, validate_edges,
)
from .envelopes import (
    DB_PER_TAU, ENV_FLOOR, AttackReleaseDetector, lookahead_samples,
    measure_fall_time_90_10_ms, measure_rise_time_10_90_ms, one_pole_coeff,
    step_reach_fraction,
)
from .pipeline import (
    DEFAULT_AUDIOGRAM_DB_HL, HARD_GUARD, RAIL, SILENCE_RMS_DBFS,
    CompressorConfig, HearingAidPipeline, ProcessResult, Status,
    pipeline_for_fs, sanitize_input,
)
from .synth import (
    DBFS_TO_DB_SPL, FS_HZ, FULL_SCALE_AMPLITUDE, SYLLABIC_RATE_HZ,
    amplitude_for_dbfs, dbfs_for_db_spl, make_programme, one_pole_lp_coeff,
    single_impulse, speech_shaped_noise, tone_burst, wide_burst,
)

__all__ = [
    "BAND_EDGE_FREQS_HZ", "CompressorConfig", "CROSSOVER_ORDER", "DBFS_TO_DB_SPL",
    "DB_PER_TAU", "DEFAULT_AUDIOGRAM_DB_HL", "ENV_DB_HI", "ENV_DB_LO",
    "ENV_DB_STEP", "ENV_FLOOR", "FS_HZ", "FULL_SCALE_AMPLITUDE", "GainComputer",
    "HARD_GUARD", "HearingAidPipeline", "NALR_K_DB", "NALR_K_FREQS_HZ",
    "NALR_REF_FREQS_HZ", "OutputLimiter", "ProcessResult", "RAIL", "Status",
    "SILENCE_RMS_DBFS", "SYLLABIC_RATE_HZ", "AttackReleaseDetector",
    "amplitude_for_dbfs", "band_center_freqs_hz", "band_group_delay_s",
    "band_power_sum_deviation", "band_response_db", "dbfs_for_db_spl",
    "design_band_sections", "design_edge_pair", "gain_reduction_db",
    "knee_ceiling_level_db", "lookahead_samples", "make_programme",
    "measure_fall_time_90_10_ms", "measure_rise_time_10_90_ms",
    "nal_r_target_gain_db", "nalr_k_db", "one_pole_coeff", "one_pole_lp_coeff",
    "pipeline_for_fs", "sanitize_input", "single_impulse",
    "speech_shaped_noise", "step_reach_fraction", "tone_burst",
    "validate_edges", "validate_law_params", "wide_burst",
]

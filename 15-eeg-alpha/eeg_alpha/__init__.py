"""Multi-channel EEG alpha-wave neurofeedback engine (synthetic sessions).

Simulates 10-electrode (10-20 system subset) EEG with the Berger effect - alpha
rising with eyes-closed relaxation, suppressed by eyes-open task - over a 1/f
background, with blink/EOG artefacts and hardware faults. The analyzer runs a
causal IIR chain (mains notches, order-8 Butterworth 8-12 Hz alpha band-pass,
4-7.5 Hz theta watch), a rolling RMS envelope fused with posterior weights,
quality gates that withhold the verdict instead of guessing, and a dwell +
hysteresis alert state machine against a threshold calibrated on one synthetic
cohort and evaluated on a held-out one. Everything is simulation: no hardware
was built, no human data was recorded, nothing here is a clinical or
regulatory claim.
"""

from .analyze import (
    AlphaEngine, EngineConfig, HopRecord, SessionResult, Status,
    ThresholdCalibration, WITHHOLD_MASK, analyze_session, steady_state_mask,
)
from .filters import (
    ALPHA_BAND_HZ, BANDPASS_ORDER, DRIFT_LP_HZ, MAINS_GUARD_HZ,
    MAINS_LINE_FREQS_HZ, NOTCH_FREQS_HZ, THETA_BAND_HZ, apply_causal,
    design_alpha_sos, design_blink_lp_sos, design_drift_lp_sos, design_notch_sos,
    design_theta_sos, group_delay_s, mains_line_ratio, response_db,
    rolloff_db_per_octave,
)
from .metrics import (
    alert_onset_lag_s, binom_p_below, bonferroni_alpha, cohens_d, detection_rate,
    false_alarm_rate, release_lag_s, scored_state_mask, withheld_fraction,
)
from .physiology import (
    ALPHA_DECAY_LENGTH, CHANNEL_LABELS, DROWSY_ALPHA_MULT, DROWSY_THETA_MULT,
    EOG_CHANNELS, IFCN_BANDS_HZ, OPEN_BLOCK_S, RELAX_BLOCK_S, SCORING_CHANNELS,
    State, Subject, blink_spread_gains, build_schedule, drowsy_subject,
    posterior_alpha_gains, relax_blocks, sample_subject, scoring_weights,
    schedule_state_per_sample, validate_subject,
)
from .quality import (
    AMP_MAX_STD_UV, BLINK_DETECT_UV, BLINK_MAX_FRAC, DRIFT_PP_UV, FLAT_STD_UV,
    POP_ISOLATION_RATIO, POP_JUMP_UV, POP_HOLD_S, RAIL_FRAC_MAX, amplitude_std_uv,
    blink_indicator, contamination_fraction, drifting_channels, flat_channels,
    out_of_range_channels, pop_isolated_jumps, pop_jump_uv, rail_fractions,
    saturated_channels,
)
from .realtime import AlertStateMachine, RollingRms, RmsConfig
from .synth import (
    ADC_STEP_UV, Faults, FS_HZ, FULL_SCALE_UV, N_CHANNELS, Recording,
    background_noise_uv, generate_session,
)

__all__ = [
    "ADC_STEP_UV", "ALPHA_BAND_HZ", "ALPHA_DECAY_LENGTH", "AMP_MAX_STD_UV",
    "AlphaEngine", "AlertStateMachine", "BANDPASS_ORDER", "BLINK_DETECT_UV",
    "BLINK_MAX_FRAC", "CHANNEL_LABELS", "DRIFT_LP_HZ", "DRIFT_PP_UV",
    "DROWSY_ALPHA_MULT", "DROWSY_THETA_MULT", "EOG_CHANNELS", "EngineConfig",
    "FS_HZ", "FULL_SCALE_UV", "Faults", "FLAT_STD_UV", "HopRecord",
    "IFCN_BANDS_HZ", "MAINS_GUARD_HZ", "MAINS_LINE_FREQS_HZ", "N_CHANNELS",
    "NOTCH_FREQS_HZ", "OPEN_BLOCK_S", "POP_HOLD_S", "POP_ISOLATION_RATIO",
    "POP_JUMP_UV", "RAIL_FRAC_MAX", "Recording", "RELAX_BLOCK_S", "RmsConfig",
    "SCORING_CHANNELS", "SessionResult", "State", "Status", "Subject",
    "THETA_BAND_HZ", "ThresholdCalibration", "WITHHOLD_MASK",
    "alert_onset_lag_s", "amplitude_std_uv", "analyze_session",
    "background_noise_uv", "binom_p_below", "blink_indicator",
    "blink_spread_gains", "bonferroni_alpha", "build_schedule", "cohens_d",
    "contamination_fraction", "design_alpha_sos", "design_blink_lp_sos",
    "design_drift_lp_sos", "design_notch_sos", "design_theta_sos",
    "detection_rate", "drifting_channels", "drowsy_subject",
    "false_alarm_rate", "flat_channels", "generate_session", "group_delay_s",
    "mains_line_ratio", "out_of_range_channels", "pop_isolated_jumps",
    "pop_jump_uv", "posterior_alpha_gains", "rail_fractions", "release_lag_s",
    "relax_blocks", "rolloff_db_per_octave", "sample_subject",
    "saturated_channels", "scoring_weights", "schedule_state_per_sample",
    "scored_state_mask", "steady_state_mask", "validate_subject",
    "withheld_fraction",
]

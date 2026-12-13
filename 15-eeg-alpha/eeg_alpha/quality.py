"""The quality gate: every condition under which the engine withholds the
relaxation verdict instead of showing one ("never invents readings").

The gates run on ring buffers of raw and filtered samples that the engine keeps
per channel (analyze.py). Each gate is a small, testable predicate:

  blink contamination (equation 20). Blinks are watched on the FP1/FP2 envelope
  (causal 4 Hz low-pass of the EOG pair): a blink is present when the envelope
  exceeds BLINK_DETECT_UV. The contamination fraction over the last
  BLINK_GATE_WINDOW_S is

      contam(t) = (1/W) sum 1[blink envelope(t') > BLINK_DETECT_UV]            (20)

  withheld above BLINK_MAX_FRAC. The 8-12 Hz filter attenuates blink energy
  (>~24 dB already at the 7.5 Hz theta edge, far more below), but a >100 uV
  transient still rings a 16-pole IIR for several tenths of a second inside the
  passband - so storms are withheld, not filtered away.

  electrode off / saturation (equations 21-22). A flat electrode (disconnected)
  carries almost no variance,

      std_c(1 s) < FLAT_STD_UV                       -> CHANNEL_OFF           (21)

  and a saturated front end pins the amplifier rails,

      frac(|x_c| >= 0.98 x full scale, 1 s) > RAIL_FRAC_MAX   -> SATURATED     (22)

  impedance-proxy drift (equation 23). High electrode impedance shows up as slow
  (<0.5 Hz) voltage wander; the causal 0.5 Hz low-pass of each scoring channel
  over the last DRIFT_WINDOW_S must stay inside

      max - min < DRIFT_PP_UV                        -> IMPEDANCE_DRIFT       (23)

  out-of-range amplitude (equation 24). Raw STD of a scoring channel over 1 s
  (STD, not RMS: a standing DC offset is the drift gate's business, a wild
  signal is this one's):

      STD_c(1 s) > AMP_MAX_STD_UV                    -> AMPLITUDE_RANGE       (24)

  electrode pop (equation 25). A pop is an abrupt contact change: a ONE-sample
  step that is an OUTLIER against the block's own jump statistics,

      |x[n] - x[n-1]| > POP_JUMP_UV   and
      |x[n] - x[n-1]| > POP_ISOLATION_RATIO x median_jumps(block)
                                                     -> ELECTRODE_POP         (25)

  the ratio requirement separates a step from fast smooth interference: 250 uV
  of 50 Hz mains has per-sample jumps of ~314 uV (above the absolute limit),
  but its median jump is ~200 uV, so no jump stands out; a pop's 1500 uV step
  against a ~2 uV median does. Withheld for POP_HOLD_S after the last pop (the
  IIR ring must decay).
"""

from __future__ import annotations

import numpy as np

# --- gate thresholds (tuned on design seeds 8500-8509; see analyze.EngineConfig) ---
FLAT_STD_UV = 0.6                 # equation (21): disconnected electrode
RAIL_FRAC_MAX = 0.30              # equation (22): share of rail-pinned samples
RAIL_EDGE_FRAC = 0.98             # |x| >= 0.98 x full scale counts as pinned
DRIFT_PP_UV = 70.0                # equation (23): sub-0.5 Hz wander limit
AMP_MAX_STD_UV = 350.0            # equation (24): raw 1 s std limit
POP_JUMP_UV = 60.0                # equation (25): per-sample jump limit
POP_ISOLATION_RATIO = 6.0         # jump must exceed this x the block's median jump
POP_HOLD_S = 2.0                  # withhold this long after the last pop jump
BLINK_DETECT_UV = 65.0            # FP envelope level that marks a blink
BLINK_MAX_FRAC = 0.25             # contamination fraction that withholds


def blink_indicator(fp_env_uv: np.ndarray,
                    detect_uv: float = BLINK_DETECT_UV) -> np.ndarray:
    """Per-sample blink presence from the frontal (EOG) envelope."""
    fp_env_uv = np.asarray(fp_env_uv, dtype=float)
    if fp_env_uv.size == 0:
        raise ValueError("blink indicator needs a non-empty envelope")
    if detect_uv <= 0.0:
        raise ValueError("detect threshold must be positive")
    return np.abs(fp_env_uv) > detect_uv


def contamination_fraction(indicator: np.ndarray) -> float:
    """Equation (20): share of True in the blink-indicator window (0 when empty)."""
    indicator = np.asarray(indicator, dtype=bool)
    return float(np.mean(indicator)) if indicator.size else 0.0


def flat_channels(raw_ring_uv: np.ndarray,
                  flat_std_uv: float = FLAT_STD_UV) -> np.ndarray:
    """Equation (21): boolean per channel, True where the 1 s raw std is below
    the flat limit (a disconnected electrode)."""
    raw_ring_uv = np.asarray(raw_ring_uv, dtype=float)
    if raw_ring_uv.ndim != 2 or raw_ring_uv.shape[0] < 8:
        raise ValueError("flat check needs a (>=8 samples, channels) ring")
    if flat_std_uv <= 0.0:
        raise ValueError("flat std limit must be positive")
    return np.std(raw_ring_uv, axis=0) < flat_std_uv


def rail_fractions(raw_ring_uv: np.ndarray, full_scale_uv: float,
                   edge_frac: float = RAIL_EDGE_FRAC) -> np.ndarray:
    """Equation (22) shares: per-channel fraction of samples pinned at a rail."""
    raw_ring_uv = np.asarray(raw_ring_uv, dtype=float)
    if raw_ring_uv.ndim != 2 or raw_ring_uv.shape[0] < 8:
        raise ValueError("rail check needs a (>=8 samples, channels) ring")
    if full_scale_uv <= 0.0:
        raise ValueError("full scale must be positive")
    return np.mean(np.abs(raw_ring_uv) >= edge_frac * full_scale_uv, axis=0)


def saturated_channels(raw_ring_uv: np.ndarray, full_scale_uv: float,
                       rail_frac_max: float = RAIL_FRAC_MAX) -> np.ndarray:
    """Equation (22): boolean per channel, True above the rail-pinned share."""
    if not 0.0 < rail_frac_max < 1.0:
        raise ValueError("rail fraction limit must lie in (0, 1)")
    return rail_fractions(raw_ring_uv, full_scale_uv) > rail_frac_max


def drift_pp_uv(drift_lp_ring_uv: np.ndarray) -> np.ndarray:
    """Equation (23) values: per-channel peak-to-peak of the 0.5 Hz low-passed
    signal over the drift window (the impedance proxy)."""
    drift_lp_ring_uv = np.asarray(drift_lp_ring_uv, dtype=float)
    if drift_lp_ring_uv.ndim != 2 or drift_lp_ring_uv.shape[0] < 8:
        raise ValueError("drift check needs a (>=8 samples, channels) ring")
    return np.max(drift_lp_ring_uv, axis=0) - np.min(drift_lp_ring_uv, axis=0)


def drifting_channels(drift_lp_ring_uv: np.ndarray,
                      drift_pp_uv_limit: float = DRIFT_PP_UV) -> np.ndarray:
    """Equation (23): boolean per scoring channel above the drift limit."""
    if drift_pp_uv_limit <= 0.0:
        raise ValueError("drift limit must be positive")
    return drift_pp_uv(drift_lp_ring_uv) > drift_pp_uv_limit


def amplitude_std_uv(raw_ring_uv: np.ndarray) -> np.ndarray:
    """Equation (24) values: per-channel raw STD over the 1 s quality ring."""
    raw_ring_uv = np.asarray(raw_ring_uv, dtype=float)
    if raw_ring_uv.ndim != 2 or raw_ring_uv.shape[0] < 8:
        raise ValueError("amplitude check needs a (>=8 samples, channels) ring")
    return np.std(raw_ring_uv, axis=0)


def out_of_range_channels(raw_ring_uv: np.ndarray,
                          amp_max_std_uv: float = AMP_MAX_STD_UV) -> np.ndarray:
    """Equation (24): boolean per scoring channel above the raw std limit."""
    if amp_max_std_uv <= 0.0:
        raise ValueError("amplitude limit must be positive")
    return amplitude_std_uv(raw_ring_uv) > amp_max_std_uv


def pop_jump_uv(block_raw_uv: np.ndarray) -> np.ndarray:
    """Equation (25) values: per-channel largest |sample-to-sample jump| in the
    block (uV). The raw jump statistic - mains and real pops both score here;
    use pop_isolated for the verdict."""
    block_raw_uv = np.asarray(block_raw_uv, dtype=float)
    if block_raw_uv.ndim != 2 or block_raw_uv.shape[0] < 2:
        raise ValueError("pop check needs a (>=2 samples, channels) block")
    return np.max(np.abs(np.diff(block_raw_uv, axis=0)), axis=0)


def pop_isolated_jumps(block_raw_uv: np.ndarray, limit_uv: float = POP_JUMP_UV,
                       isolation_ratio: float = POP_ISOLATION_RATIO) -> np.ndarray:
    """Equation (25): boolean per channel, True when the block contains a jump
    above limit_uv that also exceeds isolation_ratio x the block's median jump
    (a one-sample step outlier, not a fast smooth sine whose jumps all share
    the same size)."""
    block_raw_uv = np.asarray(block_raw_uv, dtype=float)
    if block_raw_uv.ndim != 2 or block_raw_uv.shape[0] < 4:
        raise ValueError("pop check needs a (>=4 samples, channels) block")
    if limit_uv <= 0.0 or isolation_ratio <= 0.0:
        raise ValueError("pop limit and isolation ratio must be positive")
    diff = np.abs(np.diff(block_raw_uv, axis=0))
    median_jump = np.maximum(np.median(diff, axis=0), 1e-9)
    standout = (diff > limit_uv) & (diff > isolation_ratio * median_jump[None, :])
    return standout.any(axis=0)

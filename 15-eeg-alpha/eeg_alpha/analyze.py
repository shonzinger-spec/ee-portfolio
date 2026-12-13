"""The alpha-neurofeedback engine: streaming block processing, quality gating,
drowsiness watch, calibrated threshold and the alert verdict.

Pipeline per block of block_s seconds (all causal, equations continue from the
other modules):

  1. causal mains notches (filters equation 15 sections) on every channel; the
     notched stream feeds both band-passes.
  2. causal order-8 Butterworth 8-12 Hz band-pass (filters equations 12-13) per
     channel -> rolling RMS envelope (realtime equation 16); the per-channel
     alpha RMS values are fused with the posterior gains (physiology equation 2)
     into one decision variable (equation 30 here):

        alpha_env(t) = sum_c w_c x RMS_c(t),  w = scoring weights, sum w = 1    (30)

     O1/O2 dominate the fusion - the Berger topography is the signal, the
     frontal channels are the noise.
  3. theta watch: order-4 band-pass 4-7.5 Hz on the same stream, envelope
     averaged over the frontal-central four electrodes; DROWSY when

        theta_env > DROWSY_RATIO x alpha_env  for DROWSY_DWELL_S,              (25)

     released when the ratio falls below DROWSY_RELEASE_RATIO x DROWSY_RATIO.
     Drowsiness suppresses the alert - theta dominance is not relaxation, even
     where theta leakage into the 8-12 Hz band nudges the envelope.
  4. quality gates (quality.py equations 20-25) on raw/filtered rings: blink
     contamination, electrode off (flat), saturation, impedance-proxy drift,
     out-of-range amplitude, electrode pop. Any withholding gate sets its flag
     and unscores the hop; the dwell counters reset (realtime.update).
  5. mains detector (filters equation 15) on the raw ring every
     mains_check_interval_s: POWERLINE flags the recording, the verdict STAYS -
     the notches hold the passband clean, and hiding the interference from the
     operator would be the worse failure.
  6. verdict: the scored hops drive the dwell + hysteresis state machine
     (realtime equations 18-19) against the calibrated threshold. TOO_SHORT
     sessions (below min_session_s) are processed but never scored: a session
     too short for the dwell logic to demonstrate anything shows no verdict.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntFlag

import numpy as np

from . import filters, metrics, quality
from .physiology import (
    CHANNEL_LABELS, EOG_CHANNELS, SCORING_CHANNELS, State, scoring_weights,
)
from .realtime import AlertStateMachine, RollingRms
from .synth import FULL_SCALE_UV

# --- verdict thresholds (tuned on design seeds 8500-8509, never on cohorts) ---
BLOCK_S = 0.125                   # processing block = RMS hop = update cadence
RMS_WINDOW_S = 0.5                # equation (16) window (~5 alpha cycles)
SETTLE_S = 2.0                    # filter transient + window fill + margin
ENGAGE_DWELL_S = 1.0              # equation (18): above-threshold persistence
RELEASE_DWELL_S = 0.25            # equation (19): below-threshold persistence
HYSTERESIS_FRAC = 0.18            # thr_off = thr_on x (1 - this)
MIN_SCORING_CHANNELS = 5          # of 8; fewer -> LOW_CHANNELS, withheld
MIN_SESSION_S = 20.0              # below this: TOO_SHORT, no verdict at all
DROWSY_RATIO = 2.4                # equation (25): theta/alpha envelope ratio
DROWSY_RELEASE_RATIO = 0.8        # release when ratio < this x DROWSY_RATIO
DROWSY_DWELL_S = 3.0              # theta dominance must persist this long
MAINS_CHECK_INTERVAL_S = 1.0      # equation (15) cadence on the 4 s raw ring
MAINS_RATIO_THRESHOLD = 6.0


class Status(IntFlag):
    """Hop/session status flags (bitmask; several can be set at once)."""

    OK = 0
    POWERLINE = 1
    BLINK = 2
    CHANNEL_OFF = 4
    SATURATED = 8
    ELECTRODE_POP = 16
    IMPEDANCE_DRIFT = 32
    AMPLITUDE_RANGE = 64
    DROWSY = 128
    LOW_CHANNELS = 256
    TOO_SHORT = 512


# gates that unscore a hop (the verdict is withheld, never guessed)
WITHHOLD_MASK = (Status.BLINK | Status.SATURATED | Status.ELECTRODE_POP
                 | Status.IMPEDANCE_DRIFT | Status.AMPLITUDE_RANGE
                 | Status.LOW_CHANNELS | Status.TOO_SHORT)


@dataclass(frozen=True)
class EngineConfig:
    """Engine settings and gate thresholds; validated on construction."""

    fs_hz: float = 250.0
    block_s: float = BLOCK_S
    rms_window_s: float = RMS_WINDOW_S
    settle_s: float = SETTLE_S
    engage_dwell_s: float = ENGAGE_DWELL_S
    release_dwell_s: float = RELEASE_DWELL_S
    hysteresis_frac: float = HYSTERESIS_FRAC
    min_scoring_channels: int = MIN_SCORING_CHANNELS
    min_session_s: float = MIN_SESSION_S
    blink_detect_uv: float = quality.BLINK_DETECT_UV
    blink_gate_window_s: float = 2.0
    blink_max_frac: float = quality.BLINK_MAX_FRAC
    pop_jump_uv: float = quality.POP_JUMP_UV
    pop_hold_s: float = quality.POP_HOLD_S
    drift_pp_uv: float = quality.DRIFT_PP_UV
    drift_window_s: float = 5.0
    flat_std_uv: float = quality.FLAT_STD_UV
    rail_frac_max: float = quality.RAIL_FRAC_MAX
    amp_max_std_uv: float = quality.AMP_MAX_STD_UV
    quality_window_s: float = 1.0
    drowsy_ratio: float = DROWSY_RATIO
    drowsy_release_ratio: float = DROWSY_RELEASE_RATIO
    drowsy_dwell_s: float = DROWSY_DWELL_S
    mains_check_interval_s: float = MAINS_CHECK_INTERVAL_S
    mains_ratio_threshold: float = MAINS_RATIO_THRESHOLD

    def __post_init__(self):
        if not 125.0 <= self.fs_hz <= 1000.0:
            raise ValueError("sample rate outside 125-1000 Hz")
        if not 0.02 <= self.block_s <= 1.0:
            raise ValueError("block_s outside 0.02-1.0 s")
        if not self.block_s <= self.rms_window_s <= 5.0:
            raise ValueError("rms_window_s must lie in [block_s, 5.0]")
        if self.settle_s < self.rms_window_s:
            raise ValueError("settle_s must cover at least the RMS window")
        if self.engage_dwell_s < 0.0 or self.release_dwell_s < 0.0:
            raise ValueError("dwell times must be >= 0")
        if not 0.0 <= self.hysteresis_frac < 1.0:
            raise ValueError("hysteresis_frac outside [0, 1)")
        if not 1 <= self.min_scoring_channels <= len(SCORING_CHANNELS):
            raise ValueError("min_scoring_channels outside 1..8")
        if self.min_session_s <= 0.0:
            raise ValueError("min_session_s must be positive")
        if self.blink_detect_uv <= 0.0 or self.blink_max_frac <= 0.0:
            raise ValueError("blink thresholds must be positive")
        if self.pop_jump_uv <= 0.0 or self.pop_hold_s < 0.0:
            raise ValueError("pop thresholds must be positive")
        if self.drift_pp_uv <= 0.0 or self.drift_window_s <= 0.0:
            raise ValueError("drift thresholds must be positive")
        if self.flat_std_uv <= 0.0 or self.amp_max_std_uv <= 0.0:
            raise ValueError("channel-quality thresholds must be positive")
        if not 0.0 < self.rail_frac_max < 1.0:
            raise ValueError("rail_frac_max outside (0, 1)")
        if not 0.0 < self.drowsy_release_ratio < self.drowsy_ratio:
            raise ValueError("drowsy release ratio must lie in (0, drowsy_ratio)")
        if self.drowsy_dwell_s < 0.0:
            raise ValueError("drowsy dwell must be >= 0")
        if self.mains_check_interval_s <= 0.0 or self.mains_ratio_threshold <= 0.0:
            raise ValueError("mains detector settings must be positive")

    @property
    def threshold_off_factor(self) -> float:
        """thr_off = thr_on x this (equation 19)."""
        return 1.0 - self.hysteresis_frac

    @property
    def block_samples(self) -> int:
        """Samples per processing block (= RMS hop)."""
        return max(int(round(self.block_s * self.fs_hz)), 2)


@dataclass(frozen=True)
class HopRecord:
    """One update step of the engine (one block)."""

    time_s: float
    alpha_env_uv: float
    theta_env_uv: float
    scored: bool
    status: Status
    alert: bool
    blink_frac: float
    usable_channels: int


@dataclass(frozen=True)
class SessionResult:
    """The engine's output stream for one session plus the derived summary."""

    hop_times_s: np.ndarray
    alpha_env_uv: np.ndarray
    theta_env_uv: np.ndarray
    thr_on_uv: float
    thr_off_uv: float
    scored: np.ndarray
    status_codes: np.ndarray
    alert: np.ndarray
    blink_frac: np.ndarray
    usable_channels: np.ndarray
    true_state_hops: np.ndarray
    session_status: Status
    threshold_uv: float
    duration_s: float
    n_switches: int
    engage_times_s: tuple[float, ...]
    block_spans_s: tuple[tuple[float, float], ...]

    @property
    def withheld_frac(self) -> float:
        """Equation (28)."""
        return float(1.0 - np.mean(self.scored)) if self.scored.size else float("nan")

    def detection(self) -> tuple[float, int, int]:
        """Equation (26) on this session."""
        from . import metrics
        return metrics.detection_rate(self.alert, self.scored, self.true_state_hops)

    def false_alarm(self) -> tuple[float, int, int]:
        """Equation (27) on this session."""
        from . import metrics
        return metrics.false_alarm_rate(self.alert, self.scored, self.true_state_hops)

    def status_counts(self) -> dict[str, int]:
        """How many hops carried each non-OK flag."""
        counts = {}
        for flag in Status:
            if flag is Status.OK:
                continue
            n = int(np.sum((self.status_codes & int(flag)) != 0))
            if n:
                counts[flag.name] = n
        return counts


class AlphaEngine:
    """Stateful causal engine: process_block() steps one block of raw uV.

    The engine owns the SOS states of the notch/alpha/theta/EOG/drift chains and
    every ring buffer; nothing but the current block and the carried state
    enters the arithmetic (the real-time contract, pinned by check S02).
    """

    def __init__(self, config: EngineConfig, threshold_uv: float):
        if threshold_uv <= 0.0:
            raise ValueError("threshold must be positive")
        self.config = config
        self.threshold_uv = float(threshold_uv)
        self.thr_off_uv = float(threshold_uv * config.threshold_off_factor)
        fs = config.fs_hz
        self._fs = fs
        self._block_samples = config.block_samples
        self._full_scale_uv = FULL_SCALE_UV
        self._sos_notch = filters.design_notch_sos(fs)
        self._sos_alpha = filters.design_alpha_sos(fs)
        self._sos_theta = filters.design_theta_sos(fs)
        self._sos_blink = filters.design_blink_lp_sos(fs)
        self._sos_drift = filters.design_drift_lp_sos(fs)
        self.tau_filter_s = float(filters.group_delay_s(
            self._sos_alpha, np.array([np.sqrt(np.prod(filters.ALPHA_BAND_HZ))]),
            fs)[0])
        self._scoring_idx = [CHANNEL_LABELS.index(c) for c in SCORING_CHANNELS]
        self._eog_idx = [CHANNEL_LABELS.index(c) for c in EOG_CHANNELS]
        self._frontal_theta_idx = [CHANNEL_LABELS.index(c)
                                   for c in ("F3", "F4", "C3", "C4")]
        self._weights = scoring_weights()
        self._alpha_ring = RollingRms(len(CHANNEL_LABELS),
                                      max(int(round(config.rms_window_s * fs)), 4))
        self._theta_ring = RollingRms(len(CHANNEL_LABELS),
                                      max(int(round(config.rms_window_s * fs)), 4))
        blink_win = max(int(round(config.blink_gate_window_s * fs)), 4)
        self._blink_ring = np.zeros((blink_win, len(EOG_CHANNELS)))
        self._blink_filled = 0
        drift_win = max(int(round(config.drift_window_s * fs)), 8)
        self._drift_ring = np.zeros((drift_win, len(self._scoring_idx)))
        self._drift_filled = 0
        qual_win = max(int(round(config.quality_window_s * fs)), 8)
        self._raw_ring = np.zeros((qual_win, len(CHANNEL_LABELS)))
        self._raw_filled = 0
        mains_win = max(int(round(filters.MAINS_WINDOW_S * fs)), 8)
        self._mains_ring = np.zeros((mains_win, len(self._scoring_idx)))
        self._mains_filled = 0
        # SOS states: (n_sections, 2 states, n_channels) for axis=0 streams
        self._notch_zi = np.zeros((self._sos_notch.shape[0], 2, len(CHANNEL_LABELS)))
        self._alpha_zi = np.zeros((self._sos_alpha.shape[0], 2, len(CHANNEL_LABELS)))
        self._theta_zi = np.zeros((self._sos_theta.shape[0], 2, len(CHANNEL_LABELS)))
        self._blink_zi = np.zeros((self._sos_blink.shape[0], 2, len(EOG_CHANNELS)))
        self._drift_zi = np.zeros((self._sos_drift.shape[0], 2,
                                   len(self._scoring_idx)))
        self._samples_seen = 0
        self._pop_until_s = -1.0
        self._mains_next_check_s = 0.0
        self._powerline_latched = False
        self._drowsy_latched = False
        self._drowsy_run = 0
        self._flat_cache = np.zeros(len(CHANNEL_LABELS), dtype=bool)
        self._rail_cache = np.zeros(len(CHANNEL_LABELS), dtype=bool)
        self.state_machine = AlertStateMachine(
            config.engage_dwell_s, config.release_dwell_s, config.block_s)

    # ------------------------------------------------------------------ core
    def process_block(self, block_uv: np.ndarray) -> HopRecord:
        """Advance one block (n_samples, n_channels) of raw uV; one hop out."""
        block_uv = np.asarray(block_uv, dtype=float)
        if block_uv.ndim != 2 or block_uv.shape[1] != len(CHANNEL_LABELS):
            raise ValueError("block must be (n_samples, 10 channels)")
        cfg = self.config
        t_end = (self._samples_seen + block_uv.shape[0]) / self._fs

        # causal chain: notches -> alpha/theta band-passes (equations 12-13)
        notched, self._notch_zi = filters.apply_causal(
            self._sos_notch, block_uv, self._notch_zi)
        alpha_f, self._alpha_zi = filters.apply_causal(
            self._sos_alpha, notched, self._alpha_zi)
        theta_f, self._theta_zi = filters.apply_causal(
            self._sos_theta, notched, self._theta_zi)
        self._alpha_ring.push(alpha_f)
        self._theta_ring.push(theta_f)

        # EOG envelope (FP pair) and impedance-drift look (scoring channels)
        blink_lp, self._blink_zi = filters.apply_causal(
            self._sos_blink, block_uv[:, self._eog_idx], self._blink_zi)
        self._blink_ring = np.roll(self._blink_ring, -block_uv.shape[0], axis=0)
        self._blink_ring[-block_uv.shape[0]:] = blink_lp
        self._blink_filled = min(self._blink_filled + block_uv.shape[0],
                                 self._blink_ring.shape[0])
        drift_lp, self._drift_zi = filters.apply_causal(
            self._sos_drift, block_uv[:, self._scoring_idx], self._drift_zi)
        self._drift_ring = np.roll(self._drift_ring, -block_uv.shape[0], axis=0)
        self._drift_ring[-block_uv.shape[0]:] = drift_lp
        self._drift_filled = min(self._drift_filled + block_uv.shape[0],
                                 self._drift_ring.shape[0])

        # raw rings for the quality gates and the mains detector
        self._raw_ring = np.roll(self._raw_ring, -block_uv.shape[0], axis=0)
        self._raw_ring[-block_uv.shape[0]:] = block_uv
        self._raw_filled = min(self._raw_filled + block_uv.shape[0],
                               self._raw_ring.shape[0])
        self._mains_ring = np.roll(self._mains_ring, -block_uv.shape[0], axis=0)
        self._mains_ring[-block_uv.shape[0]:] = block_uv[:, self._scoring_idx]
        self._mains_filled = min(self._mains_filled + block_uv.shape[0],
                                 self._mains_ring.shape[0])
        self._samples_seen += block_uv.shape[0]

        status = Status.OK
        # electrode pop (equation 25): isolated one-sample step, withhold pop_hold_s
        if bool(np.any(quality.pop_isolated_jumps(block_uv, cfg.pop_jump_uv))):
            self._pop_until_s = t_end + cfg.pop_hold_s
        if t_end <= self._pop_until_s:
            status |= Status.ELECTRODE_POP

        # flat / rail / amplitude gates on the 1 s raw ring (equations 21-22, 24)
        if self._raw_filled >= self._raw_ring.shape[0]:
            self._flat_cache = quality.flat_channels(self._raw_ring, cfg.flat_std_uv)
            self._rail_cache = quality.saturated_channels(
                self._raw_ring, self._full_scale_uv, cfg.rail_frac_max)
            if bool(np.any(self._rail_cache)):
                status |= Status.SATURATED
            scoring_flat = self._flat_cache[self._scoring_idx]
            scoring_rail = self._rail_cache[self._scoring_idx]
            if bool(np.any(scoring_flat)):
                status |= Status.CHANNEL_OFF
            if bool(np.any(quality.out_of_range_channels(
                    self._raw_ring[:, self._scoring_idx], cfg.amp_max_std_uv))):
                status |= Status.AMPLITUDE_RANGE
            usable = int(np.sum(~(scoring_flat | scoring_rail)))
        else:
            usable = len(SCORING_CHANNELS)
        if usable < cfg.min_scoring_channels:
            status |= Status.LOW_CHANNELS

        # impedance-proxy drift (equation 23)
        if self._drift_filled >= self._drift_ring.shape[0] and bool(
                np.any(quality.drifting_channels(self._drift_ring, cfg.drift_pp_uv))):
            status |= Status.IMPEDANCE_DRIFT

        # blink contamination (equation 20)
        blink_frac = quality.contamination_fraction(
            quality.blink_indicator(
                np.max(np.abs(self._blink_ring[:self._blink_filled]), axis=1),
                cfg.blink_detect_uv))
        if blink_frac > cfg.blink_max_frac:
            status |= Status.BLINK

        # mains detector (filters equation 15), verdict kept
        if t_end >= self._mains_next_check_s and self._mains_filled >= \
                self._mains_ring.shape[0]:
            ratio = max(
                filters.mains_line_ratio(self._mains_ring[:, c], self._fs)
                for c in range(self._mains_ring.shape[1]))
            self._powerline_latched = ratio > cfg.mains_ratio_threshold
            self._mains_next_check_s = t_end + cfg.mains_check_interval_s
        if self._powerline_latched:
            status |= Status.POWERLINE

        # envelopes (equations 16, 30) and the drowsiness watch (equation 25)
        alpha_rms = self._alpha_ring.value()
        theta_rms = self._theta_ring.value()
        alpha_env = float(np.dot(self._weights, alpha_rms[self._scoring_idx]))
        theta_env = float(np.mean(theta_rms[self._frontal_theta_idx]))
        if theta_env > cfg.drowsy_ratio * alpha_env:
            self._drowsy_run += 1
            if self._drowsy_run * cfg.block_s >= cfg.drowsy_dwell_s:
                self._drowsy_latched = True
        elif theta_env < cfg.drowsy_release_ratio * cfg.drowsy_ratio * alpha_env:
            self._drowsy_run = 0
            self._drowsy_latched = False
        if self._drowsy_latched:
            status |= Status.DROWSY

        # settle + verdict
        settled = t_end >= cfg.settle_s
        ring_full = self._alpha_ring.filled_samples >= self._alpha_ring.window_size
        scored = bool(settled and ring_full and not (status & WITHHOLD_MASK))
        alert = self.state_machine.update(alpha_env, self.threshold_uv,
                                          self.thr_off_uv, scored)
        return HopRecord(time_s=t_end, alpha_env_uv=alpha_env,
                         theta_env_uv=theta_env, scored=scored, status=status,
                         alert=bool(alert and scored), blink_frac=blink_frac,
                         usable_channels=usable)


def analyze_session(recording, engine_config: EngineConfig,
                    threshold_uv: float) -> SessionResult:
    """Stream one recording through the engine and assemble the SessionResult.

    Sessions shorter than min_session_s are processed (the real-time engine
    cannot know the future) but never scored: their every hop is unscored with
    the TOO_SHORT flag - a session that cannot demonstrate the dwell logic
    shows no verdict.
    """
    cfg = engine_config
    engine = AlphaEngine(cfg, threshold_uv)
    n = recording.n_samples
    block = cfg.block_samples
    hops: list[HopRecord] = []
    spans: list[tuple[float, float]] = []
    for start in range(0, n, block):
        stop = min(start + block, n)
        hops.append(engine.process_block(recording.data_uv[start:stop]))
        spans.append((start / recording.fs_hz, stop / recording.fs_hz))
    times = np.array([h.time_s for h in hops])
    alpha_env = np.array([h.alpha_env_uv for h in hops])
    theta_env = np.array([h.theta_env_uv for h in hops])
    scored = np.array([h.scored for h in hops])
    status_codes = np.array([int(h.status) for h in hops], dtype=np.uint16)
    alert = np.array([h.alert for h in hops], dtype=bool)
    blink_frac = np.array([h.blink_frac for h in hops])
    usable = np.array([h.usable_channels for h in hops], dtype=int)
    hop_center = np.clip((times * recording.fs_hz).astype(int) - 1, 0,
                         recording.true_state.size - 1)
    true_state_hops = recording.true_state[hop_center]
    session_status = Status(int(np.bitwise_or.reduce(status_codes))) if len(hops) \
        else Status.OK
    too_short = recording.duration_s < cfg.min_session_s
    if too_short:
        scored[:] = False
        alert[:] = False
        status_codes |= int(Status.TOO_SHORT)
        session_status |= Status.TOO_SHORT
    return SessionResult(
        hop_times_s=times, alpha_env_uv=alpha_env, theta_env_uv=theta_env,
        thr_on_uv=float(threshold_uv), thr_off_uv=float(engine.thr_off_uv),
        scored=scored, status_codes=status_codes, alert=alert,
        blink_frac=blink_frac, usable_channels=usable,
        true_state_hops=true_state_hops, session_status=session_status,
        threshold_uv=float(threshold_uv), duration_s=recording.duration_s,
        n_switches=engine.state_machine.switch_count,
        engage_times_s=tuple(engine.state_machine.engage_times_s),
        block_spans_s=tuple(spans))


@dataclass(frozen=True)
class ThresholdCalibration:
    """Calibrated alert threshold from one cohort of labelled sessions.

    The threshold maximises Youden's J = TPR - FPR (equation 31) over candidate
    cut points taken from the pooled STEADY-STATE scored envelope values: hops
    within transition_guard_s of a state change are excluded from the FIT,
    because their envelope is still carrying the previous state through the
    filter - that latency is a documented, measured cost (the engage/release
    lags of equations 17 and 26-27), not distribution data. Two design
    constraints bound the optimum: the threshold must clear the cohort's
    steady eyes-open 99.9th percentile by margin_uv (the eyes-open state must
    not be able to drive the alert) and the steady false-alarm rate must stay
    at or below max_fpr. Ties resolve to the HIGHER threshold. The reported
    detection and false-alarm rates (equations 26-27) count EVERY scored hop,
    transitions included - the calibration never sees the metric's leniency.
    """

    threshold_uv: float
    youden_j: float
    tpr: float
    fpr: float
    relax_median_uv: float
    open_median_uv: float
    d_prime: float
    n_relax_hops: int
    n_open_hops: int
    n_sessions: int

    @classmethod
    def fit(cls, pairs: list[tuple[object, SessionResult]],
            transition_guard_s: float = 2.5,
            max_fpr: float = 0.02,
            margin_uv: float = 0.3) -> "ThresholdCalibration":
        relax_vals: list[np.ndarray] = []
        open_vals: list[np.ndarray] = []
        for _recording, result in pairs:
            steady = steady_state_mask(result, transition_guard_s)
            relax_vals.append(result.alpha_env_uv[
                metrics_scored_state(result, State.RELAX) & steady])
            open_vals.append(result.alpha_env_uv[
                metrics_scored_state(result, State.EYES_OPEN) & steady])
        relax = np.concatenate(relax_vals) if relax_vals else np.empty(0)
        open_p = np.concatenate(open_vals) if open_vals else np.empty(0)
        if relax.size < 50 or open_p.size < 50:
            raise ValueError("calibration needs >= 50 steady scored hops per state")
        floor = float(np.quantile(open_p, 0.999)) + margin_uv
        candidates = np.unique(np.quantile(np.concatenate([relax, open_p]),
                                           np.linspace(0.30, 0.98, 90)))
        best = (float("-inf"), float(candidates[-1]), 0.0, 1.0)
        for thr in candidates:
            if thr < floor:
                continue
            tpr = float(np.mean(relax > thr))
            fpr = float(np.mean(open_p > thr))
            if fpr > max_fpr:
                continue
            j = tpr - fpr
            if j >= best[0]:
                best = (j, float(thr), tpr, fpr)
        j, thr, tpr, fpr = best
        pooled_sd = float(np.sqrt((np.var(relax) + np.var(open_p)) / 2.0))
        d = (float(np.mean(relax)) - float(np.mean(open_p))) / pooled_sd \
            if pooled_sd > 0 else float("nan")
        return cls(threshold_uv=thr, youden_j=j, tpr=tpr, fpr=fpr,
                   relax_median_uv=float(np.median(relax)),
                   open_median_uv=float(np.median(open_p)), d_prime=d,
                   n_relax_hops=int(relax.size), n_open_hops=int(open_p.size),
                   n_sessions=len(pairs))


def steady_state_mask(result: SessionResult, guard_s: float) -> np.ndarray:
    """Hops at least guard_s after any state transition (and the session start,
    which the settle period already unscores)."""
    state = result.true_state_hops
    if state.size < 2 or result.hop_times_s.size != state.size:
        return np.zeros(state.size, dtype=bool)
    hop_s = float(np.median(np.diff(result.hop_times_s)))
    guard_hops = max(int(np.ceil(guard_s / hop_s)), 1)
    changed = np.flatnonzero(state[1:] != state[:-1]) + 1
    keep = np.ones(state.size, dtype=bool)
    for idx in changed:
        keep[idx:idx + guard_hops] = False
    return keep


def metrics_scored_state(result: SessionResult, state: State) -> np.ndarray:
    """Scored hops whose ground truth equals `state` (metrics module helper)."""
    from . import metrics
    return metrics.scored_state_mask(result.scored, result.true_state_hops, state)

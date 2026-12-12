"""Synthetic subject physiology: arterial pressure waveform and the arterial compliance model.

Arterial pressure waveform (per beat k, u = (t - t_k) / RR_k in [0, 1)):

    p_art(t) = DBP_k + (SBP_k - DBP_k) * s(u)                                     (1)

with a systolic upstroke over the first SHAPE_RISE_FRAC of the beat and an exponential
diastolic decay renormalised so the beat ends at DBP (pressure is continuous across beats):

    s(u) = u / SHAPE_RISE_FRAC                                        for u < SHAPE_RISE_FRAC
    s(u) = (exp(-(u - SHAPE_RISE_FRAC) / TAU_SHAPE) - S_END) / (1 - S_END)   otherwise      (2)

where S_END = exp(-(1 - SHAPE_RISE_FRAC) / TAU_SHAPE) makes s(1) = 0.

Beat-to-beat variation: RR intervals carry respiratory sinus arrhythmia and a small random
jitter, and the beat extremes ride a respiration wave,

    RR_k   = (60 / HR) * (1 + RSA_FRAC * sin(2 pi f_resp t_k - pi/2)) * (1 + eps_k),  eps_k ~ N(0, HRV_FRAC)
    SBP_k  = SBP + RESP_SBP_AMP * sin(2 pi f_resp t_k)                                        (3)
    DBP_k  = DBP + RESP_DBP_AMP * sin(2 pi f_resp t_k - RESP_DBP_PHASE)

Mean arterial pressure uses the standard field estimate

    MAP = DBP + (SBP - DBP) / 3                                                       (4)

Arterial compliance model. The artery under the cuff is loaded by the transmural pressure
P_tm = P_art - (P_cuff - c0), where c0 is the arm-tissue pre-tension offset (the tissue
transmits the cuff pressure with a small subject-dependent offset). The normalised arterial
volume V in [0, 1] is an asymmetric logistic (the vessel collapses steeply below zero
transmural pressure and opens gradually above it) plus a slow small-vessel recruitment term
that keeps a pulsatile coupling alive deep into the deflation, which is what makes real
oscillometric envelopes decay slowly on the low-pressure side:

              | 1 / (1 + exp(-K_COLLAPSE * P_tm))    P_tm < 0
    sigma(P) = | 1 / (1 + exp(-K_OPEN     * P_tm))    P_tm >= 0                        (5)
    V(P_tm)  = (1 - W_RECRUIT) * sigma(P_tm) + W_RECRUIT * R(P_tm)                     (6)
    R(P_tm)  = 1 - exp(-P_tm / RECRUIT_SCALE_MMHG)                     P_tm > 0, else 0

One heartbeat displaces a small blood volume into the arm. With the cuff at pressure P_cuff
the pulsatile volume swing (quasi-static: the cuff pressure barely moves within one beat) is

    dV(P_cuff) = V(SBP_k - P_cuff + c0) - V(DBP_k - P_cuff + c0)                       (7)

scaled by the subject's PULSE_VOLUME_ML. dV(P_cuff) is the oscillometric envelope before
scaling: it is bell shaped, vanishes when the cuff is far above SBP (artery collapsed) or far
below DBP (vessels fully open and saturated), and peaks within a few mmHg of MAP - the
property the oscillometric method is built on. Its peak is centred by fitting a MAP offset on
a tuning cohort (see analyze.fit_characteristic_ratios).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# --- pulse shape (equations 1-2) ---
SHAPE_RISE_FRAC = 0.12          # systolic upstroke takes this fraction of the RR interval
SHAPE_TAU = 0.58                # diastolic decay time constant, fraction of RR
SHAPE_END = float(np.exp(-(1.0 - SHAPE_RISE_FRAC) / SHAPE_TAU))  # s(1) before renormalising, 0.223

# --- respiration and heart-rate variation defaults (subject sampling ranges) ---
HRV_FRAC_DEFAULT = 0.06         # 1-sigma RR jitter as a fraction of the mean RR interval
RSA_FRAC_RANGE = (0.03, 0.07)   # respiratory sinus arrhythmia depth, fraction of RR
RESP_RATE_HZ_RANGE = (0.20, 0.33)
RESP_SBP_AMP_RANGE = (1.5, 3.5)     # mmHg
RESP_DBP_AMP_RANGE = (1.0, 2.5)     # mmHg
RESP_DBP_PHASE = 0.6            # rad, DBP wave lags the SBP wave

# --- arterial compliance defaults (equations 5-6) ---
K_COLLAPSE_DEFAULT = 0.18       # 1/mmHg, steep collapse side (P_tm < 0)
K_OPEN_DEFAULT = 0.065          # 1/mmHg, soft open side (P_tm >= 0)
W_RECRUIT_DEFAULT = 0.50        # weight of the small-vessel recruitment term
RECRUIT_SCALE_MMHG = 170.0      # recruitment range; keeps the low-cuff tail fat

# --- subject parameter spreads (log-normal sigma for the compliance shape, mmHg for offsets) ---
K_SHAPE_SPREAD = 0.12
RECRUIT_WEIGHT_SD = 0.12
TISSUE_OFFSET_SD_MMHG = 6.0     # c0 spread: dominates subject-to-subject error, like cuff fit
PULSE_VOLUME_RANGE_ML = (5.0, 9.0)   # pulsatile volume the compressed arm segment displaces
                                     # per beat (forearm plethysmography order of magnitude)
PULSE_VOLUME_LOG_SPREAD = 0.15
PP_MEAN_MMHG, PP_SD_MMHG = 42.0, 8.0
PP_CLIP_MMHG = (28.0, 75.0)
SBP_RANGE_MMHG = (95.0, 175.0)

# --- arrhythmia pattern (ectopy every third beat) ---
ECTOPIC_EVERY = 3
ECTOPIC_RR_FRAC = 0.62          # premature beat: RR shortened to this fraction
PAUSE_RR_FRAC = 1.38            # following compensatory pause
ECTOPIC_VOLUME_FRAC = 0.45      # ectopic beats pulse with less volume


@dataclass(frozen=True)
class Subject:
    """One synthetic subject: haemodynamics, arterial compliance shape and arm coupling."""

    sbp_mmhg: float
    dbp_mmhg: float
    hr_bpm: float
    hrv_frac: float = HRV_FRAC_DEFAULT
    resp_rate_hz: float = 0.25
    rsa_frac: float = 0.05
    resp_sbp_amp_mmhg: float = 2.5
    resp_dbp_amp_mmhg: float = 1.8
    pulse_volume_ml: float = 1.7
    k_collapse_per_mmhg: float = K_COLLAPSE_DEFAULT
    k_open_per_mmhg: float = K_OPEN_DEFAULT
    recruit_weight: float = W_RECRUIT_DEFAULT
    recruit_scale_mmhg: float = RECRUIT_SCALE_MMHG
    tissue_offset_mmhg: float = 0.0        # c0, arm-tissue pre-tension
    arrhythmia: bool = False

    def __post_init__(self):
        validate_subject(self)

    @property
    def map_mmhg(self) -> float:
        """Mean arterial pressure, equation (4)."""
        return self.dbp_mmhg + (self.sbp_mmhg - self.dbp_mmhg) / 3.0

    @property
    def pulse_pressure_mmhg(self) -> float:
        return self.sbp_mmhg - self.dbp_mmhg


def validate_subject(subject: Subject) -> None:
    """Reject physiologically impossible subject parameters with ValueError."""
    if subject.sbp_mmhg <= 0 or subject.dbp_mmhg <= 0:
        raise ValueError("pressures must be positive")
    if subject.dbp_mmhg >= subject.sbp_mmhg:
        raise ValueError("diastolic must be below systolic pressure")
    if subject.sbp_mmhg - subject.dbp_mmhg < 10.0:
        raise ValueError("pulse pressure below 10 mmHg")
    if not 20.0 <= subject.hr_bpm <= 250.0:
        raise ValueError("heart rate outside 20-250 bpm")
    if not 0.0 <= subject.hrv_frac <= 0.5:
        raise ValueError("heart-rate variability fraction outside 0-0.5")
    if not 0.05 <= subject.resp_rate_hz <= 1.0:
        raise ValueError("respiration rate outside 0.05-1.0 Hz")
    if not 0.0 <= subject.rsa_frac <= 0.3:
        raise ValueError("respiratory sinus arrhythmia fraction outside 0-0.3")
    if subject.pulse_volume_ml <= 0:
        raise ValueError("pulse volume must be positive")
    if subject.k_collapse_per_mmhg <= 0 or subject.k_open_per_mmhg <= 0:
        raise ValueError("compliance slopes must be positive")
    if not 0.0 <= subject.recruit_weight < 1.0:
        raise ValueError("recruitment weight outside 0-1")
    if subject.recruit_scale_mmhg <= 0:
        raise ValueError("recruitment scale must be positive")
    if subject.arrhythmia and subject.hr_bpm < 40.0:
        raise ValueError("ectopic pattern needs a base rate of at least 40 bpm")


def sample_subject(rng: np.random.Generator, sbp_mmhg: float | None = None,
                   dbp_mmhg: float | None = None, arrhythmia: bool = False,
                   pulse_volume_scale: float = 1.0) -> Subject:
    """Draw one subject from the population model (or place SBP/DBP explicitly for edge cases)."""
    if sbp_mmhg is None:
        sbp_mmhg = float(rng.uniform(*SBP_RANGE_MMHG))
    if dbp_mmhg is None:
        pp = float(np.clip(rng.normal(PP_MEAN_MMHG, PP_SD_MMHG), *PP_CLIP_MMHG))
        dbp_mmhg = sbp_mmhg - pp
    subject = Subject(
        sbp_mmhg=float(sbp_mmhg),
        dbp_mmhg=float(dbp_mmhg),
        hr_bpm=float(rng.uniform(55.0, 95.0)),
        hrv_frac=HRV_FRAC_DEFAULT * float(rng.uniform(0.7, 1.3)),
        resp_rate_hz=float(rng.uniform(*RESP_RATE_HZ_RANGE)),
        rsa_frac=float(rng.uniform(*RSA_FRAC_RANGE)),
        resp_sbp_amp_mmhg=float(rng.uniform(*RESP_SBP_AMP_RANGE)),
        resp_dbp_amp_mmhg=float(rng.uniform(*RESP_DBP_AMP_RANGE)),
        pulse_volume_ml=float(np.clip(rng.uniform(*PULSE_VOLUME_RANGE_ML)
                                      * float(np.exp(rng.normal(0.0, PULSE_VOLUME_LOG_SPREAD)))
                                      * pulse_volume_scale, 0.05, None)),
        k_collapse_per_mmhg=float(np.exp(rng.normal(np.log(K_COLLAPSE_DEFAULT), K_SHAPE_SPREAD))),
        k_open_per_mmhg=float(np.exp(rng.normal(np.log(K_OPEN_DEFAULT), K_SHAPE_SPREAD))),
        recruit_weight=float(np.clip(rng.normal(W_RECRUIT_DEFAULT, RECRUIT_WEIGHT_SD), 0.15, 0.85)),
        recruit_scale_mmhg=float(np.exp(rng.normal(np.log(RECRUIT_SCALE_MMHG), 0.25))),
        tissue_offset_mmhg=float(rng.normal(0.0, TISSUE_OFFSET_SD_MMHG)),
        arrhythmia=arrhythmia,
    )
    return subject


def arterial_volume_norm(p_tm, subject: Subject):
    """Normalised arterial volume V(P_tm) in [0, 1], equations (5)-(6)."""
    p_tm = np.asarray(p_tm, dtype=float)
    collapse = 1.0 / (1.0 + np.exp(np.clip(-subject.k_collapse_per_mmhg * p_tm, -700.0, 700.0)))
    opened = 1.0 / (1.0 + np.exp(np.clip(-subject.k_open_per_mmhg * p_tm, -700.0, 700.0)))
    main = np.where(p_tm < 0.0, collapse, opened)
    recruit = subject.recruit_weight * np.where(
        p_tm > 0.0, 1.0 - np.exp(-np.clip(p_tm, 0.0, None) / subject.recruit_scale_mmhg), 0.0)
    return (1.0 - subject.recruit_weight) * main + recruit


def beat_volume_norm(p_cuff_mmhg: float, sbp_k_mmhg: float, dbp_k_mmhg: float,
                     subject: Subject) -> float:
    """Normalised pulsatile volume swing for one beat at cuff pressure P_cuff, equation (7).

    The artery sees the cuff pressure plus the tissue pre-tension: P_tm = P_art - (P_cuff - c0).
    """
    offset = p_cuff_mmhg - subject.tissue_offset_mmhg
    return float(arterial_volume_norm(sbp_k_mmhg - offset, subject)
                 - arterial_volume_norm(dbp_k_mmhg - offset, subject))


def pulse_shape(u):
    """Normalised arterial pulse shape s(u), equations (1)-(2): 0 at beat start, 1 at peak, 0 at end."""
    u = np.asarray(u, dtype=float)
    rise = np.clip(u / SHAPE_RISE_FRAC, 0.0, 1.0)
    decay = (np.exp(-np.clip(u - SHAPE_RISE_FRAC, 0.0, None) / SHAPE_TAU) - SHAPE_END) / (1.0 - SHAPE_END)
    return np.where(u < SHAPE_RISE_FRAC, rise, decay)


@dataclass(frozen=True)
class BeatSchedule:
    """Per-beat timing and extremes for one simulated run (arrays, beat k spans [start_k, start_k + rr_k))."""

    beat_start_s: np.ndarray        # (n,) beat start times, beat 0 at t = 0
    rr_s: np.ndarray                # (n,) beat intervals
    sbp_mmhg: np.ndarray            # (n,) beat systolic extremes (respiration included)
    dbp_mmhg: np.ndarray            # (n,) beat diastolic extremes
    volume_ml: np.ndarray           # (n,) pulse volume scaling per beat (ectopics pulse less)

    def index_at(self, t_s) -> np.ndarray:
        """Index of the beat active at time t (last beat with start <= t; -1 before the first)."""
        return np.searchsorted(self.beat_start_s, t_s, side="right") - 1

    def phase_at(self, t_s):
        """Beat index and phase u = (t - start) / RR of the beat active at time t (-1, 0.0 if none)."""
        k = int(self.index_at(np.asarray(t_s)))
        if k < 0:
            return -1, 0.0
        u = (float(t_s) - float(self.beat_start_s[k])) / float(self.rr_s[k])
        return k, float(np.clip(u, 0.0, 1.0))


def build_beat_schedule(subject: Subject, duration_s: float, rng: np.random.Generator) -> BeatSchedule:
    """Beat train with respiratory sinus arrhythmia, RR jitter and (optionally) ventricular ectopy."""
    mean_rr = 60.0 / subject.hr_bpm
    n_beats = int(np.ceil(duration_s / (mean_rr * (1.0 - subject.rsa_frac - subject.hrv_frac * 3)))) + 4
    rr = np.empty(n_beats)
    sbp = np.empty(n_beats)
    dbp = np.empty(n_beats)
    volume = np.full(n_beats, 1.0)
    t = 0.0
    ectopic_next = False
    for k in range(n_beats):
        resp_phase = 2.0 * np.pi * subject.resp_rate_hz * t
        rr[k] = (mean_rr * (1.0 + subject.rsa_frac * np.sin(resp_phase - np.pi / 2.0))
                 * (1.0 + rng.normal(0.0, subject.hrv_frac)))
        sbp[k] = subject.sbp_mmhg + subject.resp_sbp_amp_mmhg * np.sin(resp_phase)
        dbp[k] = subject.dbp_mmhg + subject.resp_dbp_amp_mmhg * np.sin(resp_phase - RESP_DBP_PHASE)
        if subject.arrhythmia:
            if ectopic_next:            # compensatory pause after the ectopic beat
                rr[k] *= PAUSE_RR_FRAC
                ectopic_next = False
            elif k % ECTOPIC_EVERY == ECTOPIC_EVERY - 1:  # every third beat is premature
                rr[k] *= ECTOPIC_RR_FRAC
                volume[k] = ECTOPIC_VOLUME_FRAC
                ectopic_next = True
        rr[k] = max(rr[k], 0.25)        # no beat shorter than 0.25 s (240 bpm)
        t += rr[k]
    starts = np.zeros(n_beats)
    starts[1:] = np.cumsum(rr[:-1])
    return BeatSchedule(starts, rr, sbp, dbp, volume)


def arterial_pressure_mv(t_s, schedule: BeatSchedule, subject: Subject) -> np.ndarray:
    """Arterial pressure waveform p_art(t) in mmHg, equations (1)-(3), on a vector of times."""
    t_s = np.asarray(t_s, dtype=float)
    k = schedule.index_at(t_s)
    valid = k >= 0
    k_safe = np.clip(k, 0, None)
    u = (t_s - schedule.beat_start_s[k_safe]) / schedule.rr_s[k_safe]
    pp = schedule.sbp_mmhg[k_safe] - schedule.dbp_mmhg[k_safe]
    return np.where(valid, schedule.dbp_mmhg[k_safe] + pp * pulse_shape(u), np.nan)

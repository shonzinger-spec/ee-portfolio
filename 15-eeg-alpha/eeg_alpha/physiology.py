"""Brain-state model and 10-20 electrode geometry for the alpha-neurofeedback study.

Bands. The generator places four oscillation bands on every channel, named with the
IFCN convention used as SHAPE ONLY (band naming, not a clinical claim):

    delta < 4 Hz,  theta 4-8 Hz,  alpha 8-13 Hz,  beta > 13 Hz                 (1)

The analyzer isolates 8-12 Hz - inside the IFCN alpha band, with 1 Hz of guard to
theta (4-8 Hz) and beta (> 13 Hz) on both sides (filters.py).

Electrode set (10-20 system, shape only). Ten electrodes of the international 10-20
grid on the unit head circle (nasion (0, +1), inion (0, -1), ears (+/-1, 0)):

    FP1, FP2 at (+/-0.25, +0.85)      C3, C4 at (+/-0.85, 0)
    F3 = midpoint(FP1, C3)            P3 = midpoint(C3, O1)   (and right-side twins)
    O1, O2 at (+/-0.25, -0.85)

FP1/FP2 are the EOG pair (blink pickup, never scored for alpha); the eight scoring
electrodes are F3/F4/C3/C4/P3/P4/O1/O2.

Posterior alpha topography (Berger). Alpha amplitude is largest occipitally and falls
toward the front; the generator shapes it with an exponential decay of the distance
from the inion,

    gain_post(c) = exp(-d_inion(c) / L_alpha),   L_alpha = 0.55 head radii     (2)

normalised so O1/O2 have gain 1.0: subject.alpha_rms_open_uv is defined as the
eyes-open alpha amplitude at O1/O2. The same gains double as the posterior weights
with which the engine fuses the per-channel alpha envelopes into one decision
variable (analyze.py equation 24).

Blink spread. The blink source sits between the eyes; its field decays with an
anterior-dominant distance (blinks spread frontally along the midline, not sideways),

    d_blink(c)   = |y_c - y_eye| + 0.5 |x_c - x_eye|,   eye = (0, +1)          (3)
    gain_blink(c) = exp(-(d_blink(c) - d_blink(FP)) / L_blink),  L_blink = 0.45

normalised to 1.0 at FP1/FP2 (a full-size deflection there), ~0.28 at F3/F4,
~0.08 at the central line and ~0.02 occipitally.

Session schedule. A session alternates eyes-open and eyes-closed (relaxation) blocks
starting eyes-open, truncated to the session length:

    state(t) in {EYES_OPEN, RELAX}, alternating OPEN_BLOCK_S / RELAX_BLOCK_S    (4)

The schedule is ground truth for OFFLINE scoring only (detection and false-alarm
accounting) - the real-time engine never sees it.

Drowsiness. A drowsy segment multiplies the subject's theta amplitude by
DROWSY_THETA_MULT and the alpha amplitude by DROWSY_ALPHA_MULT, which pushes the
theta/alpha envelope ratio (analyze.py equation 25) above the drowsiness gate.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import IntEnum

import numpy as np

# --- IFCN band definitions, shape only (equation 1) ---
IFCN_BANDS_HZ = {
    "delta": (0.5, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta": (13.0, 30.0),
}

# --- 10-20 electrode set (unit head circle; shape only) ---
CHANNEL_LABELS = ("FP1", "FP2", "F3", "F4", "C3", "C4", "P3", "P4", "O1", "O2")
EOG_CHANNELS = ("FP1", "FP2")
SCORING_CHANNELS = ("F3", "F4", "C3", "C4", "P3", "P4", "O1", "O2")
EYE_POSITION = (0.0, 1.0)
INION = (0.0, -1.0)
_CHANNEL_XY = {
    "FP1": (-0.25, 0.85), "FP2": (0.25, 0.85),
    "C3": (-0.85, 0.0), "C4": (0.85, 0.0),
    "O1": (-0.25, -0.85), "O2": (0.25, -0.85),
    # F3/F4/P3/P4 are the 10-20 midpoints of the FP-C / C-O arcs
    "F3": (-0.55, 0.425), "F4": (0.55, 0.425),
    "P3": (-0.55, -0.425), "P4": (0.55, -0.425),
}

ALPHA_DECAY_LENGTH = 0.55         # L_alpha of equation (2), head radii
BLINK_DECAY_LENGTH = 0.45         # L_blink of equation (3), head radii
BLINK_ANTERIOR_WEIGHT = 0.5       # sideways spread costs half as much (equation 3)


def channel_xy(label: str) -> tuple[float, float]:
    """Unit-head coordinates of one 10-20 electrode."""
    if label not in _CHANNEL_XY:
        raise ValueError(f"unknown electrode label {label!r}")
    return _CHANNEL_XY[label]


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def posterior_alpha_gains() -> np.ndarray:
    """Equation (2) for every channel, normalised to 1.0 at O1/O2.

    Order follows CHANNEL_LABELS. Occipital-dominant: O 1.0 > P 0.40 > C 0.16 >
    F 0.11 > FP 0.06 - the Berger topography the P03 check looks for in the data.
    """
    raw = np.array([np.exp(-_distance(channel_xy(c), INION) / ALPHA_DECAY_LENGTH)
                    for c in CHANNEL_LABELS])
    return raw / raw[CHANNEL_LABELS.index("O1")]


def blink_spread_gains() -> np.ndarray:
    """Equation (3) for every channel, normalised to 1.0 at FP1/FP2."""
    d = np.array([abs(channel_xy(c)[1] - EYE_POSITION[1])
                  + BLINK_ANTERIOR_WEIGHT * abs(channel_xy(c)[0] - EYE_POSITION[0])
                  for c in CHANNEL_LABELS])
    d_fp = d[CHANNEL_LABELS.index("FP1")]
    return np.exp(-(d - d_fp) / BLINK_DECAY_LENGTH)


def scoring_weights() -> np.ndarray:
    """Posterior fusion weights of equation (24): the alpha gains of the scoring
    electrodes, normalised to sum to 1. FP1/FP2 are excluded (EOG pair)."""
    gains = posterior_alpha_gains()
    idx = [CHANNEL_LABELS.index(c) for c in SCORING_CHANNELS]
    w = gains[idx]
    return w / w.sum()


class State(IntEnum):
    """Ground-truth behavioural state of one sample (offline labels only)."""

    EYES_OPEN = 0
    RELAX = 1


OPEN_BLOCK_S = 12.0               # default eyes-open block (equation 4)
RELAX_BLOCK_S = 20.0              # default eyes-closed block (equation 4)
DROWSY_THETA_MULT = 3.4           # theta gain in a drowsy segment
DROWSY_ALPHA_MULT = 0.35          # alpha suppression in a drowsy segment
EYES_CLOSED_BLINK_FACTOR = 0.35   # blink rate drops when the eyes close


def build_schedule(duration_s: float, open_block_s: float = OPEN_BLOCK_S,
                   relax_block_s: float = RELAX_BLOCK_S,
                   start_open: bool = True) -> list[tuple[State, float, float]]:
    """Equation (4): alternating blocks from t = 0, last block truncated.

    Returns a list of (state, t_start, t_end) covering [0, duration_s); raises
    ValueError for non-positive durations or block lengths.
    """
    if duration_s <= 0.0:
        raise ValueError("session duration must be positive")
    if open_block_s <= 0.0 or relax_block_s <= 0.0:
        raise ValueError("block lengths must be positive")
    schedule: list[tuple[State, float, float]] = []
    t = 0.0
    open_now = start_open
    while t < duration_s:
        block = open_block_s if open_now else relax_block_s
        t_end = min(t + block, duration_s)
        schedule.append((State.EYES_OPEN if open_now else State.RELAX, t, t_end))
        t = t_end
        open_now = not open_now
    return schedule


def schedule_state_per_sample(schedule: list[tuple[State, float, float]],
                              duration_s: float, fs_hz: float) -> np.ndarray:
    """Per-sample State codes from a schedule (ground truth for offline scoring)."""
    n = int(round(duration_s * fs_hz))
    t = np.arange(n) / fs_hz
    codes = np.empty(n, dtype=np.int8)
    for state, t0, t1 in schedule:
        codes[(t >= t0) & (t < t1)] = int(state)
    return codes


def relax_blocks(schedule: list[tuple[State, float, float]]) -> list[tuple[float, float]]:
    """The (t_start, t_end) spans of the RELAX blocks, longest first."""
    spans = [(t0, t1) for state, t0, t1 in schedule if state is State.RELAX]
    return sorted(spans, key=lambda s: s[0] - s[1])


@dataclass(frozen=True)
class Subject:
    """One synthetic subject: band amplitudes, artefact statistics.

    Amplitudes are RMS values in uV of the named oscillator at its reference
    electrode (alpha at O1/O2, theta at F3/F4, beta at C3/C4, delta/background
    global). reactivity_ratio is the eyes-closed / eyes-open alpha amplitude
    factor (the Berger effect). All validated on construction.
    """

    alpha_rms_open_uv: float = 3.2      # eyes-open alpha amplitude at O1/O2
    reactivity_ratio: float = 3.8       # eyes-closed / eyes-open alpha amplitude
    theta_rms_f_uv: float = 4.0         # theta amplitude at F3/F4
    delta_rms_uv: float = 5.0           # delta amplitude (global)
    beta_rms_c_uv: float = 2.4          # beta amplitude at C3/C4
    background_rms_uv: float = 6.0      # 1/f background amplitude (global)
    alpha_am_depth: float = 0.35        # slow alpha amplitude-modulation depth
    blink_rate_per_min: float = 12.0    # eyes-open blink rate
    blink_amplitude_uv: float = 180.0   # blink deflection at FP1/FP2
    blink_sigma_s: float = 0.09         # blink half-width (gaussian sigma)
    slow_eye_rate_per_min: float = 1.5  # slow eye-movement rate
    slow_eye_amp_uv: float = 50.0       # slow eye-movement amplitude at FP1/FP2
    noise_sd_uv: float = 1.5            # broadband sensor noise

    @property
    def alpha_rms_relax_uv(self) -> float:
        """Eyes-closed alpha amplitude at O1/O2 (reactivity x eyes-open level)."""
        return self.reactivity_ratio * self.alpha_rms_open_uv

    @property
    def blink_rate_per_min_closed(self) -> float:
        """Blink rate with the eyes closed (equation 4 side effect)."""
        return self.blink_rate_per_min * EYES_CLOSED_BLINK_FACTOR


def validate_subject(subject: Subject) -> Subject:
    """Range-check every subject parameter; raises ValueError outside the model's
    validity box (the generator's calibration range, not a physiology claim)."""
    checks = (
        ("alpha_rms_open_uv", subject.alpha_rms_open_uv, 0.5, 15.0),
        ("reactivity_ratio", subject.reactivity_ratio, 1.2, 8.0),
        ("theta_rms_f_uv", subject.theta_rms_f_uv, 0.5, 30.0),
        ("delta_rms_uv", subject.delta_rms_uv, 0.0, 40.0),
        ("beta_rms_c_uv", subject.beta_rms_c_uv, 0.0, 20.0),
        ("background_rms_uv", subject.background_rms_uv, 0.5, 30.0),
        ("alpha_am_depth", subject.alpha_am_depth, 0.0, 0.95),
        ("blink_rate_per_min", subject.blink_rate_per_min, 0.0, 120.0),
        ("blink_amplitude_uv", subject.blink_amplitude_uv, 0.0, 1000.0),
        ("blink_sigma_s", subject.blink_sigma_s, 0.03, 0.30),
        ("slow_eye_rate_per_min", subject.slow_eye_rate_per_min, 0.0, 30.0),
        ("slow_eye_amp_uv", subject.slow_eye_amp_uv, 0.0, 300.0),
        ("noise_sd_uv", subject.noise_sd_uv, 0.05, 20.0),
    )
    for name, value, lo, hi in checks:
        if not lo <= value <= hi:
            raise ValueError(f"{name} = {value:g} outside [{lo:g}, {hi:g}]")
    return subject


def sample_subject(rng: np.random.Generator) -> Subject:
    """One subject drawn from the study population (uniform ranges below).

    The ranges are a tuning choice made on design seeds 8500-8509: the
    eyes-open alpha level and the reactivity spread set the gap the calibrated
    threshold must land in, and the amplitude-modulation depth bounds how far
    a relaxation envelope can dip toward the threshold.
    """
    return validate_subject(Subject(
        alpha_rms_open_uv=rng.uniform(1.6, 2.6),
        reactivity_ratio=rng.uniform(4.0, 5.5),
        theta_rms_f_uv=rng.uniform(3.2, 5.0),
        delta_rms_uv=rng.uniform(4.0, 6.5),
        beta_rms_c_uv=rng.uniform(1.8, 3.2),
        background_rms_uv=rng.uniform(3.8, 5.2),
        alpha_am_depth=rng.uniform(0.15, 0.28),
        blink_rate_per_min=rng.uniform(9.0, 15.0),
        blink_amplitude_uv=rng.uniform(120.0, 260.0),
        blink_sigma_s=rng.uniform(0.07, 0.11),
        slow_eye_rate_per_min=rng.uniform(0.5, 2.5),
        slow_eye_amp_uv=rng.uniform(20.0, 45.0),
        noise_sd_uv=rng.uniform(1.2, 1.9),
    ))


def drowsy_subject(subject: Subject) -> Subject:
    """The subject's drowsiness transform (theta x DROWSY_THETA_MULT, alpha x
    DROWSY_ALPHA_MULT); the engine must read this as theta dominance, not as
    relaxation."""
    return replace(
        subject,
        theta_rms_f_uv=subject.theta_rms_f_uv * DROWSY_THETA_MULT,
        reactivity_ratio=subject.reactivity_ratio * DROWSY_ALPHA_MULT,
    )

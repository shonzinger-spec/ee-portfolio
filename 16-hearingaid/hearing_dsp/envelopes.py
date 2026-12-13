"""Look-ahead envelope detection with separate attack / release one-pole
time-constant filters.

Detector (per band, running on the UNdelayed band signal so the gain it produces
is valid before the delayed audio reaches the output):

    x_abs[n] = |x_b[n]|
    env[n]   = env[n-1] + a_up * (x_abs[n] - env[n-1])   if x_abs[n] > env[n-1]
             = env[n-1] + a_dn * (x_abs[n] - env[n-1])   otherwise
    a_up     = 1 - exp(-1 / (tau_attack_s * fs))          (eq. 4)
    a_dn     = 1 - exp(-1 / (tau_release_s * fs))         (eq. 5)

a is the fraction of the remaining gap closed in one sample, so the envelope is
the classic exponential follower: a unit step reaches 1 - e^-1 = 63.21 % after
exactly tau. Two properties used by the checks follow in closed form:

  * 10-90 % rise (or fall) time of a step  =  tau * ln(9) = 2.1972 * tau
    (solve 1 - e^(-t/tau) = 0.9 minus the 0.1 crossing; same for the release).
  * in the release branch with quiet input the envelope decays geometrically,
    env(t) = env0 * e^(-t/tau), so its level in dB falls
        20*log10(e) = 8.6859 dB per tau   (eq. 6, the dB-per-time behaviour)

Look-ahead: the AUDIO is delayed by L = round(lookahead_ms * fs / 1000)
samples; the gain computed from env[n] (which already saw the future attack)
multiplies audio[n - L]. A transient is therefore anticipated by up to L
samples and the gain is partially engaged before the transient is emitted -
the pipeline never delays the GAIN, only the audio.

Denormal guard: envelope states below ENV_FLOOR are flushed to exactly 0.0 so
the feedback path can never sit in the denormal range (where IEEE-754 arithmetic
can slow execution and lose relative precision). A non-finite state cannot
reach the gain table: the loop flushes NaN/Inf states to 0.0 as well.
"""

from __future__ import annotations

import math

import numpy as np

ENV_FLOOR = 1e-30        # hygiene floor ~300 dB below full scale: states that
#          decay into the decades just above the IEEE denormal range (1e-308)
#          are flushed to exactly 0.0, so the feedback path never does
#          denormal arithmetic. Filter roundoff in silent bands (~1e-17) stays
#          above the floor and is simply treated as the near-silence it is.
DB_PER_TAU = 20.0 * math.log10(math.e)     # 8.685890 dB of envelope decay per tau


def one_pole_coeff(tau_s: float, fs_hz: float) -> float:
    """a in eq. 4/5: the per-sample gap-closing fraction of a time constant
    tau_s (seconds) at fs_hz. tau_s must be > 0, fs_hz > 0."""
    tau_s = float(tau_s)
    fs_hz = float(fs_hz)
    if not (tau_s > 0.0):
        raise ValueError(f"time constant must be > 0 s, got {tau_s:g}")
    if not (fs_hz > 0.0):
        raise ValueError(f"sample rate must be > 0 Hz, got {fs_hz:g}")
    return 1.0 - math.exp(-1.0 / (tau_s * fs_hz))


def step_reach_fraction(a: float, n_samples: int) -> float:
    """Analytic detector step response after n_samples: env = 1 - (1-a)^n."""
    if not 0.0 < a < 1.0:
        raise ValueError(f"coefficient must lie in (0, 1), got {a:g}")
    if n_samples < 0:
        raise ValueError("n_samples must be >= 0")
    return 1.0 - (1.0 - a) ** int(n_samples)


class AttackReleaseDetector:
    """One band's envelope detector (eq. 4/5) with denormal/NaN flushing.

    process() is a causal per-sample recursion - it cannot be vectorised
    because the coefficient switches between attack and release every sample.
    The loop keeps pure Python floats (faster than numpy scalars here) and
    returns (flush_count_this_call, envelope); the envelope state carries
    across calls so block-wise streaming equals one long call.
    """

    def __init__(self, attack_ms: float, release_ms: float, fs_hz: float,
                 floor: float = ENV_FLOOR):
        attack_ms = float(attack_ms)
        release_ms = float(release_ms)
        if not (attack_ms > 0.0 and release_ms > 0.0):
            raise ValueError(
                f"attack/release must be > 0 ms, got {attack_ms}/{release_ms}")
        self.attack_ms = attack_ms
        self.release_ms = release_ms
        self.fs_hz = float(fs_hz)
        self.a_attack = one_pole_coeff(attack_ms * 1e-3, fs_hz)
        self.a_release = one_pole_coeff(release_ms * 1e-3, fs_hz)
        self.floor = float(floor)
        self.n_flush_total = 0
        self.env_state = 0.0          # carried across calls (streaming state)

    def process(self, x: np.ndarray) -> np.ndarray:
        """Envelope of x (attack on rises, release on falls). Causal: env[n]
        depends only on x[0..n]. The envelope state carries across calls (a
        streaming detector); the flush count returned is THIS call's only."""
        x_list = np.abs(np.asarray(x, dtype=float)).tolist()
        env = self.env_state
        a_up, a_dn, floor = self.a_attack, self.a_release, self.floor
        out = np.empty(len(x_list))
        flush = 0
        for i, xv in enumerate(x_list):
            if xv > env:
                env += a_up * (xv - env)
            else:
                env += a_dn * (xv - env)
            # feedback-path guard: non-finite states and states that decayed
            # into the sub-floor decades are flushed to exactly 0.0
            if env < floor or not (env == env) or env == math.inf:
                if 0.0 < env < floor or not (env == env):
                    flush += 1
                env = 0.0
            out[i] = env
        self.env_state = env
        self.n_flush_total += flush
        return flush, out


def measure_rise_time_10_90_ms(env: np.ndarray, fs_hz: float,
                               start_idx: int) -> float:
    """Time for the envelope to rise from 10 % to 90 % of the total step it
    takes after start_idx (design value: tau * ln(9)). Returns NaN if the step
    is too small to resolve."""
    env = np.asarray(env, dtype=float)
    base = env[start_idx]
    target_hi = -1.0
    # the step target is the max level reached within the following 2 s
    window = env[start_idx:start_idx + int(2.0 * fs_hz)]
    target_hi = float(window.max())
    span = target_hi - base
    if span <= 0.0:
        return float("nan")
    lo_level = base + 0.10 * span
    hi_level = base + 0.90 * span
    idx_lo = start_idx + int(np.argmax(window >= lo_level))
    idx_hi = start_idx + int(np.argmax(window >= hi_level))
    if window[idx_hi] < hi_level:                  # never reached 90 %
        return float("nan")
    return (idx_hi - idx_lo) / fs_hz * 1e3


def measure_fall_time_90_10_ms(env: np.ndarray, fs_hz: float,
                               start_idx: int) -> float:
    """Time for the envelope to fall from 90 % to 10 % of the drop it takes
    after start_idx (design value: tau * ln(9) as well)."""
    env = np.asarray(env, dtype=float)
    window = env[start_idx:start_idx + int(2.0 * fs_hz)]
    base = float(window[0])
    target_lo = float(window.min())
    span = base - target_lo
    if span <= 0.0:
        return float("nan")
    hi_level = target_lo + 0.90 * span
    lo_level = target_lo + 0.10 * span
    idx_hi = start_idx + int(np.argmax(window <= hi_level))
    idx_lo = start_idx + int(np.argmax(window <= lo_level))
    if window[idx_lo] > lo_level:
        return float("nan")
    return (idx_lo - idx_hi) / fs_hz * 1e3


def lookahead_samples(lookahead_ms: float, fs_hz: float) -> int:
    """Audio delay L that pairs each gain sample with the audio it anticipates."""
    lookahead_ms = float(lookahead_ms)
    if lookahead_ms < 0.0:
        raise ValueError(f"look-ahead must be >= 0 ms, got {lookahead_ms:g}")
    return int(round(lookahead_ms * 1e-3 * fs_hz))

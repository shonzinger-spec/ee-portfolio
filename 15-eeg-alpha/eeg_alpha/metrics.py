"""Offline scoring of the alert stream against the session ground truth.

The engine's per-hop output is scored only where `scored` is True (settle period
passed, quality gates open). Against the schedule's true states:

    detection rate  = alert-on & scored & RELAX time / (scored RELAX time)      (26)
    false-alarm rate = alert-on & scored & EYES_OPEN time / (scored OPEN time)  (27)

both time-based over the whole session, so the engage dwell, the release lag and
every withheld second cost honestly. The withheld fraction,

    withheld = 1 - scored hops / hops                                          (28)

is reported separately - a withheld verdict is neither a detection nor a false
alarm. Effect size uses Cohen's d on the per-hop envelope,

    d = (mean(env | relax) - mean(env | open)) / sqrt((var + var) / 2)          (29)

and one-sided exact binomial tests (scipy.stats.binomtest) carry the
Bonferroni-corrected comparison of the per-session-length false-alarm rates
against the design limit.
"""

from __future__ import annotations

import numpy as np
from scipy import stats

from .physiology import State


def scored_state_mask(scored: np.ndarray, true_state: np.ndarray,
                      state: State) -> np.ndarray:
    """Scored hops whose ground truth equals `state`."""
    scored = np.asarray(scored, dtype=bool)
    true_state = np.asarray(true_state)
    if scored.shape != true_state.shape:
        raise ValueError("scored mask and true state must align hop for hop")
    return scored & (true_state == int(state))


def detection_rate(alert: np.ndarray, scored: np.ndarray,
                   true_state: np.ndarray) -> tuple[float, int, int]:
    """Equation (26): (rate, alert-on relax hops, scored relax hops)."""
    relax = scored_state_mask(scored, true_state, State.RELAX)
    hits = int(np.sum(np.asarray(alert, dtype=bool)[relax]))
    total = int(np.sum(relax))
    return (hits / total, hits, total) if total else (float("nan"), 0, 0)


def false_alarm_rate(alert: np.ndarray, scored: np.ndarray,
                     true_state: np.ndarray) -> tuple[float, int, int]:
    """Equation (27): (rate, alert-on eyes-open hops, scored eyes-open hops)."""
    open_hops = scored_state_mask(scored, true_state, State.EYES_OPEN)
    hits = int(np.sum(np.asarray(alert, dtype=bool)[open_hops]))
    total = int(np.sum(open_hops))
    return (hits / total, hits, total) if total else (float("nan"), 0, 0)


def withheld_fraction(scored: np.ndarray) -> float:
    """Equation (28): share of hops without a verdict."""
    scored = np.asarray(scored, dtype=bool)
    return float(1.0 - np.mean(scored)) if scored.size else float("nan")


def cohens_d(env_uv: np.ndarray, true_state: np.ndarray,
             scored: np.ndarray) -> float:
    """Equation (29): separation of the relax and eyes-open envelope means."""
    env_uv = np.asarray(env_uv, dtype=float)
    relax = env_uv[scored_state_mask(scored, true_state, State.RELAX)]
    open_hops = env_uv[scored_state_mask(scored, true_state, State.EYES_OPEN)]
    if relax.size < 2 or open_hops.size < 2:
        return float("nan")
    pooled_sd = float(np.sqrt((np.var(relax) + np.var(open_hops)) / 2.0))
    if pooled_sd <= 0.0:
        return float("nan")
    return float((np.mean(relax) - np.mean(open_hops)) / pooled_sd)


def binom_p_below(k: int, n: int, p0: float) -> float:
    """One-sided exact binomial p-value for H1: rate < p0 (H0: rate = p0).

    Used with the Bonferroni-corrected alpha 0.05 / n_comparisons: a false-alarm
    rate indistinguishable from the limit cannot be certified below it.
    """
    if n < 1 or not 0.0 <= p0 <= 1.0:
        raise ValueError("need n >= 1 and p0 in [0, 1]")
    if not 0 <= k <= n:
        raise ValueError("k must lie in [0, n]")
    return float(stats.binomtest(k, n, p0, alternative="less").pvalue)


def bonferroni_alpha(alpha: float, n_comparisons: int) -> float:
    """Per-comparison alpha that keeps the family-wise error at alpha."""
    if alpha <= 0.0 or alpha >= 1.0 or n_comparisons < 1:
        raise ValueError("alpha in (0, 1) and at least one comparison required")
    return alpha / n_comparisons


def alert_onset_lag_s(alert: np.ndarray, scored: np.ndarray, hop_times_s: np.ndarray,
                      block_spans_s: list[tuple[float, float]]) -> list[float]:
    """Lag from each relax-block start to the alert's first ON hop inside it.

    Blocks whose span is fully unscored contribute nothing (returns the list of
    measurable lags only); the median of these is the S05/C-metric latency.
    """
    alert = np.asarray(alert, dtype=bool)
    scored = np.asarray(scored, dtype=bool)
    lags: list[float] = []
    for t0, _t1 in block_spans_s:
        inside = (hop_times_s >= t0) & scored & alert
        if inside.any():
            lags.append(float(hop_times_s[inside][0] - t0))
    return lags


def release_lag_s(alert: np.ndarray, scored: np.ndarray, hop_times_s: np.ndarray,
                  block_spans_s: list[tuple[float, float]]) -> list[float]:
    """Lag from each eyes-open block start to the alert's last ON hop inside the
    block's head (how long the alert hangs on after the eyes open)."""
    alert = np.asarray(alert, dtype=bool)
    scored = np.asarray(scored, dtype=bool)
    lags: list[float] = []
    for t0, t1 in block_spans_s:
        inside = (hop_times_s >= t0) & (hop_times_s < t1) & scored & alert
        if inside.any():
            lags.append(float(hop_times_s[inside][-1] - t0))
    return lags

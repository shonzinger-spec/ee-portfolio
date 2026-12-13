"""Offline scoring: rates, withheld fraction, Cohen's d, binomial p, Bonferroni,
onset/release lags - all against hand-computed hop streams."""

import numpy as np
import pytest

from eeg_alpha import (State, alert_onset_lag_s, binom_p_below, bonferroni_alpha,
                       cohens_d, detection_rate, false_alarm_rate,
                       release_lag_s, scored_state_mask, withheld_fraction)

R, O = int(State.RELAX), int(State.EYES_OPEN)


def test_scored_state_mask_and_rates_hand_computed():
    scored = np.array([True, True, True, False])
    true = np.array([R, R, O, R])
    alert = np.array([True, False, True, True])
    # scored relax hops: idx0 (hit) + idx1 (miss); idx3 is relax but unscored
    assert scored_state_mask(scored, true, State.RELAX).tolist() == [True, True,
                                                                     False, False]
    assert detection_rate(alert, scored, true) == (0.5, 1, 2)
    # scored eyes-open hops: idx2 (hit)
    assert false_alarm_rate(alert, scored, true) == (1.0, 1, 1)
    # no scored relax hops at all -> NaN, not a fake 0
    assert np.isnan(detection_rate(alert, np.array([True, True, True, True]),
                                   np.array([O, O, O, O]))[0])


def test_withheld_fraction_hand():
    scored = np.array([True, True, False, True, True, True, True, False, True, True])
    assert withheld_fraction(scored) == pytest.approx(0.2, abs=1e-12)
    assert np.isnan(withheld_fraction(np.zeros(0, dtype=bool)))


def test_cohens_d_hand_computed():
    """relax env [6,8] (mean 7, var 1), open env [2,4] (mean 3, var 1):
    d = (7 - 3) / sqrt((1 + 1)/2) = 4.0."""
    env = np.array([6.0, 8.0, 2.0, 4.0])
    true = np.array([R, R, O, O])
    scored = np.ones(4, dtype=bool)
    assert cohens_d(env, true, scored) == pytest.approx(4.0, abs=1e-12)
    assert np.isnan(cohens_d(env[:1], true[:1], scored[:1]))   # < 2 per group
    const = np.array([5.0, 5.0, 5.0, 5.0])
    assert np.isnan(cohens_d(const, true, scored))             # zero pooled sd


def test_binom_p_below_exact_values():
    """One-sided exact binomial: P(X <= 0 | n=10, p=0.5) = 0.5^10 and
    P(X <= 1 | n=10, p=0.5) = 11/1024 - both hand-derivable fractions."""
    assert binom_p_below(0, 10, 0.5) == pytest.approx(0.0009765625, abs=1e-12)
    assert binom_p_below(1, 10, 0.5) == pytest.approx(11.0 / 1024.0, abs=1e-12)
    assert binom_p_below(10, 10, 0.5) == pytest.approx(1.0, abs=1e-12)
    with pytest.raises(ValueError):
        binom_p_below(3, 2, 0.5)
    with pytest.raises(ValueError):
        binom_p_below(0, 0, 0.5)
    with pytest.raises(ValueError):
        binom_p_below(0, 10, 1.5)


def test_bonferroni_alpha():
    assert bonferroni_alpha(0.05, 3) == pytest.approx(0.05 / 3.0)
    assert bonferroni_alpha(0.05, 1) == 0.05
    with pytest.raises(ValueError):
        bonferroni_alpha(0.05, 0)
    with pytest.raises(ValueError):
        bonferroni_alpha(1.0, 3)


def test_alert_onset_lag_hand():
    """First alert ON hop inside the relax block (t0 = 0.125) is at 0.25 s:
    lag 0.125 s. The second block contains no alert hop -> contributes nothing."""
    hop_times = np.array([0.125, 0.25, 0.375, 0.5])
    scored = np.ones(4, dtype=bool)
    alert = np.array([False, True, True, False])
    lags = alert_onset_lag_s(alert, scored, hop_times, [(0.125, 0.5), (0.5, 1.0)])
    assert lags == [pytest.approx(0.125)]
    # an unscored first hop can mask the onset
    scored2 = np.array([False, True, True, True])
    alert2 = np.array([True, False, True, True])
    lags2 = alert_onset_lag_s(alert2, scored2, hop_times, [(0.0, 0.5)])
    assert lags2 == [pytest.approx(0.375)]


def test_release_lag_hand():
    """Last alert ON hop inside the eyes-open block head (t0 = 0.5) is 0.625 s:
    the alert hangs on 0.125 s after the eyes open."""
    hop_times = np.array([0.5, 0.625, 0.75, 0.875])
    scored = np.ones(4, dtype=bool)
    alert = np.array([True, True, False, False])
    lags = release_lag_s(alert, scored, hop_times, [(0.5, 1.0)])
    assert lags == [pytest.approx(0.125)]
    assert release_lag_s(np.zeros(4, dtype=bool), scored, hop_times,
                         [(0.5, 1.0)]) == []

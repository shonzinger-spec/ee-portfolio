"""Envelope detector: one-pole time-constant coefficients against hand
values, step responses (63 % after one tau), the geometric release decay
(8.6859 dB per tau), separate attack/release, streaming state, denormal and
NaN flushing, the 10-90 % measurement helpers and look-ahead accounting."""

import numpy as np
import pytest

from hearing_dsp import (
    DB_PER_TAU, ENV_FLOOR, AttackReleaseDetector, lookahead_samples,
    measure_fall_time_90_10_ms, measure_rise_time_10_90_ms, one_pole_coeff,
    step_reach_fraction,
)

FS = 16000.0


def test_one_pole_coeff_hand_values():
    """a = 1 - exp(-1/(tau fs)): at 5 ms / 16 kHz, 1 - e^-0.0125 = 0.0124222;
    at 100 ms, 1 - e^-0.000625 = 0.00062480; at 1 ms, 1 - e^-0.0625 =
    0.0605869. Tolerances are tight enough to reject the linear approximation
    1/(tau fs) (which would give 0.0125 / 0.000625 / 0.0625)."""
    assert one_pole_coeff(0.005, FS) == pytest.approx(0.0124222, abs=1e-5)
    assert one_pole_coeff(0.1, FS) == pytest.approx(0.00062480, abs=1e-7)
    assert one_pole_coeff(0.001, FS) == pytest.approx(0.0605869, abs=1e-4)


def test_one_pole_coeff_rejects():
    """Zero or negative time constants and sample rates are refused."""
    for tau, fs in ((0.0, FS), (-0.005, FS), (0.005, 0.0), (0.005, -16000.0)):
        with pytest.raises(ValueError):
            one_pole_coeff(tau, fs)


def test_step_reach_fraction_hand():
    """env after n samples of a unit step is 1 - (1 - a)^n; with a from the
    5 ms design coefficient, (1 - a)^80 = e^-1 exactly, so after one tau the
    step has risen 1 - 1/e = 0.632121, and after ten taus 1 - e^-10 =
    0.999955."""
    a = one_pole_coeff(0.005, FS)
    assert step_reach_fraction(a, 0) == 0.0
    assert step_reach_fraction(a, 80) == pytest.approx(0.632121, abs=2e-3)
    assert step_reach_fraction(a, 800) == pytest.approx(0.999955, abs=2e-3)


def test_step_reach_fraction_rejects():
    """Coefficients outside (0, 1) and negative sample counts are refused."""
    for a in (0.0, 1.0, -0.5, 1.5):
        with pytest.raises(ValueError):
            step_reach_fraction(a, 10)
    with pytest.raises(ValueError):
        step_reach_fraction(0.5, -1)


def test_detector_step_reaches_63pct_after_tau():
    """Feeding a unit step, the envelope sits at 1 - 1/e after exactly 80
    samples (one 5 ms tau at 16 kHz) and at 1 - e^-0.1 after 8 samples - the
    closed-form per-sample recursion, not a fit."""
    det = AttackReleaseDetector(5.0, 100.0, FS)
    _flush, env = det.process(np.ones(160))
    assert env[79] == pytest.approx(1.0 - np.exp(-1.0), abs=1e-6)
    assert env[7] == pytest.approx(1.0 - np.exp(-0.1), abs=1e-4)


def test_detector_release_geometric_db_per_tau():
    """In the release branch the envelope decays geometrically: one release
    tau later it is e^-1 of its value, i.e. it has fallen 20 log10(e) =
    8.6859 dB - the dB-per-time behaviour of eq. 6."""
    det = AttackReleaseDetector(5.0, 100.0, FS)
    x = np.concatenate([np.ones(3200), np.zeros(4800)])
    _flush, env = det.process(x)
    ratio = env[3200 - 1 + 1600] / env[3200 - 1]
    assert ratio == pytest.approx(np.exp(-1.0), abs=1e-9)
    assert -20.0 * np.log10(ratio) == pytest.approx(DB_PER_TAU, abs=1e-6)


def test_detector_separate_attack_release():
    """A 1 ms attack reaches 63 % within 16 samples while a 100 ms release
    needs 1600 - the two coefficients are independent, checked on the same
    detector."""
    det = AttackReleaseDetector(1.0, 100.0, FS)
    x = np.concatenate([np.ones(3200), np.zeros(4800)])
    _flush, env = det.process(x)
    assert env[15] == pytest.approx(1.0 - np.exp(-1.0), abs=1e-3)
    assert env[3199 + 1600] / env[3199] == pytest.approx(np.exp(-1.0), abs=1e-9)


def test_detector_streaming_equals_batch():
    """Block-wise processing with the carried state is bit-identical to one
    long call, and the per-call flush counts add up."""
    rng = np.random.default_rng(11)
    x = rng.standard_normal(5000)
    whole_flush, whole = AttackReleaseDetector(5.0, 100.0, FS).process(x)
    det = AttackReleaseDetector(5.0, 100.0, FS)
    f1, part1 = det.process(x[:777])
    f2, part2 = det.process(x[777:])
    assert np.array_equal(whole, np.concatenate([part1, part2]))
    assert whole_flush == f1 + f2


def test_detector_flushes_subfloor_states():
    """A 1e-40 constant (far below the 1e-30 floor) keeps the recursion in the
    sub-floor decades: every sample is flushed to exactly 0.0 and counted, so
    the feedback path never does denormal arithmetic."""
    assert ENV_FLOOR == 1e-30
    det = AttackReleaseDetector(5.0, 100.0, FS)
    flush, env = det.process(np.full(200, 1e-40))
    assert flush == 200
    assert det.n_flush_total == 200
    assert np.all(env == 0.0)


def test_detector_flushes_nan():
    """A NaN sample drives the state non-finite; the guard resets it to 0.0,
    counts the flush, and the output stays finite."""
    det = AttackReleaseDetector(5.0, 100.0, FS)
    flush, env = det.process(np.array([0.1, np.nan, 0.1]))
    assert flush == 1
    assert env[1] == 0.0
    assert np.all(np.isfinite(env))


def test_measure_rise_time_matches_ln9_tau():
    """On the analytic step env = 1 - e^(-t/tau) with tau = 5 ms the 10-90 %
    rise is ln(9) x tau = 10.986 ms (measured 11.0 ms, one sample of
    quantisation)."""
    env = 1.0 - np.exp(-np.arange(4000) / 80.0)
    assert measure_rise_time_10_90_ms(env, FS, 0) == pytest.approx(
        np.log(9.0) * 5.0, abs=0.3)


def test_measure_fall_time_matches_ln9_tau():
    """On the analytic decay env = e^(-t/tau) with tau = 10 ms (well inside the
    2 s analysis window) the 90-10 % fall is ln(9) x tau = 21.972 ms."""
    env = np.exp(-np.arange(4000) / 160.0)
    assert measure_fall_time_90_10_ms(env, FS, 0) == pytest.approx(
        np.log(9.0) * 10.0, abs=0.3)


def test_measure_returns_nan_when_flat():
    """A constant envelope has no step to measure: both helpers say NaN rather
    than inventing a time."""
    const = np.full(4000, 0.5)
    assert np.isnan(measure_rise_time_10_90_ms(const, FS, 0))
    assert np.isnan(measure_fall_time_90_10_ms(const, FS, 0))


def test_lookahead_samples_hand():
    """L = round(lookahead_ms x fs / 1000): 3 ms at 16 kHz = 48 samples,
    2 ms = 32, 0 ms = 0, and 0.1001 ms at 8 kHz rounds to 1."""
    for ms, fs, want in ((0.0, FS, 0), (2.0, FS, 32), (3.0, FS, 48),
                         (0.1001, 8000.0, 1)):
        assert lookahead_samples(ms, fs) == want
    with pytest.raises(ValueError):
        lookahead_samples(-1.0, FS)

"""Statistics helpers: hand-computed Theil-Sen, moments, t-test, Spearman, error bands."""

import numpy as np
import pytest

from emg_fatigue import metrics


def test_theil_sen_hand_computed_pairwise_median():
    """x = [0,1,2,3], y = [0,1,0,1]: the six pairwise gradients are -1, 0, 0, 1/3, 1, 1;
    their median is 1/6. The intercept follows as median(y) - slope*median(x)
    = 0.5 - (1/6)*1.5 = 0.25 (the scipy.stats.theilslopes definition)."""
    slope, intercept = metrics.theil_sen_slope([0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 0.0, 1.0])
    assert slope == pytest.approx(1.0 / 6.0, abs=1e-12)
    assert intercept == pytest.approx(0.25, abs=1e-12)


def test_theil_sen_perfect_line():
    slope, intercept = metrics.theil_sen_slope([0.0, 1.0, 2.0, 3.0], [2.0, 4.0, 6.0, 8.0])
    assert slope == pytest.approx(2.0, abs=1e-12)
    assert intercept == pytest.approx(2.0, abs=1e-12)


@pytest.mark.parametrize("x, y", [
    ([1.0], [1.0, 2.0]),                      # too few points
    ([1.0, 2.0, 3.0], [1.0, 2.0]),            # shape mismatch
    ([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]),       # no distinct x
    ([1.0, np.nan], [1.0, 2.0]),              # fewer than 2 finite after cleaning
])
def test_theil_sen_rejects_degenerate_input(x, y):
    with pytest.raises(ValueError):
        metrics.theil_sen_slope(x, y)


def test_theil_sen_ignores_nan_points():
    x = np.arange(10, dtype=float)
    y = 3.0 * x + 1.0
    y[3] = np.nan
    slope, intercept = metrics.theil_sen_slope(x, y)
    assert slope == pytest.approx(3.0, abs=1e-12)
    assert intercept == pytest.approx(1.0, abs=1e-12)


def test_mean_sd_rms_hand_computed_with_nan_excluded():
    assert metrics.mean_finite([1.0, np.nan, 3.0]) == 2.0
    assert metrics.sd_finite([1.0, 2.0, 3.0]) == pytest.approx(1.0, abs=1e-12)  # ddof=1
    assert metrics.rms_finite([3.0, 4.0]) == pytest.approx(3.5355339059, abs=1e-9)
    assert np.isnan(metrics.mean_finite([np.nan]))
    assert np.isnan(metrics.sd_finite([5.0]))
    assert np.isnan(metrics.rms_finite([]))


def test_one_sample_t_hand_computed():
    """[1, 2, 3]: mean 2, sd 1, t = 2 / (1/sqrt(3)) = 3.4641, two-sided p (df 2) = 0.0742."""
    t_stat, p_val = metrics.one_sample_t([1.0, 2.0, 3.0])
    assert t_stat == pytest.approx(2.0 * np.sqrt(3.0), abs=1e-9)
    assert p_val == pytest.approx(0.0741799, abs=1e-4)


def test_one_sample_t_nan_on_degenerate_input():
    t_stat, p_val = metrics.one_sample_t([1.0])
    assert np.isnan(t_stat) and np.isnan(p_val)


def test_bonferroni_alpha():
    assert metrics.bonferroni_alpha(0.05, 4) == pytest.approx(0.0125)
    assert metrics.bonferroni_alpha(0.05, 1) == pytest.approx(0.05)
    with pytest.raises(ValueError):
        metrics.bonferroni_alpha(1.0, 3)
    with pytest.raises(ValueError):
        metrics.bonferroni_alpha(0.05, 0)


def test_spearman_rho_monotone_cases():
    assert metrics.spearman_rho([1.0, 2.0, 3.0, 4.0], [10.0, 20.0, 30.0, 40.0]) == pytest.approx(1.0)
    assert metrics.spearman_rho([1.0, 2.0, 3.0, 4.0], [40.0, 30.0, 20.0, 10.0]) == pytest.approx(-1.0)
    assert np.isnan(metrics.spearman_rho([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]))


def test_linear_fit_hand_computed():
    a, b, r2 = metrics.linear_fit([0.0, 1.0, 2.0, 3.0], [1.0, 3.0, 5.0, 7.0])
    assert a == pytest.approx(2.0, abs=1e-12)
    assert b == pytest.approx(1.0, abs=1e-12)
    assert r2 == pytest.approx(1.0, abs=1e-12)
    with pytest.raises(ValueError):
        metrics.linear_fit([1.0, 1.0, 1.0], [1.0, 2.0, 3.0])


def test_error_bands_hand_computed():
    refs = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    errs = np.array([-1.0, -1.0, -1.0, 1.0, 1.0, 1.0])
    bands = metrics.error_bands(errs, refs, n_bands=2)
    assert len(bands) == 2
    lo0, hi0, mean0, sd0, n0 = bands[0]
    lo1, hi1, mean1, sd1, n1 = bands[1]
    assert (lo0, hi0, n0) == (1.0, 3.0, 3)
    assert (lo1, hi1, n1) == (4.0, 6.0, 3)
    assert mean0 == pytest.approx(-1.0)
    assert mean1 == pytest.approx(1.0)
    assert sd0 == pytest.approx(0.0)

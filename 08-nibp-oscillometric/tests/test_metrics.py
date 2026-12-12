"""Accuracy statistics (ISO 81060-2 shape) on hand-computed examples."""

import numpy as np
import pytest

from nibp_sim.metrics import bias_mmhg, bonferroni_alpha, error_bands, one_sample_t, rms_mmhg, sd_mmhg, z_limit


def test_bias_sd_rms_hand_computed_with_nan_excluded():
    errors = np.array([1.0, -1.0, 3.0, np.nan, 5.0])
    assert bias_mmhg(errors) == pytest.approx(2.0)
    assert sd_mmhg(errors) == pytest.approx(np.std([1.0, -1.0, 3.0, 5.0], ddof=1))
    assert rms_mmhg(errors) == pytest.approx(np.sqrt(np.mean([1.0, 1.0, 9.0, 25.0])))
    assert sd_mmhg(np.array([2.0, 2.0])) == pytest.approx(0.0)
    empty = np.array([])                      # degenerate inputs stay NaN, not a crash
    for value in (bias_mmhg(empty), sd_mmhg(empty), rms_mmhg(empty)):
        assert np.isnan(value)
    stat, p = one_sample_t(np.array([1.0]))
    assert np.isnan(stat) and np.isnan(p)


def test_error_bands_split_the_reference_into_equal_count_bands():
    rng = np.random.default_rng(7)
    reference = np.sort(rng.uniform(95.0, 175.0, 60))
    errors = rng.normal(0.0, 4.0, 60)
    bands = error_bands(errors, reference, 3)
    assert len(bands) == 3
    counts = [n for *_, n in bands]
    assert sum(counts) == 60
    assert max(counts) - min(counts) <= 1
    assert bands[0][0] == pytest.approx(reference.min())      # lowest band starts at the minimum
    assert bands[-1][1] == pytest.approx(reference.max())
    lo, hi, mean, sd, _ = bands[0]
    first = errors[:20]
    assert mean == pytest.approx(float(np.mean(first)), abs=1e-9)
    assert lo <= hi


def test_one_sample_t_separates_biased_from_unbiased():
    rng = np.random.default_rng(8)
    unbiased = rng.normal(0.0, 5.0, 200)
    _, p_unbiased = one_sample_t(unbiased)
    _, p_biased = one_sample_t(unbiased + 4.0)
    assert p_unbiased > 0.05
    assert p_biased < 0.001


def test_bonferroni_alpha_and_z_limits():
    assert bonferroni_alpha(0.05, 3) == pytest.approx(0.05 / 3)
    assert bonferroni_alpha(0.05, 9) == pytest.approx(0.05 / 9)
    assert z_limit(1) == pytest.approx(2.5758293035489004, rel=1e-9)   # 1 % family-wise, 1 test
    assert 3.34 < z_limit(12) < 3.35                                   # e.g. 12 comparisons
    with pytest.raises(ValueError):
        bonferroni_alpha(0.0, 3)
    with pytest.raises(ValueError):
        bonferroni_alpha(0.05, 0)



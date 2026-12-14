"""Hand-computed metric tests."""

from __future__ import annotations

import math

import numpy as np
import pytest

from dicom_sim.metrics import (
    gradient_center_of_mass_px,
    mean_squared_error,
    peak_signal_to_noise_ratio_db,
    regional_peak_signal_to_noise_ratio_db,
)


def test_mean_squared_error_hand_value_and_shape_check():
    reference = np.array([[1.0, 2.0], [3.0, 5.0]])
    test = np.array([[2.0, 4.0], [3.0, 0.0]])
    assert mean_squared_error(reference, test) == pytest.approx(7.5)
    with pytest.raises(ValueError):
        mean_squared_error(np.ones((2, 2)), np.ones((3, 2)))


def test_psnr_hand_value_infinite_identical_and_invalid_range():
    reference = np.zeros((2, 2))
    test = np.array([[1.0, 0.0], [0.0, 0.0]])
    actual = peak_signal_to_noise_ratio_db(reference, test, intensity_range=2.0)
    assert actual == pytest.approx(10.0 * math.log10(4.0 / 0.25))
    plane = np.array([[1.0, 2.0], [3.0, 4.0]])
    assert peak_signal_to_noise_ratio_db(plane, plane, 3.0) == float("inf")
    for intensity_range in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            peak_signal_to_noise_ratio_db(
                np.zeros((2, 2)), np.ones((2, 2)), intensity_range)


def test_regional_psnr_ignores_outside_mask_and_rejects_bad_masks():
    reference = np.zeros((2, 2))
    test = np.array([[1.0, 100.0], [100.0, 100.0]])
    mask = np.array([[True, False], [False, False]])
    actual = regional_peak_signal_to_noise_ratio_db(
        reference, test, mask, intensity_range=2.0)
    assert actual == pytest.approx(10.0 * math.log10(4.0))
    all_good = np.array([[False, True], [True, False]])
    infinite = regional_peak_signal_to_noise_ratio_db(
        reference, np.array([[100.0, 0.0], [0.0, 0.0]]), all_good, 2.0)
    assert infinite == float("inf")
    with pytest.raises(ValueError):
        regional_peak_signal_to_noise_ratio_db(
            reference, test, np.zeros((2, 2), dtype=bool), 2.0)
    with pytest.raises(ValueError):
        regional_peak_signal_to_noise_ratio_db(
            reference, test, np.ones((2, 2)), 2.0)
    with pytest.raises(ValueError):
        regional_peak_signal_to_noise_ratio_db(
            reference, test, np.ones((3, 2), dtype=bool), 2.0)


def test_gradient_centroid_symmetric_hand_and_weighted_values():
    assert gradient_center_of_mass_px(np.array([0.0, 4.0, 4.0, 0.0])) == (
        pytest.approx(1.5))
    profile = np.array([1.0, 2.0, 3.0])
    expected = (0.0 + 4.0 + 18.0) / 14.0
    assert gradient_center_of_mass_px(profile) == pytest.approx(expected)


def test_gradient_centroid_rejects_zero_non_planar_negative_or_nonfinite_profiles():
    for profile in (
        np.zeros(4), np.array([[1.0, 2.0]]), np.array([1.0, -2.0]),
        np.array([1.0, np.nan]),
    ):
        with pytest.raises(ValueError):
            gradient_center_of_mass_px(profile)

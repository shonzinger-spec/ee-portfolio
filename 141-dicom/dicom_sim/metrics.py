"""Small numeric metrics, independent of the filter implementation."""

from __future__ import annotations

import numpy as np

from .image_ops import validate_image


def mean_squared_error(reference_intensity: object, test_intensity: object) -> float:
    reference = validate_image(reference_intensity, name="reference_intensity")
    test = validate_image(test_intensity, name="test_intensity")
    if reference.shape != test.shape:
        raise ValueError("reference and test shapes must match")
    difference = test - reference
    return float(np.mean(difference * difference))


def peak_signal_to_noise_ratio_db(
    reference_intensity: object, test_intensity: object, intensity_range: float
) -> float:
    """PSNR = 10 log10(intensity_range^2 / MSE); identical planes give inf."""

    if not np.isfinite(intensity_range) or intensity_range <= 0.0:
        raise ValueError("intensity_range must be finite and positive")
    mse = mean_squared_error(reference_intensity, test_intensity)
    if mse == 0.0:
        return float("inf")
    return float(10.0 * np.log10(float(intensity_range) ** 2 / mse))


def regional_peak_signal_to_noise_ratio_db(
    reference_intensity: object,
    test_intensity: object,
    region_mask: object,
    intensity_range: float,
) -> float:
    """PSNR over an explicit 2-D region, rejecting an empty mask."""

    reference = validate_image(reference_intensity, name="reference_intensity")
    test = validate_image(test_intensity, name="test_intensity")
    mask = np.asarray(region_mask)
    if reference.shape != test.shape or mask.shape != reference.shape:
        raise ValueError("reference, test, and region mask shapes must match")
    if mask.dtype != np.bool_:
        raise ValueError("region_mask must be Boolean")
    if not np.any(mask):
        raise ValueError("region_mask must select at least one pixel")
    if not np.isfinite(intensity_range) or intensity_range <= 0.0:
        raise ValueError("intensity_range must be finite and positive")
    difference = test[mask] - reference[mask]
    mse = float(np.mean(difference * difference))
    if mse == 0.0:
        return float("inf")
    return float(10.0 * np.log10(float(intensity_range) ** 2 / mse))


def gradient_center_of_mass_px(gradient_magnitude_per_px: object) -> float:
    """Sub-pixel edge location x = sum(x*m^2)/sum(m^2) on a 1-D profile."""

    profile = np.asarray(gradient_magnitude_per_px, dtype=np.float64)
    if profile.ndim != 1 or profile.size == 0:
        raise ValueError("gradient profile must be a non-empty 1-D array")
    if not np.all(np.isfinite(profile)) or np.any(profile < 0.0):
        raise ValueError("gradient profile must be finite and non-negative")
    weights = profile * profile
    weight_sum = float(np.sum(weights))
    if weight_sum == 0.0:
        raise ValueError("gradient profile has no edge energy")
    coordinate_px = np.arange(profile.size, dtype=np.float64)
    return float(np.sum(coordinate_px * weights) / weight_sum)

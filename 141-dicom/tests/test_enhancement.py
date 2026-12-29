"""Hand-computed enhancement and status-flag tests."""

from __future__ import annotations

import numpy as np
import pytest

from dicom_sim.enhancement import (
    EnhancementConfig,
    bone_boundary_sharpen,
    enhance_slice,
)
from dicom_sim.image_ops import gaussian_blur, sobel_gradients


def test_default_configuration_is_frozen_design_shape():
    config = EnhancementConfig()
    assert (config.kernel_sigma_px, config.boundary_mode,
            config.bone_threshold_intensity, config.edge_gain,
            config.edge_magnitude_threshold_per_px) == (
        1.25, "reflect", 300.0, 0.45, 0.0)


def test_bone_boundary_sharpen_hand_known_answer_and_thresholds():
    base = np.array([[100.0, 400.0], [500.0, 100.0]])
    magnitude = np.array([[10.0, 20.0], [30.0, 40.0]])
    sharpened, mask = bone_boundary_sharpen(
        base, magnitude, bone_threshold_intensity=300.0,
        edge_gain=0.5, edge_magnitude_threshold_per_px=15.0,
    )
    assert np.array_equal(mask, [[False, True], [True, False]])
    assert np.array_equal(sharpened, [[100.0, 410.0], [515.0, 100.0]])
    at_threshold, threshold_mask = bone_boundary_sharpen(
        np.array([[299.0, 300.0]]), np.array([[1.0, 1.0]]),
        bone_threshold_intensity=300.0, edge_gain=1.0,
    )
    assert threshold_mask.tolist() == [[False, True]]
    assert at_threshold.tolist() == [[299.0, 301.0]]
    at_edge_threshold, edge_mask = bone_boundary_sharpen(
        np.array([[500.0, 500.0]]), np.array([[9.0, 10.0]]),
        bone_threshold_intensity=300.0, edge_gain=1.0,
        edge_magnitude_threshold_per_px=10.0,
    )
    assert edge_mask.tolist() == [[False, True]]
    assert at_edge_threshold.tolist() == [[500.0, 510.0]]


def test_enhancement_adds_only_inside_active_bone_side_mask():
    image = np.zeros((9, 11))
    image[:, 6:] = 1000.0
    result = enhance_slice(image, EnhancementConfig(
        bone_threshold_intensity=300.0, edge_gain=0.5,
        edge_magnitude_threshold_per_px=1.0,
    ))
    addition = result.sharpened_intensity - result.smoothed_intensity
    assert np.max(np.abs(addition[~result.active_bone_boundary_mask])) == 0.0
    assert np.any(result.active_bone_boundary_mask)
    assert np.mean(addition[result.active_bone_boundary_mask]) > 0.0


def test_enhancement_smooths_before_measuring_gradients():
    image = np.zeros((10, 12))
    image[:, 7:] = 1000.0
    config = EnhancementConfig(edge_gain=0.0)
    result = enhance_slice(image, config)
    smoothed = gaussian_blur(image, config.kernel_sigma_px, config.boundary_mode)
    reference = sobel_gradients(smoothed, config.boundary_mode)
    assert np.array_equal(result.smoothed_intensity, smoothed)
    assert np.array_equal(
        result.gradient.gradient_magnitude_per_px,
        reference.gradient_magnitude_per_px,
    )


def test_edge_gain_zero_and_unclipped_float_output():
    step = np.zeros((7, 8))
    step[:, 5:] = 1000.0
    zero_gain = enhance_slice(step, EnhancementConfig(edge_gain=0.0))
    assert np.array_equal(
        zero_gain.sharpened_intensity, zero_gain.smoothed_intensity
    )
    strong = enhance_slice(step, EnhancementConfig(
        edge_gain=4.0, edge_magnitude_threshold_per_px=0.0,
    ))
    assert float(np.max(strong.sharpened_intensity)) > 1000.0


def test_constant_one_pixel_and_bone_free_slices_report_explicit_flags():
    black = enhance_slice(np.zeros((6, 7)), EnhancementConfig(
        bone_threshold_intensity=300.0, edge_gain=0.5))
    white = enhance_slice(np.full((6, 7), 1000.0), EnhancementConfig(
        bone_threshold_intensity=300.0, edge_gain=0.5))
    assert "CONSTANT_INPUT" in black.status_flags
    assert "NO_BONE_PIXELS" in black.status_flags
    assert np.all(black.sharpened_intensity == 0.0)
    assert "CONSTANT_INPUT" in white.status_flags
    assert np.all(white.sharpened_intensity == 1000.0)
    one = enhance_slice(np.array([[5.0]]), EnhancementConfig(
        kernel_sigma_px=2.0, bone_threshold_intensity=1.0))
    assert "SINGLE_PIXEL_AXIS" in one.status_flags
    assert one.smoothed_intensity.shape == (1, 1)
    np.testing.assert_allclose(one.smoothed_intensity, 5.0, rtol=0.0, atol=1e-12)
    tissue = enhance_slice(np.full((6, 7), 100.0), EnhancementConfig(
        bone_threshold_intensity=300.0, edge_gain=0.5))
    assert {"NO_BONE_PIXELS", "NO_ACTIVE_BOUNDARIES"}.issubset(tissue.status_flags)


def test_original_input_is_copied_not_aliased():
    image = np.zeros((8, 8))
    image[:, 5:] = 900.0
    result = enhance_slice(image, EnhancementConfig())
    image[0, 0] = -99.0
    assert result.original_intensity[0, 0] == 0.0


def test_invalid_enhancement_configurations_are_rejected():
    cases = (
        {"kernel_sigma_px": 0.0}, {"kernel_sigma_px": -1.0},
        {"kernel_sigma_px": 33.0}, {"kernel_sigma_px": float("nan")},
        {"kernel_sigma_px": True}, {"boundary_mode": "invented"},
        {"bone_threshold_intensity": float("inf")}, {"edge_gain": -0.1},
        {"edge_gain": 4.1}, {"edge_gain": float("nan")},
        {"edge_magnitude_threshold_per_px": -1.0},
        {"edge_magnitude_threshold_per_px": float("inf")},
    )
    rejected = 0
    for kwargs in cases:
        try:
            EnhancementConfig(**kwargs)
        except ValueError:
            rejected += 1
    assert rejected == len(cases)


def test_bone_sharpen_rejects_bad_magnitude_or_shape():
    with pytest.raises(ValueError):
        bone_boundary_sharpen(
            np.array([[500.0]]), np.array([[-1.0]]),
            bone_threshold_intensity=300.0, edge_gain=0.5)
    with pytest.raises(ValueError):
        bone_boundary_sharpen(
            np.ones((2, 2)), np.ones((3, 3)),
            bone_threshold_intensity=0.0, edge_gain=1.0)

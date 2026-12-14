"""Hand-computed unit and regression tests for the library-free 2-D filters."""

from __future__ import annotations

import math

import numpy as np
import pytest

from dicom_sim.image_ops import (
    ImageValidationError,
    KernelValidationError,
    convolve2d,
    gaussian_blur,
    gaussian_blur_full2d,
    gaussian_kernel_1d,
    pad_image,
    separable_convolve,
    sobel_gradients,
    validate_image,
)


def test_gaussian_kernel_matches_hand_weights_and_truncation_rule():
    half = gaussian_kernel_1d(0.5)
    offsets = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    expected = np.exp(-offsets**2 / 0.5)
    assert half.shape == (5,)
    assert np.allclose(half, expected / expected.sum(), rtol=0.0, atol=1e-16)
    quarter = gaussian_kernel_1d(0.25)
    raw = np.exp(-np.array([1.0, 0.0, 1.0]) / 0.125)
    assert np.allclose(quarter, raw / raw.sum(), rtol=0.0, atol=1e-16)
    one_point_two_five = gaussian_kernel_1d(1.25)
    assert one_point_two_five.shape == (9,)
    assert np.array_equal(one_point_two_five, one_point_two_five[::-1])
    assert abs(float(one_point_two_five.sum()) - 1.0) <= 2.0e-15


def test_gaussian_kernel_rejects_invalid_sigma_values():
    for sigma in (0.0, -1.0, 33.0, float("nan"), float("inf"), "1.0", True):
        with pytest.raises(ValueError):
            gaussian_kernel_1d(sigma)


def test_convolve2d_hand_known_answer_and_impulse_response():
    image = np.array([[1.0, 2.0], [3.0, 4.0]])
    kernel = np.arange(1.0, 10.0).reshape(3, 3)
    assert np.array_equal(
        convolve2d(image, kernel, "zero"), [[23.0, 33.0], [53.0, 63.0]]
    )
    impulse = np.zeros((5, 5))
    impulse[2, 2] = 1.0
    actual = convolve2d(impulse, kernel, "zero")
    assert np.array_equal(actual[1:4, 1:4], kernel)
    assert np.count_nonzero(actual) == 9


def test_convolve2d_off_centre_impulse_reveals_kernel_orientation():
    # Same-mode convolution flips the kernel in the sliding window: a tap one
    # column right of centre lands one column right of an off-centre impulse.
    # Cross-correlation would put it one column left instead.
    image = np.zeros((3, 3))
    image[1, 1] = 1.0
    kernel = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 7.0], [0.0, 0.0, 0.0]])
    actual = convolve2d(image, kernel, "zero")
    assert actual[1, 2] == pytest.approx(7.0)
    assert actual[1, 0] == 0.0


def test_constant_image_zero_boundary_shows_edge_loss():
    actual = convolve2d(np.full((4, 5), 3.0), np.full((3, 3), 1.0 / 9.0), "zero")
    assert actual[1:-1, 1:-1] == pytest.approx(3.0)
    assert actual[0, 0] == pytest.approx(3.0 * 4.0 / 9.0)


def test_separable_gaussian_equals_full_two_dimensional_gaussian_in_all_modes():
    image = np.arange(13.0 * 11.0).reshape(13, 11) / 5.0 - 2.0
    kernel = gaussian_kernel_1d(1.1)
    for boundary_mode in ("zero", "replicate", "reflect"):
        direct = gaussian_blur_full2d(image, 1.1, boundary_mode)
        separable = separable_convolve(image, kernel, kernel, boundary_mode)
        assert np.max(np.abs(direct - separable)) <= 2.0e-12


def test_gaussian_blur_preserves_constant_plane_with_replicate_boundary():
    actual = gaussian_blur(np.full((6, 7), 12.5), 1.3, "replicate")
    assert np.max(np.abs(actual - 12.5)) <= 2.0e-15


def test_padding_hand_answers_and_radius_larger_than_image():
    row = np.array([[1.0, 2.0]])
    assert np.array_equal(pad_image(row, 0, 2, "reflect"),
                          [[1.0, 2.0, 1.0, 2.0, 1.0, 2.0]])
    assert np.array_equal(pad_image(row, 0, 2, "replicate"),
                          [[1.0, 1.0, 1.0, 2.0, 2.0, 2.0]])
    assert np.array_equal(pad_image(row, 0, 1, "zero"), [[0.0, 1.0, 2.0, 0.0]])
    padded = pad_image(np.array([[2.0], [5.0]]), 4, 0, "reflect")
    assert padded.shape == (10, 1)
    assert np.array_equal(
        padded[:, 0], [2.0, 5.0, 2.0, 5.0, 2.0, 5.0, 2.0, 5.0, 2.0, 5.0]
    )
    assert np.array_equal(pad_image(np.array([[7.0]]), 2, 0, "reflect"),
                          np.full((5, 1), 7.0))


def test_image_validation_rejects_bad_inputs_and_accepts_hu_floats():
    for bad_image in (
        np.array([[np.nan, 1.0]]), np.array([[np.inf, 1.0]]), np.zeros(3),
        np.empty((0, 2)), np.zeros((2, 2, 2)), "not an array",
    ):
        with pytest.raises(ImageValidationError):
            validate_image(bad_image)
    image = validate_image(np.array([[0.5, -12.25]]))
    assert image.dtype == np.float64


def test_kernel_and_boundary_validation_rejects_unsupported_filters():
    for bad_kernel in (
        np.ones((2, 2)), np.ones((3, 2)), np.array([[np.nan]]),
        np.array([[np.inf]]), np.empty((0, 1)),
    ):
        with pytest.raises(KernelValidationError):
            validate_kernel_public(bad_kernel)
    with pytest.raises(ValueError):
        convolve2d(np.ones((2, 2)), np.ones((1, 1)), "circular")
    with pytest.raises(ValueError):
        pad_image(np.ones((2, 2)), 1, 1, "mirror")


def validate_kernel_public(kernel):
    # convolve2d owns kernel validation; a 1x1 image uses it directly.
    return convolve2d(np.array([[1.0]]), kernel, "zero")


def test_one_pixel_axes_support_kernel_radius_six():
    row = gaussian_blur(np.arange(7.0)[None, :], 2.0, "reflect")
    column = gaussian_blur(np.arange(7.0)[:, None], 2.0, "replicate")
    assert row.shape == (1, 7)
    assert column.shape == (7, 1)
    assert np.all(np.isfinite(row)) and np.all(np.isfinite(column))
    assert np.array_equal(gaussian_blur(np.array([[4.0]]), 2.0), [[4.0]])


def test_sobel_horizontal_and_vertical_steps_match_analytic_gradients():
    step = np.repeat(np.array([[0.0, 0.0, 8.0, 8.0, 8.0]]), 5, axis=0)
    horizontal = sobel_gradients(step, "reflect")
    assert horizontal.gradient_x_per_px[2, 1:3] == pytest.approx([4.0, 4.0])
    assert horizontal.gradient_x_per_px[2, 0] == pytest.approx(0.0)
    assert horizontal.gradient_y_per_px[2, 1] == pytest.approx(0.0)
    assert horizontal.gradient_direction_rad[2, 1] == pytest.approx(0.0)
    vertical = sobel_gradients(step.T, "reflect")
    assert vertical.gradient_y_per_px[1, 2] == pytest.approx(4.0)
    assert vertical.gradient_direction_rad[1, 2] == pytest.approx(math.pi / 2.0)


def test_sobel_flat_image_is_exactly_zero():
    gradient = sobel_gradients(np.full((5, 6), 123.0), "reflect")
    assert np.array_equal(gradient.gradient_x_per_px, np.zeros((5, 6)))
    assert np.array_equal(gradient.gradient_y_per_px, np.zeros((5, 6)))
    assert np.array_equal(gradient.gradient_magnitude_per_px, np.zeros((5, 6)))


def test_gradient_magnitude_is_hypot_of_components():
    image = np.zeros((5, 5))
    image[:, 3:] = 8.0
    image[3:, :] = 8.0
    gradient = sobel_gradients(image, "reflect")
    assert np.array_equal(
        gradient.gradient_magnitude_per_px,
        np.hypot(gradient.gradient_x_per_px, gradient.gradient_y_per_px),
    )

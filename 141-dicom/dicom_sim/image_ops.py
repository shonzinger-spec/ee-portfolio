"""Small, explicit 2-D spatial filters for synthetic slice arrays.

No imaging or signal-processing library is used here.  Convolution is evaluated
as a sum of shifted array slices, one shifted slice per kernel tap.  The kernel
is reversed on both axes, so ``convolve2d`` implements mathematical convolution
rather than silently substituting correlation.

Array values are generic linear intensities.  For the CT phantom they are HU;
for the MRI-shaped phantom they are arbitrary display units, not HU.
"""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Real

import numpy as np

BOUNDARY_MODES = frozenset({"zero", "replicate", "reflect"})
MAX_KERNEL_SIGMA_PX = 32.0

# These are *convolution* kernels (the usual displayed Sobel correlation
# kernels reversed on both axes).  Division by 8 makes a step of height h
# produce h/2 at each of the two adjacent samples, consistent with a central
# difference on a smoothed 3-pixel neighbourhood.
SOBEL_X_CONVOLUTION_KERNEL = np.array(
    [[1.0, 0.0, -1.0], [2.0, 0.0, -2.0], [1.0, 0.0, -1.0]]
) / 8.0
SOBEL_Y_CONVOLUTION_KERNEL = np.array(
    [[1.0, 2.0, 1.0], [0.0, 0.0, 0.0], [-1.0, -2.0, -1.0]]
) / 8.0


class ImageValidationError(ValueError):
    """The slice shape or values cannot be processed without ambiguity."""


class KernelValidationError(ValueError):
    """A kernel has an unsupported shape, extent, or value."""


def validate_image(pixel_intensity: object, *, name: str = "pixel_intensity") -> np.ndarray:
    """Return a float64 view/copy of a finite, non-empty 2-D array.

    NaN and infinity are rejected instead of being allowed to spread through
    every kernel neighbourhood.  Non-integer finite intensities are valid.
    """

    try:
        image = np.asarray(pixel_intensity, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ImageValidationError(f"{name} must be convertible to float64") from exc
    if image.ndim != 2:
        raise ImageValidationError(f"{name} must be 2-D; got {image.ndim} dimensions")
    if image.shape[0] == 0 or image.shape[1] == 0:
        raise ImageValidationError(f"{name} must not have an empty axis")
    if not np.all(np.isfinite(image)):
        raise ImageValidationError(f"{name} contains NaN or infinity")
    return image


def validate_kernel(kernel: object, *, name: str = "kernel") -> np.ndarray:
    """Validate a finite 2-D kernel with odd extent on both axes."""

    try:
        array = np.asarray(kernel, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise KernelValidationError(f"{name} must be convertible to float64") from exc
    if array.ndim != 2:
        raise KernelValidationError(f"{name} must be 2-D")
    if array.shape[0] == 0 or array.shape[1] == 0:
        raise KernelValidationError(f"{name} must not be empty")
    if array.shape[0] % 2 == 0 or array.shape[1] % 2 == 0:
        raise KernelValidationError(
            f"{name} extents must both be odd; got {array.shape}"
        )
    if not np.all(np.isfinite(array)):
        raise KernelValidationError(f"{name} contains NaN or infinity")
    return array


def _boundary_indices(length: int, radius: int, boundary_mode: str) -> np.ndarray:
    """Map padded coordinates to source indices for replicate/reflect modes.

    Reflect means ``c b | a b c d | c b`` (edge sample not repeated).  The
    modulo form supports a radius larger than the image and a one-pixel axis.
    """

    coordinates = np.arange(-radius, length + radius, dtype=np.int64)
    if boundary_mode == "replicate":
        return np.clip(coordinates, 0, length - 1)
    if length == 1:
        return np.zeros_like(coordinates)
    period = 2 * (length - 1)
    folded = np.mod(coordinates, period)
    return np.where(folded < length, folded, period - folded).astype(np.int64)


def pad_image(
    pixel_intensity: object, radius_y: int, radius_x: int, boundary_mode: str = "reflect"
) -> np.ndarray:
    """Pad a slice with explicit zero, replicate, or reflect semantics."""

    image = validate_image(pixel_intensity)
    if boundary_mode not in BOUNDARY_MODES:
        raise ValueError(f"boundary_mode must be one of {sorted(BOUNDARY_MODES)}")
    for radius, axis_name in ((radius_y, "radius_y"), (radius_x, "radius_x")):
        if isinstance(radius, bool) or not isinstance(radius, (int, np.integer)):
            raise ValueError(f"{axis_name} must be an integer")
        if radius < 0:
            raise ValueError(f"{axis_name} must be non-negative")
    if boundary_mode == "zero":
        padded = np.zeros(
            (image.shape[0] + 2 * radius_y, image.shape[1] + 2 * radius_x),
            dtype=np.float64,
        )
        padded[radius_y : radius_y + image.shape[0], radius_x : radius_x + image.shape[1]] = image
        return padded
    row_indices = _boundary_indices(image.shape[0], radius_y, boundary_mode)
    column_indices = _boundary_indices(image.shape[1], radius_x, boundary_mode)
    return image[row_indices[:, None], column_indices[None, :]]


def convolve2d(
    pixel_intensity: object, kernel: object, boundary_mode: str = "reflect"
) -> np.ndarray:
    """Convolve an image directly: y[i,j] = sum K[u,v] X[i-u,j-v].

    With zero-based padded coordinates the implementation evaluates
    ``sum(K flipped[u,v] * Xpad[i+u,j+v])``.  Odd rectangular kernels are
    supported; even kernels are rejected because they have no central tap.
    """

    image = validate_image(pixel_intensity)
    weights = validate_kernel(kernel)
    if boundary_mode not in BOUNDARY_MODES:
        raise ValueError(f"boundary_mode must be one of {sorted(BOUNDARY_MODES)}")
    radius_y, radius_x = weights.shape[0] // 2, weights.shape[1] // 2
    padded = pad_image(image, radius_y, radius_x, boundary_mode)
    flipped = weights[::-1, ::-1]
    rows, columns = image.shape
    output = np.zeros_like(image, dtype=np.float64)
    for kernel_row in range(weights.shape[0]):
        for kernel_column in range(weights.shape[1]):
            weight = flipped[kernel_row, kernel_column]
            if weight != 0.0:
                output += weight * padded[
                    kernel_row : kernel_row + rows,
                    kernel_column : kernel_column + columns,
                ]
    return output


def _validate_1d_kernel(kernel: object, *, name: str) -> np.ndarray:
    try:
        array = np.asarray(kernel, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise KernelValidationError(f"{name} must be convertible to float64") from exc
    if array.ndim != 1 or array.size == 0:
        raise KernelValidationError(f"{name} must be a non-empty 1-D kernel")
    if array.size % 2 == 0:
        raise KernelValidationError(f"{name} length must be odd")
    if not np.all(np.isfinite(array)):
        raise KernelValidationError(f"{name} contains NaN or infinity")
    return array


def separable_convolve(
    pixel_intensity: object,
    row_kernel: object,
    column_kernel: object,
    boundary_mode: str = "reflect",
) -> np.ndarray:
    """Apply horizontal then vertical 1-D convolution, preserving float64."""

    row = _validate_1d_kernel(row_kernel, name="row_kernel")
    column = _validate_1d_kernel(column_kernel, name="column_kernel")
    horizontal = convolve2d(pixel_intensity, row[None, :], boundary_mode)
    return convolve2d(horizontal, column[:, None], boundary_mode)


def _normalise_weights(weights: np.ndarray) -> np.ndarray:
    """Normalise DC gain to one; isolated by name for the negative gate."""

    weight_sum = float(np.sum(weights))
    if not np.isfinite(weight_sum) or weight_sum <= 0.0:
        raise KernelValidationError("Gaussian weights have an invalid sum")
    return weights / weight_sum


def gaussian_kernel_1d(kernel_sigma_px: Real) -> np.ndarray:
    """Return the sampled Gaussian g[x] = exp(-x^2/(2 sigma^2))/sum(g).

    The truncation radius is ceil(3*sigma) pixels.  A finite implementation cap
    of 32 px rejects unreasonable requests before allocating a large kernel;
    radii larger than an image axis remain perfectly valid.
    """

    if isinstance(kernel_sigma_px, bool) or not isinstance(kernel_sigma_px, Real):
        raise ValueError("kernel_sigma_px must be a real number")
    sigma = float(kernel_sigma_px)
    if not np.isfinite(sigma) or sigma <= 0.0:
        raise ValueError("kernel_sigma_px must be finite and greater than zero")
    if sigma > MAX_KERNEL_SIGMA_PX:
        raise ValueError(
            f"kernel_sigma_px exceeds the {MAX_KERNEL_SIGMA_PX:g} px implementation cap"
        )
    radius = int(np.ceil(3.0 * sigma))
    offset_px = np.arange(-radius, radius + 1, dtype=np.float64)
    unnormalised = np.exp(-(offset_px**2) / (2.0 * sigma**2))
    return _normalise_weights(unnormalised)


def gaussian_blur(
    pixel_intensity: object, kernel_sigma_px: Real, boundary_mode: str = "reflect"
) -> np.ndarray:
    """Separable Gaussian smoothing, rows then columns."""

    image = validate_image(pixel_intensity)
    kernel = gaussian_kernel_1d(kernel_sigma_px)
    return separable_convolve(image, kernel, kernel, boundary_mode)


def gaussian_blur_full2d(
    pixel_intensity: object, kernel_sigma_px: Real, boundary_mode: str = "reflect"
) -> np.ndarray:
    """Reference path using the explicit 2-D outer-product Gaussian kernel."""

    image = validate_image(pixel_intensity)
    kernel = gaussian_kernel_1d(kernel_sigma_px)
    return convolve2d(image, np.outer(kernel, kernel), boundary_mode)


@dataclass(frozen=True)
class GradientResult:
    """Sobel derivatives in input-intensity units per pixel."""

    gradient_x_per_px: np.ndarray
    gradient_y_per_px: np.ndarray
    gradient_magnitude_per_px: np.ndarray
    gradient_direction_rad: np.ndarray


def sobel_gradients(
    pixel_intensity: object, boundary_mode: str = "reflect"
) -> GradientResult:
    """Return Sobel Gx, Gy, hypot(Gx,Gy), and atan2(Gy,Gx)."""

    image = validate_image(pixel_intensity)
    gradient_x = convolve2d(image, SOBEL_X_CONVOLUTION_KERNEL, boundary_mode)
    gradient_y = convolve2d(image, SOBEL_Y_CONVOLUTION_KERNEL, boundary_mode)
    return GradientResult(
        gradient_x_per_px=gradient_x,
        gradient_y_per_px=gradient_y,
        gradient_magnitude_per_px=np.hypot(gradient_x, gradient_y),
        gradient_direction_rad=np.arctan2(gradient_y, gradient_x),
    )

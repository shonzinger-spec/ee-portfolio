"""Gaussian + Sobel enhancement pipeline with explicit status flags."""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Real

import numpy as np

from .image_ops import (
    BOUNDARY_MODES,
    GradientResult,
    gaussian_blur,
    sobel_gradients,
    validate_image,
)


@dataclass(frozen=True)
class EnhancementConfig:
    """Filter parameters; intensity thresholds use the input array's units."""

    kernel_sigma_px: float = 1.25
    boundary_mode: str = "reflect"
    bone_threshold_intensity: float = 300.0
    edge_gain: float = 0.45
    edge_magnitude_threshold_per_px: float = 0.0

    def __post_init__(self) -> None:
        real_fields = (
            "kernel_sigma_px",
            "bone_threshold_intensity",
            "edge_gain",
            "edge_magnitude_threshold_per_px",
        )
        for field_name in real_fields:
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"{field_name} must be a real number")
            if not np.isfinite(float(value)):
                raise ValueError(f"{field_name} must be finite")
        if self.kernel_sigma_px <= 0.0 or self.kernel_sigma_px > 32.0:
            raise ValueError("kernel_sigma_px must be in (0, 32]")
        if self.boundary_mode not in BOUNDARY_MODES:
            raise ValueError(f"boundary_mode must be one of {sorted(BOUNDARY_MODES)}")
        if not 0.0 <= self.edge_gain <= 4.0:
            raise ValueError("edge_gain must be in [0, 4]")
        if self.edge_magnitude_threshold_per_px < 0.0:
            raise ValueError("edge_magnitude_threshold_per_px must be non-negative")


@dataclass(frozen=True)
class EnhancementResult:
    """All intermediate planes, kept for audit and figures."""

    original_intensity: np.ndarray
    smoothed_intensity: np.ndarray
    gradient: GradientResult
    active_bone_boundary_mask: np.ndarray
    sharpened_intensity: np.ndarray
    status_flags: frozenset[str]


def bone_boundary_sharpen(
    smoothed_intensity: object,
    gradient_magnitude_per_px: object,
    *,
    bone_threshold_intensity: float,
    edge_gain: float,
    edge_magnitude_threshold_per_px: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Add gain*magnitude only on the high-intensity side of a boundary.

    S[i,j] = B[i,j] + a M[i,j] 1[B[i,j] >= T, M[i,j] >= Mmin].

    The float plane is not clipped: display windows are a separate operation,
    and clipping here would hide the actual enhancement arithmetic.
    """

    base = validate_image(smoothed_intensity, name="smoothed_intensity")
    magnitude = validate_image(
        gradient_magnitude_per_px, name="gradient_magnitude_per_px"
    )
    if base.shape != magnitude.shape:
        raise ValueError("gradient magnitude shape must match the smoothed image")
    for value, name in (
        (bone_threshold_intensity, "bone_threshold_intensity"),
        (edge_gain, "edge_gain"),
        (edge_magnitude_threshold_per_px, "edge_magnitude_threshold_per_px"),
    ):
        if isinstance(value, bool) or not isinstance(value, Real) or not np.isfinite(value):
            raise ValueError(f"{name} must be a finite real number")
    if edge_gain < 0.0:
        raise ValueError("edge_gain must be non-negative")
    if edge_magnitude_threshold_per_px < 0.0:
        raise ValueError("edge_magnitude_threshold_per_px must be non-negative")
    if np.any(magnitude < 0.0):
        raise ValueError("gradient magnitude must be non-negative")
    mask = (base >= bone_threshold_intensity) & (
        magnitude >= edge_magnitude_threshold_per_px
    )
    sharpened = base + edge_gain * magnitude * mask
    if not np.all(np.isfinite(sharpened)):
        raise FloatingPointError("bone-boundary sharpening produced non-finite output")
    return sharpened, mask


def enhance_slice(
    pixel_intensity: object, config: EnhancementConfig = EnhancementConfig()
) -> EnhancementResult:
    """Smooth, measure gradients on the smoothed plane, then sharpen bone."""

    if not isinstance(config, EnhancementConfig):
        raise TypeError("config must be an EnhancementConfig")
    image = validate_image(pixel_intensity)
    smoothed = gaussian_blur(image, config.kernel_sigma_px, config.boundary_mode)
    gradient = sobel_gradients(smoothed, config.boundary_mode)
    sharpened, active_mask = bone_boundary_sharpen(
        smoothed,
        gradient.gradient_magnitude_per_px,
        bone_threshold_intensity=config.bone_threshold_intensity,
        edge_gain=config.edge_gain,
        edge_magnitude_threshold_per_px=config.edge_magnitude_threshold_per_px,
    )
    flags: set[str] = set()
    if float(np.ptp(image)) == 0.0:
        flags.add("CONSTANT_INPUT")
    if 1 in image.shape:
        flags.add("SINGLE_PIXEL_AXIS")
    if not np.any(smoothed >= config.bone_threshold_intensity):
        flags.add("NO_BONE_PIXELS")
    if not np.any(active_mask):
        flags.add("NO_ACTIVE_BOUNDARIES")
    return EnhancementResult(
        original_intensity=image.copy(),
        smoothed_intensity=smoothed,
        gradient=gradient,
        active_bone_boundary_mask=active_mask,
        sharpened_intensity=sharpened,
        status_flags=frozenset(flags),
    )

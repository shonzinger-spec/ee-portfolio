"""Simulated DICOM-shaped spatial filtering and metadata scrubbing."""

from .enhancement import EnhancementConfig, EnhancementResult, enhance_slice
from .image_ops import (
    convolve2d,
    gaussian_blur,
    gaussian_blur_full2d,
    gaussian_kernel_1d,
    sobel_gradients,
)
from .metadata import AnonymizationResult, anonymize_metadata, derive_patient_pseudonym
from .phantom import SyntheticSlice, synthesize_slice

__all__ = [
    "AnonymizationResult",
    "EnhancementConfig",
    "EnhancementResult",
    "SyntheticSlice",
    "anonymize_metadata",
    "convolve2d",
    "derive_patient_pseudonym",
    "enhance_slice",
    "gaussian_blur",
    "gaussian_blur_full2d",
    "gaussian_kernel_1d",
    "sobel_gradients",
    "synthesize_slice",
]

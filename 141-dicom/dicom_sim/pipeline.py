"""Composition of pixel enhancement and metadata-only scrubbing."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .enhancement import EnhancementConfig, EnhancementResult, enhance_slice
from .metadata import AnonymizationResult, anonymize_metadata
from .phantom import SyntheticSlice


@dataclass(frozen=True)
class PipelineResult:
    enhancement: EnhancementResult
    anonymization: AnonymizationResult
    anonymization_pixel_max_abs_delta: float


def process_synthetic_slice(
    synthetic_slice: SyntheticSlice,
    enhancement_config: EnhancementConfig,
    pseudonym_key: bytes,
) -> PipelineResult:
    """Run both paths; metadata scrubbing never receives the pixel array."""

    enhancement = enhance_slice(synthetic_slice.pixel_intensity, enhancement_config)
    pixels_before = synthetic_slice.pixel_intensity.copy()
    anonymization = anonymize_metadata(synthetic_slice.metadata, pseudonym_key)
    pixel_delta = float(
        np.max(np.abs(synthetic_slice.pixel_intensity - pixels_before))
    )
    return PipelineResult(enhancement, anonymization, pixel_delta)

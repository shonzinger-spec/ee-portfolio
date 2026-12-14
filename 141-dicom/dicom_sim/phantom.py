"""Seeded CT/MRI-shaped digital phantoms; no patient or DICOM file input."""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Real

import numpy as np

from .metadata import make_tag

DESIGN_SEEDS = frozenset(range(8090, 8100))


@dataclass(frozen=True)
class SyntheticSlice:
    pixel_intensity: np.ndarray
    clean_pixel_intensity: np.ndarray
    metadata: dict
    modality: str
    intensity_unit: str
    seed: int
    slice_thickness_mm: float
    pixel_spacing_mm: tuple[float, float]

    @property
    def pixel_intensity_hu(self) -> np.ndarray:
        if self.intensity_unit != "HU":
            raise AttributeError("MRI-shaped pixels are arbitrary units, not HU")
        return self.pixel_intensity

    @property
    def pixel_intensity_au(self) -> np.ndarray:
        if self.intensity_unit != "arbitrary":
            raise AttributeError("CT pixels are HU, not MRI arbitrary units")
        return self.pixel_intensity

    @property
    def intensity_range(self) -> float:
        return float(np.ptp(self.clean_pixel_intensity))


def _ellipse(x: np.ndarray, y: np.ndarray, radius_x: float, radius_y: float) -> np.ndarray:
    return (x / radius_x) ** 2 + (y / radius_y) ** 2 <= 1.0


def synthetic_metadata(modality: str, size_px: int) -> dict:
    """Populate deliberately fictional identity and technical attributes."""

    patient_id = f"PATIENT-{modality}-01"
    metadata = {
        "(0008,0018)": make_tag("0008", "0018", "UI", "2.25.999999999999999999"),
        "(0008,0020)": make_tag("0008", "0020", "DA", "20300102"),
        "(0008,0050)": make_tag("0008", "0050", "SH", "PHANTOM-ACCESSION-01"),
        "(0008,0060)": make_tag("0008", "0060", "CS", modality),
        "(0008,0080)": make_tag("0008", "0080", "LO", "PHANTOM IMAGING CENTRE"),
        "(0008,0090)": make_tag("0008", "0090", "PN", "PHANTOM^REFERRER"),
        "(0010,0010)": make_tag("0010", "0010", "PN", "PHANTOM^ALICE"),
        "(0010,0020)": make_tag("0010", "0020", "LO", patient_id),
        "(0010,0030)": make_tag("0010", "0030", "DA", "20300102"),
        "(0010,0040)": make_tag("0010", "0040", "CS", "O"),
        "(0010,1000)": make_tag("0010", "1000", "LO", "PHANTOM-OTHER-ID"),
        "(0010,1040)": make_tag("0010", "1040", "LT", "999 SYNTHETIC AVENUE"),
        "(0018,0050)": make_tag("0018", "0050", "DS", "2.5"),
        "(0020,000D)": make_tag("0020", "000D", "UI", "2.25.999999999999999998"),
        "(0020,000E)": make_tag("0020", "000E", "UI", "2.25.999999999999999997"),
        "(0020,4000)": make_tag(
            "0020", "4000", "ST",
            "PHANTOM^ALICE; synthetic pixels only; acquisition 20300102",
        ),
        "(0028,0002)": make_tag("0028", "0002", "US", 1),
        "(0028,0004)": make_tag("0028", "0004", "CS", "MONOCHROME2"),
        "(0028,0010)": make_tag("0028", "0010", "US", size_px),
        "(0028,0011)": make_tag("0028", "0011", "US", size_px),
        "(0028,0030)": make_tag("0028", "0030", "DS", ["0.75", "0.75"]),
        "(0028,0100)": make_tag("0028", "0100", "US", 16),
        "(0028,1052)": make_tag("0028", "1052", "DS", "-1000" if modality == "CT" else "0"),
        "(0028,1053)": make_tag("0028", "1053", "DS", "1"),
        "(0011,0010)": make_tag("0011", "0010", "LO", "PHANTOM_PRIVATE_CREATOR"),
        "(0011,1001)": make_tag("0011", "1001", "ST", "PHANTOM^ALICE private note"),
    }
    if modality == "CT":
        metadata.update({
            "(0018,0060)": make_tag("0018", "0060", "DS", "120"),
            "(0028,1050)": make_tag("0028", "1050", "DS", "400"),
            "(0028,1051)": make_tag("0028", "1051", "DS", "1800"),
        })
    else:
        metadata.update({
            "(0018,0080)": make_tag("0018", "0080", "DS", "2500"),
            "(0018,0081)": make_tag("0018", "0081", "DS", "80"),
            "(0018,0087)": make_tag("0018", "0087", "DS", "3.0"),
            "(0028,1050)": make_tag("0028", "1050", "DS", "425"),
            "(0028,1051)": make_tag("0028", "1051", "DS", "850"),
        })
    return metadata


def synthesize_slice(
    modality: str,
    seed: int,
    *,
    size_px: int = 128,
    detector_noise_std: float | None = None,
    slice_thickness_mm: float = 2.5,
    pixel_spacing_mm: tuple[float, float] = (0.75, 0.75),
) -> SyntheticSlice:
    """Create one analytic tissue/bone phantom and add seeded detector noise.

    CT uses additive Gaussian HU noise.  The MRI-shaped array uses a magnitude
    (Rician) noise model in arbitrary units; its bright rim is a geometric test
    feature, not a claim about cortical-bone MR contrast.
    """

    if modality not in {"CT", "MRI"}:
        raise ValueError("modality must be 'CT' or 'MRI'")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise ValueError("seed must be an integer")
    seed = int(seed)
    if not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed must fit an unsigned 32-bit generator seed")
    if seed in DESIGN_SEEDS:
        raise ValueError("seeds 8090-8099 are a forbidden design/tuning block")
    if isinstance(size_px, bool) or not isinstance(size_px, (int, np.integer)):
        raise ValueError("size_px must be an integer")
    if not 8 <= size_px <= 256:
        raise ValueError("size_px must be in [8, 256]")
    if detector_noise_std is None:
        detector_noise_std = 20.0 if modality == "CT" else 18.0
    if (
        isinstance(detector_noise_std, bool)
        or not isinstance(detector_noise_std, Real)
        or not np.isfinite(detector_noise_std)
        or detector_noise_std < 0.0
    ):
        raise ValueError("detector_noise_std must be finite and non-negative")
    if not np.isfinite(slice_thickness_mm) or slice_thickness_mm <= 0.0:
        raise ValueError("slice_thickness_mm must be finite and positive")
    if (
        len(pixel_spacing_mm) != 2
        or any(not np.isfinite(value) or value <= 0.0 for value in pixel_spacing_mm)
    ):
        raise ValueError("pixel_spacing_mm must contain two positive finite values")

    coordinate = np.linspace(-1.0, 1.0, int(size_px), dtype=np.float64)
    x, y = np.meshgrid(coordinate, coordinate)
    outer = _ellipse(x, y, 0.82, 0.72)
    skull_outer = _ellipse(x, y, 0.7626, 0.6696)  # 0.93 * outer radii
    skull_inner = _ellipse(x, y, 0.64, 0.55)
    bone_rim = skull_outer & ~skull_inner
    left_fat = _ellipse(x + 0.29, y - 0.02, 0.13, 0.22) & skull_inner
    right_muscle = _ellipse(x - 0.31, y + 0.08, 0.11, 0.20) & skull_inner
    ventricle_left = _ellipse(x + 0.10, y + 0.08, 0.065, 0.14)
    ventricle_right = _ellipse(x - 0.10, y + 0.08, 0.065, 0.14)
    dense_focus = _ellipse(x - 0.20, y - 0.23, 0.045, 0.045)

    if modality == "CT":
        clean = np.full((size_px, size_px), -1000.0, dtype=np.float64)
        clean[outer] = 25.0
        clean[skull_inner] = 38.0
        clean[bone_rim] = 1200.0
        clean[left_fat] = -85.0
        clean[right_muscle] = 65.0
        clean[ventricle_left | ventricle_right] = 5.0
        clean[dense_focus] = 850.0
    else:
        clean = np.zeros((size_px, size_px), dtype=np.float64)
        clean[outer] = 250.0
        clean[skull_inner] = 480.0
        clean[bone_rim] = 850.0
        clean[left_fat] = 650.0
        clean[right_muscle] = 390.0
        clean[ventricle_left | ventricle_right] = 120.0
        clean[dense_focus] = 760.0

    rng = np.random.default_rng(seed)
    noise_std = float(detector_noise_std)
    if modality == "CT":
        pixel_intensity_hu = clean + rng.normal(0.0, noise_std, clean.shape)
        measured = pixel_intensity_hu
        intensity_unit = "HU"
    else:
        noise_real = rng.normal(0.0, noise_std, clean.shape)
        noise_imaginary = rng.normal(0.0, noise_std, clean.shape)
        pixel_intensity_au = np.hypot(clean + noise_real, noise_imaginary)
        measured = pixel_intensity_au
        intensity_unit = "arbitrary"

    return SyntheticSlice(
        pixel_intensity=measured,
        clean_pixel_intensity=clean,
        metadata=synthetic_metadata(modality, int(size_px)),
        modality=modality,
        intensity_unit=intensity_unit,
        seed=seed,
        slice_thickness_mm=float(slice_thickness_mm),
        pixel_spacing_mm=(float(pixel_spacing_mm[0]), float(pixel_spacing_mm[1])),
    )

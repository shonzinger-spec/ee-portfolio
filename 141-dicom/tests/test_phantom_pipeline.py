"""Phantom, configuration, and end-to-end pipeline regression tests."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from dicom_sim.enhancement import EnhancementConfig
from dicom_sim.metadata import derive_patient_pseudonym
from dicom_sim.phantom import DESIGN_SEEDS, SyntheticSlice, synthesize_slice
from dicom_sim.pipeline import process_synthetic_slice

KEY = b"pipeline-test pseudonym key"
CT_CONFIG = EnhancementConfig(
    kernel_sigma_px=1.25, bone_threshold_intensity=300.0,
    edge_gain=0.45, edge_magnitude_threshold_per_px=15.0,
)


def test_forbidden_design_seed_block_is_rejected():
    rejected = 0
    for seed in DESIGN_SEEDS:
        try:
            synthesize_slice("CT", seed, size_px=8)
        except ValueError:
            rejected += 1
    assert rejected == len(DESIGN_SEEDS) == 10


def test_ct_and_mri_phantom_models_have_documented_units_and_levels():
    ct = synthesize_slice("CT", 8120, size_px=64, detector_noise_std=20.0)
    assert ct.intensity_unit == "HU"
    assert ct.pixel_intensity_hu is ct.pixel_intensity
    assert float(ct.clean_pixel_intensity.min()) == -1000.0
    assert float(ct.clean_pixel_intensity.max()) == 1200.0
    mri = synthesize_slice("MRI", 8121, size_px=64, detector_noise_std=18.0)
    assert mri.intensity_unit == "arbitrary"
    assert np.all(mri.pixel_intensity >= 0.0)
    with pytest.raises(AttributeError):
        mri.pixel_intensity_hu
    with pytest.raises(AttributeError):
        ct.pixel_intensity_au


def test_phantoms_repeat_bit_for_bit_and_seed_changes_only_noise():
    first = synthesize_slice("CT", 8120, size_px=48)
    second = synthesize_slice("CT", 8120, size_px=48)
    other = synthesize_slice("CT", 8121, size_px=48)
    assert np.array_equal(first.pixel_intensity, second.pixel_intensity)
    assert not np.array_equal(first.pixel_intensity, other.pixel_intensity)
    assert np.array_equal(first.clean_pixel_intensity, other.clean_pixel_intensity)
    mri_a = synthesize_slice("MRI", 8121, size_px=48)
    mri_b = synthesize_slice("MRI", 8121, size_px=48)
    assert np.array_equal(mri_a.pixel_intensity, mri_b.pixel_intensity)


def test_zero_noise_returns_clean_phantom_exactly():
    clean = synthesize_slice("CT", 8122, size_px=32, detector_noise_std=0.0)
    assert np.array_equal(clean.pixel_intensity, clean.clean_pixel_intensity)


def test_phantom_input_validation_rejects_bad_requests():
    cases = (
        ("Ultrasound", 8123, 32), ("CT", -1, 32), ("CT", 2**32, 32),
        ("CT", True, 32), ("CT", 8123, 7), ("CT", 8123, 257),
        ("CT", 8123, True),
    )
    rejected = 0
    for modality, seed, size in cases:
        try:
            synthesize_slice(modality, seed, size_px=size)
        except ValueError:
            rejected += 1
    assert rejected == len(cases)
    for make_call in (
        lambda: synthesize_slice("CT", 8123, detector_noise_std=-0.1),
        lambda: synthesize_slice("CT", 8123, detector_noise_std=float("nan")),
        lambda: synthesize_slice("CT", 8123, slice_thickness_mm=0.0),
        lambda: synthesize_slice("CT", 8123, pixel_spacing_mm=(0.75,)),
    ):
        with pytest.raises(ValueError):
            make_call()


def test_synthetic_metadata_carries_identity_private_and_technical_tags():
    record = synthesize_slice("CT", 8120, size_px=32)
    assert record.metadata["(0010,0010)"]["value"] == "PHANTOM^ALICE"
    assert record.metadata["(0010,0020)"]["value"] == "PATIENT-CT-01"
    assert record.metadata["(0018,0060)"]["value"] == "120"
    assert record.metadata["(0011,1001)"]["vr"] == "ST"
    assert record.metadata["(0028,0010)"]["value"] == 32


def test_slice_record_preserves_geometry_and_units():
    record = synthesize_slice(
        "CT", 8123, size_px=40, slice_thickness_mm=1.25,
        pixel_spacing_mm=(0.5, 0.8),
    )
    assert (record.slice_thickness_mm, record.pixel_spacing_mm,
            record.seed, record.modality) == (1.25, (0.5, 0.8), 8123, "CT")


def test_pipeline_runs_both_paths_without_mutating_source():
    record = synthesize_slice("CT", 8120, size_px=64)
    metadata_frozen = copy.deepcopy(record.metadata)
    pixels_frozen = record.pixel_intensity.copy()
    result = process_synthetic_slice(record, CT_CONFIG, KEY)
    assert np.array_equal(record.pixel_intensity, pixels_frozen)
    assert record.metadata == metadata_frozen
    assert result.anonymization_pixel_max_abs_delta == 0.0
    assert result.enhancement.original_intensity.shape == (64, 64)
    assert result.anonymization.metadata["(0010,0010)"]["value"] == "ANONYMOUS"


def test_pipeline_is_deterministic_and_pixel_scrubbing_is_separate():
    record = synthesize_slice("CT", 8120, size_px=64)
    first = process_synthetic_slice(record, CT_CONFIG, KEY)
    second = process_synthetic_slice(record, CT_CONFIG, KEY)
    assert np.array_equal(
        first.enhancement.sharpened_intensity,
        second.enhancement.sharpened_intensity,
    )
    assert first.anonymization.metadata == second.anonymization.metadata
    assert first.anonymization_pixel_max_abs_delta == 0.0
    assert first.anonymization.metadata["(0010,0020)"]["value"] == (
        derive_patient_pseudonym("PATIENT-CT-01", KEY)
    )


def test_synthetic_slice_rejects_unknown_intensity_unit_property():
    record = SyntheticSlice(
        pixel_intensity=np.zeros((2, 2)),
        clean_pixel_intensity=np.zeros((2, 2)),
        metadata={}, modality="CT", intensity_unit="unexpected",
        seed=8123, slice_thickness_mm=1.0, pixel_spacing_mm=(1.0, 1.0),
    )
    with pytest.raises(AttributeError):
        record.pixel_intensity_hu

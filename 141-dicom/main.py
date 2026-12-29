"""Prompt 39 validation driver: synthetic DICOM-shaped filtering + scrubbing.

Run from this directory with ``python3 main.py``.  All random seeds and design
constants are frozen below.  Seeds 8090-8099 are forbidden and unused.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import math
from pathlib import Path
import sys

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from dicom_sim.enhancement import (  # noqa: E402
    EnhancementConfig,
    EnhancementResult,
    bone_boundary_sharpen,
    enhance_slice,
)
from dicom_sim.image_ops import (  # noqa: E402
    ImageValidationError,
    KernelValidationError,
    convolve2d,
    gaussian_blur,
    gaussian_blur_full2d,
    gaussian_kernel_1d,
    pad_image,
    sobel_gradients,
)
from dicom_sim.metadata import (  # noqa: E402
    PHILeakError,
    TAG_ACTIONS,
    anonymize_metadata,
    derive_patient_pseudonym,
    remaining_phi_strings,
)
from dicom_sim.metrics import (  # noqa: E402
    gradient_center_of_mass_px,
    peak_signal_to_noise_ratio_db,
    regional_peak_signal_to_noise_ratio_db,
)
from dicom_sim.phantom import SyntheticSlice, synthesize_slice  # noqa: E402
from dicom_sim.pipeline import process_synthetic_slice  # noqa: E402

# ------------------------- frozen configuration -------------------------
SLICE_SIZE_PX = 128
CT_SEED = 8120
MRI_SEED = 8121
FORBIDDEN_DESIGN_SEEDS = tuple(range(8090, 8100))
CT_DETECTOR_NOISE_STD_HU = 20.0
MRI_DETECTOR_NOISE_STD_AU = 18.0
SLICE_THICKNESS_MM = 2.5
PIXEL_SPACING_MM = (0.75, 0.75)
PSEUDONYM_KEY = b"141-dicom public demonstration key"  # public demo, not a secret
PSEUDONYM_KNOWN_ANSWER = "SIM-F58C8DDE5927D1A65DCE"
CT_CONFIG = EnhancementConfig(
    kernel_sigma_px=1.25,
    boundary_mode="reflect",
    bone_threshold_intensity=300.0,
    edge_gain=0.45,
    edge_magnitude_threshold_per_px=15.0,
)
MRI_CONFIG = EnhancementConfig(
    kernel_sigma_px=1.25,
    boundary_mode="reflect",
    bone_threshold_intensity=600.0,
    edge_gain=0.35,
    edge_magnitude_threshold_per_px=12.0,
)
SEPARABILITY_TOLERANCE = 2.0e-12
EDGE_SHIFT_TOLERANCE_PX = 0.02
MIN_PSNR_GAIN_DB = 0.5
GAUSSIAN_SUM_TOLERANCE = 2.0e-15
DOCS_DIRECTORY = Path(__file__).resolve().parent / "docs"
# ----------------------------------------------------------------------


@dataclass
class RunContext:
    ct: SyntheticSlice
    mri: SyntheticSlice
    ct_enhanced: EnhancementResult
    mri_enhanced: EnhancementResult


@dataclass
class CheckResult:
    passed: bool
    detail: str
    metrics: tuple[tuple[str, float], ...] = ()


def build_context() -> RunContext:
    common = dict(
        size_px=SLICE_SIZE_PX,
        slice_thickness_mm=SLICE_THICKNESS_MM,
        pixel_spacing_mm=PIXEL_SPACING_MM,
    )
    ct = synthesize_slice(
        "CT", CT_SEED, detector_noise_std=CT_DETECTOR_NOISE_STD_HU, **common
    )
    mri = synthesize_slice(
        "MRI", MRI_SEED, detector_noise_std=MRI_DETECTOR_NOISE_STD_AU, **common
    )
    return RunContext(
        ct=ct,
        mri=mri,
        ct_enhanced=enhance_slice(ct.pixel_intensity, CT_CONFIG),
        mri_enhanced=enhance_slice(mri.pixel_intensity, MRI_CONFIG),
    )


def result(passed: bool, detail: str, **metrics: float) -> CheckResult:
    return CheckResult(bool(passed), detail, tuple(metrics.items()))


def check_c01(ctx: RunContext) -> CheckResult:
    repeat = synthesize_slice(
        "CT", CT_SEED, size_px=SLICE_SIZE_PX,
        detector_noise_std=CT_DETECTOR_NOISE_STD_HU,
    )
    clean = ctx.ct.clean_pixel_intensity
    ok = (
        ctx.ct.intensity_unit == "HU"
        and float(clean.min()) == -1000.0
        and float(clean.max()) == 1200.0
        and np.array_equal(ctx.ct.pixel_intensity, repeat.pixel_intensity)
        and not np.array_equal(ctx.ct.pixel_intensity, clean)
    )
    return result(
        ok,
        f"CT clean range {clean.min():.0f}..{clean.max():.0f} HU; Gaussian noise "
        f"sigma {CT_DETECTOR_NOISE_STD_HU:g} HU; seed {CT_SEED} repeats bit-for-bit",
        ct_clean_range_hu=ctx.ct.intensity_range,
    )


def check_c02(ctx: RunContext) -> CheckResult:
    repeat = synthesize_slice(
        "MRI", MRI_SEED, size_px=SLICE_SIZE_PX,
        detector_noise_std=MRI_DETECTOR_NOISE_STD_AU,
    )
    ok = (
        ctx.mri.intensity_unit == "arbitrary"
        and np.all(ctx.mri.pixel_intensity >= 0.0)
        and np.array_equal(ctx.mri.pixel_intensity, repeat.pixel_intensity)
        and not np.array_equal(ctx.mri.pixel_intensity, ctx.mri.clean_pixel_intensity)
    )
    return result(
        ok,
        f"MRI-shaped magnitude pixels are non-negative arbitrary units; Rician noise "
        f"sigma {MRI_DETECTOR_NOISE_STD_AU:g} per quadrature; seed {MRI_SEED} repeats",
        mri_clean_range_au=ctx.mri.intensity_range,
    )


def check_g01(ctx: RunContext) -> CheckResult:
    del ctx
    kernel = gaussian_kernel_1d(0.5)
    expected = np.exp(-2.0 * np.array([-2.0, -1.0, 0.0, 1.0, 2.0]) ** 2)
    expected /= expected.sum()
    sum_error = abs(float(gaussian_kernel_1d(CT_CONFIG.kernel_sigma_px).sum()) - 1.0)
    ok = (
        kernel.size == 5
        and np.allclose(kernel, expected, rtol=0.0, atol=1e-16)
        and gaussian_kernel_1d(1.25).size == 9
        and sum_error <= GAUSSIAN_SUM_TOLERANCE
    )
    return result(
        ok,
        f"sigma 0.5 hand weights exp(-2x^2), radius ceil(3 sigma); sigma 1.25 -> "
        f"9 taps; |sum-1| {sum_error:.3g} <= {GAUSSIAN_SUM_TOLERANCE:g}",
        gaussian_kernel_sum_error=sum_error,
    )


def check_g02(ctx: RunContext) -> CheckResult:
    del ctx
    image = np.array([[1.0, 2.0], [3.0, 4.0]])
    kernel = np.arange(1.0, 10.0).reshape(3, 3)
    actual = convolve2d(image, kernel, "zero")
    expected = np.array([[23.0, 33.0], [53.0, 63.0]])
    ok = np.array_equal(actual, expected)
    return result(ok, f"2x2 image, non-symmetric 3x3 kernel; hand zero-pad result {expected.tolist()}")


def check_g03(ctx: RunContext) -> CheckResult:
    image = np.arange(12 * 11, dtype=float).reshape(12, 11) / 7.0 - 3.0
    worst = 0.0
    for mode in ("zero", "replicate", "reflect"):
        direct = gaussian_blur_full2d(image, 1.1, mode)
        separable = gaussian_blur(image, 1.1, mode)
        worst = max(worst, float(np.max(np.abs(direct - separable))))
    ok = worst <= SEPARABILITY_TOLERANCE
    return result(
        ok,
        f"outer-product 2-D convolution == rows-then-columns in all 3 boundary modes; "
        f"worst |delta| {worst:.3g} <= {SEPARABILITY_TOLERANCE:g}",
        separable_max_abs_error=worst,
    )


def check_g04(ctx: RunContext) -> CheckResult:
    del ctx
    image = np.array([[1.0, 2.0]])
    reflected = pad_image(image, 0, 2, "reflect")
    replicated = pad_image(image, 0, 2, "replicate")
    zeroed = pad_image(image, 0, 1, "zero")
    ok = (
        np.array_equal(reflected, [[1.0, 2.0, 1.0, 2.0, 1.0, 2.0]])
        and np.array_equal(replicated, [[1.0, 1.0, 1.0, 2.0, 2.0, 2.0]])
        and np.array_equal(zeroed, [[0.0, 1.0, 2.0, 0.0]])
    )
    return result(
        ok,
        "1x2 hand pads: reflect [1 2|1 2|1 2], replicate [1 1|1 2|2 2], zero [0|1 2|0]",
    )


def check_g05(ctx: RunContext) -> CheckResult:
    one_pixel = enhance_slice(np.array([[5.0]]), EnhancementConfig(
        kernel_sigma_px=2.0, bone_threshold_intensity=1.0,
        edge_magnitude_threshold_per_px=0.0,
    ))
    row = gaussian_blur(np.arange(7.0)[None, :], 2.0, "reflect")
    column = gaussian_blur(np.arange(7.0)[:, None], 2.0, "replicate")
    ok = (
        one_pixel.smoothed_intensity.shape == (1, 1)
        and np.allclose(one_pixel.smoothed_intensity, 5.0, rtol=0.0, atol=1e-12)
        and "SINGLE_PIXEL_AXIS" in one_pixel.status_flags
        and row.shape == (1, 7)
        and column.shape == (7, 1)
        and np.all(np.isfinite(row))
        and np.all(np.isfinite(column))
    )
    return result(ok, "1x1 and 1-pixel-wide images work with radius 6 > image extent; explicit flag")


def _step_edge_location(image: np.ndarray) -> float:
    gradient = sobel_gradients(image, "reflect")
    middle_row = image.shape[0] // 2
    return gradient_center_of_mass_px(gradient.gradient_magnitude_per_px[middle_row])


def check_s01(ctx: RunContext) -> CheckResult:
    del ctx
    horizontal_step = np.repeat(np.array([[0.0, 0.0, 8.0, 8.0, 8.0]]), 5, axis=0)
    vertical_step = horizontal_step.T
    horizontal = sobel_gradients(horizontal_step, "reflect")
    vertical = sobel_gradients(vertical_step, "reflect")
    ok = (
        horizontal.gradient_x_per_px[2, 1] == 4.0
        and horizontal.gradient_x_per_px[2, 2] == 4.0
        and horizontal.gradient_x_per_px[2, 0] == 0.0
        and horizontal.gradient_y_per_px[2, 1] == 0.0
        and vertical.gradient_y_per_px[1, 2] == 4.0
        and horizontal.gradient_direction_rad[2, 1] == 0.0
        and vertical.gradient_direction_rad[1, 2] == math.pi / 2.0
    )
    return result(ok, "analytic 8-unit step -> Gx=4 at both edge samples, direction 0; rotated -> Gy=4, pi/2")


def check_s02(ctx: RunContext) -> CheckResult:
    del ctx
    base = np.array([[100.0, 400.0], [500.0, 100.0]])
    magnitude = np.array([[10.0, 20.0], [30.0, 40.0]])
    sharpened, mask = bone_boundary_sharpen(
        base, magnitude, bone_threshold_intensity=300.0, edge_gain=0.5,
        edge_magnitude_threshold_per_px=15.0,
    )
    expected_mask = np.array([[False, True], [True, False]])
    expected = np.array([[100.0, 410.0], [515.0, 100.0]])
    ok = np.array_equal(mask, expected_mask) and np.array_equal(sharpened, expected)
    return result(ok, "hand mask [[0,1],[1,0]]; S=B+0.5*M*mask -> [[100,410],[515,100]]")


def _uniform_tissue_mask(clean: np.ndarray, tissue_level: float) -> np.ndarray:
    """Seven-by-seven-eroded exact-level region; no library morphology."""

    indicator = (clean == tissue_level).astype(float)
    neighbourhood_count = convolve2d(indicator, np.ones((7, 7)), "zero")
    return neighbourhood_count == 49.0


def check_p01(ctx: RunContext) -> CheckResult:
    noisy = peak_signal_to_noise_ratio_db(
        ctx.ct.clean_pixel_intensity, ctx.ct.pixel_intensity, ctx.ct.intensity_range
    )
    blurred = peak_signal_to_noise_ratio_db(
        ctx.ct.clean_pixel_intensity, ctx.ct_enhanced.smoothed_intensity, ctx.ct.intensity_range
    )
    tissue_mask = _uniform_tissue_mask(ctx.ct.clean_pixel_intensity, 38.0)
    tissue_noisy = regional_peak_signal_to_noise_ratio_db(
        ctx.ct.clean_pixel_intensity, ctx.ct.pixel_intensity, tissue_mask,
        ctx.ct.intensity_range,
    )
    tissue_blurred = regional_peak_signal_to_noise_ratio_db(
        ctx.ct.clean_pixel_intensity, ctx.ct_enhanced.smoothed_intensity, tissue_mask,
        ctx.ct.intensity_range,
    )
    tissue_gain = tissue_blurred - tissue_noisy
    global_change = blurred - noisy
    ok = np.any(tissue_mask) and tissue_gain >= MIN_PSNR_GAIN_DB
    return result(
        ok,
        f"CT uniform-tissue PSNR {tissue_noisy:.3f} -> {tissue_blurred:.3f} dB "
        f"(+{tissue_gain:.3f}); whole-slice PSNR {noisy:.3f} -> {blurred:.3f} dB "
        f"({global_change:+.3f}) exposes the high-contrast edge cost",
        ct_tissue_psnr_noisy_db=tissue_noisy, ct_tissue_psnr_blurred_db=tissue_blurred,
        ct_tissue_psnr_improvement_db=tissue_gain,
        ct_psnr_noisy_db=noisy, ct_psnr_blurred_db=blurred,
        ct_whole_slice_psnr_change_db=global_change,
    )


def check_p02(ctx: RunContext) -> CheckResult:
    step = np.zeros((32, 33), dtype=float)
    step[:, 17:] = 1000.0
    blurred = gaussian_blur(step, CT_CONFIG.kernel_sigma_px, "reflect")
    before = _step_edge_location(step)
    after = _step_edge_location(blurred)
    shift = abs(after - before)
    ok = before == 16.5 and shift <= EDGE_SHIFT_TOLERANCE_PX
    return result(
        ok,
        f"1000-HU vertical bone step: Sobel centroid {before:.6f} -> {after:.6f} px; "
        f"|shift| {shift:.3g} <= {EDGE_SHIFT_TOLERANCE_PX:g} px",
        edge_location_before_px=before, edge_location_after_px=after,
        gaussian_edge_shift_px=shift,
    )


def check_p03(ctx: RunContext) -> CheckResult:
    enhanced = ctx.ct_enhanced
    mask = enhanced.active_bone_boundary_mask
    addition = enhanced.sharpened_intensity - enhanced.smoothed_intensity
    outside_delta = float(np.max(np.abs(addition[~mask]))) if np.any(~mask) else 0.0
    mean_addition = float(np.mean(addition[mask])) if np.any(mask) else 0.0
    ok = np.any(mask) and outside_delta == 0.0 and mean_addition > 0.0
    return result(
        ok,
        f"CT bone-side mask has {int(mask.sum())} pixels; outside-mask max change "
        f"{outside_delta:g}; mean active-edge addition {mean_addition:.3f} HU",
        ct_active_boundary_pixels=int(mask.sum()),
        ct_mean_bone_edge_addition_hu=mean_addition,
    )


def check_p04(ctx: RunContext) -> CheckResult:
    noisy = peak_signal_to_noise_ratio_db(
        ctx.mri.clean_pixel_intensity, ctx.mri.pixel_intensity, ctx.mri.intensity_range
    )
    blurred = peak_signal_to_noise_ratio_db(
        ctx.mri.clean_pixel_intensity, ctx.mri_enhanced.smoothed_intensity, ctx.mri.intensity_range
    )
    tissue_mask = _uniform_tissue_mask(ctx.mri.clean_pixel_intensity, 480.0)
    tissue_noisy = regional_peak_signal_to_noise_ratio_db(
        ctx.mri.clean_pixel_intensity, ctx.mri.pixel_intensity, tissue_mask,
        ctx.mri.intensity_range,
    )
    tissue_blurred = regional_peak_signal_to_noise_ratio_db(
        ctx.mri.clean_pixel_intensity, ctx.mri_enhanced.smoothed_intensity, tissue_mask,
        ctx.mri.intensity_range,
    )
    tissue_gain = tissue_blurred - tissue_noisy
    global_change = blurred - noisy
    ok = np.any(tissue_mask) and tissue_gain >= MIN_PSNR_GAIN_DB
    return result(
        ok,
        f"MRI-shaped uniform-tissue PSNR {tissue_noisy:.3f} -> {tissue_blurred:.3f} dB "
        f"(+{tissue_gain:.3f}); whole-slice change {global_change:+.3f} dB; arbitrary units, not HU",
        mri_tissue_psnr_noisy_db=tissue_noisy, mri_tissue_psnr_blurred_db=tissue_blurred,
        mri_tissue_psnr_improvement_db=tissue_gain,
        mri_psnr_noisy_db=noisy, mri_psnr_blurred_db=blurred,
        mri_whole_slice_psnr_change_db=global_change,
    )


def check_a01(ctx: RunContext) -> CheckResult:
    scrubbed = anonymize_metadata(ctx.ct.metadata, PSEUDONYM_KEY)
    leaks = remaining_phi_strings(ctx.ct.metadata, scrubbed.metadata)
    required_removed = {
        "(0008,0018)", "(0008,0020)", "(0008,0050)", "(0008,0090)",
        "(0010,0030)", "(0010,1000)", "(0010,1040)", "(0020,000D)",
        "(0020,000E)", "(0020,4000)", "(0011,0010)", "(0011,1001)",
    }
    ok = not leaks and required_removed.issubset(scrubbed.removed_tags)
    return result(
        ok,
        f"default-deny scrub removed {len(scrubbed.removed_tags)} tags incl. dates, "
        f"UIDs, comment and private note; deep PHI survivor count {len(leaks)}",
        phi_tags_removed=len(scrubbed.removed_tags), phi_survivor_count=len(leaks),
    )


def check_a02(ctx: RunContext) -> CheckResult:
    pseudonym = derive_patient_pseudonym("PATIENT-CT-01", PSEUDONYM_KEY)
    other_key = derive_patient_pseudonym("PATIENT-CT-01", b"different demonstration key")
    ok = (
        pseudonym == PSEUDONYM_KNOWN_ANSWER
        and pseudonym == derive_patient_pseudonym("PATIENT-CT-01", PSEUDONYM_KEY)
        and pseudonym != other_key
    )
    return result(
        ok,
        f"HMAC-SHA256 known answer {pseudonym}; deterministic repeat; different key -> different ID",
    )


def check_a03(ctx: RunContext) -> CheckResult:
    original_metadata = copy.deepcopy(ctx.ct.metadata)
    original_pixels = ctx.ct.pixel_intensity.copy()
    first = process_synthetic_slice(ctx.ct, CT_CONFIG, PSEUDONYM_KEY)
    second = process_synthetic_slice(ctx.ct, CT_CONFIG, PSEUDONYM_KEY)
    ok = (
        first.anonymization.metadata == second.anonymization.metadata
        and ctx.ct.metadata == original_metadata
        and np.array_equal(ctx.ct.pixel_intensity, original_pixels)
        and first.anonymization_pixel_max_abs_delta == 0.0
        and second.anonymization_pixel_max_abs_delta == 0.0
    )
    return result(
        ok,
        "two complete runs produce identical scrubbed dictionaries; source metadata and pixels unchanged",
        anonymization_pixel_max_abs_delta=first.anonymization_pixel_max_abs_delta,
    )


def check_a04(ctx: RunContext) -> CheckResult:
    scrubbed = anonymize_metadata(ctx.ct.metadata, PSEUDONYM_KEY)
    expected = tuple(sorted(tag for tag in ctx.ct.metadata if TAG_ACTIONS.get(tag) == "keep"))
    values_match = all(
        scrubbed.metadata[tag]["value"] == ctx.ct.metadata[tag]["value"]
        for tag in expected
    )
    ok = scrubbed.retained_technical_tags == expected and values_match
    return result(
        ok,
        f"{len(expected)} technical tags retained exactly: kVp, slice thickness mm, "
        f"pixel spacing mm, geometry, window and rescale tags",
        retained_technical_tag_count=len(expected),
    )


def check_e01(ctx: RunContext) -> CheckResult:
    del ctx
    black = enhance_slice(np.zeros((8, 9)), CT_CONFIG)
    white = enhance_slice(np.full((8, 9), 1000.0), CT_CONFIG)
    ok = (
        "CONSTANT_INPUT" in black.status_flags
        and "NO_BONE_PIXELS" in black.status_flags
        and "CONSTANT_INPUT" in white.status_flags
        and np.all(black.sharpened_intensity == 0.0)
        and np.all(white.sharpened_intensity == 1000.0)
    )
    return result(ok, "all-black and all-white slices remain finite and unchanged; CONSTANT_INPUT flagged")


def check_e02(ctx: RunContext) -> CheckResult:
    del ctx
    bad_images = [np.array([[np.nan]]), np.array([[np.inf]]), np.zeros(3), np.empty((0, 2))]
    rejected = 0
    for image in bad_images:
        try:
            enhance_slice(image)
        except ImageValidationError:
            rejected += 1
    return result(rejected == len(bad_images), f"NaN, Inf, 1-D and empty images: {rejected}/{len(bad_images)} explicit errors", invalid_images_rejected=rejected)


def check_e03(ctx: RunContext) -> CheckResult:
    del ctx
    cases = [
        lambda: convolve2d(np.ones((2, 2)), np.ones((2, 2))),
        lambda: convolve2d(np.ones((2, 2)), np.array([[np.nan]])),
        lambda: convolve2d(np.ones((2, 2)), np.ones((1, 1)), "invented"),
    ]
    rejected = 0
    for case in cases:
        try:
            case()
        except (KernelValidationError, ValueError):
            rejected += 1
    return result(rejected == 3, f"even kernel, NaN kernel and unknown boundary: {rejected}/3 rejected", invalid_kernel_cases_rejected=rejected)


def check_e04(ctx: RunContext) -> CheckResult:
    del ctx
    invalid_sigmas = [0.0, -1.0, 33.0, float("nan"), "bad"]
    rejected = 0
    for sigma in invalid_sigmas:
        try:
            gaussian_kernel_1d(sigma)  # type: ignore[arg-type]
        except ValueError:
            rejected += 1
    return result(rejected == len(invalid_sigmas), f"zero/negative/too-large/NaN/non-numeric sigma: {rejected}/5 rejected", invalid_sigmas_rejected=rejected)


def check_e05(ctx: RunContext) -> CheckResult:
    del ctx
    empty = anonymize_metadata({}, PSEUDONYM_KEY)
    missing_id = anonymize_metadata({
        "(0008,0060)": {"group": "0008", "element": "0060", "vr": "CS", "value": "CT"}
    }, PSEUDONYM_KEY)
    ok = (
        empty.metadata == {}
        and empty.status_flags == frozenset({"EMPTY_METADATA"})
        and "PATIENT_ID_MISSING" in missing_id.status_flags
        and missing_id.metadata["(0008,0060)"]["value"] == "CT"
    )
    return result(ok, "empty tag dictionary returns EMPTY_METADATA; absent PatientID is flagged, not invented")


def check_e06(ctx: RunContext) -> CheckResult:
    malicious = copy.deepcopy(ctx.ct.metadata)
    malicious["(0028,1050)"]["value"] = "PHANTOM^ALICE"
    caught = False
    try:
        anonymize_metadata(malicious, PSEUDONYM_KEY)
    except PHILeakError:
        caught = True
    return result(caught, "PHI injected into a retained technical value triggers PHILeakError; no unsafe result returned")


def check_d01(ctx: RunContext) -> CheckResult:
    first = enhance_slice(ctx.ct.pixel_intensity, CT_CONFIG)
    second = enhance_slice(ctx.ct.pixel_intensity, CT_CONFIG)
    different_seed = synthesize_slice("CT", CT_SEED + 1, size_px=SLICE_SIZE_PX)
    forbidden_rejected = 0
    for seed in FORBIDDEN_DESIGN_SEEDS:
        try:
            synthesize_slice("CT", seed, size_px=8)
        except ValueError:
            forbidden_rejected += 1
    ok = (
        np.array_equal(first.sharpened_intensity, second.sharpened_intensity)
        and not np.array_equal(ctx.ct.pixel_intensity, different_seed.pixel_intensity)
        and forbidden_rejected == 10
    )
    return result(ok, f"filter is bit-deterministic; seed changes pixels; forbidden design seeds rejected {forbidden_rejected}/10", forbidden_design_seeds_rejected=forbidden_rejected)


def check_v01(ctx: RunContext) -> CheckResult:
    del ctx
    cases = [
        lambda: EnhancementConfig(kernel_sigma_px=0.0),
        lambda: EnhancementConfig(kernel_sigma_px=-1.0),
        lambda: EnhancementConfig(kernel_sigma_px=33.0),
        lambda: EnhancementConfig(kernel_sigma_px=float("nan")),
        lambda: EnhancementConfig(boundary_mode="invented"),
        lambda: EnhancementConfig(bone_threshold_intensity=float("inf")),
        lambda: EnhancementConfig(edge_gain=-0.1),
        lambda: EnhancementConfig(edge_gain=4.1),
        lambda: EnhancementConfig(edge_gain=float("nan")),
        lambda: EnhancementConfig(edge_magnitude_threshold_per_px=-1.0),
        lambda: EnhancementConfig(edge_magnitude_threshold_per_px=float("inf")),
        lambda: EnhancementConfig(kernel_sigma_px=True),
    ]
    rejected = 0
    for case in cases:
        try:
            case()
        except ValueError:
            rejected += 1
    return result(rejected == len(cases), f"invalid enhancement configurations rejected {rejected}/{len(cases)}", invalid_configs_rejected=rejected)


CHECKS = (
    ("C01", "Synthetic CT physical values and repeatability", check_c01),
    ("C02", "Synthetic MRI-shaped magnitude model", check_c02),
    ("G01", "Gaussian equation, truncation and DC normalization", check_g01),
    ("G02", "Direct 2-D convolution hand known answer", check_g02),
    ("G03", "Full 2-D Gaussian equals separable implementation", check_g03),
    ("G04", "Zero/replicate/reflect boundary known answers", check_g04),
    ("G05", "Radius larger than one-pixel image axes", check_g05),
    ("S01", "Sobel analytic step gradients and directions", check_s01),
    ("S02", "Bone-side sharpening hand arithmetic", check_s02),
    ("P01", "CT tissue PSNR gain and whole-slice edge trade-off", check_p01),
    ("P02", "Symmetric blur does not translate the bone edge", check_p02),
    ("P03", "CT enhancement is restricted to active bone-side edges", check_p03),
    ("P04", "MRI-shaped Gaussian smoothing improves PSNR", check_p04),
    ("A01", "Strict identity/private/comment scrub and deep PHI search", check_a01),
    ("A02", "Keyed pseudonym known answer and key separation", check_a02),
    ("A03", "Re-run stability and pixel/source non-mutation", check_a03),
    ("A04", "Technical acquisition and geometry tags survive exactly", check_a04),
    ("E01", "All-black/all-white status and finite output", check_e01),
    ("E02", "NaN/Inf/non-2-D/empty pixels fail explicitly", check_e02),
    ("E03", "Even/nonfinite kernels and invalid boundaries fail", check_e03),
    ("E04", "Invalid Gaussian sigma values fail", check_e04),
    ("E05", "Empty metadata and missing PatientID statuses", check_e05),
    ("E06", "PHI in a retained technical value fails closed", check_e06),
    ("D01", "Determinism and forbidden design-seed exclusion", check_d01),
    ("V01", "Enhancement configuration validation", check_v01),
)


def _format_metric(value: float) -> str:
    return f"{value:.6g}"


def print_configuration() -> None:
    print("DICOM spatial filter + PHI scrubber 141 - main.py "
          "(simulated, open source; no real DICOM/patient data)")
    print("Configuration")
    print(f"  slices: analytic CT/MRI-shaped {SLICE_SIZE_PX}x{SLICE_SIZE_PX}; "
          f"slice_thickness_mm={SLICE_THICKNESS_MM}; pixel_spacing_mm={PIXEL_SPACING_MM}")
    print(f"  noise: CT Gaussian sigma={CT_DETECTOR_NOISE_STD_HU:g} HU; "
          f"MRI-shaped Rician sigma={MRI_DETECTOR_NOISE_STD_AU:g} arbitrary units/quadrature")
    print(f"  CT filter: sigma={CT_CONFIG.kernel_sigma_px} px, radius=ceil(3 sigma), "
          f"boundary={CT_CONFIG.boundary_mode}, bone threshold={CT_CONFIG.bone_threshold_intensity} HU, "
          f"edge gain={CT_CONFIG.edge_gain}, magnitude threshold={CT_CONFIG.edge_magnitude_threshold_per_px} HU/px")
    print(f"  MRI-shaped filter: sigma={MRI_CONFIG.kernel_sigma_px} px, boundary={MRI_CONFIG.boundary_mode}, "
          f"rim threshold={MRI_CONFIG.bone_threshold_intensity} arbitrary, edge gain={MRI_CONFIG.edge_gain}, "
          f"magnitude threshold={MRI_CONFIG.edge_magnitude_threshold_per_px}/px")
    print("  Sobel: hand 3x3 convolution kernels /8; magnitude=hypot(Gx,Gy), direction=atan2(Gy,Gx)")
    print("  metadata: default-deny allowlist; HMAC-SHA256 PatientID pseudonym; public demonstration key")
    print(f"  seeds: CT={CT_SEED}, MRI={MRI_SEED}; design seeds 8090-8099 forbidden and unused")
    print(f"  tolerances: separability={SEPARABILITY_TOLERANCE:g}, edge shift={EDGE_SHIFT_TOLERANCE_PX:g} px, "
          f"minimum PSNR gain={MIN_PSNR_GAIN_DB:g} dB")


def make_figures(ctx: RunContext) -> None:
    image_directory = DOCS_DIRECTORY / "img"
    image_directory.mkdir(parents=True, exist_ok=True)
    for prefix, synthetic, enhanced, window, label in (
        ("ct", ctx.ct, ctx.ct_enhanced, (-1000.0, 1400.0), "CT (HU)"),
        ("mri", ctx.mri, ctx.mri_enhanced, (0.0, 900.0), "MRI-shaped (arbitrary units)"),
    ):
        fig, axes = plt.subplots(2, 3, figsize=(12, 7.4), constrained_layout=True)
        planes = (
            (synthetic.clean_pixel_intensity, "Clean analytic phantom", "gray"),
            (synthetic.pixel_intensity, "Seeded noisy input", "gray"),
            (enhanced.smoothed_intensity, "Separable Gaussian", "gray"),
            (enhanced.gradient.gradient_magnitude_per_px, "Sobel magnitude", "magma"),
            (enhanced.active_bone_boundary_mask.astype(float), "Active high-side mask", "gray"),
            (enhanced.sharpened_intensity, "Boundary-sharpened float output", "gray"),
        )
        for axis, (plane, title, cmap) in zip(axes.flat, planes):
            if title == "Sobel magnitude":
                image = axis.imshow(plane, cmap=cmap, origin="upper")
            else:
                image = axis.imshow(plane, cmap=cmap, origin="upper", vmin=window[0], vmax=window[1])
            axis.set_title(title, fontsize=10)
            axis.set_xlabel("column (px)")
            axis.set_ylabel("row (px)")
            fig.colorbar(image, ax=axis, shrink=0.76)
        fig.suptitle(f"{label}; seed {synthetic.seed}; simulated data only")
        fig.savefig(image_directory / f"{prefix}_enhancement.png", dpi=150)
        plt.close(fig)

    kernel = gaussian_kernel_1d(CT_CONFIG.kernel_sigma_px)
    step = np.zeros((32, 33))
    step[:, 17:] = 1000.0
    blurred = gaussian_blur(step, CT_CONFIG.kernel_sigma_px)
    raw_gradient = sobel_gradients(step).gradient_magnitude_per_px[16]
    blurred_gradient = sobel_gradients(blurred).gradient_magnitude_per_px[16]
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8), constrained_layout=True)
    axes[0].stem(np.arange(-4, 5), kernel, basefmt=" ")
    axes[0].set_title("Gaussian: sigma 1.25 px, radius 4")
    axes[0].set_xlabel("offset (px)")
    axes[0].set_ylabel("normalized weight")
    axes[1].plot(step[16], "o-", label="clean step", ms=3)
    axes[1].plot(blurred[16], "s-", label="Gaussian", ms=3)
    axes[1].set_xlim(10, 23)
    axes[1].set_xlabel("column (px)")
    axes[1].set_ylabel("intensity (HU-shaped)")
    axes[1].legend()
    axes[1].set_title("Symmetric smoothing")
    axes[2].plot(raw_gradient, "o-", label="before blur", ms=3)
    axes[2].plot(blurred_gradient, "s-", label="after blur", ms=3)
    axes[2].set_xlim(10, 23)
    axes[2].set_xlabel("column (px)")
    axes[2].set_ylabel("Sobel magnitude / px")
    axes[2].legend()
    axes[2].set_title("Edge centroid remains 16.5 px")
    fig.savefig(image_directory / "gaussian_sobel_edge.png", dpi=150)
    plt.close(fig)


def run_checks(*, make_plots: bool = False, print_header: bool = True) -> list[tuple[str, bool]]:
    if print_header:
        print_configuration()
        print()
    ctx = build_context()
    outcomes: list[tuple[str, bool]] = []
    for check_id, title, function in CHECKS:
        try:
            check = function(ctx)
        except Exception as exc:  # a failed safeguard is a FAIL, not a silent crash
            check = CheckResult(False, f"unexpected {type(exc).__name__}: {exc}")
        outcomes.append((check_id, check.passed))
        print(f"  {check_id} {title:<56s} {check.detail} {'PASS' if check.passed else 'FAIL'}")
        for metric_name, metric_value in check.metrics:
            print(f"METRIC {metric_name} {_format_metric(metric_value)}")
    if make_plots:
        make_figures(ctx)
    return outcomes


def main() -> int:
    outcomes = run_checks(make_plots=True)
    passed = sum(ok for _, ok in outcomes)
    print(f"\n{passed}/{len(outcomes)} checks passed")
    print("figures written to docs/img/ (3 PNG files)")
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())

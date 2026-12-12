"""Accuracy statistics for the validation study (ISO 81060-2 in shape, synthetic subjects)."""

from __future__ import annotations

import numpy as np
from scipy import stats


def bias_mmhg(errors: np.ndarray) -> float:
    """Mean error (reading - reference); NaN entries are excluded."""
    errors = np.asarray(errors, dtype=float)
    return float(np.mean(errors[np.isfinite(errors)]))


def sd_mmhg(errors: np.ndarray) -> float:
    """Standard deviation of the errors (ddof=1); NaN entries excluded."""
    errors = np.asarray(errors, dtype=float)
    keep = np.isfinite(errors)
    return float(np.std(errors[keep], ddof=1)) if keep.sum() > 1 else float("nan")


def rms_mmhg(errors: np.ndarray) -> float:
    """Root-mean-square error; NaN entries excluded."""
    errors = np.asarray(errors, dtype=float)
    keep = np.isfinite(errors)
    return float(np.sqrt(np.mean(errors[keep] ** 2)))


def error_bands(errors: np.ndarray, reference_mmhg: np.ndarray, n_bands: int = 3):
    """Error statistics in equal-count bands of the reference pressure (Bland-Altman view).

    Returns a list of (lo_mmhg, hi_mmhg, mean_err, sd_err, n).
    """
    errors = np.asarray(errors, dtype=float)
    reference_mmhg = np.asarray(reference_mmhg, dtype=float)
    keep = np.isfinite(errors) & np.isfinite(reference_mmhg)
    order = np.argsort(reference_mmhg[keep])
    ref_sorted = reference_mmhg[keep][order]
    err_sorted = errors[keep][order]
    edges = np.linspace(0, ref_sorted.size, n_bands + 1).astype(int)
    bands = []
    for lo_i, hi_i in zip(edges[:-1], edges[1:]):
        band_err = err_sorted[lo_i:hi_i]
        band_ref = ref_sorted[lo_i:hi_i]
        bands.append((float(band_ref.min()), float(band_ref.max()),
                      bias_mmhg(band_err), sd_mmhg(band_err), int(band_err.size)))
    return bands


def one_sample_t(errors: np.ndarray) -> tuple[float, float]:
    """Two-sided one-sample t-test of mean error = 0 (H0: unbiased)."""
    errors = np.asarray(errors, dtype=float)
    keep = errors[np.isfinite(errors)]
    if keep.size < 2:
        return float("nan"), float("nan")
    result = stats.ttest_1samp(keep, 0.0)
    return float(result.statistic), float(result.pvalue)


def bonferroni_alpha(alpha: float, n_comparisons: int) -> float:
    """Per-comparison alpha that keeps the family-wise error at alpha."""
    if alpha <= 0 or alpha >= 1 or n_comparisons < 1:
        raise ValueError("alpha in (0, 1) and at least one comparison required")
    return alpha / n_comparisons


def z_limit(n_comparisons: int, alpha: float = 0.01) -> float:
    """Two-sided normal limit that keeps a family of n comparisons at family-wise alpha."""
    return float(stats.norm.ppf(1.0 - bonferroni_alpha(alpha, n_comparisons) / 2.0))

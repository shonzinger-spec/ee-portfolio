"""Statistics helpers for the fatigue study (robust fits, agreement, error bands)."""

from __future__ import annotations

import numpy as np
from scipy import stats


def theil_sen_slope(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Robust linear fit y = intercept + slope * t (Theil-Sen, equation 25).

    The slope is the median over all pairwise gradients

        slope = median_{i<j} (y_j - y_i) / (x_j - x_i)                              (25)

    and the intercept follows as median(y) - slope * median(x) (the definition used by
    scipy.stats.theilslopes, which this forwards). A minority of corrupted windows (motion
    residue, an ECG beat, dropout glitches) cannot drag it the way least squares can.
    Returns (slope, intercept); raises ValueError with fewer than 2 distinct x.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.shape != y.shape or x.size < 2:
        raise ValueError("Theil-Sen fit needs matching arrays of at least 2 points")
    keep = np.isfinite(x) & np.isfinite(y)
    x, y = x[keep], y[keep]
    if x.size < 2 or np.unique(x).size < 2:
        raise ValueError("Theil-Sen fit needs two distinct, finite x values")
    result = stats.theilslopes(y, x)
    return float(result[0]), float(result[1])


def mean_finite(values: np.ndarray) -> float:
    """Mean over the finite entries; NaN when none remain."""
    values = np.asarray(values, dtype=float)
    keep = values[np.isfinite(values)]
    return float(np.mean(keep)) if keep.size else float("nan")


def sd_finite(values: np.ndarray) -> float:
    """Sample SD (ddof=1) over the finite entries; NaN when fewer than 2 remain."""
    values = np.asarray(values, dtype=float)
    keep = values[np.isfinite(values)]
    return float(np.std(keep, ddof=1)) if keep.size > 1 else float("nan")


def rms_finite(values: np.ndarray) -> float:
    """Root-mean-square over the finite entries; NaN when none remain."""
    values = np.asarray(values, dtype=float)
    keep = values[np.isfinite(values)]
    return float(np.sqrt(np.mean(keep ** 2))) if keep.size else float("nan")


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


def spearman_rho(x: np.ndarray, y: np.ndarray) -> float:
    """Spearman rank correlation (monotonicity measure); NaN if either side is constant."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    if keep.sum() < 3:
        return float("nan")
    result = stats.spearmanr(x[keep], y[keep])
    return float(result.statistic)


def linear_fit(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    """Ordinary least-squares fit y = a x + b returning (a, b, r_squared).

    Used only where robustness is not the point (cohort-level proportionality summary);
    every per-recording trend uses the Theil-Sen fit.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    if keep.sum() < 3 or np.unique(x[keep]).size < 2:
        raise ValueError("linear fit needs at least 3 points with 2 distinct x")
    a, b = np.polyfit(x[keep], y[keep], 1)
    predicted = a * x[keep] + b
    ss_res = float(np.sum((y[keep] - predicted) ** 2))
    ss_tot = float(np.sum((y[keep] - np.mean(y[keep])) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return float(a), float(b), r2


def error_bands(errors: np.ndarray, reference: np.ndarray, n_bands: int = 3):
    """Error statistics in equal-count bands of the reference value.

    Returns a list of (lo, hi, mean_err, sd_err, n) from the lowest to the highest
    reference value (dose bands of the planted fatigue rate in this project).
    """
    errors = np.asarray(errors, dtype=float)
    reference = np.asarray(reference, dtype=float)
    keep = np.isfinite(errors) & np.isfinite(reference)
    order = np.argsort(reference[keep])
    ref_sorted = reference[keep][order]
    err_sorted = errors[keep][order]
    edges = np.linspace(0, ref_sorted.size, n_bands + 1).astype(int)
    bands = []
    for lo_i, hi_i in zip(edges[:-1], edges[1:]):
        band_err = err_sorted[lo_i:hi_i]
        band_ref = ref_sorted[lo_i:hi_i]
        bands.append((float(band_ref.min()), float(band_ref.max()),
                      mean_finite(band_err), sd_finite(band_err), int(band_err.size)))
    return bands

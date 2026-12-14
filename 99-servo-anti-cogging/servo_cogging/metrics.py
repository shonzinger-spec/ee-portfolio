"""Ripple statistics and angle-harmonic spectra.

The ripple quantities are all computed against the ANGLE (not time), because
cogging is a spatial phenomenon: folding the record by mechanical angle and
projecting onto integer orders-per-revolution is the natural domain.
"""

from __future__ import annotations

import numpy as np

from .plant import TWO_PI


def ac_rms(x):
    """RMS of the zero-mean (AC) part: std with the mean removed."""
    x = np.asarray(x, dtype=float)
    return float(np.std(x))


def fold_and_bin(theta_rad, y, n_bins: int):
    """Fold theta into [0, 2*pi), bin-average y by angle.

    Returns (centers, means, counts): bin centres at (j+0.5)*2*pi/n_bins,
    the per-bin mean of y (NaN where a bin got no samples).
    """
    theta = np.mod(np.asarray(theta_rad, dtype=float), TWO_PI)
    y = np.asarray(y, dtype=float)
    # 1e-9 of a bin guards exact-grid samples whose float index lands an
    # ulp below the boundary (scattered empty+double bins otherwise)
    j = np.floor(theta / TWO_PI * n_bins + 1e-9).astype(np.int64)
    j = np.minimum(np.maximum(j, 0), n_bins - 1)
    sums = np.bincount(j, weights=y, minlength=n_bins)
    counts = np.bincount(j, minlength=n_bins).astype(float)
    with np.errstate(invalid="ignore"):
        means = np.where(counts > 0, sums / np.maximum(counts, 1.0), np.nan)
    centers = (np.arange(n_bins) + 0.5) * TWO_PI / n_bins
    return centers, means, counts


def angle_harmonics(theta_rad, y, max_order: int, n_bins: int = 8192):
    """Amplitudes of orders 1..max_order (cycles per mechanical revolution).

    The record is folded by angle and bin-averaged onto a uniform grid, then
    projected onto sin/cos at each integer order; the amplitude of a pure
    A*sin(k*theta + phi) is returned as A (single-side-band convention).
    """
    centers, means, counts = fold_and_bin(theta_rad, y, n_bins)
    if np.any(counts == 0):
        raise ValueError("angle record does not cover all bins")
    x = means - np.mean(means)              # DC removed before projection
    ang = 2.0 * np.pi * np.arange(1, max_order + 1)[:, None] * centers[None, :] / TWO_PI
    # projection with uniform weights on a uniform grid
    a_cos = 2.0 * np.mean(x[None, :] * np.cos(ang), axis=1)
    a_sin = 2.0 * np.mean(x[None, :] * np.sin(ang), axis=1)
    return np.hypot(a_cos, a_sin)


def reduction_factor(before, after):
    """before/after ratio for RMS-style quantities (both must be > 0)."""
    b = float(before)
    a = float(after)
    if b <= 0.0 or a <= 0.0:
        raise ValueError("reduction_factor needs positive inputs")
    return b / a

"""Runtime compensation map: periodic linear interpolation over angle bins.

The calibration produces one feed-forward torque value per angle bin.  At
run time the drive adds

    T_ff(theta) = interp(map, theta)

to the velocity-loop output, where interp is linear between bin centres and
periodic across the 0 / 2*pi boundary (the map wraps: the segment from the
last bin centre to the first bin centre crosses 2*pi = 0 and is interpolated
with the same rule, so the lookup is continuous everywhere on the circle).

Bin centres sit at theta_j = (j + 0.5) * (2*pi / n_bins), j = 0..n_bins-1,
i.e. every bin centre is offset half a bin from the quantization grid edge,
which is the standard choice when the map is indexed by an absolute encoder:
each encoder count falls in exactly one bin and no centre coincides with a
count-to-count transition.

Validation rules (V01 in main.py rejects violations):

- n_bins must be a multiple of the cogging fundamental order
  lcm(slots, poles) so bin boundaries align with cogging periods, and at
  least 6x that order (enough points to represent the modelled harmonics);
- values must be finite; a NaN or Inf in any bin raises on construction.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .plant import PlantConfig, TWO_PI


@dataclass(frozen=True)
class CompensationMap:
    """One feed-forward torque sample per angle bin (periodic)."""

    n_bins: int
    values_nm: np.ndarray            # T_ff to ADD at each bin centre (N*m)
    omega_cal_rad_s: float = 0.0     # drag speed used to build it
    revolutions_per_direction: int = 0
    encoder_counts_per_rev: int = 1 << 20

    @property
    def bin_width_rad(self) -> float:
        return TWO_PI / self.n_bins

    @property
    def theta_centers_rad(self) -> np.ndarray:
        return (np.arange(self.n_bins) + 0.5) * self.bin_width_rad

    @classmethod
    def zeros(cls, n_bins: int, **meta):
        """A disabled (all-zero) map: feed-forward becomes a no-op."""
        return cls(n_bins=n_bins, values_nm=np.zeros(n_bins), **meta)

    def validate(self, plant_cfg: PlantConfig):
        m = plant_cfg.cogging_periods_per_rev
        if self.n_bins < 6 * m:
            raise ValueError(
                f"n_bins={self.n_bins} below 6 x cogging order {m}"
            )
        if self.n_bins % m != 0:
            raise ValueError(
                f"n_bins={self.n_bins} not a multiple of cogging order {m}"
            )
        if not np.all(np.isfinite(self.values_nm)):
            raise ValueError("map contains NaN or Inf values")
        if self.values_nm.shape != (self.n_bins,):
            raise ValueError("map length does not match n_bins")


def interpolate_map(map_: CompensationMap, theta_rad):
    """Periodic linear interpolation of the map at theta (rad), any shape.

    For theta exactly at a bin centre the centre value is returned exactly
    (weight 0 on both neighbour segments); between centres the value is the
    straight-line blend of the two neighbours; across 0/2*pi the segment
    wraps so the function is continuous on the circle.
    """
    theta = np.asarray(theta_rad, dtype=float)
    n = map_.n_bins
    w = map_.bin_width_rad
    u = np.mod(theta, TWO_PI) / w - 0.5        # 0 at every bin centre
    j0 = np.floor(u).astype(np.int64)          # left centre index
    frac = u - j0                              # in [0, 1) between centres
    j0m = np.mod(j0, n)
    j1m = np.mod(j0 + 1, n)
    v = map_.values_nm
    return v[j0m] * (1.0 - frac) + v[j1m] * frac


def interpolate_scalar(map_: CompensationMap, theta: float) -> float:
    """Scalar hot-path twin of interpolate_map (identical arithmetic)."""
    n = map_.n_bins
    w = map_.bin_width_rad
    u = math.fmod(theta, TWO_PI)
    if u < 0.0:
        u += TWO_PI
    u = u / w - 0.5
    j0 = math.floor(u)
    frac = u - j0
    v = map_.values_nm
    j0m = j0 % n
    j1m = (j0 + 1) % n
    return v[j0m] * (1.0 - frac) + v[j1m] * frac

"""The Stanley steering law.

Classic formulation (Hoffmann et al., DARPA Stanley), written here in the
convention used throughout this project:

    delta = psi_e - atan2(k * e_ct, v + k_soft)

with BOTH signs defined for a left-positive world:

- psi_e = wrap(path_tangent_angle - vehicle_heading): the path points left
  of the nose -> steer left (positive delta);
- e_ct = cross-track of the FRONT AXLE, positive when the axle is LEFT of
  the path (dot with the path's left normal).  Being left of the path
  requires steering RIGHT, so the cross-track term enters through the
  atan2 with a NEGATIVE sign in code.  (References that write
  +atan2(k*e, v) define e as the path-relative-to-vehicle lateral, the
  opposite sign; the closed loop is identical.)

k (1/s) scales how aggressively lateral error becomes steering at speed;
k_soft (m/s) keeps atan2 finite and bounded as v -> 0 (a parked AGV with
1 m of error commands atan2(k*1, k_soft) ~ 63 deg, not 90 - removing
k_soft drives the term toward a full 90-degree command at creep).

The heading error is wrapped to [-pi, pi) so a nose pointing anywhere on
the circle converges toward the path direction (mutant M2 flips this term;
M1 flips the cross-track term - both unstable).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .path import PathTracker, WarehousePath


@dataclass(frozen=True)
class StanleyConfig:
    k_gain: float = 1.0                    # 1/s: lateral-error authority
    k_soft_m_s: float = 0.5                # softening speed for atan2
    cross_track_front_axle: bool = True    # classic Stanley control point

    def __post_init__(self):
        if self.k_gain <= 0.0:
            raise ValueError("k_gain must be positive")
        if self.k_soft_m_s < 0.0:
            raise ValueError("k_soft_m_s must be non-negative")


def wrap_pi(angle: float) -> float:
    """Wrap to [-pi, pi).

    C-style fmod keeps the dividend's sign, so the naive
    fmod(a + pi, 2*pi) - pi lands outside the range for negative inputs
    (wrap_pi(-336 deg) -> -336 deg, a 2*pi flip at exactly the +/-180 deg
    tangent seam where a rectangular circuit turns) - the second branch
    is the whole point of this function.
    """
    r = math.fmod(angle + math.pi, 2.0 * math.pi)
    if r < 0.0:
        r += 2.0 * math.pi
    return r - math.pi


class StanleyController:
    """Closed-loop steering command generator on a WarehousePath."""

    def __init__(self, path: WarehousePath, wheelbase_m: float,
                 cfg: StanleyConfig | None = None,
                 tracker: PathTracker | None = None):
        if wheelbase_m <= 0.0:
            raise ValueError("wheelbase_m must be positive")
        self.path = path
        self.wheelbase_m = float(wheelbase_m)
        self.cfg = cfg or StanleyConfig()
        self.tracker = tracker or PathTracker(path)

    def command(self, x: float, y: float, psi: float, v: float):
        """Returns (delta_cmd, e_ct, psi_e, idx) for this pose."""
        if self.cfg.cross_track_front_axle:
            cx = x + self.wheelbase_m * math.cos(psi)
            cy = y + self.wheelbase_m * math.sin(psi)
        else:                               # degenerate rear-axle variant
            cx, cy = x, y
        idx, e_ct = self.tracker.nearest(cx, cy)
        theta_t = math.atan2(self.path.ty[idx], self.path.tx[idx])
        psi_e = wrap_pi(theta_t - psi)
        delta = psi_e - math.atan2(self.cfg.k_gain * e_ct,
                                   v + self.cfg.k_soft_m_s)
        return delta, e_ct, psi_e, idx

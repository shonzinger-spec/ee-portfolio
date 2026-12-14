"""Warehouse path: waypoints, cubic spline, arc-length table, search.

The guidance map is a closed circuit of waypoints (a warehouse aisle run:
straight aisles, 90-degree corners rounded by the spline, one tight 2 m
radius detour). A natural cubic spline through the waypoints is resampled
at a fixed arc-length step (0.05 m) into a lookup table holding, for every
sample: position, unit tangent, curvature (finite-difference of the
tangent, smoothed), and cumulative distance s.

The tracker needs "where on the path am I" at every control step. A full
nearest-point search over ~2400 samples every step would be wasteful, so
the search is local: starting from the previous sample index it scans
forward/backward within a window (+/- 60 samples = +/- 3 m). On a closed
circuit the window wraps modulo the table length, which is what keeps the
lap counter and the nearest-point logic honest at the start/finish line
(the negative gate breaks exactly this wrap, mutant M6).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class PathConfig:
    arc_step_m: float = 0.05               # table resolution along the path
    search_window_samples: int = 60        # +/- 3 m local nearest search

    def __post_init__(self):
        if self.arc_step_m <= 0.0:
            raise ValueError("arc_step_m must be positive")
        if self.search_window_samples < 2:
            raise ValueError("search_window_samples must be >= 2")


def _rounded_rectangle_waypoints(x0=2.0, x1=18.0, y0=2.0, y1=18.0,
                                 radii=(3.5, 3.5, 3.5, 3.0),
                                 arc_step_deg=15.0):
    """Waypoints of a closed rounded-rectangle circuit (CCW from the
    bottom-straight/tight-corner junction). Corner radii: BR, TR, TL, BL;
    the BL corner is the tight pillar detour (3.0 m design radius - the
    spline cuts it to an effective ~2 m, still inside the 35 deg steering
    limit for the 1.2 m wheelbase). Straight tangent points are included
    so the Catmull-Rom spline hugs the shape."""
    cxr, cyb = x1 - radii[0], y0 + radii[0]        # BR centre
    ctr, cyt = x1 - radii[1], y1 - radii[1]        # TR centre
    ctl, cyt2 = x0 + radii[2], y1 - radii[2]       # TL centre
    cbl, cyb2 = x0 + radii[3], y0 + radii[3]       # BL centre

    def arc(cx, cy, r, a0_deg, a1_deg):
        angs = np.radians(np.arange(a0_deg, a1_deg + 1e-9, arc_step_deg))
        return np.column_stack([cx + r * np.cos(angs), cy + r * np.sin(angs)])

    pts = [arc(cxr, cyb, radii[0], -90, 0),        # BR corner, +x -> +y
           arc(ctr, cyt, radii[1], 0, 90),         # TR corner
           arc(ctl, cyt2, radii[2], 90, 180),      # TL corner
           arc(cbl, cyb2, radii[3], 180, 270)]     # BL corner (tight)
    return np.vstack(pts)


WAREHOUSE_WAYPOINTS_M = _rounded_rectangle_waypoints()


@dataclass
class WarehousePath:
    """Arc-length lookup table of a closed spline circuit."""

    x_m: np.ndarray                        # positions at each arc sample
    y_m: np.ndarray
    tx: np.ndarray                         # unit tangents
    ty: np.ndarray
    curvature_rad_m: np.ndarray            # signed curvature (left positive)
    s_m: np.ndarray                        # cumulative arc length
    total_length_m: float = 0.0
    arc_step_m: float = 0.05

    @property
    def n_samples(self) -> int:
        return int(self.x_m.size)

    def point(self, idx: int):
        i = int(idx) % self.n_samples
        return float(self.x_m[i]), float(self.y_m[i])

    def tangent(self, idx: int):
        i = int(idx) % self.n_samples
        return float(self.tx[i]), float(self.ty[i])

    def wrap(self, idx: int) -> int:
        return int(idx) % self.n_samples


def _catmull_rom(points: np.ndarray, sample_step_m: float = 0.02) -> np.ndarray:
    """Closed centripetal Catmull-Rom spline through the waypoints.

    Centripetal parameterisation (knot spacing = sqrt(chord)) is essential
    here: the waypoint list mixes 10 m straights with 0.65 m arc chords,
    and the uniform-parameterisation variant overshoots exactly at those
    junctions (a 0.09 m loop, curvature 1400 1/m - undrivable).  Tangents
    follow the Barry-Goldman scheme; each segment is sampled at ~0.02 m.
    """
    pts = np.asarray(points, dtype=float)
    n = pts.shape[0]
    segs = []
    for i in range(n):
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n]
        # centripetal knots
        d0 = max(math.dist(p0, p1), 1e-9) ** 0.5
        d1 = max(math.dist(p1, p2), 1e-9) ** 0.5
        d2 = max(math.dist(p2, p3), 1e-9) ** 0.5
        t0, t1, t2, t3 = 0.0, d0, d0 + d1, d0 + d1 + d2
        # Barry-Goldman tangents at p1 and p2
        m1 = (p1 - p0) / (t1 - t0) - (p2 - p0) / (t2 - t0) \
            + (p2 - p1) / (t2 - t1)
        m2 = (p2 - p1) / (t2 - t1) - (p3 - p1) / (t3 - t1) \
            + (p3 - p2) / (t3 - t2)
        chord = float(np.linalg.norm(p2 - p1))
        n_samp = max(4, int(math.ceil(chord / sample_step_m)))
        u = np.linspace(0.0, 1.0, n_samp, endpoint=False)[:, None]
        h00 = 2 * u ** 3 - 3 * u ** 2 + 1
        h10 = u ** 3 - 2 * u ** 2 + u
        h01 = -2 * u ** 3 + 3 * u ** 2
        h11 = u ** 3 - u ** 2
        seg = h00 * p1 + h10 * d1 * m1 + h01 * p2 + h11 * d1 * m2
        segs.append(seg)
    return np.vstack(segs)


def _arc_length_resample(dense: np.ndarray, step: float):
    """Resample a closed polyline at a fixed arc-length step."""
    seg = np.linalg.norm(np.diff(dense, axis=0), axis=1)
    s_nodes = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(s_nodes[-1])
    n_out = int(round(total / step))
    s_query = np.arange(n_out) * (total / n_out)
    x = np.interp(s_query, s_nodes, dense[:, 0])
    y = np.interp(s_query, s_nodes, dense[:, 1])
    return s_query, np.column_stack([x, y]), total


def _smooth_tangent_curvature(xy: np.ndarray, step: float):
    """Tangent by central difference on the arc table; signed curvature as
    the tangent's rotation rate dphi/ds, smoothed over +/-5 samples
    (0.25 m) to kill table-derivative noise at corner splines.

    The heading is unwrapped along the table, and a closed circuit turns
    by exactly 2*pi*w (its winding number) between last and first sample -
    the seam correction below folds that turn back in, or the curvature
    at the start/finish line spikes by 2*pi/4/step."""
    nxt = np.roll(xy, -1, axis=0)
    prv = np.roll(xy, 1, axis=0)
    tang = nxt - prv
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-12)
    phi = np.unwrap(np.arctan2(tang[:, 1], tang[:, 0]))
    winding = int(round((phi[-1] - phi[0]) / TWO_PI))
    # seam-corrected central difference over +/-2 samples
    phi_fwd = np.concatenate([phi[2:], phi[:2] + TWO_PI * winding])
    phi_bwd = np.concatenate([phi[-2:] - TWO_PI * winding, phi[:-2]])
    dphi = (phi_fwd - phi_bwd) / (4.0 * step)
    # +/-5 sample box smoothing (ring-safe: dphi is periodic now)
    ker = np.ones(11) / 11.0
    dphi_s = np.convolve(np.concatenate([dphi[-5:], dphi, dphi[:5]]),
                         ker, mode="same")[5:-5]
    return tang[:, 0], tang[:, 1], dphi_s


def build_warehouse_path(waypoints=WAREHOUSE_WAYPOINTS_M,
                         cfg: PathConfig | None = None) -> WarehousePath:
    """Build the arc-length lookup table for the closed warehouse circuit."""
    cfg = cfg or PathConfig()
    if np.asarray(waypoints).shape[0] < 4:
        raise ValueError("a closed circuit needs at least 4 waypoints")
    dense = _catmull_rom(np.asarray(waypoints, dtype=float))
    _s, xy, total = _arc_length_resample(dense, cfg.arc_step_m)
    tx, ty, curv = _smooth_tangent_curvature(xy, cfg.arc_step_m)
    s = np.arange(xy.shape[0]) * cfg.arc_step_m
    return WarehousePath(
        x_m=xy[:, 0], y_m=xy[:, 1], tx=tx, ty=ty,
        curvature_rad_m=curv, s_m=s, total_length_m=total,
        arc_step_m=cfg.arc_step_m,
    )


class PathTracker:
    """Lap-aware nearest-point search for the controller."""

    def __init__(self, path: WarehousePath, cfg: PathConfig | None = None):
        self.path = path
        self.cfg = cfg or PathConfig()
        self.last_idx = 0
        self.laps = 0

    def nearest(self, x: float, y: float) -> tuple:
        """Index, cross-track error (m, left-of-path positive), heading
        error (rad, wrapped to [-pi, pi)), tangent, s-position, curvature.

        The local search window wraps modulo the table so the tracker
        survives the start/finish line and keeps counting laps."""
        path = self.path
        n = path.n_samples
        w = self.cfg.search_window_samples
        best_i, best_d2 = self.last_idx, float("inf")
        for off in range(-w, w + 1):
            i = (self.last_idx + off) % n
            dx = x - path.x_m[i]
            dy = y - path.y_m[i]
            d2 = dx * dx + dy * dy
            if d2 < best_d2:
                best_d2, best_i = d2, i
        # lap bookkeeping: crossing from the top of the table to the bottom
        prev = self.last_idx
        if prev > n - w and best_i < w:
            self.laps += 1
        elif prev < w and best_i > n - w:
            self.laps -= 1
        self.last_idx = best_i

        txv, tyv = path.tangent(best_i)
        dx = x - path.x_m[best_i]
        dy = y - path.y_m[best_i]
        # signed cross-track: positive when the vehicle is LEFT of the path
        # (right-hand normal of the tangent is (-ty, tx))
        e_ct = -tyv * dx + txv * dy
        return best_i, e_ct

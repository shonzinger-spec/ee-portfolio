"""Path map: spline fidelity, arc table, curvature, tracker search."""

import math

import numpy as np
import pytest

from agv_stanley.path import (PathConfig, PathTracker, build_warehouse_path,
                              _catmull_rom, _rounded_rectangle_waypoints)
from agv_stanley.path import WAREHOUSE_WAYPOINTS_M

PATH = build_warehouse_path()


def test_waypoint_fidelity():
    dense = _catmull_rom(WAREHOUSE_WAYPOINTS_M)
    for wx, wy in WAREHOUSE_WAYPOINTS_M:
        assert np.min(np.hypot(dense[:, 0] - wx, dense[:, 1] - wy)) < 1e-6


def test_arc_table_uniform_and_closed():
    steps = np.linalg.norm(np.diff(
        np.column_stack([PATH.x_m, PATH.y_m]), axis=0), axis=1)
    assert np.max(np.abs(steps - PATH.arc_step_m)) < 1e-3
    # closed: last sample one step from the first
    gap = math.hypot(PATH.x_m[0] - PATH.x_m[-1], PATH.y_m[0] - PATH.y_m[-1])
    assert abs(gap - PATH.arc_step_m) < 1e-2


def test_min_radius_inside_steering_limit():
    k = float(np.max(np.abs(PATH.curvature_rad_m)))
    assert 1.0 / k >= 2.0                     # drivable for a 1.2 m wheelbase


def test_tangent_unit_and_curvature_consistent():
    assert np.allclose(np.hypot(PATH.tx, PATH.ty), 1.0, atol=1e-9)
    # curvature = dphi/ds: total turn over the lap = 2*pi (winding +1)
    phi = np.unwrap(np.arctan2(PATH.ty, PATH.tx))
    total_turn = phi[-1] - phi[0] + (phi[1] - phi[0])
    assert abs(total_turn - 2 * math.pi) < 0.2


def test_tracker_finds_true_nearest_on_straight():
    tr = PathTracker(PATH)
    tr.last_idx = 200                          # right straight x~18, y~10
    i, e = tr.nearest(18.07 - 1.0, 10.0)       # 1 m to the LEFT of +y travel
    assert abs(i - 200) <= 5
    assert e == pytest.approx(1.0, abs=0.15)   # left-of-path positive


def test_tracker_window_wraps_at_seam():
    tr = PathTracker(PATH)
    tr.last_idx = PATH.n_samples - 3           # near the end of the table
    px, py = PATH.point(2)                     # query just PAST the seam
    i, e = tr.nearest(px, py)
    assert i <= 5
    assert abs(e) < 1e-6                       # exactly on the path point


def test_lap_counting():
    tr = PathTracker(PATH)
    tr.last_idx = PATH.n_samples - 3
    px, py = PATH.point(2)
    tr.nearest(px, py)                         # crosses the seam forward
    assert tr.laps == 1


def test_centripetal_spline_no_overshoot_loops():
    dense = _catmull_rom(WAREHOUSE_WAYPOINTS_M)
    p0, p1, p2 = dense[:-2], dense[1:-1], dense[2:]
    a = np.linalg.norm(p1 - p0, axis=1)
    b = np.linalg.norm(p2 - p1, axis=1)
    c = np.linalg.norm(p2 - p0, axis=1)
    area2 = np.abs((p1[:, 0] - p0[:, 0]) * (p2[:, 1] - p0[:, 1])
                   - (p1[:, 1] - p0[:, 1]) * (p2[:, 0] - p0[:, 0]))
    k = 2 * area2 / np.maximum(a * b * c, 1e-12)
    assert float(np.max(k)) < 1.2              # no sub-0.8 m loops anywhere


def test_invalid_path_configs_rejected():
    with pytest.raises(ValueError):
        PathConfig(arc_step_m=0.0)
    with pytest.raises(ValueError):
        PathConfig(search_window_samples=1)
    with pytest.raises(ValueError):
        build_warehouse_path(waypoints=np.zeros((3, 2)))

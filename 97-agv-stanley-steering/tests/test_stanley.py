"""Stanley law: signs, wraparound, softening, control-point geometry."""

import math

import numpy as np
import pytest

from agv_stanley.path import PathTracker, build_warehouse_path
from agv_stanley.stanley import StanleyConfig, StanleyController, wrap_pi
from agv_stanley.vehicle import VehicleConfig

PATH = build_warehouse_path()
VC = VehicleConfig()


def _ctrl(**kw):
    tr = PathTracker(PATH)
    tr.last_idx = 200                          # right straight, x~18, y~10
    c = StanleyController(PATH, VC.wheelbase_m, StanleyConfig(**kw), tr)
    return c


def test_wrap_pi_handles_negative_and_seam():
    assert wrap_pi(math.pi) == pytest.approx(-math.pi, abs=1e-9)
    assert wrap_pi(-math.pi) == pytest.approx(-math.pi, abs=1e-9) or \
        wrap_pi(-math.pi) == pytest.approx(math.pi, abs=1e-9)
    # the -336 deg case: must come back as +24 deg, NOT -336 deg
    assert wrap_pi(math.radians(-336)) == pytest.approx(math.radians(24),
                                                        abs=1e-9)
    for a in np.linspace(-4 * math.pi, 4 * math.pi, 200):
        assert -math.pi <= wrap_pi(float(a)) < math.pi


def test_on_path_aligned_zero_command():
    c = _ctrl()
    # rear axle placed so the FRONT axle sits on the straight
    fx, fy = PATH.x_m[200], PATH.y_m[200]
    psi = math.atan2(PATH.ty[200], PATH.tx[200])
    x = fx - VC.wheelbase_m * math.cos(psi)
    y = fy - VC.wheelbase_m * math.sin(psi)
    d, e, pe, i = c.command(x, y, psi, 2.0)
    assert abs(e) < 1e-3
    assert abs(pe) < 1e-3
    assert abs(d) < 1e-3


def test_left_offset_steers_right():
    c = _ctrl()
    fx, fy = PATH.x_m[200], PATH.y_m[200]
    psi = math.pi / 2.0                        # +y travel; left = -x
    d, e, pe, i = c.command(fx - 1.0, fy, psi, 2.0)
    assert e > 0.9                             # left-of-path positive
    assert d < -0.2                            # steer right (negative)


def test_right_offset_steers_left():
    c = _ctrl()
    fx, fy = PATH.x_m[200], PATH.y_m[200]
    psi = math.pi / 2.0
    d, e, pe, i = c.command(fx + 1.0, fy, psi, 2.0)
    assert e < -0.9
    assert d > 0.2


def test_heading_error_term_sign():
    c = _ctrl()
    fx, fy = PATH.x_m[200], PATH.y_m[200]
    psi = math.pi / 2.0 + math.radians(10)     # nose 10 deg LEFT of path
    # command() takes the REAR axle; put it 1.2 m back along the nose so
    # the front axle lands on the path point
    x = fx - VC.wheelbase_m * math.cos(psi)
    y = fy - VC.wheelbase_m * math.sin(psi)
    d, e, pe, i = c.command(x, y, psi, 2.0)
    assert pe == pytest.approx(math.radians(-10), abs=1e-2)
    assert d == pytest.approx(math.radians(-10), abs=0.05)


def test_creep_softening_bounds_command():
    c = _ctrl()
    fx, fy = PATH.x_m[200], PATH.y_m[200]
    psi = math.pi / 2.0
    d, e, pe, i = c.command(fx - 1.0, fy, psi, 0.0)
    assert abs(d) < math.radians(75.0)         # k_soft keeps atan2 < 90 deg
    d2, _, _, _ = c.command(fx - 1.0, fy, psi, 1e-9)
    assert math.isfinite(d2)


def test_rear_axle_variant_flags():
    cfg = StanleyConfig(cross_track_front_axle=False)
    tr = PathTracker(PATH)
    tr.last_idx = 200
    c = StanleyController(PATH, VC.wheelbase_m, cfg, tr)
    fx, fy = PATH.x_m[200], PATH.y_m[200]
    psi = math.pi / 2.0
    d, e, pe, i = c.command(fx, fy, psi, 2.0)  # rear axle ON the path
    assert abs(e) < 1e-3 and abs(d) < 1e-3


def test_invalid_stanley_configs_rejected():
    with pytest.raises(ValueError):
        StanleyConfig(k_gain=0.0)
    with pytest.raises(ValueError):
        StanleyConfig(k_soft_m_s=-0.1)
    with pytest.raises(ValueError):
        StanleyController(PATH, -1.0)

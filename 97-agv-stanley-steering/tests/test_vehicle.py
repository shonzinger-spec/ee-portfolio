"""Vehicle: kinematics, actuator chains, integration accuracy."""

import math

import numpy as np
import pytest

from agv_stanley.vehicle import KinematicBicycle, VehicleConfig

CFG = VehicleConfig()


def test_straight_line_kinematics():
    agv = KinematicBicycle(CFG, x_m=0.0, y_m=0.0, psi_rad=0.0, v_m_s=0.0)
    for _ in range(100):
        agv.step(0.0, 1.0)
    assert agv.y == pytest.approx(0.0, abs=1e-12)
    assert agv.psi == pytest.approx(0.0, abs=1e-12)
    # speed ramps with the 0.3 s lag: travel is between the lagged bounds
    assert 0.0 < agv.x < 1.0 * 100 * CFG.dt_s


def test_speed_lag_reaches_reference():
    agv = KinematicBicycle(CFG, v_m_s=0.0)
    for _ in range(300):                       # 3 s
        agv.step(0.0, 2.0)
    assert agv.v == pytest.approx(2.0, abs=0.02)


def test_speed_lag_time_constant():
    agv = KinematicBicycle(CFG, v_m_s=0.0)
    for _ in range(int(0.3 / CFG.dt_s)):       # one tau
        agv.step(0.0, 1.0)
    assert agv.v == pytest.approx(1.0 * (1 - math.exp(-1.0)), rel=0.05)


def test_steer_rate_limit_enforced():
    agv = KinematicBicycle(CFG, v_m_s=1.0)
    prev = agv.delta
    max_rate = 0.0
    for _ in range(50):
        _x, _y, _psi, _v, delta, _s = agv.step(0.61, 1.0)   # demand full lock
        max_rate = max(max_rate, abs(delta - prev) / CFG.dt_s)
        prev = delta
    assert max_rate <= CFG.steer_rate_max_rad_s + 1e-9
    assert agv.delta < CFG.steer_angle_max_rad  # lag has not reached it yet


def test_steer_angle_clamped():
    agv = KinematicBicycle(CFG, v_m_s=1.0)
    for _ in range(500):
        agv.step(1.0, 1.0)                     # demand 57 deg - beyond limit
    assert agv.delta <= CFG.steer_angle_max_rad + 1e-9
    assert agv._delta_target <= CFG.steer_angle_max_rad + 1e-9


def test_turn_radius_matches_bicycle_geometry():
    """Steady steer delta on a circle: R = L / tan(delta); positive delta
    turns left, so the centre sits at (0, +R) from the start pose."""
    L = CFG.wheelbase_m
    delta = math.radians(20.0)
    R = L / math.tan(delta)
    agv = KinematicBicycle(CFG, x_m=0.0, y_m=0.0, psi_rad=0.0, v_m_s=1.5)
    agv.delta = delta
    agv._delta_target = delta
    for _ in range(400):
        _x, _y, _psi, _v, _d, _s = agv.step(delta, 1.5)
    assert math.hypot(agv.x, agv.y - R) == pytest.approx(R, rel=0.02)


def test_forward_only_clamp():
    agv = KinematicBicycle(CFG, v_m_s=1.0)
    for _ in range(50):
        agv.step(0.0, -5.0)                    # demand reverse
    assert agv.v == 0.0


def test_pose_psi_wrapped():
    agv = KinematicBicycle(CFG, v_m_s=1.0)
    agv.psi = 3.0
    agv.delta = 0.5                            # hard left, spins heading
    for _ in range(400):
        agv.step(0.5, 2.0)
    assert -math.pi <= agv.psi < math.pi


def test_invalid_vehicle_configs_rejected():
    with pytest.raises(ValueError):
        VehicleConfig(wheelbase_m=0.0)
    with pytest.raises(ValueError):
        VehicleConfig(steer_angle_max_rad=2.0)
    with pytest.raises(ValueError):
        VehicleConfig(tau_steer_s=0.0)
    with pytest.raises(ValueError):
        VehicleConfig(dt_s=0.0)

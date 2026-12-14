"""Closed-loop scenarios: convergence, circuit tracking, kick recovery."""

import math

import numpy as np
import pytest

from agv_stanley import (PathConfig, StanleyConfig, VehicleConfig,
                         build_warehouse_path, run_circuit, run_kick,
                         run_offset_start)
from agv_stanley.path import _rounded_rectangle_waypoints

PATH = build_warehouse_path()
VC, SC, PC = VehicleConfig(), StanleyConfig(), PathConfig()


@pytest.fixture(scope="module")
def circuit():
    return run_circuit(PATH, VC, SC, PC)


def test_full_lap_completes(circuit):
    assert circuit.laps == 1
    assert circuit.distance_m >= PATH.total_length_m


def test_circuit_tracking_quality(circuit):
    mask = circuit.s_m > 5.0
    assert float(np.std(circuit.e_ct_m[mask])) <= 0.03
    assert float(np.max(np.abs(circuit.e_ct_m[mask]))) <= 0.15


def test_corner_speed_policy_slows_down(circuit):
    """The reference drops inside high-curvature sections and the drive
    lag means the achieved speed there is below cruise."""
    idx = (circuit.s_m / PATH.arc_step_m).astype(int) % PATH.n_samples
    curv = np.abs(PATH.curvature_rad_m[idx])
    tight = curv > 0.3
    assert tight.any()
    assert float(np.max(circuit.v_ref_m_s[tight])) <= 1.3
    assert float(np.max(circuit.v_m_s[tight])) < 2.0


def test_offset_starts_converge():
    for off in (+1.0, -1.0):
        res = run_offset_start(PATH, off, VC, SC, PC)
        above = np.where(np.abs(res.e_ct_m) >= 0.02)[0]
        d_conv = res.distance_m * (above[-1] + 1) / res.n if above.size else 0.0
        assert d_conv <= 12.0


def test_offset_runs_symmetric():
    d = []
    for off in (+1.0, -1.0):
        res = run_offset_start(PATH, off, VC, SC, PC)
        above = np.where(np.abs(res.e_ct_m) >= 0.02)[0]
        d.append(res.distance_m * (above[-1] + 1) / res.n if above.size else 0.0)
    assert abs(d[0] - d[1]) <= 2.0


def test_kick_recovery():
    kick = run_kick(PATH, 30.0, 0.5, VC, SC, PC)
    i_kick = int(kick.n * 30.0 / max(kick.distance_m, 1e-9))
    e = np.abs(kick.e_ct_m[i_kick:])
    above = np.where(e >= 0.02)[0]
    d_rec = kick.distance_m * (i_kick + above[-1] + 1) / kick.n - 30.0 \
        if above.size else 0.0
    assert d_rec <= 10.0


def test_actuator_limits_over_circuit(circuit):
    assert float(np.max(np.abs(circuit.delta_rad))) \
        <= VC.steer_angle_max_rad + 1e-9
    rate = np.abs(np.diff(np.degrees(circuit.delta_rad))) / VC.dt_s
    assert float(np.max(rate)) <= math.degrees(VC.steer_rate_max_rad_s) * 1.02


def test_steer_actually_saturates_never_on_circuit(circuit):
    assert not circuit.steer_saturated.any()


def test_runresult_shapes_consistent(circuit):
    n = circuit.n
    for name in ("t_s", "x_m", "y_m", "psi_rad", "v_m_s", "delta_rad",
                 "delta_cmd_rad", "e_ct_m", "psi_e_rad", "s_m",
                 "v_ref_m_s", "steer_saturated"):
        assert getattr(circuit, name).shape == (n,)


def test_waypoint_helper_radii():
    wp = _rounded_rectangle_waypoints(radii=(3.0, 3.0, 3.0, 3.0))
    assert wp.shape[0] == 4 * (90 // 15 + 1)   # 7 points per 90 deg arc

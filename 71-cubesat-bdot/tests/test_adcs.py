"""Unit tests for orbit/field physics, attitude dynamics and B-dot."""

import math

import numpy as np
import pytest

from adcs import (BdotController, I_BODY, MU_EARTH, R_EARTH,
                  dipole_field_eci, orbit_state, quat_to_dcm, rk4_step)
from adcs.bdot import M_MAX


def test_orbit_period_and_radius():
    r0 = R_EARTH + 500e3
    _r, _v, n = orbit_state(0.0, r0)
    assert abs(2 * math.pi / n - 2 * math.pi * math.sqrt(r0 ** 3 / MU_EARTH)) \
        < 1e-6
    rs = [np.linalg.norm(orbit_state(t, r0)[0])
          for t in np.linspace(0, 2 * math.pi / n, 20)]
    assert max(rs) - min(rs) < 1.0


def test_dipole_equator_pole():
    tilt = math.radians(11.5)
    m = np.array([math.sin(tilt), 0.0, math.cos(tilt)])
    c = 7.94e15 / R_EARTH ** 3
    r_eq = R_EARTH * np.array([math.cos(tilt), 0.0, -math.sin(tilt)])
    assert np.linalg.norm(dipole_field_eci(r_eq)) == pytest.approx(c, rel=1e-9)
    assert np.linalg.norm(dipole_field_eci(R_EARTH * m)) == \
        pytest.approx(2 * c, rel=1e-9)


def test_dcm_orthonormal():
    q = np.array([0.9, 0.1, -0.2, 0.3])
    R = quat_to_dcm(q)
    assert np.allclose(R @ R.T, np.eye(3), atol=1e-12)


def test_zero_torque_conserves_energy_short_run():
    state = np.concatenate([np.array([1.0, 0, 0, 0]),
                            np.array([0.5, 0.3, -0.2])])
    e0 = 0.5 * state[4:] @ I_BODY @ state[4:]
    for _ in range(100):
        state = rk4_step(state, 0.05, np.zeros(3), lambda t: np.zeros(3))
    e1 = 0.5 * state[4:] @ I_BODY @ state[4:]
    assert abs(e1 - e0) / e0 < 1e-6


def test_bdot_controller_saturates_and_opposes():
    ctrl = BdotController(2e-6, fs=10.0)
    b1 = np.array([3e-5, 0, 0])
    b2 = np.array([3e-5, 1e-6, 0])     # rotating field -> positive b_dot y
    ctrl.update(b1)
    m = ctrl.update(b2)
    assert np.linalg.norm(m) <= M_MAX + 1e-12
    assert m[1] < 0                      # m anti-parallel to b_dot

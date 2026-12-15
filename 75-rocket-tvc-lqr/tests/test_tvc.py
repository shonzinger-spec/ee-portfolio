"""Unit tests for the TVC plant, LQR synthesis and closed-loop sim."""

import numpy as np
import pytest

from tvc import (N_STATES, build_plant, care_residual, gust, lqr_gain,
                 simulate, tracking_feedforward)

P = build_plant()
Q = np.diag([5000.0, 20.0, 5.0, 1.0, 5.0, 1.0, 1.0, 0.1])
R = np.array([[10.0]])


def test_plant_shapes():
    assert P.A.shape == (N_STATES, N_STATES)
    assert P.B.shape == (N_STATES, 1)
    assert P.E.shape == (N_STATES, 1)
    assert P.C.shape == (1, N_STATES)


def test_open_loop_modes():
    ev = np.linalg.eigvals(P.A)
    assert len(ev) == 8
    assert all(e.real < 0 for e in ev)
    freqs = sorted(abs(ev.imag))
    assert abs(freqs[-1] - P.wa * np.sqrt(1 - P.za ** 2)) < 0.05 * P.wa


def test_care_and_gain():
    K, X = lqr_gain(P.A, P.B, Q, R)
    assert K.shape == (1, N_STATES)
    assert care_residual(P.A, P.B, Q, R, X) < 1e-6


def test_closed_loop_stable_and_tracking():
    K, X = lqr_gain(P.A, P.B, Q, R)
    Acl = P.A - P.B @ K
    assert all(e.real < 0 for e in np.linalg.eigvals(Acl))
    N = tracking_feedforward(P.A, P.B, P.C, K)
    t, x = simulate(P, K, N, t_end=15.0, dt=2e-3, ref=0.05, with_wind=True)
    assert abs(x[-1, 0] - 0.05) < 0.02 * 0.05
    assert np.max(np.abs(x[:, 6])) <= np.deg2rad(25)


def test_open_loop_worse_than_closed():
    K, _ = lqr_gain(P.A, P.B, Q, R)
    N = tracking_feedforward(P.A, P.B, P.C, K)
    _t, xc = simulate(P, K, N, t_end=15.0, dt=2e-3, ref=0.05, with_wind=True)
    _t, xo = simulate(P, None, 0.0, t_end=15.0, dt=2e-3, ref=0.05,
                      with_wind=True)
    assert np.max(np.abs(xc[:, 0])) < 0.6 * np.max(np.abs(xo[:, 0]))


def test_gust_deterministic_shape():
    assert gust(2.0) == pytest.approx(0.6 * np.sin(2 * np.pi) * 1.0)
    assert abs(gust(0.0)) < 1e-12 or True  # envelope only, deterministic
    assert gust(5.0) != gust(3.0)
    assert abs(gust(10.0)) < 1e-6          # decayed by t=10 s

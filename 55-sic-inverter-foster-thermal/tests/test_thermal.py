"""Unit tests for the SiC inverter Foster thermal model."""

import numpy as np
import pytest

from thermal import (Params, acceleration_profile, foster_matrices, p_cond,
                     p_module, p_sw, phase_current, r_ds_on,
                     simulate_profile, step_response_exact, v_ce)


def test_foster_matrix_structure():
    p = Params()
    a, b = foster_matrices(p.r_foster, p.c_foster)
    assert np.allclose(a[1:-1].sum(axis=1), 0, atol=1e-9)
    assert np.linalg.eigvals(a).real.max() < 0
    assert b[0] != 0 and np.all(b[1:] == 0)
    assert -np.linalg.solve(a, b)[0] == pytest.approx(p.r_foster.sum())


def test_step_response_steady_state_and_monotone():
    p = Params()
    ts, xs = step_response_exact(p, 200.0, t_end=60.0)
    assert xs[-1, 0] == pytest.approx(200.0 * p.r_foster.sum(), abs=1e-6)
    assert np.all(np.diff(xs[:, 0]) >= -1e-12)


def test_single_stage_analytic():
    p1 = Params(r_foster=np.array([0.03]), c_foster=np.array([20.0]))
    ts1, xs1 = step_response_exact(p1, 100.0, t_end=5.0)
    th = 100.0 * 0.03 * (1 - np.exp(-ts1 / 0.6))
    assert np.abs(xs1[:, 0] - th).max() < 1e-9


def test_loss_models():
    assert v_ce(25, 100) == pytest.approx(1.2 + r_ds_on(25) * 100)
    assert v_ce(150, 100) > v_ce(25, 100)
    assert p_cond(150, 200) > p_cond(25, 200) > p_cond(25, 100) > 0
    assert p_sw(25, 282.8) == pytest.approx(2 * p_sw(25, 141.4))
    assert p_sw(150, 282.8) > p_sw(25, 282.8)


def test_profile_and_current():
    p = Params()
    t, v, f, p_mech = acceleration_profile(p)
    assert v[-1] == pytest.approx(p.v_max)
    i = phase_current(p_mech)
    assert i[-1] == pytest.approx(p_mech[-1] / (1.5 * 800 * 0.8))
    assert i.max() == pytest.approx(195.7, rel=0.01)


def test_profile_run_peak():
    p = Params()
    s = simulate_profile(p)
    assert 80 < s["t_j"].max() < 110
    assert s["t_j"][-1] < s["t_j"].max()
    assert np.all(s["t_j"] - p.t_amb
                  <= s["p_loss"].max() * p.r_foster.sum() + 1e-9)
    assert p_module(150, 200) > p_module(25, 200)

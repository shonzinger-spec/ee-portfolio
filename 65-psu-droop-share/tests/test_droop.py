"""Unit tests for the droop load-share model."""

import numpy as np
import pytest

from droop import Params, load_profile, simulate, steady_state


def test_steady_state_analytic():
    p = Params()
    v, i = steady_state(p, 10.0)
    r_o = p.r_o_arr()
    assert abs(i.sum() - 10.0) < 1e-12
    assert np.allclose(p.v0 - v, (p.m + r_o) * i, atol=1e-12)


def test_load_profile_steps():
    p = Params()
    t = np.array([0.0, 1.9, 2.0, 3.9])
    assert list(load_profile(p, t)) == [10.0, 10.0, 30.0, 30.0]


def test_sim_matches_analytic_and_shares():
    p = Params()
    t, V, I = simulate(p, remove_psu=True)
    assert V.shape == (len(t),) and I.shape == (len(t), p.n)
    mask = t < p.step_at - 0.2
    v_ss, i_ss = steady_state(p, p.i_load0)
    assert abs(V[mask][-1] - v_ss) / v_ss < 1e-3
    i_num = I[mask][-1]
    assert np.max(np.abs(i_num - i_num.mean())) / i_num.mean() < 0.01
    # droop law per PSU
    r_o = p.r_o_arr()
    assert np.max(np.abs(p.v0 - V[mask][-1] - (p.m + r_o) * i_num)) < 1e-3


def test_step_load_dip_and_settle():
    p = Params()
    t, V, I = simulate(p)
    v_fin, _ = steady_state(p, p.i_load1)
    pre = V[t < p.step_at][-1]
    seg = (t >= p.step_at) & (t < p.remove_at)
    dip = pre - V[seg].min()
    assert 0.01 * p.v0 < dip < 0.08 * p.v0
    tail = (t >= p.step_at + 0.05) & (t < p.remove_at)
    assert np.max(np.abs(V[tail] - v_fin)) / v_fin < 5e-3
    assert abs(I[tail][-1].sum() - p.i_load1) / p.i_load1 < 1e-3


def test_hot_unplug_reshare():
    p = Params()
    t, V, I = simulate(p, remove_psu=True)
    post = t >= p.remove_at + 0.05
    assert np.max(np.abs(I[post, 0])) < 1e-6
    act = I[post][-1, 1:]
    assert np.max(np.abs(act - act.mean())) / act.mean() < 0.02
    assert abs(I[post][-1].sum() - p.i_load1) / p.i_load1 < 1e-3

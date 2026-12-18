"""Unit tests for the active balancing model."""

import numpy as np
import pytest

from bal import (Params, initial_voltages, pack_energy, run_active,
                 run_passive, step_active, step_passive)


def test_initial_distribution_seeded():
    p = Params()
    v = initial_voltages(p)
    assert len(v) == 100
    assert np.array_equal(v, initial_voltages(p))
    assert 0.15 < v.max() - v.min() < 0.25
    assert abs(v.min() - 3.6024) < 1e-3 and abs(v.max() - 3.8071) < 1e-3


def test_step_active_picks_extremes():
    p = Params()
    v = np.array([3.6, 3.9, 3.7, 3.5])
    v2, i, j, dq = step_active(v, p)
    assert (i, j) == (1, 3)
    assert dq == pytest.approx(p.alpha * p.c_cell * 0.4)
    d_v = dq / p.c_cell
    assert v2[1] == pytest.approx(3.9 - d_v)
    assert v2[3] == pytest.approx(3.5 + p.eta * d_v)
    assert v2.max() - v2.min() < v.max() - v.min()


def test_energy_decreases_and_matches_formula():
    p = Params()
    v = np.array([3.6, 3.9, 3.7, 3.5])
    v2, _i, _j, dq = step_active(v, p)
    d_v = dq / p.c_cell
    formula = p.c_cell * d_v * ((p.eta * 3.5 - 3.9) + d_v * (1 + p.eta**2) / 2)
    assert pack_energy(v2, p) - pack_energy(v, p) == pytest.approx(formula)
    assert pack_energy(v2, p) < pack_energy(v, p)


def test_active_converges_passive_does_not():
    p = Params()
    va, ka, ea, sa = run_active(p, record=True)
    assert ka < p.max_iter and va.max() - va.min() <= p.target_spread
    assert all(sa[k + 1] <= sa[k] + 1e-12 for k in range(len(sa) - 1))
    assert all(ea[k + 1] <= ea[k] + 1e-9 for k in range(len(ea) - 1))
    vp, kp = run_passive(p)
    assert kp == p.max_iter and vp.max() - vp.min() > p.target_spread


def test_active_beats_passive_at_equal_iters():
    p = Params()
    va = initial_voltages(p)
    vp = initial_voltages(p)
    for _ in range(200):
        va, *_ = step_active(va, p)
        vp, *_ = step_passive(vp, p)
    assert va.max() - va.min() < vp.max() - vp.min()
    assert pack_energy(va, p) > pack_energy(vp, p)

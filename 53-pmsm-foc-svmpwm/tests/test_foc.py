"""Unit tests for the PMSM FOC model."""

import numpy as np
import pytest

from foc import (Params, clarke, inverse_clarke, inverse_park, park,
                 pi_step, simulate, svpwm_duties, torque_em)


def test_clarke_roundtrip_and_balance():
    va, vb = clarke(3.0, -1.2, -1.8)
    a, b, c = inverse_clarke(va, vb)
    assert max(abs(a - 3.0), abs(b + 1.2), abs(c + 1.8)) < 1e-12
    assert clarke(1.0, -0.5, -0.5) == pytest.approx((1.0, 0.0))


def test_park_roundtrip_and_dc():
    va, vb, th = 2.0, 1.0, 0.7
    vd, vq = park(va, vb, th)
    assert inverse_park(vd, vq, th) == pytest.approx((va, vb))
    tt = np.linspace(0, 0.01, 50)
    ang = 2 * np.pi * 100 * tt
    vd_arr = [park(5 * np.cos(ang[i]), 5 * np.sin(ang[i]), ang[i])[0]
              for i in range(50)]
    assert np.std(vd_arr) < 1e-9 and np.mean(vd_arr) == pytest.approx(5.0)


def test_svpwm_volt_second_and_range():
    for th in np.linspace(0, 2 * np.pi, 13):
        for vd, vq in [(0, 100), (50, 80), (-120, 30)]:
            da, db, dc = svpwm_duties(vd, vq, th, 400.0)
            assert min(da, db, dc) >= -1e-9 and max(da, db, dc) <= 1 + 1e-9
            va_c, vb_c = inverse_park(vd, vq, th)
            va_r, vb_r = clarke((da - .5) * 400, (db - .5) * 400,
                                 (dc - .5) * 400)
            assert abs(va_r - va_c) < 1e-9 and abs(vb_r - vb_c) < 1e-9


def test_pi_anti_windup():
    x = 0.0
    for _ in range(10):
        u, x = pi_step(1e6, x, 1.0, 10.0, 0.01, -5.0, 5.0)
        assert u == 5.0
    assert x <= (5.0 - 1e6) / 10.0 + 1e6 * 0.01 + 1e-6
    u, _ = pi_step(-1e6, 0.0, 1.0, 10.0, 0.01, -5.0, 5.0)
    assert u == -5.0


def test_torque_formula():
    p = Params()
    assert torque_em(p.p, p.psi_f, p.ld, p.lq, 0.0, 2.0) == \
        pytest.approx(1.5 * p.p * p.psi_f * 2.0)


def test_closed_loop_tracking():
    p = Params()
    t, out, _ = simulate(p)
    assert abs(out["w_m"][-1] - p.w_ref) / p.w_ref < 0.01
    i_end = int(0.79 / p.dt)
    theory = (p.t_load_mag + p.b * p.w_ref) / (1.5 * p.p * p.psi_f)
    assert abs(out["i_q"][i_end] - theory) < 0.05
    assert abs(out["i_d"][-1]) < 0.5
    assert np.array_equal(simulate(p)[1]["w_m"], out["w_m"])

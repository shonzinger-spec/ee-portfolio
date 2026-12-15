"""Unit tests for the SoH degradation model."""

import numpy as np
import pytest

from soh import (Params, arrhenius_ratio, calendar_fade_analytic,
                 cyclic_fade_analytic, simulate, years_to_eol)
from soh.model import K_R


def test_ah_throughput():
    p = Params()
    s = simulate(p)
    assert s["ah_cum"][-1] == pytest.approx(p.ah_per_day() * p.years
                                            * p.days_per_year)


def test_calendar_analytic():
    p = Params(km_per_day=0.0)
    s = simulate(p)
    assert 1 - s["soh"][-1] == pytest.approx(calendar_fade_analytic(p),
                                            rel=1e-12)
    # cyclic part is zero when no driving
    assert 1 - s["soh"][-1] > 0


def test_cyclic_analytic():
    p = Params(v_cell=0.0)
    s = simulate(p)
    assert 1 - s["soh"][-1] == pytest.approx(
        cyclic_fade_analytic(p, s["ah_cum"][-1]), rel=1e-12)


def test_arrhenius_ratio():
    r = arrhenius_ratio(25.0, 45.0)
    assert r == pytest.approx(2.43, rel=0.01)
    assert arrhenius_ratio(45.0, 25.0) == pytest.approx(1 / r, rel=1e-12)


def test_superposition_and_monotone():
    p = Params()
    s = simulate(p)
    f = calendar_fade_analytic(p) + cyclic_fade_analytic(p,
                                                         s["ah_cum"][-1])
    assert 1 - s["soh"][-1] == pytest.approx(f, rel=1e-12)
    assert np.all(np.diff(s["soh"]) <= 1e-15)
    assert np.all(np.diff(s["r_rel"]) >= -1e-15)
    assert s["r_rel"][-1] - 1 == pytest.approx(K_R * (1 - s["soh"][-1]))


def test_eol_temperature_sensitivity():
    assert 6.0 <= years_to_eol(Params()) <= 10.0
    assert years_to_eol(Params(t_c=35.0)) < years_to_eol(Params())

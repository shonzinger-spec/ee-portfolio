import numpy as np
import pytest

from fdtd.solver import C0, Config, make_masks, simulate


def small_config(**changes):
    values = dict(nx=144, ny=128, dx_m=.01, frequency_hz=500e6, steps=700,
                  courant_fraction=.95, source_current_a_m2=1e-3,
                  enclosure=(36, 108, 25, 103), gap_width_cells=7,
                  source_xy=(70, 64), probe_stride=20)
    values.update(changes)
    return Config(**values)


def test_timestep_obeys_two_dimensional_courant_bound():
    c = small_config()
    assert c.dt_s == pytest.approx(.95 * c.dx_m / (C0 * np.sqrt(2)))
    assert c.dt_s <= c.dx_m / (C0 * np.sqrt(2))
    with pytest.raises(ValueError):
        small_config(courant_fraction=1.01).validate()


def test_geometry_keeps_source_in_cavity_and_opens_only_requested_wall_cells():
    c = small_config()
    pec_open, inside = make_masks(c)
    pec_closed, _ = make_masks(c, close_gap=True)
    assert inside[c.source_xy[1], c.source_xy[0]]
    assert not pec_open[c.source_xy[1], c.source_xy[0]]
    assert np.count_nonzero(pec_closed) - np.count_nonzero(pec_open) == c.gap_width_cells
    x0, x1, y0, y1 = c.enclosure
    gap = np.flatnonzero(~pec_open[y0:y1 + 1, x1]) + y0
    assert len(gap) == c.gap_width_cells
    assert gap.min() > y0 and gap.max() < y1


def test_simulation_is_finite_deterministic_and_enforces_pec():
    c = small_config(steps=360)
    a = simulate(c)
    b = simulate(c)
    assert np.array_equal(a.envelope_v_m, b.envelope_v_m)
    assert np.isfinite(a.envelope_v_m).all()
    assert np.all(a.envelope_v_m[a.pec_mask] == 0)
    assert a.envelope_v_m.max() > 0


def test_open_gap_couples_field_outside_and_closed_wall_suppresses_it():
    c = small_config(steps=700)
    open_result = simulate(c)
    closed_result = simulate(c, close_gap=True)
    assert open_result.max_inside_v_m > 0
    assert open_result.max_outside_v_m > open_result.max_inside_v_m * 0.005
    assert closed_result.max_outside_v_m < open_result.max_outside_v_m * 0.1
    assert open_result.leakage_ratio > closed_result.leakage_ratio


def test_invalid_source_geometry_and_gap_width_are_rejected():
    with pytest.raises(ValueError):
        small_config(source_xy=(10, 10)).validate()
    with pytest.raises(ValueError):
        small_config(gap_width_cells=100).validate()


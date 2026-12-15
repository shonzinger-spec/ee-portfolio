import numpy as np
import pytest

from traction.model import (Config, PowerSegment, Train, calculate_vuf_pct,
                            phase_currents_from_pair_loads, run, solve_catenary_voltage)


def balanced_phases(vll=110_000.0):
    vp = vll / np.sqrt(3)
    return vp*np.array([1, np.exp(-2j*np.pi/3), np.exp(2j*np.pi/3)])


def test_equal_loads_rotated_across_phase_pairs_cancel_negative_sequence():
    v = balanced_phases()
    currents = phase_currents_from_pair_loads({"AB": 10e6+1e6j, "BC": 10e6+1e6j, "CA": 10e6+1e6j}, v)
    loaded = v - (0.08+0.8j)*currents
    assert calculate_vuf_pct(loaded) < 1e-10


def test_single_phase_pair_load_creates_voltage_unbalance():
    v = balanced_phases()
    currents = phase_currents_from_pair_loads({"AB": 15e6+4e6j}, v)
    loaded = v - (0.08+0.8j)*currents
    assert calculate_vuf_pct(loaded) > 0.01


def test_catenary_sag_increases_with_power_and_distance_impedance():
    vs = 25_000 + 0j
    near, _ = solve_catenary_voltage(vs, 5e6, .95, .05+.2j)
    far, _ = solve_catenary_voltage(vs, 5e6, .95, .8+2.0j)
    heavy, _ = solve_catenary_voltage(vs, 9e6, .95, .05+.2j)
    assert abs(near) > abs(far)
    assert abs(near) > abs(heavy)


def test_regeneration_can_raise_local_voltage():
    v, _ = solve_catenary_voltage(25_000+0j, -2e6, 1.0, .15+.1j)
    assert abs(v) > 25_000


def test_moving_train_assignment_and_full_profile_are_finite():
    seg = (PowerSegment(0, 100, 2.0),)
    # Cover the 7.5 km nearest-substation boundary during this short run.
    train = Train("test", 1, 100, 0, seg)
    c = Config(duration_s=100, dt_s=10, trains=(train,))
    out = run(c)
    assert out["train_position_km"][-1, 0] > out["train_position_km"][0, 0]
    assert set(out["train_substation_index"][:, 0]) >= {0, 1}
    assert np.isfinite(out["vuf_pct"]).all()
    assert np.isfinite(out["pantograph_voltage_v"]).all()


def test_noncontiguous_train_power_schedule_is_rejected():
    c = Config(duration_s=10, dt_s=1,
               trains=(Train("bad", 1, 0, 0, (PowerSegment(0, 4, 1), PowerSegment(5, 10, 0))),))
    with pytest.raises(ValueError):
        c.validate()

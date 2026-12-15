import numpy as np
import pytest

from traction.model import Config, Segment, Train, run, solve_step


def train(speed=10.0, current=500.0):
    return Train("test", 0.3, speed, 0.0, (Segment(0, 20, current),))


def config(**kwargs):
    values = dict(duration_s=20, dt_s=5, nx=17, soil_ny=7,
                  trains=(train(),))
    values.update(kwargs)
    return Config(**values)


def test_zero_load_network_has_zero_potential_and_current():
    c = config(trains=(train(current=0),))
    result = solve_step(c, 5)
    for key in ("rail_voltage_v", "rebar_voltage_v", "soil_potential_v", "rail_leakage_a_per_cell"):
        assert np.max(np.abs(result[key])) == pytest.approx(0.0, abs=1e-12)


def test_loaded_network_has_finite_rail_mesh_and_soil_potentials():
    result = solve_step(config(), 5)
    assert np.isfinite(result["soil_potential_v"]).all()
    assert np.max(result["rail_voltage_v"]) > 0
    assert np.max(result["rebar_voltage_v"]) > 0
    assert np.max(result["soil_potential_v"]) > 0
    assert np.max(np.abs(result["rail_leakage_a_per_cell"])) > 0


def test_current_balance_closes_at_rail_nodes():
    result = run(config())
    err = result["source_current_a"] - result["station_return_current_a"] - result["total_rail_leakage_a"]
    assert np.max(np.abs(err)) < 1e-8


def test_stronger_rail_to_mesh_coupling_increases_leakage():
    weak = solve_step(config(rail_concrete_resistance_ohm_per_cell=900), 5)
    strong = solve_step(config(rail_concrete_resistance_ohm_per_cell=100), 5)
    assert abs(strong["total_rail_leakage_a"]) > abs(weak["total_rail_leakage_a"])


def test_train_moves_and_leakage_hotspot_moves_with_it():
    c = config(trains=(Train("moving", 0.1, 20, 0, (Segment(0, 20, 800),)),))
    result = run(c)
    assert result["train_position_km"][-1, 0] > result["train_position_km"][0, 0]
    assert not np.allclose(result["rail_voltage_v"][0], result["rail_voltage_v"][2])
    assert np.isfinite(result["rebar_to_soil_a_per_cell"]).all()


def test_invalid_resistance_and_noncontiguous_schedule_rejected():
    with pytest.raises(ValueError):
        config(soil_resistivity_ohm_m=0).validate()
    bad = Train("bad", 0.3, 0, 0, (Segment(0, 5, 1), Segment(6, 20, 0)))
    with pytest.raises(ValueError):
        config(trains=(bad,)).validate()

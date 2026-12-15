import pytest

from ion.model import Config, simulate


def test_default_converter_builds_near_one_kilovolt_with_small_sampled_ripple():
    _, summary = simulate()
    assert 1004.0 <= summary["settled_mean_output_v"] <= 1013.0
    assert summary["settled_ripple_v_pp"] < 0.1
    assert summary["final_input_bus_v"] < Config().bus_voltage_v


def test_heavier_load_reduces_output_and_bus_voltage():
    _, light = simulate(Config(load_current_a=0.025))
    _, heavy = simulate(Config(load_current_a=0.065))
    assert heavy["settled_mean_output_v"] < light["settled_mean_output_v"]
    assert heavy["final_input_bus_v"] < light["final_input_bus_v"]


def test_no_load_reaches_ideal_stage_sum():
    _, summary = simulate(Config(load_current_a=0.0))
    assert summary["settled_mean_output_v"] == pytest.approx(summary["ideal_no_load_voltage_v"], abs=1e-8)
    assert summary["settled_ripple_v_pp"] == pytest.approx(0.0)


def test_more_stages_raise_ideal_no_load_voltage():
    assert Config(stages=12).ideal_no_load_v > Config(stages=10).ideal_no_load_v


def test_invalid_configuration_is_rejected():
    with pytest.raises(ValueError):
        simulate(Config(stages=1))
    with pytest.raises(ValueError):
        simulate(Config(converter_efficiency=1.1))


def test_trace_sampling_covers_requested_duration():
    cfg = Config(simulation_time_s=0.01, capture_every_steps=20)
    rows, summary = simulate(cfg)
    assert rows[0].time_s == 0.0
    assert rows[-1].time_s == pytest.approx(cfg.simulation_time_s)
    assert summary["sample_count"] == len(rows)


def test_non_step_aligned_duration_ends_at_requested_time():
    cfg = Config(simulation_time_s=0.010003)
    rows, _ = simulate(cfg)
    assert rows[-1].time_s == pytest.approx(cfg.simulation_time_s)


def test_nan_configuration_is_rejected():
    with pytest.raises(ValueError):
        simulate(Config(bus_voltage_v=float("nan")))

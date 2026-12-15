import pytest

from cccv_charger.simulation import ChargerConfig, simulate


def test_charge_transitions_smoothly_and_respects_limits():
    result = simulate()
    rows = result["samples"]
    summary = result["summary"]
    assert summary["entered_cv"]
    assert summary["max_charge_current_a"] <= 1.0 + 1e-9
    assert summary["max_current_command_a"] <= 1.0 + 1e-9
    assert summary["max_cell_voltage_v"] <= 4.2 + 0.005
    assert summary["final_soc"] > 0.9
    assert rows[-1]["cv_blend"] > 0.9
    # Blending must not introduce a current-reference jump larger than the CC envelope.
    assert max(abs(b["current_reference_a"] - a["current_reference_a"]) for a, b in zip(rows, rows[1:])) < 0.08


def test_current_loop_tracks_a_lower_cv_request():
    cfg = ChargerConfig(duration_s=10, current_limit_a=0.4, voltage_limit_v=4.2)
    result = simulate(cfg)
    assert result["summary"]["max_charge_current_a"] <= 0.4 + 1e-9


def test_invalid_configuration_fails_closed():
    with pytest.raises(ValueError, match="initial_soc"):
        simulate(ChargerConfig(initial_soc=1.0))

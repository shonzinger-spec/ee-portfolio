from dataclasses import replace

import numpy as np
import pytest

from evcharger import model
from evcharger.model import (Charger, Pack, make_telegram, simulate, telegram_valid,
                             thermal_current_limit, thermal_level)

NAN = float("nan")
FIELDS = dict(soc=.5, core_temp_c=30., max_cell_terminal_v=3.8, max_cell_ocv_v=3.7, pack_terminal_v=810.)


def changes(status):
    return int(np.count_nonzero(status[1:] != status[:-1]))


def with_sensor(monkeypatch, field, function):
    """Alter one reported value while the simulated pack keeps its true value."""
    original = model.make_telegram
    names = ("sequence", "timestamp_s", *FIELDS)

    def altered(*values):
        data = dict(zip(names, values))
        data[field] = function(data["timestamp_s"], data[field])
        return original(**data)
    monkeypatch.setattr(model, "make_telegram", altered)


def test_thermal_thresholds_step_down_at_inclusive_limits():
    for temp, expected in ((10.0, (100, "CC")), (44.999, (100, "CC")), (45.0, (75.0, "THERMAL_LEVEL_1")),
                           (50.0, (65.0, "THERMAL_LEVEL_2")), (55.0, (0.0, "THERMAL_CUTOFF")),
                           (9.999, (30.0, "COLD_LIMIT")), (0.0, (30.0, "COLD_LIMIT")),
                           (-0.001, (0.0, "COLD_STOP")), (NAN, (0.0, "THERMAL_CUTOFF"))):
        assert thermal_current_limit(100, temp) == expected


def test_thermal_level_clears_two_degrees_lower():
    assert [thermal_level(t, 1) for t in (44.9, 43.0, 42.99)] == [1, 1, 0]
    assert [thermal_level(t, 2) for t in (48.0, 47.99, 42.0)] == [2, 1, 0]


def test_telegram_integrity_sequence_and_freshness():
    frame = make_telegram(4, 1.0, .5, 30, 3.8, 3.7, 810)
    assert telegram_valid(frame, 4, 1.5, 2.0)
    assert telegram_valid(frame, 4, 3.0, 2.0)
    assert not telegram_valid(frame, 5, 1.5, 2.0)
    assert not telegram_valid(frame, 4, 3.01, 2.0)
    assert not telegram_valid(frame, 4, 0.9, 2.0), "a frame from the future"
    assert not telegram_valid(replace(frame, crc32=frame.crc32 ^ 1), 4, 1.5, 2.0)


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", [NAN, float("inf"), -300.0, 1e9])
def test_implausible_reading_rejects_the_frame(field, value):
    assert not telegram_valid(make_telegram(1, 0.0, **{**FIELDS, field: value}), 1, 0.0, 2.0)


def test_failed_temperature_sensor_stops_charging(monkeypatch):
    with_sensor(monkeypatch, "core_temp_c", lambda t, v: NAN if t >= 100 else v)
    out = simulate(300)
    assert out["current_a"][100] > 80
    assert np.all(out["current_a"][101:] == 0)
    assert set(out["status"][100:]) == {"COMM_FAULT"}


def test_no_charging_below_freezing_and_reduced_when_cold():
    for temp, limit in ((-30, 0), (-0.1, 0), (5, 27.0)):
        out = simulate(60, pack=Pack(initial_core_temp_c=temp, ambient_temp_c=temp))
        assert out["current_a"].max() == pytest.approx(limit, abs=0.01)


def test_hot_pack_trips_and_latches_charge_current_off():
    out = simulate(duration_s=3600, dt_s=1, pack=Pack(initial_soc=.5,
        initial_core_temp_c=44.9, pack_thermal_resistance_k_per_w=.08))
    assert out["summary"]["thermal_cutoff"]
    assert 55.0 <= out["summary"]["max_core_temp_c"] < 55.05
    assert "THERMAL_LEVEL_1" in out["status"] and "THERMAL_LEVEL_2" in out["status"]
    cutoff = np.flatnonzero(out["status"] == "THERMAL_CUTOFF")[0]
    assert out["core_temp_c"][-1] < 53.0, "it cools far enough to restart if it were not latched"
    assert np.all(out["current_target_a"][cutoff:] == 0)
    assert np.all(out["current_a"][cutoff + 1:] == 0)


def test_current_does_not_chatter_near_a_thermal_step():
    out = simulate(3600, pack=Pack(initial_soc=.1, initial_core_temp_c=44.99,
                                   pack_thermal_resistance_k_per_w=.0145))
    assert "THERMAL_LEVEL_1" in out["status"]
    assert changes(out["status"]) <= 20


def test_thermal_level_reduces_the_actual_current():
    out = simulate(120, pack=Pack(initial_soc=.3, initial_core_temp_c=46))
    assert out["current_a"][-1] == pytest.approx(67.5, abs=0.1)
    out = simulate(120, pack=Pack(initial_soc=.3, initial_core_temp_c=51))
    assert out["current_a"][-1] == pytest.approx(58.5, abs=0.1)


def test_corrupt_frame_stops_at_once_then_ramps_back():
    out = simulate(duration_s=60, corrupt_sequence=30)
    assert out["status"][30] == "COMM_FAULT" and out["status"][31] == "CC"
    assert out["current_a"][30] > 80 and out["current_a"][31] == 0
    assert out["current_a"][32] == pytest.approx(20)


@pytest.mark.parametrize("temp,c_rate", [(25.0, 1.0), (44.9, 1.0), (44.5, 2.2)])
def test_slew_limit_holds_in_both_directions_except_for_a_stop(temp, c_rate):
    out = simulate(3600, pack=Pack(initial_soc=.5, initial_core_temp_c=temp,
                                   pack_thermal_resistance_k_per_w=.08), charger=Charger(cc_c_rate=c_rate))
    step = np.diff(out["current_a"])
    stopped = np.isin(out["status"][:-1], ["THERMAL_CUTOFF", "COMPLETE", "COMM_FAULT"])
    assert np.max(step) <= 20 + 1e-9
    assert np.min(step[~stopped]) >= -20 - 1e-9
    level = np.flatnonzero(out["status"] == "THERMAL_LEVEL_1")[0]
    assert out["current_a"][level + 1] > out["current_target_a"][level] + 5, "the current lags a lower target"


@pytest.mark.parametrize("c_rate", [1.0, 2.2, 3.0])
@pytest.mark.parametrize("soc", [0.1, 0.5, 0.9])
def test_cell_station_and_power_limits(c_rate, soc):
    out = simulate(3600, pack=Pack(initial_soc=soc, pack_thermal_resistance_k_per_w=.004),
                   charger=Charger(cc_c_rate=c_rate, max_current_a=250))
    assert np.max(out["max_cell_terminal_v"]) <= 4.15
    assert np.max(out["pack_voltage_v"]) <= 900
    assert np.max(out["pack_voltage_v"] * out["current_a"]) <= 150_000
    assert np.max(out["current_a"]) <= 250
    if c_rate > 2 and soc == 0.5:
        assert np.max(out["pack_voltage_v"] * out["current_a"]) > 149_000, "the power limit is reached"


def test_station_current_limit():
    assert simulate(300, charger=Charger(max_current_a=40))["current_a"].max() == pytest.approx(40, abs=0.01)


def test_low_station_voltage_limit_is_approached_smoothly():
    out = simulate(3600, charger=Charger(max_output_voltage_v=860))
    assert 857 < np.max(out["pack_voltage_v"]) < 860
    assert "STATION_VOLTAGE_LIMIT" in out["status"]
    assert changes(out["status"]) <= 6
    assert out["summary"]["final_soc"] < 1.0


def test_energy_balance():
    """Electrical input equals stored energy plus heat, and heat equals warming plus cooling."""
    p = Pack(initial_soc=.3)
    out = simulate(1800, pack=p)
    i, temp = out["current_a"][1:], out["core_temp_c"]
    heat = np.sum(np.diff(temp) * p.pack_heat_capacity_j_per_k
                  + (temp[:-1] - p.ambient_temp_c) / p.pack_thermal_resistance_k_per_w)
    stored = np.sum(i * p.cells_in_series * np.array([p.cell_ocv(s) for s in out["soc"][:-1]]))
    electrical = np.sum(i * out["pack_voltage_v"][1:])
    assert electrical - stored == pytest.approx(heat, rel=0.03)


def test_completion_stops_charging():
    out = simulate(3600)
    done = np.flatnonzero(out["status"] == "COMPLETE")[0]
    assert np.all(out["current_a"][done + 1:] == 0)
    assert np.all(np.diff(out["soc"]) >= 0)


@pytest.mark.parametrize("bad", [dict(initial_soc=1.1), dict(initial_core_temp_c=NAN), dict(cells_in_series=216.5),
                                 dict(initial_core_temp_c=1e6), dict(ambient_temp_c=float("inf"))])
def test_invalid_pack_rejected(bad):
    with pytest.raises(ValueError):
        Pack(**bad).validate()


def test_invalid_charger_and_timestep_rejected():
    for bad in (dict(max_power_w=0), dict(max_power_w=NAN)):
        with pytest.raises(ValueError):
            Charger(**bad).validate()
    with pytest.raises(ValueError):
        simulate(10, dt_s=2.5)

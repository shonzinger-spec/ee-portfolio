from dataclasses import replace

import numpy as np
import pytest

from evcharger.model import (BmsTelegram, Charger, Pack, make_telegram, simulate,
                             telegram_valid, thermal_current_limit)


def test_thermal_thresholds_step_down_at_inclusive_limits():
    assert thermal_current_limit(100, 44.999) == (100, "CC")
    assert thermal_current_limit(100, 45.0) == (75.0, "THERMAL_LEVEL_1")
    assert thermal_current_limit(100, 50.0) == (65.0, "THERMAL_LEVEL_2")
    assert thermal_current_limit(100, 55.0) == (0.0, "THERMAL_CUTOFF")


def test_telegram_integrity_sequence_and_freshness():
    frame = make_telegram(4, 1.0, .5, 30, 3.8, 3.7, 810)
    assert telegram_valid(frame, 4, 1.5, 2.0)
    assert not telegram_valid(frame, 5, 1.5, 2.0)
    assert not telegram_valid(frame, 4, 4.0, 2.0)
    assert not telegram_valid(replace(frame, crc32=frame.crc32 ^ 1), 4, 1.5, 2.0)


def test_hot_pack_trips_and_latches_charge_current_off():
    out = simulate(duration_s=3600, dt_s=1, pack=Pack(initial_soc=.5,
        initial_core_temp_c=44.9, pack_thermal_resistance_k_per_w=.08))
    assert out["summary"]["thermal_cutoff"]
    assert out["summary"]["max_core_temp_c"] >= 55.0
    assert "THERMAL_LEVEL_1" in out["status"] and "THERMAL_LEVEL_2" in out["status"]
    assert "THERMAL_CUTOFF" in out["status"]
    cutoff = np.flatnonzero(out["status"] == "THERMAL_CUTOFF")[0]
    assert out["current_target_a"][cutoff] == 0
    assert np.all(out["current_a"][cutoff + 1:] == 0)


def test_corrupt_frame_fails_current_to_zero():
    out = simulate(duration_s=20, corrupt_sequence=3)
    assert out["status"][3] == "COMM_FAULT"
    assert out["current_target_a"][3] == 0
    assert out["current_a"][4] < out["current_a"][3]


def test_pack_voltage_and_station_power_limits():
    out = simulate(duration_s=1800)
    assert np.max(out["max_cell_terminal_v"]) <= 4.15 + 1e-9
    assert np.max(out["pack_voltage_v"]) <= 900 + 1e-9
    assert np.all(out["current_a"] <= 200 + 1e-9)
    assert np.all(np.diff(out["soc"]) >= 0)
    assert np.max(out["core_temp_c"]) < 55.0 or out["summary"]["thermal_cutoff"]
    if out["summary"]["final_soc"] == 1.0:
        assert "COMPLETE" in out["status"]


def test_invalid_pack_and_charger_configuration_rejected():
    with pytest.raises(ValueError):
        Pack(initial_soc=1.1).validate()
    with pytest.raises(ValueError):
        Charger(max_power_w=0).validate()

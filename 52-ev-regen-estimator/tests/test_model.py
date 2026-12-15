import numpy as np
import pytest

from evregen.model import Vehicle, load_cycle, simulate


def test_cycle_is_full_epa_trace():
    t, v = load_cycle("data/ftp75.txt")
    assert t[0] == 0 and t[-1] == 1874
    assert len(t) == 1875
    assert np.max(v) > 25
    assert np.all(np.diff(t) == 1)


def test_braking_split_is_conservative_and_limits_respected():
    t = np.arange(7.0)
    v = np.array([0, 8, 12, 12, 9, 4, 0], dtype=float)
    cfg = Vehicle(battery_charge_limit_kw=4.0, initial_soc=.97)
    out = simulate(t, v, cfg)
    gross = out["braking_mechanical_w"]
    split = out["regen_mechanical_w"] + out["friction_brake_w"]
    assert np.allclose(gross, split, atol=1e-9)
    assert np.all(out["regen_dc_w"] <= 4000 + 1e-9)
    assert np.all(out["regen_mechanical_w"] <= gross + 1e-9)
    assert np.allclose(out["regen_wheel_torque_nm"] + out["friction_brake_torque_nm"],
                       out["wheel_brake_torque_nm"], atol=1e-8)
    assert np.all((out["soc"] >= .97) & (out["soc"] <= 1.0))


def test_zero_braking_recovers_nothing():
    out = simulate(np.arange(4.0), np.array([0, 5, 10, 15], dtype=float))
    assert np.sum(out["regen_dc_w"]) == pytest.approx(0.0)
    assert np.sum(out["friction_brake_w"]) == pytest.approx(0.0)
    assert out["summary"]["recovery_ratio_pct"] == 0.0


def test_validation_rejects_invalid_efficiency():
    with pytest.raises(ValueError):
        Vehicle(regen_efficiency=((1.1,) * 5,) * 5).validate()

import numpy as np
import pytest

from traction.model import Config, simulate


def test_zero_power_leaves_state_unchanged():
    c = Config()
    out = simulate(np.zeros(20), c)
    assert np.all(out["battery_soc_end"] == pytest.approx(c.battery_initial_soc))
    assert np.all(out["cap_soc_end"] == pytest.approx(c.cap_initial_soc))
    assert out["battery_throughput_kwh"] == 0


def test_traction_discharges_and_regen_charges_storage():
    out = simulate(np.array([300.0]*20 + [-300.0]*20), Config(dt_s=1))
    assert out["battery_soc_end"][5] < out["battery_soc"][5]
    assert out["cap_soc_end"][22] > out["cap_soc"][22]


def test_soc_and_power_limits_are_enforced():
    c = Config(dt_s=1, cap_initial_soc=.94, battery_initial_soc=.16,
               battery_max_power_kw=100, battery_charge_power_kw=80, cap_max_power_kw=60)
    out = simulate(np.array([10000.0, -10000.0]*10), c)
    assert np.max(np.abs(out["battery_power_kw"])) <= 100+1e-9
    assert np.max(np.abs(out["cap_power_kw"])) <= 60+1e-9
    assert np.all(out["battery_soc_end"] >= c.battery_min_soc-1e-12)
    assert np.all(out["battery_soc_end"] <= c.battery_max_soc+1e-12)
    assert np.all(out["cap_soc_end"] >= c.cap_min_soc-1e-12)
    assert np.all(out["cap_soc_end"] <= c.cap_max_soc+1e-12)


def test_hybrid_smooths_battery_power_on_pulse_duty_cycle():
    duty = np.array([400.0]*8 + [0.0]*12 + [-450.0]*6 + [0.0]*12 + [350.0]*8 + [0.0]*12)
    out = simulate(duty, Config())
    assert out["battery_peak_power_kw"] < out["battery_only_peak_power_kw"]
    assert np.max(np.abs(out["cap_power_kw"])) > 0
    assert out["battery_cycle_throughput_reduction_pct_proxy"] > 0


def test_bus_storage_power_balance_and_conversion_energy_close():
    out = simulate(np.array([250.0]*20 + [-200.0]*10 + [50.0]*10), Config())
    assert out["storage_energy_balance_error_kwh"] == pytest.approx(0.0, abs=1e-10)
    assert out["storage_conversion_losses_kwh"] >= 0


def test_invalid_configuration_or_profile_rejected():
    with pytest.raises(ValueError):
        Config(dt_s=0).validate()
    with pytest.raises(ValueError):
        simulate(np.array([1.0, np.nan]), Config())

from dataclasses import replace
import json
import math
from pathlib import Path

import pytest

from cccv_charger.simulation import ChargerConfig, simulate

C = ChargerConfig()
FINE = dict(log_interval_s=.1)


@pytest.fixture(scope="module")
def charge():
    return simulate(replace(C, **FINE))


def test_charge_runs_cc_then_cv_then_stops(charge):
    rows, summary = charge["samples"], charge["summary"]
    assert [b["mode"] for a, b in zip([{"mode": ""}] + rows, rows) if a["mode"] != b["mode"]] == ["CC", "CV", "DONE"]
    assert summary["entered_cv"] and summary["stop_reason"] == "DONE"
    assert summary["max_charge_current_a"] <= 1.0 + 1e-9
    assert summary["max_current_command_a"] <= 1.0
    assert summary["max_cell_voltage_v"] <= 4.2 + 0.005
    assert .99 < summary["final_soc"] < 1.0


def test_constant_current_phase_matches_hand_calculation(charge):
    """1 A into 2 Ah from 20%: the taper starts when 3 + 1.2 soc + 0.06 reaches 4.2 V."""
    row = next(r for r in charge["samples"] if r["mode"] == "CV")
    soc = (4.2 - .06 - 3.0) / 1.2
    assert row["soc"] == pytest.approx(soc, abs=.003)
    assert row["time_s"] == pytest.approx((soc - .2) * 2 * 3600, rel=.005)
    held = [r for r in charge["samples"] if 60 < r["time_s"] < row["time_s"]]
    assert all(r["charge_current_a"] == pytest.approx(1.0, abs=.0101) for r in held)


def test_requests_change_smoothly(charge):
    rows = [r for r in charge["samples"] if r["mode"] in ("CC", "CV")]
    assert max(abs(b["current_reference_a"] - a["current_reference_a"]) for a, b in zip(rows, rows[1:])) < .001


def test_voltage_is_held_during_the_taper(charge):
    rows = [r for r in charge["samples"] if r["mode"] == "CV"]
    tail = rows[len(rows) // 2:]
    assert all(r["cell_voltage_v"] == pytest.approx(4.2, abs=.003) for r in tail)


def test_charge_ends_after_the_hold_time_and_stays_off(charge):
    rows = charge["samples"]
    stop = charge["summary"]["stop_time_s"]
    low = next(r["time_s"] for r in rows if r["mode"] == "CV" and r["charge_current_a"] < .1)
    assert stop - low == pytest.approx(30, abs=.2)
    after = [r for r in rows if r["time_s"] > stop + 3]
    assert after and all(r["charge_current_a"] < 1e-4 and r["mode"] == "DONE" for r in after)


def test_low_current_at_the_start_is_not_the_end_of_charge():
    result = simulate(replace(C, duration_s=60, cutoff_hold_s=.1))
    assert result["summary"]["stop_reason"] is None


@pytest.mark.parametrize("resistance", [.02, .06, .1, .3, 1.0])
@pytest.mark.parametrize("soc", [.2, .9, .99])
def test_voltage_limit_over_cells_with_scaled_gains(resistance, soc):
    result = simulate(replace(C, cell_resistance_ohm=resistance, initial_soc=soc,
                              voltage_kp=.3 / resistance, voltage_ki=.06 / resistance, duration_s=20_000))
    assert result["summary"]["max_cell_voltage_v"] <= 4.2 + .005
    assert result["summary"]["max_charge_current_a"] <= 1.0 + 1e-9
    assert result["summary"]["stop_reason"] == "DONE"


@pytest.mark.parametrize("dt", [.02, .05, .125])
def test_result_does_not_depend_on_the_step(charge, dt):
    other = simulate(replace(C, dt_s=dt, duration_s=8000))["summary"]
    assert other["stop_time_s"] == pytest.approx(charge["summary"]["stop_time_s"], abs=5)
    assert other["max_cell_voltage_v"] == pytest.approx(charge["summary"]["max_cell_voltage_v"], abs=2e-4)


def test_lower_current_limit_is_respected():
    result = simulate(replace(C, duration_s=100, current_limit_a=.4))
    assert result["samples"][-1]["charge_current_a"] == pytest.approx(.4, abs=1e-6)
    assert result["summary"]["max_charge_current_a"] <= .4 + 1e-9


def test_overvoltage_stops_the_charge_and_latches():
    """A tiny cell charged at 60 times its capacity per hour outruns the voltage loop."""
    result = simulate(replace(C, capacity_ah=1 / 60, initial_soc=.8, duration_s=300, **FINE))
    summary = result["summary"]
    assert summary["stop_reason"] == "FAULT_OVERVOLTAGE"
    crossing = next(r["time_s"] for r in result["samples"] if r["cell_voltage_v"] > 4.25)
    assert summary["stop_time_s"] == pytest.approx(crossing)
    assert result["samples"][-1]["mode"] == "FAULT_OVERVOLTAGE"
    assert result["samples"][-1]["current_command_a"] == 0


@pytest.mark.parametrize("bad", [
    dict(initial_soc=1.0), dict(voltage_limit_v=4.25), dict(cutoff_current_a=1.0), dict(dt_s=.5),
    dict(cell_resistance_ohm=.3), dict(current_limit_a=math.nan), dict(duration_s=math.inf), dict(capacity_ah=0)])
def test_unsafe_configuration_is_refused(bad):
    with pytest.raises(ValueError):
        simulate(replace(C, **bad))


def test_example_matches_the_defaults():
    data = json.loads((Path(__file__).resolve().parents[1] / "data/example_config.json").read_text())
    assert ChargerConfig(**data) == C

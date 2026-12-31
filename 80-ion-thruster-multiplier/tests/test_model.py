import csv
import json
import math
from dataclasses import replace
from pathlib import Path
import subprocess
import sys

import pytest

from ion.model import Config, simulate

ROOT = Path(__file__).resolve().parents[1]


def load_drop(cfg, summary):
    """Output lost below the ideal sum at the measured bus voltage."""
    return cfg.stages * (2 * cfg.gain * summary["final_input_bus_v"] - 2 * cfg.diode_drop_v) - summary["mean_output_v"]


@pytest.fixture(scope="module")
def default():
    return simulate()


def test_default_supply_reaches_about_one_kilovolt(default):
    _, _, s = default
    assert s["settled"]
    assert s["mean_output_v"] == pytest.approx(1000, abs=10)
    assert s["voltage_error_from_1000v"] == pytest.approx(s["mean_output_v"] - 1000)
    assert s["secondary_peak_no_sag_v"] == pytest.approx(28 * 2.0 * 0.98)
    assert s["ideal_no_load_voltage_v"] == pytest.approx(10 * (2 * 54.88 - 1.3))


@pytest.mark.parametrize("frequency, steps, time_s", [(12_500.0, 400, 0.08), (25_000.0, 200, 0.04), (50_000.0, 200, 0.04)])
def test_drop_and_ripple_match_the_textbook(frequency, steps, time_s):
    cfg = Config(switching_frequency_hz=frequency, steps_per_period=steps, simulation_time_s=time_s)
    _, _, s = simulate(cfg)
    # 10 stages: 716.67 and 55 times I/(fC), from the published formulas.
    unit = 0.05 / (frequency * 20e-6)
    assert s["textbook_load_drop_v"] == pytest.approx((2000 / 3 + 50 - 10 / 6) * unit)
    assert load_drop(cfg, s) == pytest.approx(715 * unit, rel=0.12)
    assert s["ripple_v_pp"] == pytest.approx(55 * unit, rel=0.03)


def test_no_load_reaches_the_ideal_sum():
    cfg = Config(load_current_a=0.0)
    _, _, s = simulate(cfg)
    assert s["mean_output_v"] == pytest.approx(s["ideal_no_load_voltage_v"], rel=0.005)
    assert s["mean_output_v"] <= s["ideal_no_load_voltage_v"]
    assert s["ripple_v_pp"] < 0.3


def test_one_stage_doubles_the_peak():
    cfg = Config(stages=1, load_current_a=0.001, simulation_time_s=0.01)
    _, _, s = simulate(cfg)
    assert s["mean_output_v"] == pytest.approx(2 * 54.88 - 1.3, abs=0.5)


def test_energy_from_the_supply_is_accounted_for(default):
    rows, _, s = default
    assert abs(s["energy_imbalance_percent"]) < 1.5
    total = s["energy_to_load_j"] + s["energy_stored_j"] + s["energy_lost_j"]
    assert s["energy_from_supply_j"] == pytest.approx(total, rel=0.015)
    period = Config().period_s
    assert sum(28 * r.input_current_a for r in rows) * period == pytest.approx(s["energy_from_supply_j"])
    assert sum(r.output_v * r.load_current_a for r in rows) * period == pytest.approx(s["energy_to_load_j"], rel=0.02)
    # Twenty capacitors near 2 x peak (the first near 1 x) hold about 2 J.
    assert s["energy_stored_j"] == pytest.approx(0.5 * 20e-6 * (19 * 101**2 + 53**2), rel=0.05)
    # At steady output the converter efficiency sets the smallest possible input.
    assert s["final_input_current_a"] * 28 > s["mean_output_v"] * 0.05 / 0.82


def test_charging_draws_a_surge_and_sags_the_bus(default):
    rows, _, s = default
    assert s["peak_input_current_a"] == pytest.approx(max(r.input_current_a for r in rows))
    assert s["peak_input_current_a"] > 5 * s["final_input_current_a"]
    lowest = min(r.input_bus_v for r in rows)
    assert lowest == pytest.approx(28 - 0.15 * s["peak_input_current_a"], abs=0.3)
    # Battery current in steady state is the sag over the source resistance.
    assert s["final_input_current_a"] == pytest.approx((28 - s["final_input_bus_v"]) / 0.15, rel=0.05)


def test_heavier_load_lowers_output_and_bus():
    results = [simulate(Config(load_current_a=a))[2] for a in (0.025, 0.1, 0.5)]
    for light, heavy in zip(results, results[1:]):
        assert heavy["mean_output_v"] < light["mean_output_v"]
        assert heavy["final_input_bus_v"] < light["final_input_bus_v"]


def test_a_short_run_says_it_has_not_settled():
    assert not simulate(Config(simulation_time_s=0.004))[2]["settled"]


def test_full_waveform_is_kept_for_the_last_periods(default):
    rows, detail, s = default
    assert len(rows) == s["sample_count"] == 1000
    assert rows[1].time_s == pytest.approx(Config().period_s)
    assert len(detail) == 600
    secondary = [d[1] for d in detail]
    assert max(secondary) == pytest.approx(1.96 * s["final_input_bus_v"], rel=0.002)
    assert min(secondary) == pytest.approx(-max(secondary), rel=0.002)
    output = [d[2] for d in detail[-200:]]
    assert max(output) - min(output) == pytest.approx(s["ripple_v_pp"])
    assert sum(output) / 200 == pytest.approx(s["mean_output_v"])


def test_time_step_does_not_change_the_answer(default):
    fine = simulate(Config(steps_per_period=400))[2]
    assert fine["mean_output_v"] == pytest.approx(default[2]["mean_output_v"], rel=0.002)


@pytest.mark.parametrize("changes", [
    dict(stages=0), dict(stages=2.5), dict(stages=41), dict(converter_efficiency=1.1), dict(bus_voltage_v=math.nan),
    dict(load_current_a=-0.01), dict(load_current_a=math.inf), dict(stage_capacitance_f=0.0), dict(simulation_time_s=1e-4),
    dict(steps_per_period=20), dict(stage_capacitance_f=2e-6), dict(stages=20)])
def test_invalid_configuration_is_rejected(changes):
    with pytest.raises(ValueError):
        simulate(replace(Config(), **changes))


def test_command_line_output(tmp_path):
    subprocess.run([sys.executable, "-m", "ion", "--output", str(tmp_path), "--duration-ms", "2"], cwd=ROOT, check=True,
                   capture_output=True)
    rows = list(csv.DictReader((tmp_path / "trace.csv").read_text().splitlines()))
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert len(rows) == summary["sample_count"] == 50
    assert float(rows[-1]["output_v"]) > float(rows[0]["output_v"]) == 0
    assert "</svg>" in (tmp_path / "waveforms.svg").read_text()

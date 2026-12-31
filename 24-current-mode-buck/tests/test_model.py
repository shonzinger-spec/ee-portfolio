from dataclasses import replace
import math

import numpy as np
import pytest

from buck_control import (BuckConfig, averaged_load_step, frequency_response, linearize, loop_stability,
                          slope_compensation, switching_simulation)

C = BuckConfig()


def test_operating_point_and_slopes_by_hand():
    # 30 V at 10 A with 0.05 ohm in the inductor: 30.5 V before it.
    assert C.duty_ratio == pytest.approx(30.5 / 48)
    s = slope_compensation(C)
    assert s["inductor_rise_slope_a_per_s"] == pytest.approx(17.5 / 500e-6)
    assert s["inductor_fall_slope_a_per_s"] == pytest.approx(30.5 / 500e-6)
    assert s["minimum_compensation_a_per_s"] == pytest.approx(13000)
    assert s["selected_compensation_a_per_s"] == pytest.approx(39000)
    assert s["modulator_gain_duty_per_v"] == pytest.approx(50000 / (0.02 * 74000))
    assert s["cycle_error_ratio"] == pytest.approx(-22 / 74)
    assert s["half_frequency_q"] == pytest.approx(1 / (math.pi * (74 / 35 * (1 - 30.5 / 48) - 0.5)))


def test_ramp_is_needed_only_above_half_duty():
    low = slope_compensation(replace(C, output_voltage_v=12.0))
    assert low["minimum_compensation_a_per_s"] == 0 and abs(low["cycle_error_ratio"]) < 1
    assert slope_compensation(replace(C, slope_compensation_factor=1.0))["cycle_error_ratio"] == pytest.approx(-1)


def test_power_stage_matches_the_circuit_impedances():
    m = linearize(C)
    for f in (10.0, 300.0, 5000.0, 40000.0):
        s = 2j * np.pi * f
        capacitor = 0.03 + 1 / (s * 470e-6)
        shunt = 3 * capacitor / (3 + capacitor)
        inductor = 0.05 + s * 500e-6
        states = np.linalg.inv(s * np.eye(2) - m["A"])
        assert (m["C"] @ states @ m["B_duty"])[0, 0] == pytest.approx(48 * shunt / (shunt + inductor), rel=1e-9)
        # Extra load current sees the inductor and the shunt in parallel.
        assert (m["C"] @ states @ m["B_load"])[0, 0] + m["D_load"] == pytest.approx(-shunt * inductor / (shunt + inductor), rel=1e-9)


def test_control_voltage_sets_the_current():
    r = frequency_response(np.array([1.0, 2000.0]), C)
    # With the current loop closed the inductor is a current source: no resonance, about R / Ri at low frequency.
    assert abs(r["control_to_output"][0]) == pytest.approx(3 / 0.02, rel=0.12)
    wide = np.abs(frequency_response(np.logspace(0, 4, 400), C)["control_to_output"])
    assert np.all(np.diff(wide) < 0)
    assert np.abs(frequency_response(np.array([328.0]), C)["duty_to_output"])[0] > 2 * 48


@pytest.mark.parametrize("target_hz, tolerance", [(500, .01), (2200, .01), (6000, .02), (12000, .08)])
def test_loop_matches_the_switching_simulation(target_hz, tolerance):
    cycles = round(50000 / target_hz * 20)
    f = 50000 * 20 / cycles
    r = switching_simulation(C, .01 + cycles / 50000, reference_v=lambda t: .02 * np.sin(2 * np.pi * f * t))
    t, y = r["time_s"][-cycles:], r["output_v"][-cycles:]
    measured = 2j * np.mean((y - y.mean()) * np.exp(-2j * np.pi * f * t)) / .02
    # The reference is held and the output averaged over each cycle.
    held = np.sinc(f / 50000)
    expected = frequency_response(np.array([f]), C)["closed_loop"][0] * held**2 * np.exp(-1j * np.pi * f / 50000)
    assert abs(measured - expected) < tolerance


def test_margins_use_the_worst_crossing():
    s = loop_stability(C)
    assert len(s["gain_crossings_hz"]) == 1 and 2000 < s["gain_crossover_hz"] < 5000
    assert s["phase_margin_deg"] > 45 and s["gain_margin_db"] > 6
    at = frequency_response(np.array([s["gain_crossover_hz"]]), C)["open_loop"][0]
    assert abs(at) == pytest.approx(1, abs=1e-4)
    assert s["phase_margin_deg"] == pytest.approx(180 + np.degrees(np.angle(at)), abs=.01)
    at = frequency_response(np.array([s["phase_crossover_hz"]]), C)["open_loop"][0]
    assert at.real == pytest.approx(-10 ** (-s["gain_margin_db"] / 20), rel=1e-3) and abs(at.imag) < 1e-4


def test_several_crossings_report_the_smallest_margin():
    # Weak current sensing leaves the output filter resonance in place, and the loop crosses 1 three times.
    weak = replace(C, current_sense_gain_v_per_a=1e-5, slope_compensation_factor=5000.0, pi_kp_v_per_v=2.4e-4, pi_ki_v_per_v_s=.048)
    s = loop_stability(weak)
    assert len(s["gain_crossings_hz"]) == 3
    margins = 180 + np.degrees(np.angle(frequency_response(np.array(s["gain_crossings_hz"]), weak)["open_loop"]))
    assert s["phase_margin_deg"] == pytest.approx(margins.min(), abs=.1)
    assert margins.max() > margins.min() + 60


def test_gain_margin_is_where_the_switching_simulation_loses_control():
    ratio = 10 ** (loop_stability(C)["gain_margin_db"] / 20)
    spread = []
    for factor in (.6 * ratio, 1.3 * ratio):
        r = switching_simulation(replace(C, pi_kp_v_per_v=factor * C.pi_kp_v_per_v, pi_ki_v_per_v_s=factor * C.pi_ki_v_per_v_s),
                                 .008, lambda t: .5 if t > .002 else 0)
        spread.append(np.ptp(r["duty"][-60:]))
    assert spread[0] < 1e-3 and spread[1] > .05


def test_without_the_ramp_the_current_alternates():
    kick = lambda t: .2 if t > .001 else 0
    good = switching_simulation(C, .006, kick)
    bad = switching_simulation(replace(C, slope_compensation_factor=0.0), .006, kick)
    assert np.ptp(good["duty"][-20:]) < 1e-4
    assert np.ptp(bad["duty"][-20:]) > .1


def test_switching_simulation_holds_its_operating_point():
    r = switching_simulation(C, .01)
    np.testing.assert_allclose(r["output_v"][-50:], 30, atol=1e-3)
    np.testing.assert_allclose(r["duty"][-50:], C.duty_ratio, atol=1e-4)
    finer = switching_simulation(C, .004, lambda t: 2.0, substeps=800)
    np.testing.assert_allclose(switching_simulation(C, .004, lambda t: 2.0)["output_v"], finer["output_v"], atol=1e-3)


def test_load_step_agrees_between_models():
    a = averaged_load_step(C, 1.0)
    s = switching_simulation(C, .01, lambda t: 1.0 if t >= .005 - 1e-9 else 0.0)
    after = s["time_s"] > .005
    y = s["output_v"][after] - 30
    expected = np.interp(s["time_s"][after] - .005, a["time_s"], a["output_deviation_v"])
    assert np.abs(y - expected).max() < .012
    # At first only the capacitor's resistance shows: 1 A through 0.03 ohm beside the 3 ohm load.
    assert a["output_deviation_v"][0] == pytest.approx(-.09 / 3.03)
    assert -.15 < y.min() < -.1 and abs(y[-1]) < .002
    np.testing.assert_allclose(averaged_load_step(C, -2.0)["output_deviation_v"], -2 * a["output_deviation_v"])


@pytest.mark.parametrize("name", list(vars(C)))
def test_every_setting_refuses_missing_and_negative_values(name):
    for bad in (math.nan, -1.0):
        with pytest.raises(ValueError):
            replace(C, **{name: bad})


def test_other_bad_input_is_refused():
    with pytest.raises(ValueError, match="duty ratio"):
        replace(C, output_voltage_v=46.0)
    for grid in ([0.0], [math.nan], [[1.0]]):
        with pytest.raises(ValueError, match="frequency"):
            frequency_response(np.array(grid))
    for duration in (0.0, math.nan):
        with pytest.raises(ValueError, match="duration"):
            switching_simulation(C, duration)

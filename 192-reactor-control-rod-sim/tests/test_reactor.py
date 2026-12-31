from __future__ import annotations

import csv
import json
from dataclasses import replace

import numpy as np
import pytest
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

import reactor
from reactor import (
    ReactorConfig,
    _move_stepper,
    equilibrium_precursors,
    kinetics_rhs,
    linearized_lqi_gain,
    normalized_state,
    run_experiment,
    simulate,
    target_state,
    validate,
    write_outputs,
)

CFG = ReactorConfig()


@pytest.fixture(scope="module")
def default():
    return simulate(CFG)


def column(rows, name):
    return np.array([row[name] for row in rows])


def test_nominal_state_is_critical() -> None:
    assert CFG.beta == pytest.approx(0.0065)
    state = np.concatenate(([1.0], equilibrium_precursors(CFG), [0.0, 0.0]))
    assert np.max(np.abs(kinetics_rhs(0.0, state, CFG, 0.0))) < 1e-10


def test_growth_rate_matches_the_inhour_equation() -> None:
    # With constant reactivity the slowest mode grows at w: rho = w*(L + sum(b/(w+l))).
    cfg = replace(CFG, fuel_feedback_per_k=0.0, coolant_feedback_per_k=0.0)
    b, l = np.array(cfg.beta_groups), np.array(cfg.lambda_groups_s)
    for rho in (0.001, -0.001):
        low, high = (1e-6, 10.0) if rho > 0 else (-0.0123, -1e-7)
        w = brentq(lambda x: rho - x * (cfg.prompt_generation_s + np.sum(b / (x + l))), low, high)
        start = np.concatenate(([1.0], equilibrium_precursors(cfg), [0.0, 0.0]))
        y = solve_ivp(lambda t, s: kinetics_rhs(t, s, cfg, rho / 0.012), (0, 400), start, method="Radau",
                      rtol=1e-9, atol=1e-12, t_eval=[380, 400]).y[0]
        assert np.log(y[1] / y[0]) / 20 == pytest.approx(w, rel=0.02)


def test_temperatures_and_their_feedback_by_hand() -> None:
    state = np.concatenate(([1.1], equilibrium_precursors(CFG, 1.1), [15.0, 6.0]))
    d = kinetics_rhs(0.0, state, CFG, 0.05)
    assert d[7] == pytest.approx((200 * 0.1 - 15) / 5)
    assert d[8] == pytest.approx((40 * 0.1 + 0.7 * 9 - 6) / 18)
    rho = 0.012 * 0.05 - 8e-6 * 15 - 1.5e-5 * 6
    assert d[0] == pytest.approx(rho / 1e-4 * 1.1)
    np.testing.assert_allclose(d[1:7], 0, atol=1e-9)


def test_target_state_is_an_equilibrium() -> None:
    for power in (0.8, 0.4):
        x = target_state(power, 0.0, CFG)
        state = np.concatenate(([power], equilibrium_precursors(CFG, power), x[7:9] * 100))
        assert np.max(np.abs(kinetics_rhs(0.0, state, CFG, x[9]))) < 1e-9
        np.testing.assert_allclose(normalized_state(state, x[9], CFG), x, atol=1e-12)


def test_controller_design_model_matches_the_nonlinear_plant(monkeypatch) -> None:
    captured = {}
    original = reactor.cont2discrete
    monkeypatch.setattr(reactor, "cont2discrete", lambda system, dt: captured.update(a=system[0]) or original(system, dt))
    assert linearized_lqi_gain(CFG).shape == (1, 11)
    base = np.concatenate(([1.0], equilibrium_precursors(CFG), [0.0, 0.0]))
    scale = np.concatenate(([1.0], equilibrium_precursors(CFG), [100.0, 100.0]))
    for j in range(9):
        step = np.zeros(9)
        step[j] = 1e-5 * scale[j]
        slope = (kinetics_rhs(0, base + step, CFG, 0.0) - kinetics_rhs(0, base - step, CFG, 0.0)) / 2e-5 / scale
        np.testing.assert_allclose(captured["a"][:9, j], slope, atol=1e-4)
    slope = (kinetics_rhs(0, base, CFG, 1e-4) - kinetics_rhs(0, base, CFG, -1e-4)) / 2e-4 / scale
    np.testing.assert_allclose(captured["a"][:9, 9], slope, atol=1e-6)


def test_stepper_keeps_fractions_and_obeys_its_limits() -> None:
    rod, fraction = 0.0, 0.0
    for _ in range(100):  # 0.013 pu/s for 5 s is 32.5 steps of 0.002
        rod, fraction = _move_stepper(rod, fraction, -0.013, CFG)
    assert rod == pytest.approx(-0.064)
    assert fraction == pytest.approx(-0.5)
    assert _move_stepper(0.0, 0.0, 99.0, CFG)[0] == pytest.approx(0.004)  # 0.1 pu/s is 2.5 steps
    assert _move_stepper(0.799, 0.0, 99.0, CFG) == (0.8, 0.0)


def test_default_transient(default) -> None:
    rows, s = default
    assert s["settling_time_after_event_s"] == pytest.approx(1.45, abs=0.2)
    # Overshoot stays inside the 0.02 band; it used to be 0.098.
    assert s["minimum_flux_after_event_pu"] > 0.785
    assert s["peak_abs_reactivity"] == pytest.approx(np.max(np.abs(column(rows, "reactivity"))))
    assert 0.0005 < s["peak_abs_reactivity"] < CFG.beta
    rod = column(rows, "rod_position_pu")
    assert np.max(np.abs(np.diff(rod))) <= 0.1 * 0.05 + 1e-12
    np.testing.assert_allclose(rod / 0.002, np.round(rod / 0.002), atol=1e-8)


@pytest.mark.parametrize("target, duration", [(0.95, 30.0), (0.6, 30.0), (0.4, 40.0), (0.1, 150.0)])
def test_larger_reductions_do_not_undershoot(target, duration) -> None:
    rows, s = simulate(replace(CFG, target_power_after_rejection_pu=target, duration_s=duration))
    assert s["minimum_flux_after_event_pu"] > target - 0.021
    assert s["settling_time_after_event_s"] is not None
    assert abs(rows[-1]["neutron_flux_pu"] - target) < 0.006


def test_travel_limit_is_respected_and_left_again() -> None:
    rows, s = simulate(replace(CFG, rod_min_pu=-0.05))
    assert column(rows, "rod_position_pu").min() == -0.05
    assert s["settling_time_after_event_s"] is None


def test_rod_rests_at_steady_power(default) -> None:
    rows, s = default
    rod = column(rows, "rod_position_pu")
    times = column(rows, "time_s")
    assert np.all(rod[times <= 3.0] == 0)
    moves = int(np.sum(np.diff(rod)[times[1:] > 20] != 0))
    assert s["rod_steps_in_last_10_s"] == moves <= 5
    _, busy = simulate(replace(CFG, rest_band_pu=0.0))
    assert busy["rod_steps_in_last_10_s"] > 20


def test_rows_run_from_zero_to_the_end_once(default) -> None:
    rows, s = default
    np.testing.assert_allclose(column(rows, "time_s"), 0.05 * np.arange(601), atol=1e-9)
    assert rows[0]["neutron_flux_pu"] == 1.0
    target = column(rows, "target_power_pu")
    assert target[59] == 1.0 and target[60] == 0.8
    # At the instant the target falls the flux has not moved yet.
    assert s["max_abs_tracking_error_after_event_pu"] == pytest.approx(0.2, abs=1e-6)


def test_settling_requires_staying_inside_the_band() -> None:
    row = lambda k, flux: dict(time_s=k * 0.05, target_power_pu=0.8 if k else 1.0, neutron_flux_pu=flux, reactivity=-0.001,
                               fuel_temperature_delta_k=-3.0, coolant_temperature_delta_k=1.0, rod_position_pu=0.0)
    flux = [1.0, 0.9, 0.81, 0.75, 0.81, 0.80]
    s = reactor.summarize([row(k, f) for k, f in enumerate(flux)], CFG, True)
    assert s["settling_time_after_event_s"] == pytest.approx(3 * 0.05)
    assert s["minimum_flux_after_event_pu"] == 0.75
    assert s["peak_abs_reactivity"] == 0.001


def test_outputs(tmp_path) -> None:
    rows, result = run_experiment(replace(CFG, duration_s=12.0))
    assert result["rod_held_comparison"]["minimum_flux_after_event_pu"] == pytest.approx(1.0)
    write_outputs(tmp_path, rows, result)
    saved = list(csv.DictReader((tmp_path / "transient.csv").read_text().splitlines()))
    assert len(saved) == 241
    assert float(saved[-1]["neutron_flux_pu"]) == rows[-1]["neutron_flux_pu"]
    assert json.loads((tmp_path / "summary.json").read_text())["controlled"] == result["controlled"]
    assert (tmp_path / "control_transient.svg").stat().st_size > 1000


@pytest.mark.parametrize("changes, message", [
    (dict(beta_groups=(0.0065,)), "six delayed-neutron groups"),
    (dict(rod_min_pu=0.0), "rod travel"),
    (dict(target_power_after_rejection_pu=1.0), "post-event target"),
    (dict(rod_rate_limit_pu_s=0.01), "at least one actuator step"),
    (dict(fuel_feedback_per_k=float("nan")), "finite"),
    (dict(rest_band_pu=float("nan")), "finite"),
    (dict(rest_band_pu=-0.1), "nonnegative"),
    (dict(duration_s=30.02), "integer multiple"),
])
def test_validation_rejects_nonphysical_setup(changes, message) -> None:
    with pytest.raises(ValueError, match=message):
        validate(replace(CFG, **changes))

from dataclasses import replace
import json
import math
from pathlib import Path

import numpy as np
import pytest

from wsp.model import Config, Surface, adhesion_coefficient, best_speed_gain, compare, run

DRY = Surface("dry", 0, 2, .32, .018)
NAN = float("nan")


@pytest.fixture(scope="module")
def result():
    config = Config()
    fixed, controlled = run(config, controlled=False), run(config, controlled=True)
    return config, fixed, controlled, compare(config, fixed, controlled)


def one_surface(surface, seconds=2.0, **changes):
    return replace(Config(), duration_s=seconds, surfaces=(replace(surface, start_s=0.0, end_s=seconds),), **changes)


def test_adhesion_curve_has_declared_single_peak():
    s = Surface("dry", 0, 1, .3, .02)
    assert adhesion_coefficient(.02, s) == pytest.approx(.3)
    grid = [adhesion_coefficient(x, s) for x in np.linspace(0, .2, 201)]
    assert np.argmax(grid) == 20
    assert np.all(np.diff(grid[:21]) > 0) and np.all(np.diff(grid[20:]) < 0)
    assert adhesion_coefficient(10, s) == pytest.approx(.06)


def reference_plant(torque, vehicle, slip, seconds, surface=DRY, steps=100_000):
    """Independent fixed-step solution of J dw/dt = T - F r and m dv/dt = F with F = mu(slip) N."""
    omega, h = vehicle * (1 + slip) / .46, seconds / steps
    for _ in range(steps):
        x = (.46 * omega - vehicle) / max(vehicle, 1.0)
        force = math.copysign(adhesion_coefficient(abs(x), surface) * 90_000, x)
        vehicle, omega = vehicle + h * force / 10_000, omega + h * (torque - .46 * force) / 120
    return vehicle, .46 * omega


@pytest.mark.parametrize("torque,slip", [(0, .012), (300, .012), (0, .5), (9000, .01), (0, -.01)])
def test_wheel_motion_matches_a_fine_step_reference(torque, slip):
    from wsp.model import _step_plant
    vehicle, omega = 5.0, 5.0 * (1 + slip) / .46
    for _ in range(100):
        vehicle, omega = _step_plant(vehicle, omega, torque, DRY, Config())
    expected = reference_plant(torque, 5.0, slip, .1)
    assert vehicle == pytest.approx(expected[0], abs=2e-4)
    assert .46 * omega == pytest.approx(expected[1], abs=2e-3)


def test_wheel_grips_again_when_torque_is_removed():
    from wsp.model import _step_plant
    vehicle, omega = 5.0, 5.0 * 1.012 / .46
    for _ in range(50):
        vehicle, omega = _step_plant(vehicle, omega, 0.0, DRY, Config())
    assert abs(.46 * omega / vehicle - 1) < 1e-4


@pytest.mark.parametrize("controlled", [False, True])
def test_energy_balance(controlled):
    """Motor work equals kinetic energy plus friction loss, and friction never adds energy."""
    c = Config()
    out = run(c, controlled=controlled)
    v, w = out.vehicle_speed_m_s, out.wheel_speed_rad_s
    work = np.sum(out.applied_torque_nm[:-1] * (w[:-1] + w[1:]) / 2) * c.dt_s
    kinetic = .5 * c.equivalent_vehicle_mass_kg * v[-1]**2 + .5 * c.wheel_inertia_kg_m2 * w[-1]**2
    rail_force = np.diff(v) * c.equivalent_vehicle_mass_kg / c.dt_s
    loss = np.sum(rail_force * (c.wheel_radius_m * (w[:-1] + w[1:]) / 2 - (v[:-1] + v[1:]) / 2)) * c.dt_s
    assert loss > 0
    assert work == pytest.approx(kinetic + loss, rel=5e-3)


@pytest.mark.parametrize("dt", [.0005, .002, .005])
def test_result_does_not_depend_on_the_step(result, dt):
    config, _, controlled, _ = result
    # Keep the release time the same when the sample period changes.
    other = run(replace(config, dt_s=dt, release_samples=round(.02 / dt)), controlled=True)
    assert other.vehicle_speed_m_s[-1] == pytest.approx(controlled.vehicle_speed_m_s[-1], rel=.05)


def test_limiter_improves_traction_on_every_slippery_surface(result):
    config, _, controlled, summary = result
    fixed, limited = summary["surface_metrics_fixed_torque"], summary["surface_metrics_controlled"]
    for name in ("wet", "leaf", "ice"):
        assert limited[name]["share_of_best_speed_gain"] > .6
        assert limited[name]["vehicle_speed_gain_m_s"] > 2 * fixed[name]["vehicle_speed_gain_m_s"]
        assert limited[name]["peak_slip_ratio"] < .1 < 10 < fixed[name]["peak_slip_ratio"]
    assert limited["dry"]["vehicle_speed_gain_m_s"] == pytest.approx(fixed["dry"]["vehicle_speed_gain_m_s"])
    assert limited["dry"]["share_of_best_speed_gain"] > .8
    assert np.all(controlled.applied_torque_nm <= config.requested_torque_nm + 1e-9)
    assert summary["overall_time_above_alarm_controlled_s"] == 0


def test_no_metric_exceeds_the_best_possible(result):
    for case in ("surface_metrics_fixed_torque", "surface_metrics_controlled"):
        assert all(m["share_of_best_speed_gain"] <= 1.001 for m in result[3][case].values())


def test_torque_returns_when_grip_improves():
    c = replace(Config(), duration_s=5.0, surfaces=(Surface("ice", 0, 2, .045, .075), Surface("dry", 2, 5, .32, .018)))
    out = run(c, controlled=True)
    assert out.applied_torque_nm[1999] < 2500
    assert out.applied_torque_nm[-1] == pytest.approx(12_000)


def test_limiter_uses_the_sensor_path():
    slow = run(one_surface(Surface("wet", 0, 2, .18, .025), sensor_filter_tau_s=.05), controlled=True)
    fast = run(one_surface(Surface("wet", 0, 2, .18, .025)), controlled=True)
    assert slow.slip_ratio.max() > 2 * fast.slip_ratio.max()
    c = one_surface(DRY, 1.0)
    out = run(c, controlled=True)
    filtered, expected = 0.0, []
    for speed in out.vehicle_speed_m_s[:-1]:
        filtered += .5 * (round(speed / .002) * .002 - filtered)
        expected.append(filtered)
    np.testing.assert_allclose(out.measured_vehicle_speed_m_s[:-1], expected, atol=1e-12)


def test_surfaces_may_be_listed_in_any_order(result):
    config, _, controlled, _ = result
    other = run(replace(config, surfaces=tuple(reversed(config.surfaces))), controlled=True)
    assert list(other.surface[[1000, 3000, 5000, 7000, -1]]) == ["dry", "wet", "leaf", "ice", "ice"]
    np.testing.assert_array_equal(other.slip_ratio, controlled.slip_ratio)


def test_best_speed_gain():
    c = Config()
    assert best_speed_gain(c.surfaces[3], c) == pytest.approx(.81)
    assert best_speed_gain(c.surfaces[0], c) < 12_000 / .46 / 10_000 * 2


@pytest.mark.parametrize("bad", [
    dict(slip_trigger=NAN), dict(slip_release=NAN), dict(slip_speed_trigger_m_s=NAN), dict(slip_speed_trigger_m_s=-1.0),
    dict(slip_trigger=.01), dict(resume_fraction=1.0), dict(confirm_samples=1.5), dict(release_samples=0),
    dict(minimum_torque_fraction=0), dict(dt_s=.003),
    dict(surfaces=(Surface("a", 0, 1, .3, .02), Surface("b", 1.1, 8, .1, .04))),
    dict(surfaces=(Surface("a", 0, 7, .3, .02),))])
def test_invalid_configuration_rejected(bad):
    with pytest.raises(ValueError):
        replace(Config(), **bad).validate()


def test_example_matches_the_defaults():
    data = json.loads((Path(__file__).resolve().parents[1] / "examples/demo.json").read_text())
    data["surfaces"] = tuple(Surface(**s) for s in data["surfaces"])
    assert Config(**data) == Config()

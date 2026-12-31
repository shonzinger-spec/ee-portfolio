import csv
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from evregen.model import Vehicle, _efficiency, load_cycle, simulate

ROOT = Path(__file__).resolve().parents[1]
FLAT = dict(regen_efficiency=((0.8,) * 5,) * 5)


def ftp(**changes):
    t, v = load_cycle(ROOT / "data/ftp75.txt")
    return simulate(t, v, Vehicle(**changes))


def one_step(v0, v1, **changes):
    out = simulate(np.array([0.0, 1.0]), np.array([v0, v1]), Vehicle(**changes))
    return {k: float(x[0]) for k, x in out.items() if k != "summary"}


def test_cycle_is_the_full_epa_trace():
    t, v = load_cycle(ROOT / "data/ftp75.txt")
    assert t[0] == 0 and t[-1] == 1874 and len(t) == 1875
    assert np.all(np.diff(t) == 1)
    assert np.max(v) == pytest.approx(56.7 * 0.44704)
    # EPA gives 11.04 miles for the three phases.
    assert ftp()["summary"]["distance_km"] == pytest.approx(11.04 * 1.609344, rel=0.002)


def test_one_braking_second_by_hand():
    # 20 to 18 m/s: 1976 kg * -2 = -3952 N, drag 0.5*1.225*0.6075*361 = 134.33 N, rolling 186.33 N.
    s = one_step(20.0, 18.0, **FLAT)
    brake = (3952 - 134.325 - 186.326) * 19
    assert s["braking_mechanical_w"] == pytest.approx(brake, rel=1e-5)
    assert s["regen_mechanical_w"] == pytest.approx(brake, rel=1e-5)
    omega = 19 / 0.34 * 9
    assert s["regen_torque_nm"] == pytest.approx(brake * 0.97 / omega, rel=1e-5)
    assert s["regen_dc_w"] == pytest.approx(brake * 0.97 * 0.8, rel=1e-5)
    assert s["wheel_brake_torque_nm"] == pytest.approx(brake / 19 * 0.34, rel=1e-5)
    assert s["battery_drawn_w"] == pytest.approx(400)
    assert s["soc"] == pytest.approx(0.5 + (brake * 0.97 * 0.8 - 400) / (75 * 3.6e6), rel=1e-9)


def test_one_driving_second_by_hand():
    s = one_step(18.0, 20.0)
    wheel = (3952 + 134.325 + 186.326) * 19
    assert s["battery_drawn_w"] == pytest.approx(wheel / 0.88 + 400, rel=1e-5)
    assert s["braking_mechanical_w"] == s["regen_dc_w"] == s["friction_brake_w"] == 0


def test_efficiency_map():
    car = Vehicle()
    assert _efficiency(4000, 100, car) == pytest.approx(0.90)
    assert _efficiency(2750, 140, car) == pytest.approx((0.86 + 0.89 + 0.90 + 0.92) / 4)
    assert _efficiency(99999, 999, car) == pytest.approx(0.78)


def test_friction_brakes_make_the_final_stop():
    # 5 km/h and below: none. 8.5 km/h: half way through the fade. 12 km/h and above: all.
    for kph, share in ((3.0, 0.0), (5.0, 0.0), (8.5, 0.5), (12.0, 1.0), (40.0, 1.0)):
        v = kph / 3.6
        s = one_step(v + 0.5, v - 0.5, **FLAT)
        assert s["regen_mechanical_w"] / s["braking_mechanical_w"] == pytest.approx(share, abs=1e-9)
        assert s["friction_brake_w"] == pytest.approx((1 - share) * s["braking_mechanical_w"])
    assert ftp()["summary"]["friction_brake_energy_kwh"] > 0.01


def test_motor_torque_and_power_limits():
    s = one_step(21.0, 11.0, **FLAT, battery_charge_limit_kw=1000.0)
    assert s["regen_torque_nm"] == pytest.approx(260)
    fast = one_step(41.0, 31.0, **FLAT, battery_charge_limit_kw=1000.0)
    omega = 36 / 0.34 * 9
    assert fast["regen_torque_nm"] == pytest.approx(150e3 / omega)
    assert fast["regen_dc_w"] == pytest.approx(150e3 * 0.8)
    assert fast["friction_brake_w"] == pytest.approx(fast["braking_mechanical_w"] - 150e3 / 0.97)


def test_battery_limit_reports_the_torque_really_used():
    out = simulate(np.arange(5.0), np.array([25.0, 25, 20, 15, 10]), Vehicle(battery_charge_limit_kw=10.0))
    omega = out["speed_mps"] / 0.34 * 9
    active = out["regen_dc_w"] > 0
    assert active.sum() == 3
    np.testing.assert_allclose(out["regen_dc_w"][active], 10_000, rtol=1e-6)
    np.testing.assert_allclose(out["regen_torque_nm"] * omega, out["regen_mechanical_w"] * 0.97, atol=1e-6)
    for w, q, e in zip(omega[active], out["regen_torque_nm"][active], out["regen_efficiency"][active]):
        assert e == pytest.approx(_efficiency(w * 60 / (2 * np.pi), q, Vehicle()))
        assert q * w * e == pytest.approx(10_000, rel=1e-6)


def test_charge_limit_tapers_as_the_battery_fills():
    for soc, factor in ((0.5, 1.0), (0.90, 1.0), (0.94, 0.5), (0.98, 0.0), (1.0, 0.0)):
        s = one_step(20.0, 18.0, initial_soc=soc)
        assert s["battery_charge_limit_w"] == pytest.approx(120e3 * factor, abs=1e-6)


def test_energy_balances_over_the_cycle():
    out = ftp()
    s = out["summary"]
    np.testing.assert_allclose(out["regen_mechanical_w"] + out["friction_brake_w"], out["braking_mechanical_w"], atol=1e-6)
    np.testing.assert_allclose(out["regen_wheel_torque_nm"] + out["friction_brake_torque_nm"], out["wheel_brake_torque_nm"], atol=1e-8)
    assert np.all(out["regen_dc_w"] <= 0.97 * out["regen_mechanical_w"] + 1e-9)
    assert s["final_soc"] < s["initial_soc"]
    assert (s["initial_soc"] - s["final_soc"]) * 75 == pytest.approx(s["net_battery_energy_kwh"])
    assert s["net_battery_energy_kwh"] == pytest.approx(s["battery_energy_drawn_kwh"] - s["recovered_battery_energy_kwh"])
    assert s["recovery_ratio_pct"] == pytest.approx(100 * s["recovered_battery_energy_kwh"] / s["gross_braking_energy_kwh"])
    assert s["energy_saved_by_regen_pct"] == pytest.approx(100 * s["recovered_battery_energy_kwh"] / s["battery_energy_drawn_kwh"])
    assert s["net_consumption_wh_per_km"] == pytest.approx(1000 * s["net_battery_energy_kwh"] / s["distance_km"])


def test_result_does_not_depend_on_the_time_step():
    t, v = load_cycle(ROOT / "data/ftp75.txt")
    fine = np.arange(0, 1874.01, 0.2)
    a, b = simulate(t, v)["summary"], simulate(fine, np.interp(fine, t, v))["summary"]
    for key in ("recovered_battery_energy_kwh", "battery_energy_drawn_kwh"):
        assert a[key] == pytest.approx(b[key], rel=0.005)


def test_empty_battery_stops_the_run():
    with pytest.raises(ValueError, match="battery is empty"):
        ftp(initial_soc=0.01)


@pytest.mark.parametrize("changes", [
    dict(regen_efficiency=((1.1,) * 5,) * 5), dict(mass_kg=float("nan")), dict(battery_charge_limit_kw=float("nan")),
    dict(gear_ratio=float("inf")), dict(initial_soc=1.1), dict(driveline_efficiency=0.0), dict(traction_efficiency=1.2),
    dict(regen_full_above_kph=5.0), dict(accessory_power_kw=-1.0), dict(motor_max_regen_power_kw=-1.0)])
def test_invalid_vehicles_are_refused(changes):
    with pytest.raises(ValueError):
        Vehicle(**changes).validate()


@pytest.mark.parametrize("t, v", [([0, 1], [1]), ([0, 0], [1, 1]), ([0, 1], [1, -1]), ([0, 1], [1, np.nan]), ([0], [1])])
def test_invalid_cycles_are_refused(t, v):
    with pytest.raises(ValueError):
        simulate(np.array(t, float), np.array(v, float))


def test_command_line_output(tmp_path):
    subprocess.run([sys.executable, "-m", "evregen", "--out", str(tmp_path)], cwd=ROOT, check=True, capture_output=True)
    rows = list(csv.DictReader((tmp_path / "trace.csv").read_text().splitlines()))
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert len(rows) == 1874
    assert sum(float(r["regen_dc_w"]) for r in rows) / 3.6e6 == pytest.approx(summary["recovered_battery_energy_kwh"], rel=1e-6)

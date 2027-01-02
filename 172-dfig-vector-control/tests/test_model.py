import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest
from scipy.linalg import expm
from scipy.optimize import minimize_scalar

from dfig.io import segment_report
from dfig.model import (BEST_TIP_SPEED_RATIO, Config, Controller, Plant, Segment, best_speed, currents, limited, load, power_coefficient, requested_power, simulate,
                        torque, turbine_power)

ROOT = Path(__file__).resolve().parents[1]
C = Config()
HEAVY = replace(C, inertia_kg_m2=1e12)  # a shaft that keeps its speed


@pytest.fixture(scope="module")
def demo():
    config, segments = load(ROOT / "examples/demo.json")
    return config, segments, simulate(segments, config)


def test_currents_and_flux():
    i_s, i_r = 120 - 30j, -45 + 80j
    psi_s, psi_r = C.stator_h * i_s + C.lm_h * i_r, C.lm_h * i_s + C.rotor_h * i_r
    assert currents(psi_s, psi_r, C) == pytest.approx((i_s, i_r))
    assert C.leakage_h == pytest.approx(C.rotor_leakage_h + C.lm_h * C.stator_leakage_h / (C.lm_h + C.stator_leakage_h))


def test_turbine():
    top = minimize_scalar(lambda x: -power_coefficient(x), bounds=(3, 12), method="bounded", options={"xatol": 1e-9})
    assert BEST_TIP_SPEED_RATIO == pytest.approx(top.x, rel=1e-5) and power_coefficient(top.x) == pytest.approx(.4382, abs=1e-4)
    speed = best_speed(10, C)
    assert speed * 40 / 80 / 10 == pytest.approx(top.x, rel=1e-5) and turbine_power(10, speed, C) == pytest.approx(.5 * 1.225 * math.pi * 1600 * .43821 * 1000, rel=1e-4)
    assert requested_power(speed, C) == pytest.approx(turbine_power(10, speed, C)) and requested_power(.9 * speed, C) == pytest.approx(.729 * turbine_power(10, speed, C))
    assert turbine_power(0, 150, C) == 0 and turbine_power(20, 200, C) == 2e6 and power_coefficient(100) == 0


def electrical_matrix(c, speed):
    """Flux equations written out in real numbers, independent of the complex-number code."""
    det = c.stator_h * c.rotor_h - c.lm_h**2
    ws, wr = c.grid_rad_s, c.grid_rad_s - c.pole_pairs * speed
    a, b = -c.rs_ohm * c.rotor_h / det, c.rs_ohm * c.lm_h / det
    d, e = c.rr_ohm * c.lm_h / det, -c.rr_ohm * c.stator_h / det
    return np.array([[a, ws, b, 0], [-ws, a, 0, b], [d, 0, e, wr], [0, d, -wr, e]])


def test_machine_against_the_exact_solution():
    speed, v_r = 130.0, 40 - 25j
    a, drive = electrical_matrix(HEAVY, speed), np.array([HEAVY.grid_peak_v, 0, v_r.real, v_r.imag])
    start = np.array([.2, -1.5, .3, -1.2])
    plant = Plant(HEAVY, .2 - 1.5j, .3 - 1.2j, speed)
    for _ in range(5000):
        plant.step(v_r, 8.0)
    rest = -np.linalg.solve(a, drive)
    want = rest + expm(a * 1.0) @ (start - rest)
    assert [plant.psi_s.real, plant.psi_s.imag, plant.psi_r.real, plant.psi_r.imag] == pytest.approx(want, abs=2e-3) and plant.speed == pytest.approx(speed)


def test_power_and_torque_balance():
    speed, v_r = 130.0, 90 + 20j
    a = electrical_matrix(C, speed)
    x = -np.linalg.solve(a, [C.grid_peak_v, 0, v_r.real, v_r.imag])
    psi_s, psi_r = complex(*x[:2]), complex(*x[2:])
    i_s, i_r = currents(psi_s, psi_r, C)
    electric_in = 1.5 * (C.grid_peak_v * i_s.real + (v_r * i_r.conjugate()).real)
    loss = 1.5 * (C.rs_ohm * abs(i_s) ** 2 + C.rr_ohm * abs(i_r) ** 2)
    assert torque(psi_s, i_s, C) * speed == pytest.approx(electric_in - loss, rel=1e-9)


def test_energy_adds_up(demo):
    c, _, r = demo
    def magnetic(k):
        ps = r["flux_wb"][k]
        i_r = complex(r["ir_d_a"][k], r["ir_q_a"][k])
        i_s = (ps - c.lm_h * i_r) / c.stator_h
        return .75 * (ps * i_s.conjugate() + (c.lm_h * i_s + c.rotor_h * i_r) * i_r.conjugate()).real
    a, b = 1000, len(r["time_s"]) - 1
    flow = (r["turbine_power_w"] - r["p_export_w"] - r["copper_loss_w"])[a:b + 1]
    kinetic = .5 * c.inertia_kg_m2 * (r["speed_rad_s"][b] ** 2 - r["speed_rad_s"][a] ** 2)
    assert np.trapezoid(flow, dx=c.dt_s) == pytest.approx(kinetic + magnetic(b) - magnetic(a), rel=.002)


def test_demo_follows_every_request(demo):
    c, segments, r = demo
    report = segment_report(segments, r, c)
    assert [s["start_s"] for s in report] == pytest.approx([0, 1, 7, 8])
    for s in report:
        assert s["final_active_error_w"] < 3000 and s["final_reactive_error_var"] < 3000
    assert report[1]["settled_after_s"] == 0 and 0 < report[2]["settled_after_s"] < .05 and 0 < report[3]["settled_after_s"] < .05
    k = np.searchsorted(r["time_s"], 7)
    assert np.abs(r["p_export_w"][k:k + 4000] - r["p_ref_w"][k:k + 4000]).max() < .02 * c.rated_power_w  # a reactive step barely moves active power
    assert r["p_rotor_w"][k] < 0 < r["p_stator_w"][k] and r["p_rotor_w"] + r["p_stator_w"] == pytest.approx(r["p_export_w"])
    assert np.all(np.diff(r["speed_rad_s"][5000:k]) > 0)  # more wind: the rotor speeds up
    assert r["speed_rad_s"][-1] - r["speed_rad_s"][k + 5000] > 2  # power cap: the surplus speeds it up too


def test_long_run_stays_steady():
    c = replace(C, dt_s=4e-4)
    r = simulate([Segment(40, 9.0)], c)
    last = slice(-25000, None)
    assert np.ptp(r["flux_wb"][last]) < 1e-4 and r["p_export_w"][-1] == pytest.approx(r["p_ref_w"][-1], rel=1e-4)
    balance = r["turbine_power_w"][-1] - r["copper_loss_w"][-1]
    assert r["p_export_w"][-1] == pytest.approx(balance, rel=.002) and .97 * best_speed(9, c) < r["speed_rad_s"][-1] < best_speed(9, c)


def test_result_does_not_depend_on_the_time_step():
    parts = [Segment(.4, 9.5), Segment(.2, 9.5, 3e5), Segment(.2, 9.5, 3e5, 5e5)]
    a, b = (simulate(parts, replace(C, dt_s=dt)) for dt in (2e-4, 5e-5))
    for name, scale in (("p_export_w", 2e6), ("q_export_var", 2e6), ("ir_q_a", 3000)):
        assert a[name][1500:] == pytest.approx(b[name][6000::4], abs=.04 * scale)
        assert a[name][-1] == pytest.approx(b[name][-1], abs=.002 * scale)


def test_current_loop_speed():
    control, flux = Controller(HEAVY), HEAVY.grid_peak_v / (1j * HEAVY.grid_rad_s)
    i_r = (abs(flux) / C.lm_h) * -1j
    plant = Plant(HEAVY, flux, (flux - C.lm_h * i_r) / C.stator_h * C.lm_h + C.rotor_h * i_r, 150.0)
    sizes = []
    for _ in range(25):
        v, now, target = control(plant.psi_s, plant.psi_r, plant.speed, 3e5, 0.0, 3e5, 0.0)
        sizes.append((target.imag - now.imag) / target.imag)
        plant.step(v, 0.0)
    assert sizes[0] == pytest.approx(1, abs=1e-6) and sizes[13] == pytest.approx(math.exp(-400 * 13 * 2e-4), abs=.06)


def test_limits_hold():
    assert limited(3 + 4j, 10) == 3 + 4j and limited(30 + 40j, 5) == pytest.approx(3 + 4j)
    low_current = simulate([Segment(1, 9.5)], replace(C, rotor_current_limit_a=1500.0))
    target = np.hypot(low_current["ir_d_ref_a"], low_current["ir_q_ref_a"])
    assert target.max() <= 1500.001 and low_current["p_export_w"][-1] < .9 * low_current["p_ref_w"][-1]
    low_voltage = simulate([Segment(.3, 8.5)], replace(C, rotor_voltage_limit_v=120.0))
    assert low_voltage["vr_mag_v"].max() <= 120.001
    # After the limits have been active, the controller must come back without a long detour.
    back = simulate([Segment(.5, 10.0, 1.2e6), Segment(.5, 10.0, 0.0)], replace(C, rotor_current_limit_a=2200.0))
    k = round(.6 / C.dt_s)
    assert np.hypot(back["ir_d_ref_a"], back["ir_q_ref_a"])[1000] > 2199 and np.abs(back["q_export_var"][k:]).max() < 4e4


def test_integral_waits_at_the_voltage_limit():
    flux = C.grid_peak_v / (1j * C.grid_rad_s)
    i_r = abs(flux) / C.lm_h * -1j
    psi_r = (flux - C.lm_h * i_r) / C.stator_h * C.lm_h + C.rotor_h * i_r
    small, large = Controller(C), Controller(C)
    assert abs(small(flux, psi_r, 150.0, 1e5, 0.0, 1e5, 0.0)[0]) < 225 and abs(small.integral) > 0
    assert abs(large(flux, psi_r, 110.0, 2e6, 0.0, 2e6, 0.0)[0]) == pytest.approx(225) and large.integral == 0


def test_report_marks_what_never_settles():
    r = {"time_s": np.arange(10) * 2e-4, "p_ref_w": np.zeros(10), "p_export_w": np.array([9e4] * 4 + [0] * 6), "q_ref_var": np.zeros(10), "q_export_var": np.zeros(10), "speed_rad_s": np.ones(10)}
    part = [Segment(2e-3, 9.0)]
    assert segment_report(part, r, C)[0]["settled_after_s"] == pytest.approx(8e-4)
    r["q_export_var"][-1] = 5e4
    assert segment_report(part, r, C)[0]["settled_after_s"] is None


def test_bad_input_is_refused():
    for f in fields(Config):
        for bad in (0, math.nan, -1.0):
            with pytest.raises(ValueError, match=f.name):
                replace(C, **{f.name: bad})
    for change in ({"dt_s": 1e-3}, {"pole_pairs": 2.5}):
        with pytest.raises(ValueError):
            replace(C, **change)
    for values in ((0, 9.0), (1, -1.0), (1, math.nan), (1, 9.0, math.inf), (1, 9.0, 0.0, -5.0)):
        with pytest.raises(ValueError, match="segment"):
            Segment(*values)
    with pytest.raises(ValueError, match="segment"):
        simulate([])
    with pytest.raises(ValueError, match="multiple"):
        simulate([Segment(.10005, 9.0)])
    with pytest.raises(ValueError, match="first speed"):
        simulate([Segment(.1, 4.0)])
    with pytest.raises(ValueError, match="speed range"):
        simulate([Segment(3, 15.0, 0.0, 0.0)], replace(C, inertia_kg_m2=300.0, rotor_voltage_limit_v=900.0), 180.0)


def test_command_line(tmp_path, demo):
    command = [sys.executable, "-m", "dfig", "--out", str(tmp_path), "--config"]
    subprocess.run([*command, str(ROOT / "examples/demo.json")], check=True, capture_output=True, cwd=ROOT)
    summary, r = json.loads((tmp_path / "summary.json").read_text()), demo[2]
    assert len(summary["segments"]) == 4 and summary["energy_to_grid_mj"] == pytest.approx(r["p_export_w"].sum() * 2e-4 / 1e6)
    with (tmp_path / "dfig_profile.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4500 and float(rows[700]["p_export_w"]) == pytest.approx(r["p_export_w"][7000], rel=1e-5) and float(rows[700]["time_s"]) == pytest.approx(1.4)
    assert (tmp_path / "dfig_response.png").read_bytes().startswith(b"\x89PNG")
    (tmp_path / "bad.json").write_text('{"segments": [], "current_kp_s": 60}')
    r = subprocess.run([*command, str(tmp_path / "bad.json")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 2 and "Traceback" not in r.stderr

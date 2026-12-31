from dataclasses import replace
import json

import numpy as np
import pytest

from foc_servo import (
    DriveConfig,
    Scenario,
    cogging_torque,
    electromagnetic_torque_nm,
    lookup_periodic,
    make_cogging_lookup,
    pmsm_current_derivatives,
    run_study,
    simulate,
    trajectory,
)

CFG = DriveConfig()
PERFECT = replace(CFG, table_angle_error_deg=0.0, table_gain_error=0.0)
LIGHT, HEAVY = 0.0008, 0.0030
MOVING, HOLD = "moving_position_error_rms_um", "hold_position_error_rms_um"


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    folder = tmp_path_factory.mktemp("study")
    return run_study(folder), folder


def test_motor_equations_by_hand():
    motor = replace(CFG, inductance_d_h=0.001, inductance_q_h=0.002)
    did, diq = pmsm_current_derivatives(2.0, 3.0, 5.0, 7.0, 100.0, motor)
    assert did == pytest.approx((5 - 0.8 + 100 * 0.002 * 3) / 0.001)
    assert diq == pytest.approx((7 - 1.2 - 100 * (0.001 * 2 + 0.04)) / 0.002)
    assert electromagnetic_torque_nm(2.0, 3.0, motor) == pytest.approx(6 * (0.04 * 3 - 0.001 * 2 * 3))


def test_trajectory_derivatives_match_its_position():
    assert trajectory(CFG.move_start_s, CFG) == pytest.approx((0, 0, 0))
    assert trajectory(CFG.move_end_s, CFG) == pytest.approx((2 * np.pi, 0, 0))
    for t in (0.2, 0.55, 0.9):
        h = 1e-5
        before, now, after = (trajectory(t + k * h, CFG) for k in (-1, 0, 1))
        assert now[1] == pytest.approx((after[0] - before[0]) / (2 * h), rel=1e-6)
        assert now[2] == pytest.approx((after[1] - before[1]) / (2 * h), rel=1e-5, abs=1e-5)


def test_table_matches_the_disturbance_and_wraps():
    fine = replace(PERFECT, lookup_bins=4096)
    table = make_cogging_lookup(fine)
    for angle in (-0.02, 0.0, 1.234, 2 * np.pi - 1e-4, 7.0):
        assert lookup_periodic(table, angle) == pytest.approx(cogging_torque(angle, fine), abs=2e-5)
    assert lookup_periodic(np.array([0.0, 1.0, 2.0, 3.0]), 1.75 * np.pi) == pytest.approx(1.5)


def test_table_errors_shift_and_scale_it():
    table = make_cogging_lookup(replace(CFG, table_angle_error_deg=2.0, table_gain_error=0.1))
    angles = 2 * np.pi * np.arange(256) / 256
    np.testing.assert_allclose(table, 1.1 * cogging_torque(angles + np.radians(2), CFG))


def test_plant_obeys_newton_and_the_trace_is_time_aligned():
    summary, d = simulate(CFG, Scenario(HEAVY, True, "", load_torque_nm=0.1))
    dt = 1e-4
    net = d["torque_electromagnetic_nm"] - d["cogging_torque_nm"] - 0.1 - 0.003 * d["velocity_rad_s"]
    np.testing.assert_allclose(np.diff(d["velocity_rad_s"]) / dt, net[:-1] / HEAVY, atol=1e-6)
    np.testing.assert_allclose(np.diff(d["position_rad"]) / dt, d["velocity_rad_s"][1:], atol=1e-9)
    assert d["position_rad"][0] == d["position_command_rad"][0] == 0
    k = 5000
    assert d["position_command_rad"][k] == pytest.approx(trajectory(k * dt, CFG)[0])
    np.testing.assert_allclose(d["position_error_um"], (d["position_command_rad"] - d["position_rad"]) * 5000 / (2 * np.pi))
    moving = d["position_error_um"][500:10501]
    assert summary[MOVING] == pytest.approx(np.sqrt(np.mean(moving**2)))
    assert summary["moving_position_error_peak_um"] == pytest.approx(np.max(np.abs(moving)))


def test_shaft_turns_once_past_every_disturbance_cycle(study):
    _, d = simulate(CFG, Scenario(LIGHT, False, ""))
    assert d["position_rad"][-1] == pytest.approx(2 * np.pi, abs=1e-3)
    signs = np.sign(d["cogging_torque_nm"][500:10501])
    assert np.sum(np.diff(signs) != 0) >= 46


def test_steady_load_leaves_no_lasting_error():
    for inertia in (LIGHT, HEAVY):
        for load in (0.2, -1.0):
            summary, d = simulate(CFG, Scenario(inertia, True, "", load_torque_nm=load))
            assert summary[HOLD] < 0.2
            assert abs(summary["move_final_error_um"]) < 0.02
            assert d["torque_electromagnetic_nm"][-1] == pytest.approx(load + d["cogging_torque_nm"][-1], abs=1e-3)
    stuck, _ = simulate(replace(CFG, position_ki_nm_per_rad_s=0.0), Scenario(LIGHT, True, "", load_torque_nm=0.2))
    assert stuck[HOLD] > 15  # 0.2 N·m over 8 N·m/rad is 25 mrad, or 20 µm


def test_a_good_table_helps_and_a_bad_one_hurts():
    for inertia in (LIGHT, HEAVY):
        off = simulate(CFG, Scenario(inertia, False, ""))[0][MOVING]
        perfect = simulate(PERFECT, Scenario(inertia, True, ""))[0][MOVING]
        typical = simulate(CFG, Scenario(inertia, True, ""))[0][MOVING]
        bad = simulate(replace(CFG, table_angle_error_deg=5.0), Scenario(inertia, True, ""))[0][MOVING]
        assert perfect < 0.15 * off
        assert perfect < typical < 0.8 * off
        assert bad > off


def test_feedforward_terms_keep_the_error_small_without_a_disturbance():
    smooth = replace(PERFECT, cogging_amplitudes_nm=(0.0, 0.0))
    for inertia in (LIGHT, HEAVY):
        assert simulate(smooth, Scenario(inertia, False, ""))[0]["moving_position_error_peak_um"] < 0.35


def test_disturbances_die_out_quickly():
    # Heavy payload, no table: the error 0.1 s after the move is already small.
    summary, _ = simulate(CFG, Scenario(HEAVY, False, ""))
    assert summary["hold_position_error_peak_um"] < 0.6


def test_salient_motor_keeps_its_direct_axis_current_near_zero():
    motor = replace(CFG, inductance_d_h=0.0008, inductance_q_h=0.0020)
    summary, d = simulate(motor, Scenario(HEAVY, True, "", load_torque_nm=1.0))
    assert summary["peak_abs_id_a"] < 1e-9
    assert summary[MOVING] < 30
    # Start the d axis wrong through a voltage limit; it must come back to zero.
    tight = replace(motor, max_voltage_v=3.0)
    summary, d = simulate(tight, Scenario(HEAVY, True, "", load_torque_nm=1.0))
    assert summary["voltage_saturation_fraction"] > 0
    assert np.max(np.abs(d["id_a"])) > 0.1
    assert abs(d["id_a"][-1]) < 1e-3
    assert summary[HOLD] < 10


def test_voltage_and_current_limits_hold_and_are_left_again():
    tight = replace(CFG, max_voltage_v=0.5, max_current_a=1.0)
    summary, d = simulate(tight, Scenario(HEAVY, True, ""))
    assert np.max(d["voltage_magnitude_v"]) <= 0.5 + 1e-9
    over = d["voltage_request_magnitude_v"] > 0.5
    assert 0 < np.mean(over) == pytest.approx(summary["voltage_saturation_fraction"])
    assert np.max(np.abs(d["iq_reference_a"])) <= 1.0
    small = replace(CFG, max_current_a=0.45)
    summary, _ = simulate(small, Scenario(HEAVY, True, ""))
    assert summary[HOLD] < 5  # no lasting windup after riding the current limit


def test_study_report(study):
    report, folder = study
    saved = json.loads((folder / "foc_servo_report.json").read_text())
    assert saved["scenarios"] == json.loads(json.dumps(report["scenarios"]))
    assert len(saved["scenarios"]) == 4
    assert all(saved["validation"].values())
    reductions = [row["rms_reduction_fraction"] for row in saved["table_error_sensitivity_light_payload"]]
    assert reductions == sorted(reductions, reverse=True)
    assert reductions[0] > 0.85 and reductions[-1] < 0
    assert saved["steady_load_check"][HOLD] < 0.2
    assert (folder / "foc_servo_traces.csv").read_text().count("\n") == 1 + 4 * 14001
    assert (folder / "foc_servo_results.png").stat().st_size > 1000


@pytest.mark.parametrize("changes", [
    dict(max_voltage_v=0.0), dict(cogging_orders=(24,)), dict(position_ki_nm_per_rad_s=-1.0), dict(sample_period_s=2e-3),
    dict(move_end_s=0.01), dict(lookup_bins=4)])
def test_invalid_drives_are_refused(changes):
    with pytest.raises(ValueError):
        simulate(replace(CFG, **changes), Scenario(LIGHT, True, ""))


@pytest.mark.parametrize("changes", [
    dict(phase_resistance_ohm=float("nan")), dict(target_position_rad=float("inf")),
    dict(cogging_amplitudes_nm=(0.1, float("nan")))])
def test_missing_or_infinite_settings_are_refused(changes):
    with pytest.raises(ValueError, match="must be finite"):
        simulate(replace(CFG, **changes), Scenario(LIGHT, True, ""))


@pytest.mark.parametrize("scenario", [Scenario(0.0, False, ""), Scenario(float("nan"), False, ""),
                                      Scenario(LIGHT, False, "", float("nan"))])
def test_invalid_payloads_are_refused(scenario):
    with pytest.raises(ValueError):
        simulate(CFG, scenario)

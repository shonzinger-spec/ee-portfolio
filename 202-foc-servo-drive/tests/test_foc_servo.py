from dataclasses import replace

import numpy as np
import pytest

from foc_servo import (
    DriveConfig,
    Scenario,
    electromagnetic_torque_nm,
    lookup_periodic,
    make_cogging_lookup,
    pmsm_current_derivatives,
    run_study,
    simulate,
    trajectory,
)


def test_surface_pmsm_current_and_torque_equations():
    config = DriveConfig()
    did_dt, diq_dt = pmsm_current_derivatives(0.0, 0.0, 0.0, 0.0, 10.0, config)
    assert did_dt == pytest.approx(0.0)
    assert diq_dt == pytest.approx(-10.0 * config.flux_linkage_wb / config.inductance_q_h)
    torque = electromagnetic_torque_nm(0.0, 3.0, config)
    assert torque == pytest.approx(1.5 * config.pole_pairs * config.flux_linkage_wb * 3.0)


def test_invalid_config_and_payload_are_rejected():
    with pytest.raises(ValueError):
        replace(DriveConfig(), max_voltage_v=0.0).validate()
    with pytest.raises(ValueError):
        replace(DriveConfig(), cogging_orders=(24,)).validate()
    with pytest.raises(ValueError):
        simulate(DriveConfig(), Scenario(0.0, False, "zero inertia"))


def test_cogging_lookup_is_periodic_and_wrap_interpolation_is_continuous():
    config = DriveConfig(lookup_bins=64)
    table = make_cogging_lookup(config)
    assert lookup_periodic(table, 0.0) == pytest.approx(
        lookup_periodic(table, 2.0 * np.pi), abs=1e-12
    )
    assert lookup_periodic(table, -0.02) == pytest.approx(
        lookup_periodic(table, 2.0 * np.pi - 0.02), abs=1e-12
    )
    left = lookup_periodic(table, 2.0 * np.pi - 1e-7)
    right = lookup_periodic(table, 1e-7)
    assert abs(left - right) < 1e-5


def test_quintic_trajectory_has_rest_to_rest_boundaries():
    config = DriveConfig()
    assert trajectory(config.move_start_s, config) == pytest.approx((0.0, 0.0, 0.0))
    final = trajectory(config.move_end_s, config)
    assert final == pytest.approx((config.target_position_rad, 0.0, 0.0))


def test_compensation_reduces_hold_error_for_both_payloads():
    config = DriveConfig()
    for inertia in (0.0008, 0.0030):
        without, _ = simulate(config, Scenario(inertia, False, "without"))
        with_map, _ = simulate(config, Scenario(inertia, True, "with"))
        assert without["all_states_finite"]
        assert with_map["all_states_finite"]
        assert with_map["hold_position_error_rms_um"] < without["hold_position_error_rms_um"]
        assert with_map["peak_abs_iq_a"] <= config.max_current_a


def test_voltage_saturation_is_limited_and_states_remain_finite():
    config = replace(DriveConfig(), max_voltage_v=0.2, max_current_a=1.0)
    summary, trace = simulate(config, Scenario(0.0030, True, "saturated heavy"))
    assert summary["voltage_saturation_fraction"] > 0.0
    assert summary["peak_abs_iq_a"] <= config.max_current_a + 1e-9
    assert summary["all_states_finite"]
    assert np.max(trace["voltage_magnitude_v"]) <= config.max_voltage_v + 1e-9
    assert np.max(trace["voltage_request_magnitude_v"]) > config.max_voltage_v


def test_cli_study_writes_summary_csv_and_plot(tmp_path):
    report = run_study(tmp_path)
    assert (tmp_path / "foc_servo_report.json").stat().st_size > 100
    assert (tmp_path / "foc_servo_traces.csv").stat().st_size > 1000
    assert (tmp_path / "foc_servo_results.png").stat().st_size > 1000
    assert len(report["scenarios"]) == 4
    assert report["validation"]["compensation_reduces_hold_error_in_all_inertias"]
    assert report["validation"]["applied_voltages_within_limit"]

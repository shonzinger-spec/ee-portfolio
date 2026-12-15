from dataclasses import replace

import numpy as np
import pytest

from gripper_impedance import (
    ContactConfig,
    TissueScenario,
    contact_force_n,
    run_study,
    simulate,
    stiffness_profile,
)


def test_unilateral_kelvin_voigt_contact_has_no_tension():
    config = ContactConfig()
    assert contact_force_n(0.0, -0.01, 1000.0, config) == 0.0
    assert contact_force_n(0.003, 0.01, 1000.0, config) == 0.0
    assert contact_force_n(0.006, 0.0, 1000.0, config) == pytest.approx(2.0)
    assert contact_force_n(0.006, -0.1, 1000.0, config) == pytest.approx(2.0)


def test_stiffness_change_is_continuous_and_reaches_requested_endpoints():
    config = ContactConfig()
    tissue = TissueScenario(300.0, 2400.0, "ramp")
    assert stiffness_profile(config.stiffness_ramp_start_s, tissue, config) == pytest.approx(300.0)
    assert stiffness_profile(config.stiffness_ramp_end_s, tissue, config) == pytest.approx(2400.0)
    before = stiffness_profile(config.stiffness_ramp_start_s - 1e-6, tissue, config)
    after = stiffness_profile(config.stiffness_ramp_start_s + 1e-6, tissue, config)
    assert abs(after - before) < 1e-3


def test_force_reference_and_hard_limit_configuration_are_validated():
    with pytest.raises(ValueError):
        replace(ContactConfig(), desired_force_n=5.0).validate()
    with pytest.raises(ValueError):
        simulate(ContactConfig(), TissueScenario(0.0, 1000.0, "invalid tissue"))


def test_variable_stiffness_scenarios_respect_force_limit_without_hunting():
    config = ContactConfig()
    for tissue in (
        TissueScenario(250.0, 600.0, "soft"),
        TissueScenario(700.0, 1800.0, "medium"),
        TissueScenario(1200.0, 4200.0, "firm"),
    ):
        summary, data = simulate(config, tissue)
        assert summary["all_states_finite"]
        assert summary["force_limit_respected"]
        assert summary["peak_true_force_n"] <= config.force_limit_n
        assert summary["tail_high_frequency_force_rms_n"] < 0.25
        assert np.all(np.isfinite(data["jaw_position_m"]))


def test_hysteretic_force_guard_retracts_before_force_limit():
    config = replace(ContactConfig(), desired_force_n=4.8,
                     force_admittance_m_s_n=0.006)
    summary, data = simulate(config, TissueScenario(3500.0, 4500.0, "guard exercise"))
    assert summary["force_guard_active_samples"] > 0
    assert summary["force_limit_violation_samples"] == 0
    assert summary["peak_true_force_n"] < config.force_limit_n
    assert np.min(data["jaw_velocity_m_s"]) < 0.0


def test_cli_emits_report_and_plot(tmp_path):
    report = run_study(tmp_path)
    assert (tmp_path / "gripper_impedance_report.json").stat().st_size > 100
    assert (tmp_path / "gripper_impedance_results.png").stat().st_size > 1000
    assert len(report["scenarios"]) == 3
    assert report["validation"]["all_force_limits_respected"]
    assert report["validation"]["no_high_frequency_hunting"]

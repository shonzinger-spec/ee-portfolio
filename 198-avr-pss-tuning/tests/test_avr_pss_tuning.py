import json

import numpy as np
import pytest

from avr_pss_tuning import (
    PSSParameters,
    closed_loop_matrix,
    default_operating_points,
    modal_metrics,
    optimize_pss,
    pss_state_space,
    run_study,
    target_mode,
    tuning_objective,
)


def test_operating_envelope_and_matrix_terms_are_declared():
    points = default_operating_points()
    assert len(points) == 5
    assert points[0].load_pu == pytest.approx(0.35)
    assert points[-1].load_pu == pytest.approx(0.95)
    matrix = closed_loop_matrix(points[0], PSSParameters(0.0, 10.0, 0.3, 0.05))
    assert matrix.shape == (7, 7)
    assert matrix[0, 1] == pytest.approx(2.0 * np.pi * 60.0)
    assert matrix[1, 0] == pytest.approx(
        -(points[0].synchronizing_torque_pu_per_rad
          + points[0].interarea_tie_torque_pu_per_rad) / 10.0
    )
    assert matrix[1, 2] == pytest.approx(
        points[0].interarea_tie_torque_pu_per_rad / 10.0
    )
    assert matrix[1, 4] == pytest.approx(-points[0].excitation_torque_coupling / 10.0)


def test_pss_transfer_realization_has_expected_dc_gain_and_stable_poles():
    parameters = PSSParameters(4.0, 10.0, 0.4, 0.1)
    a, b, c, d = pss_state_space(parameters)
    assert np.linalg.eigvals(a).real.max() < 0.0
    assert np.all(np.isfinite(a)) and np.all(np.isfinite(b)) and np.all(np.isfinite(c))
    assert d == pytest.approx(
        parameters.gain * parameters.lead_seconds / parameters.lag_seconds
    )
    assert (c @ np.linalg.solve(-a, b) + d) == pytest.approx(0.0, abs=1e-12)


def test_invalid_pss_parameters_are_rejected():
    with pytest.raises(ValueError):
        pss_state_space(PSSParameters(-1.0, 10.0, 0.2, 0.1))
    with pytest.raises(ValueError):
        pss_state_space(PSSParameters(1.0, 0.0, 0.2, 0.1))


def test_baseline_modes_are_finite_and_stable():
    for point in default_operating_points():
        matrix = closed_loop_matrix(point, PSSParameters(0.0, 10.0, 0.2, 0.1))
        eigenvalues = np.linalg.eigvals(matrix)
        assert np.all(np.isfinite(eigenvalues))
        assert eigenvalues.real.max() < 0.0
        assert target_mode(matrix)["frequency_hz"] > 0.10
        assert modal_metrics(matrix)


def test_optimizer_improves_tracked_mode_across_envelope():
    points = default_operating_points()
    parameters, result = optimize_pss(points)
    assert result["success"]
    assert 0.0 <= parameters.gain <= 8.0
    assert 0.02 <= parameters.lag_seconds <= 0.70
    assert parameters.lead_seconds >= 1.10 * parameters.lag_seconds
    assert parameters.washout_seconds == pytest.approx(10.0)
    assert tuning_objective(
        np.array([parameters.gain, parameters.lag_seconds,
                  parameters.lead_seconds / parameters.lag_seconds]), points
    ) == pytest.approx(result["objective"])
    for point in points:
        baseline = target_mode(
            closed_loop_matrix(point, PSSParameters(0.0, 10.0,
                                                    parameters.lead_seconds,
                                                    parameters.lag_seconds))
        )
        tuned_matrix = closed_loop_matrix(point, parameters)
        assert np.linalg.eigvals(tuned_matrix).real.max() < 0.0
        tuned = target_mode(tuned_matrix, baseline["frequency_hz"])
        assert tuned["damping_ratio"] > baseline["damping_ratio"]
        assert 0.70 <= tuned["frequency_hz"] / baseline["frequency_hz"] <= 1.30


def test_study_writes_plot_and_machine_readable_report(tmp_path):
    report = run_study(tmp_path)
    assert (tmp_path / "avr_pss_tuning.png").stat().st_size > 1000
    report_file = tmp_path / "avr_pss_report.json"
    loaded = json.loads(report_file.read_text(encoding="utf-8"))
    assert loaded["machine_base_mva"] == 1500.0
    assert loaded["validation"]["all_closed_loop_eigenvalues_stable"]
    assert loaded["validation"]["all_target_modes_improved"]
    assert report["validation"]["small_signal_response_finite"]

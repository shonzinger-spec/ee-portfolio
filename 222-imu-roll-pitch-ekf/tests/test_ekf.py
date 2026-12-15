import math

import numpy as np
import pytest

from imu_ekf import EKFConfig, RollPitchEKF, gravity_jacobian, gravity_measurement
from imu_ekf.filter import (substepped_midpoint_transition, dynamics_jacobian,
                             euler_rate_dynamics, midpoint_state_transition)
from imu_ekf.simulation import SimulationConfig, run_validation


def test_gravity_measurement_jacobian_matches_finite_difference() -> None:
    state = np.array([0.37, -0.28, 0.01, -0.02, 0.03], dtype=np.float64)
    analytic = gravity_jacobian(state[0], state[1], 9.80665)
    epsilon = 1e-6
    numeric = np.zeros((3, 5), dtype=np.float64)
    for column in range(2):
        plus = state.copy()
        minus = state.copy()
        plus[column] += epsilon
        minus[column] -= epsilon
        numeric[:, column] = (
            gravity_measurement(plus[0], plus[1], 9.80665)
            - gravity_measurement(minus[0], minus[1], 9.80665)
        ) / (2.0 * epsilon)
    np.testing.assert_allclose(analytic, numeric, rtol=1e-7, atol=1e-7)
    assert np.count_nonzero(analytic[:, 2:]) == 0


def test_dynamics_jacobian_matches_finite_difference() -> None:
    state = np.array([0.42, -0.31, 0.014, -0.008, 0.006], dtype=np.float64)
    gyro = np.array([0.25, -0.13, 0.32], dtype=np.float64)
    analytic = dynamics_jacobian(state, gyro)
    numeric = np.zeros((5, 5), dtype=np.float64)
    epsilon = 1e-6
    for column in range(5):
        plus = state.copy()
        minus = state.copy()
        plus[column] += epsilon
        minus[column] -= epsilon
        numeric[:, column] = (
            euler_rate_dynamics(plus, gyro) - euler_rate_dynamics(minus, gyro)
        ) / (2.0 * epsilon)
    np.testing.assert_allclose(analytic, numeric, rtol=2e-6, atol=2e-7)


def test_static_tilt_and_xy_gyro_bias_converge() -> None:
    config = EKFConfig(accel_noise_std_m_s2=0.05, gyro_noise_std_rad_s=0.02,
                       gyro_bias_random_walk_std_rad_s_per_sqrt_s=0.00005)
    ekf = RollPitchEKF(config)
    truth_roll = 0.12
    truth_pitch = -0.09
    gyro_bias = np.array([0.012, -0.009, 0.0], dtype=np.float64)
    acceleration = gravity_measurement(truth_roll, truth_pitch, config.gravity_m_s2)
    for _ in range(3000):
        ekf.predict(gyro_bias, 0.01)
        assert ekf.update_accelerometer(acceleration)
    np.testing.assert_allclose(ekf.state[:2], [truth_roll, truth_pitch], atol=0.003)
    np.testing.assert_allclose(ekf.state[2:4], gyro_bias[:2], atol=0.0015)
    assert np.linalg.eigvalsh(ekf.covariance).min() > -1e-10
    np.testing.assert_allclose(ekf.covariance, ekf.covariance.T, atol=1e-12)


def test_vibration_magnitude_inflates_measurement_variance() -> None:
    ekf = RollPitchEKF(EKFConfig())
    assert ekf.update_accelerometer(np.array([0.0, 0.0, 9.80665]))
    normal_scale = ekf.last_diagnostics.measurement_variance_scale
    assert ekf.update_accelerometer(np.array([0.0, 0.0, 13.0]))
    assert ekf.last_diagnostics.measurement_variance_scale > normal_scale
    assert ekf.last_diagnostics.measurement_variance_scale <= ekf.config.max_accel_variance_scale


def test_invalid_and_zero_measurements_are_handled() -> None:
    ekf = RollPitchEKF()
    with pytest.raises(ValueError):
        ekf.predict(np.array([0.0, np.nan, 0.0]), 0.01)
    with pytest.raises(ValueError):
        ekf.predict(np.zeros(3), 0.0)
    assert not ekf.update_accelerometer(np.zeros(3))
    assert ekf.rejected_updates == 1


def test_initial_state_requires_finite_five_vector() -> None:
    with pytest.raises(ValueError):
        RollPitchEKF(initial_state=np.zeros(4))
    with pytest.raises(ValueError):
        RollPitchEKF(initial_state=np.array([0.0, 0.0, 0.0, 0.0, math.inf]))


def test_seeded_vibration_and_bias_scenario_beats_single_sensor_baselines() -> None:
    _, metrics, _, _, _ = run_validation(
        SimulationConfig(duration_s=25.0, seed=88),
        EKFConfig(),
    )
    assert metrics["ekf_tilt_rmse_deg"] < 1.0
    assert metrics["ekf_tilt_rmse_deg"] < metrics["accelerometer_only_tilt_rmse_deg"]
    assert metrics["ekf_tilt_rmse_deg"] < metrics["gyro_only_tilt_rmse_deg"]
    assert metrics["max_accel_variance_scale"] > 1.0


def test_simulation_config_rejects_malformed_and_aliased_vibration() -> None:
    with pytest.raises(ValueError):
        SimulationConfig(sample_rate_hz=50.0, vibration_frequency_hz=25.0)
    with pytest.raises(ValueError):
        SimulationConfig(vibration_amplitude_m_s2=(0.1, 0.2))
    with pytest.raises(ValueError):
        SimulationConfig(gyro_bias_rad_s=(0.0, float("nan"), 0.0))


def test_magnitude_gate_does_not_claim_to_detect_norm_preserving_linear_acceleration() -> None:
    ekf = RollPitchEKF(EKFConfig())
    tilt_like_angle = math.radians(15.0)
    gravity = ekf.config.gravity_m_s2
    rotated_gravity = np.array([gravity * math.sin(tilt_like_angle), 0.0,
                                gravity * math.cos(tilt_like_angle)])
    assert ekf.update_accelerometer(rotated_gravity)
    assert ekf.last_diagnostics.measurement_variance_scale == pytest.approx(1.0)


def test_accelerometer_variance_scale_is_capped() -> None:
    ekf = RollPitchEKF(EKFConfig())
    assert ekf.update_accelerometer(np.array([0.0, 0.0, 80.0]))
    assert ekf.last_diagnostics.measurement_variance_scale == ekf.config.max_accel_variance_scale


def test_pitch_state_stays_inside_euler_singularity_guard() -> None:
    ekf = RollPitchEKF(initial_state=np.array([0.2, math.pi / 2.0, 0.0, 0.0, 0.0]))
    assert abs(ekf.state[1]) <= ekf.config.max_pitch_rad
    for _ in range(100):
        ekf.predict(np.array([0.0, 0.0, 2.0]), 0.01)
        ekf.update_accelerometer(np.array([0.0, 0.0, ekf.config.gravity_m_s2]))
    assert np.all(np.isfinite(ekf.state))
    assert abs(ekf.state[1]) <= ekf.config.max_pitch_rad


def test_midpoint_discrete_jacobian_matches_near_pitch_guard() -> None:
    state = np.array([0.4, math.radians(87.5), 0.0, 0.0, 0.0], dtype=np.float64)
    gyro = np.array([0.0, 0.5, 0.5], dtype=np.float64)
    dt_s = 0.01
    maximum_pitch = math.radians(89.0)
    _, analytic, _ = midpoint_state_transition(state, gyro, dt_s, maximum_pitch)
    numeric = np.zeros((5, 5), dtype=np.float64)
    epsilon = 1e-7
    for column in range(5):
        plus = state.copy()
        minus = state.copy()
        plus[column] += epsilon
        minus[column] -= epsilon
        predicted_plus, _, _ = midpoint_state_transition(plus, gyro, dt_s, maximum_pitch)
        predicted_minus, _, _ = midpoint_state_transition(minus, gyro, dt_s, maximum_pitch)
        numeric[:, column] = (predicted_plus - predicted_minus) / (2.0 * epsilon)
    np.testing.assert_allclose(analytic, numeric, rtol=2e-5, atol=2e-4)

    ekf = RollPitchEKF(EKFConfig(gyro_noise_std_rad_s=1e-8,
                                 gyro_bias_random_walk_std_rad_s_per_sqrt_s=1e-9))
    ekf.state[:] = state
    ekf.covariance[:] = np.diag([0.1, 0.08, 0.01, 0.01, 0.01])
    prior_covariance = ekf.covariance.copy()
    ekf.predict(gyro, dt_s)
    _, composed_transition, composed_input, bias_noise, _ = substepped_midpoint_transition(
        state, gyro, dt_s, maximum_pitch,
        ekf.config.gyro_bias_random_walk_std_rad_s_per_sqrt_s,
    )
    gyro_noise = np.eye(3) * ekf.config.gyro_noise_std_rad_s**2
    expected = (composed_transition @ prior_covariance @ composed_transition.T
                + composed_input @ gyro_noise @ composed_input.T + bias_noise)
    np.testing.assert_allclose(ekf.covariance, expected, rtol=2e-5, atol=2e-6)


def test_pitch_guard_rejects_crossing_prediction_without_losing_covariance() -> None:
    state = np.array([0.4, math.radians(88.0), 0.0, 0.0, 0.0], dtype=np.float64)
    gyro = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    ekf = RollPitchEKF()
    ekf.state[:] = state
    covariance_before = ekf.covariance.copy()
    with pytest.raises(ValueError, match="pitch"):
        ekf.predict(gyro, 0.1)
    np.testing.assert_array_equal(ekf.state, state)
    np.testing.assert_array_equal(ekf.covariance, covariance_before)


def test_pitch_guard_rejects_measurement_correction_without_mutation() -> None:
    ekf = RollPitchEKF(initial_state=np.array([0.0, math.radians(88.5), 0.0, 0.0, 0.0]))
    state_before = ekf.state.copy()
    covariance_before = ekf.covariance.copy()
    acceleration = gravity_measurement(0.0, math.radians(89.8), ekf.config.gravity_m_s2)
    assert not ekf.update_accelerometer(acceleration)
    np.testing.assert_array_equal(ekf.state, state_before)
    np.testing.assert_array_equal(ekf.covariance, covariance_before)
    assert ekf.rejected_updates == 1


def test_exact_pitch_limit_does_not_zero_pitch_covariance() -> None:
    maximum_pitch = math.radians(89.0)
    ekf = RollPitchEKF(initial_state=np.array([0.4, maximum_pitch, 0.0, 0.0, 0.0]))
    prior_pitch_variance = ekf.covariance[1, 1]
    ekf.predict(np.zeros(3), 0.01)
    assert ekf.state[1] == pytest.approx(maximum_pitch)
    assert ekf.covariance[1, 1] >= prior_pitch_variance


def test_moving_trajectory_estimates_vertical_gyro_bias() -> None:
    _, metrics, *_ = run_validation(SimulationConfig(duration_s=60.0, seed=20261214), EKFConfig())
    assert abs(metrics["gyro_bias_z_error_rad_s"]) < 0.002


def test_substepped_state_matches_high_accuracy_near_singularity_reference() -> None:
    state = np.array([0.4, math.radians(88.0), 0.0, 0.0, 0.0], dtype=np.float64)
    gyro = np.array([0.0, 0.5, 0.5], dtype=np.float64)
    predicted, _, _, _, substeps = substepped_midpoint_transition(
        state, gyro, 0.1, math.radians(89.0), 0.00015
    )
    reference = state.copy()
    reference_dt = 1e-5
    for _ in range(10000):
        k1 = euler_rate_dynamics(reference, gyro)
        k2 = euler_rate_dynamics(reference + 0.5 * reference_dt * k1, gyro)
        k3 = euler_rate_dynamics(reference + 0.5 * reference_dt * k2, gyro)
        k4 = euler_rate_dynamics(reference + reference_dt * k3, gyro)
        reference += reference_dt * (k1 + 2.0 * k2 + 2.0 * k3 + k4) / 6.0
        reference[0] = (reference[0] + math.pi) % (2.0 * math.pi) - math.pi
    assert substeps == 20
    roll_error = (predicted[0] - reference[0] + math.pi) % (2.0 * math.pi) - math.pi
    assert abs(roll_error) < 2e-4
    assert abs(predicted[1] - reference[1]) < 2e-4

import math

import numpy as np
import pytest

from imu_ekf import EKFConfig, RollPitchEKF, gravity_measurement, roll_pitch, up_direction
from imu_ekf.filter import cross_matrix, error_transition, rotation, rotation_integral
from imu_ekf.simulation import (MANEUVERS, SimulationConfig, accelerometer_tilt, angle_rmse, generate_imu_data,
                                gyro_only_attitude, run_maneuver, run_validation)

G = 9.80665


def tilt_between(a, b) -> float:
    return math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), float(a @ b)))


# --- geometry -------------------------------------------------------------

def test_up_direction_by_hand() -> None:
    np.testing.assert_allclose(up_direction(0.0, 0.0), [0, 0, 1])
    np.testing.assert_allclose(up_direction(math.pi / 2, 0.0), [0, 1, 0], atol=1e-15)
    np.testing.assert_allclose(up_direction(0.0, math.pi / 2), [-1, 0, 0], atol=1e-15)
    np.testing.assert_allclose(gravity_measurement(math.pi, 0.0, G), [0, 0, -G], atol=1e-14)


@pytest.mark.parametrize("angles", [(0.3, -0.4), (3.0, 1.2), (-2.5, -1.5), (math.pi, 0.0)])
def test_roll_pitch_undoes_up_direction(angles) -> None:
    np.testing.assert_allclose(roll_pitch(up_direction(*angles)), angles, atol=1e-12)


@pytest.mark.parametrize("vector", [(0.3, -1.1, 2.0), (1e-9, 2e-9, 0.0), (0.0, 0.0, math.pi)])
def test_rotation_matches_many_small_turns(vector) -> None:
    vector = np.array(vector)
    step = np.eye(3) + cross_matrix(vector) / 2**20
    many = np.linalg.matrix_power(step, 2**20)
    np.testing.assert_allclose(rotation(vector), many, atol=2e-5)
    np.testing.assert_allclose(rotation(vector) @ rotation(vector).T, np.eye(3), atol=1e-12)


@pytest.mark.parametrize("vector", [(0.3, -1.1, 2.0), (2e-5, -1e-5, 3e-5)])
def test_rotation_integral_matches_numeric_average(vector) -> None:
    vector = np.array(vector)
    middle = (np.arange(2000) + 0.5) / 2000
    np.testing.assert_allclose(rotation_integral(vector), np.mean([rotation(s * vector) for s in middle], axis=0), atol=1e-6)


# --- prediction -------------------------------------------------------------

def test_error_transition_matches_finite_difference() -> None:
    """Perturb the filter's attitude and bias, step truth and estimate, and read off the new error."""
    up, rate, dt, small = up_direction(0.5, -0.9), np.array([1.5, -2.0, 0.7]), 0.05, 1e-6
    transition, gyro_input = error_transition(rate * dt, dt)
    for column in range(6):
        attitude_error, bias_error = np.zeros(3), np.zeros(3)
        (attitude_error if column < 3 else bias_error)[column % 3] = small
        true_up = rotation(-(rate - bias_error) * dt) @ rotation(-attitude_error) @ up
        expected = rotation(-transition[:3, column] * small) @ rotation(-rate * dt) @ up
        np.testing.assert_allclose((true_up - expected) / small, 0.0, atol=1e-5)
    np.testing.assert_array_equal(transition[3:, 3:], np.eye(3))
    np.testing.assert_array_equal(gyro_input[:3], -transition[:3, 3:])


def test_measurement_slope_matches_finite_difference() -> None:
    up, small = up_direction(2.0, 0.6), 1e-6
    for axis in np.eye(3):
        slope = (rotation(-small * axis) @ up - up) / small
        np.testing.assert_allclose(cross_matrix(up) @ axis, slope, atol=1e-5)


def test_constant_turn_is_exact_at_any_step_length() -> None:
    for dt in (0.01, 0.1):
        ekf = RollPitchEKF(initial_roll_pitch_rad=(0.0, 0.0))
        for _ in range(int(round(1.0 / dt))):
            ekf.predict(np.array([0.0, 1.0, 0.0]), dt)
        np.testing.assert_allclose(ekf.roll_pitch_rad, (0.0, 1.0), atol=1e-12)


def test_known_bias_is_taken_off_the_gyro() -> None:
    ekf = RollPitchEKF(initial_roll_pitch_rad=(0.2, 0.0))
    ekf.bias[:] = [0.5, 0.0, 0.0]
    ekf.predict(np.array([0.5, 0.0, 0.0]), 0.1)
    np.testing.assert_allclose(ekf.roll_pitch_rad, (0.2, 0.0), atol=1e-12)


def test_uncertainty_without_measurements_grows_by_the_formula() -> None:
    config = EKFConfig(initial_bias_std_rad_s=0.01, initial_angle_std_rad=0.02, gyro_bias_random_walk_std_rad_s_per_sqrt_s=0.01)
    ekf = RollPitchEKF(config, initial_roll_pitch_rad=(0.0, 0.0))
    for _ in range(1000):
        ekf.predict(np.zeros(3), 0.01)
    t = 10.0
    variance = (0.02**2 + (0.01 * t) ** 2 + config.gyro_noise_std_rad_s**2 * 0.01 * t
                + config.gyro_bias_random_walk_std_rad_s_per_sqrt_s**2 * t**3 / 3)
    assert ekf.tilt_std_rad == pytest.approx(math.sqrt(variance), rel=1e-3)


# --- correction -------------------------------------------------------------

def test_first_reading_sets_the_starting_tilt() -> None:
    ekf = RollPitchEKF()
    assert ekf.update_accelerometer(gravity_measurement(2.8, 0.4, G))
    np.testing.assert_allclose(ekf.roll_pitch_rad, (2.8, 0.4), atol=1e-12)


def test_free_fall_or_a_hard_shove_does_not_set_the_starting_tilt() -> None:
    ekf = RollPitchEKF()
    assert not ekf.update_accelerometer(np.zeros(3))
    assert not ekf.update_accelerometer(np.array([0.0, 13.0, 0.0]))
    assert not ekf.aligned and ekf.rejected_updates == 2 and ekf.accepted_updates == 0
    np.testing.assert_array_equal(ekf.up, [0, 0, 1])
    assert ekf.update_accelerometer(np.array([0.0, G, 0.0]))
    assert ekf.aligned and ekf.accepted_updates == 1


def test_one_correction_matches_the_scalar_formula() -> None:
    config = EKFConfig(initial_angle_std_rad=0.01, accel_noise_std_m_s2=0.2)
    ekf = RollPitchEKF(config, initial_roll_pitch_rad=(0.0, 0.0))
    ekf.update_accelerometer(gravity_measurement(0.005, 0.0, G))
    gain = 0.01**2 * G**2 / (0.01**2 * G**2 + 0.2**2)
    assert ekf.roll_pitch_rad[0] == pytest.approx(gain * 0.005, rel=1e-3)
    assert ekf.tilt_std_rad == pytest.approx(0.01 * math.sqrt(1 - gain), rel=1e-6)


@pytest.mark.parametrize("start", [(0.12, -0.09), (0.3, math.pi / 2), (math.pi, 0.0)])
def test_still_device_finds_tilt_and_bias_in_any_attitude(start) -> None:
    ekf = RollPitchEKF(initial_roll_pitch_rad=(start[0] + 0.05, start[1]))
    bias, up = np.array([0.012, -0.009, 0.0]), up_direction(*start)
    for _ in range(4000):
        ekf.predict(bias, 0.01)
        ekf.update_accelerometer(G * up)
    assert tilt_between(up, ekf.up) < 0.05
    # Gravity shows nothing about bias around the vertical axis.
    level_error = (ekf.bias - bias) - up * (up @ (ekf.bias - bias))
    assert np.abs(level_error).max() < 0.0005
    assert up @ ekf.covariance[3:, 3:] @ up > 0.9 * ekf.config.initial_bias_std_rad_s**2


def test_covariance_stays_symmetric_and_nonnegative_with_no_heading_part() -> None:
    ekf, rng = RollPitchEKF(), np.random.default_rng(4)
    up = up_direction(0.0, 0.0)
    for _ in range(2000):
        rate = rng.normal(0.0, 2.0, 3)
        up = rotation(-rate * 0.01) @ up
        ekf.predict(rate, 0.01)
        ekf.update_accelerometer(G * up + rng.normal(0.0, 0.1, 3))
    np.testing.assert_allclose(ekf.covariance, ekf.covariance.T, atol=1e-15)
    assert np.linalg.eigvalsh(ekf.covariance).min() > -1e-12
    assert abs(ekf.covariance[:3, :3] @ ekf.up).max() < 1e-12
    assert np.linalg.norm(ekf.up) == pytest.approx(1.0, abs=1e-12)


def test_wrong_size_reading_is_trusted_less_up_to_a_cap() -> None:
    config = EKFConfig(disturbance_inflation=0.0)
    ekf = RollPitchEKF(config, initial_roll_pitch_rad=(0.0, 0.0))
    ekf.update_accelerometer(np.array([0.0, 0.0, G]))
    assert ekf.last_diagnostics.measurement_variance_scale == 1.0
    ekf.update_accelerometer(np.array([0.0, 0.0, 1.1 * G]))
    assert ekf.last_diagnostics.measurement_variance_scale == pytest.approx(1 + 180 * 0.1**2)
    ekf.update_accelerometer(np.array([0.0, 0.0, 8 * G]))
    assert ekf.last_diagnostics.measurement_variance_scale == config.max_accel_variance_scale


def test_steady_push_with_the_size_of_gravity_is_still_noticed() -> None:
    """Total acceleration stays exactly g, so its size alone gives nothing away."""
    ekf = RollPitchEKF()
    for k in range(3000):
        ekf.predict(np.zeros(3), 0.01)
        ekf.update_accelerometer(np.array([0.0, 0.0, G]))
    assert ekf.last_diagnostics.measurement_variance_scale == 1.0
    leaning = gravity_measurement(math.radians(15.0), 0.0, G)
    for k in range(100):
        ekf.predict(np.zeros(3), 0.01)
        ekf.update_accelerometer(leaning)
    assert ekf.last_diagnostics.measurement_variance_scale > 100
    assert abs(math.degrees(ekf.roll_pitch_rad[0])) < 1.0


def test_same_push_is_judged_the_same_at_other_sample_rates() -> None:
    errors = [run_maneuver(push_g=(0, 0.3, 0), push_s=(10, 15), duration_s=20,
                           sim=SimulationConfig(sample_rate_hz=rate, vibration_frequency_hz=18.0))["tilt_error_deg"][int(rate):].max()
              for rate in (50.0, 200.0)]
    assert max(errors) < 1.5


# --- behaviour --------------------------------------------------------------

LIMITS_DEG = {"steady 0.3 g sideways for 5 s": 1.5, "steady 0.3 g sideways for 15 s": 4.0,
              "steady 1 g forward for 5 s": 1.5, "steady 0.05 g sideways for 5 s": 3.0, "free fall for 3 s": 1.0,
              "full loop in pitch": 1.0, "full roll": 1.0, "starts upside down": 0.6}


@pytest.mark.parametrize("name", LIMITS_DEG)
def test_maneuver_error_is_bounded_and_goes_away(name) -> None:
    run = run_maneuver(**MANEUVERS[name])
    assert run["tilt_error_deg"][100:].max() < LIMITS_DEG[name]
    assert run["tilt_error_deg"][-500:].max() < 0.4


def test_very_long_push_is_a_known_limit() -> None:
    """After long enough, a steady push cannot be told from a tilt, and the claimed error is too small."""
    run = run_maneuver(**MANEUVERS["steady 0.3 g sideways for 30 s"])
    assert run["tilt_error_deg"].max() > 10
    assert run["claimed_std_deg"][100:].max() < 3
    assert run["tilt_error_deg"][-500:].max() < 0.5  # it does come back


@pytest.mark.parametrize("push", [0.03, 0.1, 0.3])
@pytest.mark.parametrize("start", [5.0, 30.0])
def test_recovers_within_ten_seconds_of_any_five_second_push(push, start) -> None:
    run = run_maneuver(push_g=(0, push, 0), push_s=(start, start + 5), duration_s=start + 18, seed=91)
    assert run["tilt_error_deg"][100:].max() < 3
    assert run["tilt_error_deg"][int((start + 15) * 100):].max() < 0.5


def test_claimed_uncertainty_is_honest_without_pushes() -> None:
    ratios = []
    for seed in range(200, 212):
        run = run_maneuver(duration_s=20, seed=seed, sim=SimulationConfig(vibration_amplitude_m_s2=(0.0, 0.0, 0.0)))
        ratios.append(np.mean((run["tilt_error_deg"][500:] / run["claimed_std_deg"][500:]) ** 2))
    # Two axes, so 2 is exact; the filter assumes a bit more noise than there is.
    assert 0.5 < np.mean(ratios) < 2.5


def test_moving_case_beats_both_single_sensors_and_finds_all_biases() -> None:
    _, metrics, *_ = run_validation(SimulationConfig(seed=88))
    assert metrics["ekf_tilt_rmse_deg"] < 0.12
    assert metrics["ekf_tilt_rmse_deg"] < 0.1 * min(metrics["accelerometer_only_tilt_rmse_deg"], metrics["gyro_only_tilt_rmse_deg"])
    assert max(abs(metrics[f"gyro_bias_{axis}_error_rad_s"]) for axis in "xyz") < 0.002


# --- comparison baselines and scoring -----------------------------------------

def test_gyro_only_is_exact_with_a_perfect_gyro() -> None:
    """So its error in the results comes from bias and noise, not from a bad start."""
    sim = SimulationConfig(duration_s=20, gyro_noise_std_rad_s=0.0, gyro_bias_rad_s=(0.0, 0.0, 0.0), sample_rate_hz=1000.0)
    data = generate_imu_data(sim, EKFConfig())
    truth = np.column_stack((data.truth_roll_rad, data.truth_pitch_rad))
    assert math.degrees(angle_rmse(gyro_only_attitude(data.gyro_rad_s, 0.001, truth[0]), truth)) < 0.05


def test_accelerometer_only_reads_a_still_tilt() -> None:
    np.testing.assert_allclose(accelerometer_tilt(np.array([gravity_measurement(-2.0, 0.7, G)])), [[-2.0, 0.7]])


def test_score_takes_the_short_way_round() -> None:
    assert angle_rmse(np.array([math.pi - 0.01]), np.array([-math.pi + 0.01])) == pytest.approx(0.02)


# --- bad input ----------------------------------------------------------------

@pytest.mark.parametrize("gyro, dt", [([0, np.nan, 0], 0.01), ([0, 0], 0.01), ([0, 0, 0], 0.0),
                                      ([0, 0, 0], 0.2), ([0, 0, 0], math.nan)])
def test_bad_gyro_input_is_refused_and_changes_nothing(gyro, dt) -> None:
    ekf = RollPitchEKF()
    before = ekf.up.copy(), ekf.covariance.copy()
    with pytest.raises(ValueError):
        ekf.predict(np.array(gyro, dtype=float), dt)
    np.testing.assert_array_equal(ekf.up, before[0])
    np.testing.assert_array_equal(ekf.covariance, before[1])


def test_bad_accelerometer_and_start_are_refused() -> None:
    for reading in ([0, 0, math.inf], [0, 9.8]):
        with pytest.raises(ValueError, match="accel_m_s2"):
            RollPitchEKF().update_accelerometer(np.array(reading, dtype=float))
    for start in ((0.0,), (0.0, math.nan)):
        with pytest.raises(ValueError, match="initial_roll_pitch_rad"):
            RollPitchEKF(initial_roll_pitch_rad=start)


@pytest.mark.parametrize("name", list(vars(EKFConfig())))
def test_every_filter_setting_refuses_nan_and_negative(name) -> None:
    for bad in (math.nan, -1.0):
        with pytest.raises(ValueError, match=name):
            EKFConfig(**{name: bad})


def test_filter_settings_must_be_in_order() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        EKFConfig(max_accel_variance_scale=0.5)
    with pytest.raises(ValueError, match="max_dt_s"):
        EKFConfig(min_dt_s=0.2)


@pytest.mark.parametrize("setting", [{"sample_rate_hz": 50.0, "vibration_frequency_hz": 25.0}, {"vibration_amplitude_m_s2": (0.1, 0.2)},
                                     {"gyro_bias_rad_s": (0.0, math.nan, 0.0)}, {"duration_s": math.nan},
                                     {"accel_noise_std_m_s2": -1.0}, {"gyro_noise_std_rad_s": math.nan}, {"yaw_rate_rad_s": math.inf}])
def test_bad_simulation_settings_are_refused(setting) -> None:
    with pytest.raises(ValueError):
        SimulationConfig(**setting)

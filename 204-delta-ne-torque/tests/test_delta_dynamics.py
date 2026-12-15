from dataclasses import replace

import numpy as np
import pytest

from delta_dynamics import (
    DeltaConfig,
    actuator_torque_profile,
    gravity_vector,
    inverse_kinematics,
    joint_jacobian,
    optimize_motion_duration,
    platform_reaction_forces,
    platform_trajectory,
    run_study,
)


def test_inverse_kinematics_closes_all_lower_rods():
    config = DeltaConfig()
    position = np.array([0.01, -0.008, -0.41])
    angles = inverse_kinematics(position, config)
    assert angles.shape == (3,)
    for leg in range(3):
        azimuth = 2.0 * np.pi * leg / 3.0
        radial = np.array([np.cos(azimuth), np.sin(azimuth), 0.0])
        base = config.base_radius_m * radial
        elbow = base + config.upper_arm_length_m * (
            np.cos(angles[leg]) * radial - np.sin(angles[leg]) * np.array([0.0, 0.0, 1.0])
        )
        platform_joint = position + config.platform_radius_m * radial
        assert np.linalg.norm(platform_joint - elbow) == pytest.approx(
            config.lower_rod_length_m, abs=1e-9
        )


def test_unreachable_point_and_invalid_parameters_are_rejected():
    with pytest.raises(ValueError, match="outside"):
        inverse_kinematics(np.array([0.0, 0.0, -1.2]), DeltaConfig())
    with pytest.raises(ValueError):
        replace(DeltaConfig(), upper_arm_length_m=0.0).validate()


def test_jacobian_matches_time_derivative_of_inverse_kinematics():
    config = DeltaConfig()
    position = np.array([0.015, 0.005, -0.42])
    cartesian_velocity = np.array([0.02, -0.015, 0.01])
    predicted = joint_jacobian(position, config) @ cartesian_velocity
    delta = 1e-5
    numeric = (inverse_kinematics(position + delta * cartesian_velocity, config)
               - inverse_kinematics(position - delta * cartesian_velocity, config)) / (2 * delta)
    assert predicted == pytest.approx(numeric, rel=1e-5, abs=1e-6)


def test_rest_to_rest_cartesian_path_boundaries():
    config = DeltaConfig()
    times = np.array([0.0, 0.5, 1.0])
    positions, velocities, accelerations = platform_trajectory(times, 1.0, config)
    assert positions[0] == pytest.approx(config.initial_position_m)
    assert positions[-1] == pytest.approx(config.final_position_m)
    assert velocities[[0, -1]] == pytest.approx(0.0, abs=1e-12)
    assert accelerations[[0, -1]] == pytest.approx(0.0, abs=1e-10)


def test_newton_euler_force_balance_is_closed():
    config = DeltaConfig()
    position = np.array(config.initial_position_m)
    angles = inverse_kinematics(position, config)
    forces, directions, residual = platform_reaction_forces(
        np.zeros(3), 1.5, gravity_vector(0.0), angles, position, config
    )
    required = (config.moving_platform_mass_kg + 1.5) * -gravity_vector(0.0)
    assert directions @ forces == pytest.approx(-required, abs=1e-10)
    assert residual < 1e-10


def test_payload_and_gravity_orientation_change_joint_torque():
    config = DeltaConfig(samples=101)
    times = np.linspace(0.0, 0.5, config.samples)
    light = actuator_torque_profile(times, 0.5, 0.5, gravity_vector(0.0), config)
    heavy = actuator_torque_profile(times, 0.5, 3.0, gravity_vector(0.0), config)
    tilted = actuator_torque_profile(times, 0.5, 3.0,
                                     gravity_vector(config.gravity_tilt_degrees), config)
    assert heavy["max_abs_torque_nm"] > light["max_abs_torque_nm"]
    assert not np.allclose(heavy["actuator_torque_nm"], tilted["actuator_torque_nm"])
    assert np.all(np.isfinite(heavy["actuator_torque_nm"]))


def test_duration_optimizer_meets_torque_limit_under_both_gravity_cases():
    config = DeltaConfig(samples=101)
    tilt = gravity_vector(config.gravity_tilt_degrees)
    duration, _ = optimize_motion_duration(
        3.0, gravity_vector(0.0), config,
        robustness_gravity_vectors=(tilt,), iterations=10,
    )
    times = np.linspace(0.0, duration, config.samples)
    for gravity in (gravity_vector(0.0), tilt):
        profile = actuator_torque_profile(times, duration, 3.0, gravity, config)
        assert profile["max_abs_torque_nm"] <= config.max_motor_torque_nm + 1e-8


def test_cli_artifacts_and_all_scenarios_pass(tmp_path):
    report = run_study(tmp_path)
    assert (tmp_path / "delta_torque_report.json").stat().st_size > 100
    assert (tmp_path / "delta_torque_profiles.csv").stat().st_size > 1000
    assert (tmp_path / "delta_torque_results.png").stat().st_size > 1000
    assert len(report["scenarios"]) == 6
    assert report["validation"]["all_torque_limits_met"]

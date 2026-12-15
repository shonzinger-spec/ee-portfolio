"""Nonlinear roll/pitch EKF with three estimated body gyro biases."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .config import EKFConfig

FloatArray = NDArray[np.float64]


def wrap_angle(angle_rad: float) -> float:
    """Wrap an angle into [-pi, pi)."""
    return (angle_rad + math.pi) % (2.0 * math.pi) - math.pi


def gravity_measurement(roll_rad: float, pitch_rad: float, gravity_m_s2: float) -> FloatArray:
    """Predicted stationary accelerometer vector in the body frame."""
    sin_roll = math.sin(roll_rad)
    cos_roll = math.cos(roll_rad)
    sin_pitch = math.sin(pitch_rad)
    cos_pitch = math.cos(pitch_rad)
    return gravity_m_s2 * np.array(
        [-sin_pitch, sin_roll * cos_pitch, cos_roll * cos_pitch], dtype=np.float64
    )


def gravity_jacobian(roll_rad: float, pitch_rad: float, gravity_m_s2: float) -> FloatArray:
    """Analytic 3x5 derivative of gravity_measurement with respect to the state."""
    sin_roll = math.sin(roll_rad)
    cos_roll = math.cos(roll_rad)
    sin_pitch = math.sin(pitch_rad)
    cos_pitch = math.cos(pitch_rad)
    result = np.zeros((3, 5), dtype=np.float64)
    result[:, 0] = gravity_m_s2 * np.array(
        [0.0, cos_roll * cos_pitch, -sin_roll * cos_pitch], dtype=np.float64
    )
    result[:, 1] = gravity_m_s2 * np.array(
        [-cos_pitch, -sin_roll * sin_pitch, -cos_roll * sin_pitch], dtype=np.float64
    )
    return result


def euler_rate_dynamics(state: FloatArray, gyro_rad_s: FloatArray) -> FloatArray:
    """Continuous state derivative for [roll, pitch, bias_x, bias_y, bias_z]."""
    roll_rad, pitch_rad = state[:2]
    corrected_p, corrected_q, corrected_r = gyro_rad_s - state[2:]
    sin_roll = math.sin(roll_rad)
    cos_roll = math.cos(roll_rad)
    cos_pitch = max(math.cos(pitch_rad), 1e-6)
    tan_pitch = math.sin(pitch_rad) / cos_pitch
    roll_rate = corrected_p + corrected_q * sin_roll * tan_pitch + corrected_r * cos_roll * tan_pitch
    pitch_rate = corrected_q * cos_roll - corrected_r * sin_roll
    return np.array([roll_rate, pitch_rate, 0.0, 0.0, 0.0], dtype=np.float64)


def dynamics_jacobian(state: FloatArray, gyro_rad_s: FloatArray) -> FloatArray:
    """Analytic continuous-time Jacobian F=df/dx evaluated at a state."""
    roll_rad, pitch_rad = state[:2]
    corrected_p, corrected_q, corrected_r = gyro_rad_s - state[2:]
    sin_roll = math.sin(roll_rad)
    cos_roll = math.cos(roll_rad)
    sin_pitch = math.sin(pitch_rad)
    cos_pitch = max(math.cos(pitch_rad), 1e-6)
    tan_pitch = sin_pitch / cos_pitch
    sec_squared_pitch = 1.0 / (cos_pitch * cos_pitch)
    jacobian = np.zeros((5, 5), dtype=np.float64)
    jacobian[0, 0] = corrected_q * cos_roll * tan_pitch - corrected_r * sin_roll * tan_pitch
    jacobian[0, 1] = (corrected_q * sin_roll + corrected_r * cos_roll) * sec_squared_pitch
    jacobian[0, 2] = -1.0
    jacobian[0, 3] = -sin_roll * tan_pitch
    jacobian[0, 4] = -cos_roll * tan_pitch
    jacobian[1, 0] = -corrected_q * sin_roll - corrected_r * cos_roll
    jacobian[1, 3] = -cos_roll
    jacobian[1, 4] = sin_roll
    return jacobian


def gyro_input_jacobian(state: FloatArray) -> FloatArray:
    """Continuous derivative df/d[gyro_x, gyro_y, gyro_z]."""
    roll_rad, pitch_rad = state[:2]
    sin_roll = math.sin(roll_rad)
    cos_roll = math.cos(roll_rad)
    cos_pitch = max(math.cos(pitch_rad), 1e-6)
    tan_pitch = math.sin(pitch_rad) / cos_pitch
    result = np.zeros((5, 3), dtype=np.float64)
    result[0] = [1.0, sin_roll * tan_pitch, cos_roll * tan_pitch]
    result[1] = [0.0, cos_roll, -sin_roll]
    return result


def midpoint_state_transition(state: FloatArray, gyro_rad_s: FloatArray, dt_s: float,
                              max_pitch_rad: float) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Return midpoint-predicted state and exact local Jacobians of that discrete step.

    A step that would cross the pitch guard is rejected rather than clipped. This
    keeps the covariance tied to a differentiable midpoint map and avoids treating
    a numeric angle limit as a perfect pitch measurement.
    """
    identity = np.eye(5, dtype=np.float64)
    first_derivative = euler_rate_dynamics(state, gyro_rad_s)
    midpoint = state + 0.5 * dt_s * first_derivative
    if not (-max_pitch_rad <= midpoint[1] <= max_pitch_rad):
        raise ValueError("midpoint pitch would cross the configured Euler guard")
    midpoint[0] = wrap_angle(float(midpoint[0]))
    midpoint_derivative = euler_rate_dynamics(midpoint, gyro_rad_s)
    predicted = state + dt_s * midpoint_derivative
    if not (-max_pitch_rad <= predicted[1] <= max_pitch_rad):
        raise ValueError("predicted pitch would cross the configured Euler guard")
    predicted[0] = wrap_angle(float(predicted[0]))

    f_initial = dynamics_jacobian(state, gyro_rad_s)
    f_midpoint = dynamics_jacobian(midpoint, gyro_rad_s)
    midpoint_state_jacobian = identity + 0.5 * dt_s * f_initial
    transition = identity + dt_s * f_midpoint @ midpoint_state_jacobian

    g_initial = gyro_input_jacobian(state)
    g_midpoint = gyro_input_jacobian(midpoint)
    midpoint_input_jacobian = 0.5 * dt_s * g_initial
    input_jacobian = dt_s * (g_midpoint + f_midpoint @ midpoint_input_jacobian)
    return predicted, transition, input_jacobian


def substepped_midpoint_transition(
    state: FloatArray,
    gyro_rad_s: FloatArray,
    dt_s: float,
    max_pitch_rad: float,
    bias_random_walk_std_rad_s_per_sqrt_s: float,
) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray, int]:
    """Integrate one sensor sample with <=5 ms midpoint substeps and compose Jacobians.

    The same sampled gyro noise is held across all internal substeps, so its input
    Jacobian is composed once before process covariance is formed. Bias random-walk
    covariance is injected per substep and propagated through the remaining steps.
    """
    max_internal_step_s = 0.005
    substep_count = max(1, int(math.ceil(dt_s / max_internal_step_s)))
    internal_dt_s = dt_s / substep_count
    integrated_state = state.copy()
    total_transition = np.eye(5, dtype=np.float64)
    total_gyro_input = np.zeros((5, 3), dtype=np.float64)
    bias_process_covariance = np.zeros((5, 5), dtype=np.float64)
    bias_random_walk_variance_per_second = bias_random_walk_std_rad_s_per_sqrt_s**2

    for _ in range(substep_count):
        next_state, local_transition, local_gyro_input = midpoint_state_transition(
            integrated_state, gyro_rad_s, internal_dt_s, max_pitch_rad
        )
        total_gyro_input = local_transition @ total_gyro_input + local_gyro_input
        bias_process_covariance = (local_transition @ bias_process_covariance
                                   @ local_transition.T)
        bias_process_covariance[2:, 2:] += (
            np.eye(3) * bias_random_walk_variance_per_second * internal_dt_s
        )
        total_transition = local_transition @ total_transition
        integrated_state = next_state

    return (integrated_state, total_transition, total_gyro_input,
            bias_process_covariance, substep_count)


@dataclass
class UpdateDiagnostics:
    acceleration_norm_m_s2: float
    measurement_variance_scale: float
    innovation_norm_m_s2: float


class RollPitchEKF:
    """EKF for gravity-referenced roll/pitch; absolute yaw is unobservable."""

    STATE_SIZE = 5

    def __init__(self, config: EKFConfig | None = None, initial_state: FloatArray | None = None):
        self.config = config or EKFConfig()
        self.state = np.zeros(self.STATE_SIZE, dtype=np.float64)
        if initial_state is not None:
            initial = np.asarray(initial_state, dtype=np.float64)
            if initial.shape != (self.STATE_SIZE,) or not np.all(np.isfinite(initial)):
                raise ValueError("initial_state must be a finite 5-element vector")
            self.state[:] = initial
            self.state[0] = wrap_angle(float(self.state[0]))
            self.state[1] = float(np.clip(self.state[1], -self.config.max_pitch_rad,
                                          self.config.max_pitch_rad))
        angle_variance = self.config.initial_angle_std_rad**2
        bias_variance = self.config.initial_bias_std_rad_s**2
        self.covariance = np.diag([angle_variance, angle_variance,
                                   bias_variance, bias_variance, bias_variance]).astype(np.float64)
        self.last_diagnostics = UpdateDiagnostics(0.0, 1.0, 0.0)
        self.accepted_updates = 0
        self.rejected_updates = 0

    def predict(self, gyro_rad_s: FloatArray, dt_s: float) -> None:
        gyro = np.asarray(gyro_rad_s, dtype=np.float64)
        if gyro.shape != (3,) or not np.all(np.isfinite(gyro)):
            raise ValueError("gyro_rad_s must be a finite 3-element vector")
        if not math.isfinite(dt_s) or not (self.config.min_dt_s <= dt_s <= self.config.max_dt_s):
            raise ValueError("dt_s is outside the configured finite interval")

        predicted_state, transition, gyro_input, bias_process_noise, _ = substepped_midpoint_transition(
            self.state, gyro, dt_s, self.config.max_pitch_rad,
            self.config.gyro_bias_random_walk_std_rad_s_per_sqrt_s,
        )
        gyro_sample_covariance = np.eye(3, dtype=np.float64) * self.config.gyro_noise_std_rad_s**2
        process_noise = gyro_input @ gyro_sample_covariance @ gyro_input.T
        process_noise += bias_process_noise
        predicted_covariance = transition @ self.covariance @ transition.T + process_noise
        self.state[:] = predicted_state
        self.covariance[:] = 0.5 * (predicted_covariance + predicted_covariance.T)

    def update_accelerometer(self, accel_m_s2: FloatArray) -> bool:
        acceleration = np.asarray(accel_m_s2, dtype=np.float64)
        if acceleration.shape != (3,) or not np.all(np.isfinite(acceleration)):
            raise ValueError("accel_m_s2 must be a finite 3-element vector")
        acceleration_norm = float(np.linalg.norm(acceleration))
        if acceleration_norm < 1e-6:
            self.rejected_updates += 1
            return False

        relative_magnitude_error = abs(acceleration_norm - self.config.gravity_m_s2) / self.config.gravity_m_s2
        scale = min(1.0 + self.config.accel_magnitude_inflation * relative_magnitude_error**2,
                    self.config.max_accel_variance_scale)
        measurement_covariance = np.eye(3, dtype=np.float64) * (
            self.config.accel_noise_std_m_s2**2 * scale
        )
        predicted_acceleration = gravity_measurement(
            float(self.state[0]), float(self.state[1]), self.config.gravity_m_s2
        )
        innovation = acceleration - predicted_acceleration
        measurement_jacobian = gravity_jacobian(
            float(self.state[0]), float(self.state[1]), self.config.gravity_m_s2
        )
        innovation_covariance = (measurement_jacobian @ self.covariance @ measurement_jacobian.T
                                 + measurement_covariance)
        try:
            gain = np.linalg.solve(
                innovation_covariance,
                measurement_jacobian @ self.covariance,
            ).T
        except np.linalg.LinAlgError:
            self.rejected_updates += 1
            return False

        raw_corrected_state = self.state + gain @ innovation
        if not (-self.config.max_pitch_rad <= raw_corrected_state[1]
                <= self.config.max_pitch_rad):
            self.rejected_updates += 1
            return False
        corrected_state = raw_corrected_state
        corrected_state[0] = wrap_angle(float(corrected_state[0]))
        identity_minus_kh = np.eye(self.STATE_SIZE) - gain @ measurement_jacobian
        corrected_covariance = (identity_minus_kh @ self.covariance @ identity_minus_kh.T
                                + gain @ measurement_covariance @ gain.T)
        corrected_covariance = 0.5 * (corrected_covariance + corrected_covariance.T)
        if not np.all(np.isfinite(corrected_state)) or not np.all(np.isfinite(corrected_covariance)):
            self.rejected_updates += 1
            return False

        self.state[:] = corrected_state
        self.covariance[:] = corrected_covariance
        self.last_diagnostics = UpdateDiagnostics(
            acceleration_norm, scale, float(np.linalg.norm(innovation))
        )
        self.accepted_updates += 1
        return True

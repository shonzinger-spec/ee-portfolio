"""Gravity-direction EKF with three estimated body gyro biases.

The filter stores which way is up as a unit vector in the body frame, not as
roll and pitch angles, so no attitude is special. Roll and pitch are computed
from it only for display.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .config import EKFConfig

FloatArray = NDArray[np.float64]


def up_direction(roll_rad: float, pitch_rad: float) -> FloatArray:
    """Unit "up" vector in the body frame: x forward, y right-hand side, z up at level."""
    return np.array([-math.sin(pitch_rad), math.sin(roll_rad) * math.cos(pitch_rad),
                     math.cos(roll_rad) * math.cos(pitch_rad)], dtype=np.float64)


def gravity_measurement(roll_rad: float, pitch_rad: float, gravity_m_s2: float) -> FloatArray:
    """Predicted stationary accelerometer vector in the body frame."""
    return gravity_m_s2 * up_direction(roll_rad, pitch_rad)


def roll_pitch(up: FloatArray) -> tuple[float, float]:
    """Roll and pitch of an up vector. Roll is arbitrary when pointing straight up or down."""
    return math.atan2(up[1], up[2]), math.atan2(-up[0], math.hypot(up[1], up[2]))


def cross_matrix(v: FloatArray) -> FloatArray:
    return np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]], dtype=np.float64)


def rotation(angle_vector: FloatArray) -> FloatArray:
    """Rotation matrix for a rotation vector (Rodrigues' formula)."""
    angle = float(np.linalg.norm(angle_vector))
    k = cross_matrix(angle_vector)
    if angle < 1e-7:
        return np.eye(3) + k + 0.5 * k @ k
    return np.eye(3) + math.sin(angle) / angle * k + (1.0 - math.cos(angle)) / angle**2 * k @ k


def rotation_integral(angle_vector: FloatArray) -> FloatArray:
    """Average of rotation(s * angle_vector) for s from 0 to 1."""
    angle = float(np.linalg.norm(angle_vector))
    k = cross_matrix(angle_vector)
    if angle < 1e-4:
        return np.eye(3) + 0.5 * k + k @ k / 6.0
    return (np.eye(3) + (1.0 - math.cos(angle)) / angle**2 * k
            + (angle - math.sin(angle)) / angle**3 * k @ k)


def error_transition(turn: FloatArray, dt_s: float) -> tuple[FloatArray, FloatArray]:
    """How attitude and bias errors, and one gyro sample's noise, carry through a step.

    The attitude error e is defined by true_up = rotation(-e) @ up. With the
    rate held over the step, up rotates by -turn, and so does e.
    """
    carry = rotation(-turn)
    spread = rotation_integral(-turn) * dt_s
    transition = np.eye(6)
    transition[:3, :3] = carry
    transition[:3, 3:] = -spread
    return transition, np.vstack((spread, np.zeros((3, 3))))


@dataclass
class UpdateDiagnostics:
    acceleration_norm_m_s2: float = 0.0
    measurement_variance_scale: float = 1.0
    innovation_norm_m_s2: float = 0.0
    disturbance_m_s2: float = 0.0
    accepted: bool = False


class RollPitchEKF:
    """EKF for gravity-referenced roll/pitch; absolute yaw is unobservable."""

    def __init__(self, config: EKFConfig | None = None, initial_roll_pitch_rad: tuple[float, float] | None = None):
        self.config = config or EKFConfig()
        self.bias = np.zeros(3, dtype=np.float64)
        self.aligned = initial_roll_pitch_rad is not None
        angles = initial_roll_pitch_rad if self.aligned else (0.0, 0.0)
        if len(angles) != 2 or not np.all(np.isfinite(angles)):
            raise ValueError("initial_roll_pitch_rad must hold two finite angles")
        self.up = up_direction(*angles)
        self.covariance = np.diag([self.config.initial_angle_std_rad**2] * 3
                                  + [self.config.initial_bias_std_rad_s**2] * 3).astype(np.float64)
        self._drop_heading_error()
        self.last_diagnostics = UpdateDiagnostics()
        self.accepted_updates = 0
        self.rejected_updates = 0
        self._disturbance = np.zeros(3)
        self._since_update_s = 0.0

    @property
    def roll_pitch_rad(self) -> tuple[float, float]:
        return roll_pitch(self.up)

    @property
    def tilt_std_rad(self) -> float:
        """Claimed standard deviation of tilt about the less certain horizontal axis."""
        return math.sqrt(max(float(np.linalg.eigvalsh(self.covariance[:3, :3])[-1]), 0.0))

    def _drop_heading_error(self) -> None:
        """Rotation about "up" changes nothing measured or reported, so keep no error for it."""
        keep = np.eye(6)
        keep[:3, :3] -= np.outer(self.up, self.up)
        covariance = keep @ self.covariance @ keep.T
        self.covariance = 0.5 * (covariance + covariance.T)

    def predict(self, gyro_rad_s: FloatArray, dt_s: float) -> None:
        gyro = np.asarray(gyro_rad_s, dtype=np.float64)
        if gyro.shape != (3,) or not np.all(np.isfinite(gyro)):
            raise ValueError("gyro_rad_s must be a finite 3-element vector")
        if not math.isfinite(dt_s) or not (self.config.min_dt_s <= dt_s <= self.config.max_dt_s):
            raise ValueError("dt_s is outside the configured finite interval")
        turn = (gyro - self.bias) * dt_s
        transition, gyro_input = error_transition(turn, dt_s)
        up = rotation(-turn) @ self.up
        self.up = up / np.linalg.norm(up)
        noise = self.config.gyro_noise_std_rad_s**2 * gyro_input @ gyro_input.T
        noise[3:, 3:] += np.eye(3) * self.config.gyro_bias_random_walk_std_rad_s_per_sqrt_s**2 * dt_s
        self.covariance = transition @ self.covariance @ transition.T + noise
        self._drop_heading_error()
        self._since_update_s += dt_s

    def update_accelerometer(self, accel_m_s2: FloatArray) -> bool:
        """Correct tilt and bias. Returns False when the reading is not usable."""
        acceleration = np.asarray(accel_m_s2, dtype=np.float64)
        if acceleration.shape != (3,) or not np.all(np.isfinite(acceleration)):
            raise ValueError("accel_m_s2 must be a finite 3-element vector")
        cfg = self.config
        gravity = cfg.gravity_m_s2
        elapsed, self._since_update_s = self._since_update_s, 0.0
        norm = float(np.linalg.norm(acceleration))
        magnitude_error = abs(norm - gravity) / gravity

        if not self.aligned:
            # Start from the first believable reading rather than from level.
            if magnitude_error > 0.2:
                self.rejected_updates += 1
                self.last_diagnostics = UpdateDiagnostics(norm)
                return False
            self.up = acceleration / norm
            self.aligned = True
            self._drop_heading_error()

        innovation = acceleration - gravity * self.up
        weight = 1.0 - math.exp(-elapsed / cfg.disturbance_filter_s)
        self._disturbance += weight * (innovation - self._disturbance)
        disturbance = float(np.linalg.norm(self._disturbance))
        scale = min(1.0 + cfg.accel_magnitude_inflation * magnitude_error**2, cfg.max_accel_variance_scale)
        # The filter's own uncertainty explains part of the difference.
        unexplained = max(0.0, disturbance - cfg.disturbance_floor_m_s2 - 3.0 * gravity * self.tilt_std_rad)
        scale *= 1.0 + cfg.disturbance_inflation * unexplained**2
        self.last_diagnostics = UpdateDiagnostics(norm, scale, float(np.linalg.norm(innovation)), disturbance, True)

        # d(rotation(-e) @ up)/de = cross(up)
        jacobian = np.zeros((3, 6))
        jacobian[:, :3] = gravity * cross_matrix(self.up)
        variance = cfg.accel_noise_std_m_s2**2 * scale
        innovation_covariance = jacobian @ self.covariance @ jacobian.T + variance * np.eye(3)
        gain = np.linalg.solve(innovation_covariance, jacobian @ self.covariance).T
        correction = gain @ innovation
        up = rotation(-correction[:3]) @ self.up
        self.up = up / np.linalg.norm(up)
        self.bias = self.bias + correction[3:]
        remaining = np.eye(6) - gain @ jacobian
        self.covariance = remaining @ self.covariance @ remaining.T + variance * gain @ gain.T
        self._drop_heading_error()
        self.accepted_updates += 1
        return True

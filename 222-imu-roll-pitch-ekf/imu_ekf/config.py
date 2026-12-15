"""Validated tuning values for the educational six-axis IMU attitude EKF."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class EKFConfig:
    gravity_m_s2: float = 9.80665
    gyro_noise_std_rad_s: float = 0.012
    gyro_bias_random_walk_std_rad_s_per_sqrt_s: float = 0.00015
    accel_noise_std_m_s2: float = 0.12
    accel_magnitude_inflation: float = 180.0
    max_accel_variance_scale: float = 100.0
    initial_angle_std_rad: float = 0.30
    initial_bias_std_rad_s: float = 0.04
    max_pitch_rad: float = math.radians(89.0)
    min_dt_s: float = 1e-5
    max_dt_s: float = 0.10

    def __post_init__(self) -> None:
        positive = {
            "gravity_m_s2": self.gravity_m_s2,
            "gyro_noise_std_rad_s": self.gyro_noise_std_rad_s,
            "gyro_bias_random_walk_std_rad_s_per_sqrt_s": self.gyro_bias_random_walk_std_rad_s_per_sqrt_s,
            "accel_noise_std_m_s2": self.accel_noise_std_m_s2,
            "max_accel_variance_scale": self.max_accel_variance_scale,
            "initial_angle_std_rad": self.initial_angle_std_rad,
            "initial_bias_std_rad_s": self.initial_bias_std_rad_s,
            "max_pitch_rad": self.max_pitch_rad,
            "min_dt_s": self.min_dt_s,
            "max_dt_s": self.max_dt_s,
        }
        for name, value in positive.items():
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")
        if not math.isfinite(self.accel_magnitude_inflation) or self.accel_magnitude_inflation < 0.0:
            raise ValueError("accel_magnitude_inflation must be finite and nonnegative")
        if self.max_dt_s <= self.min_dt_s:
            raise ValueError("max_dt_s must be greater than min_dt_s")
        if self.max_pitch_rad >= math.pi / 2.0:
            raise ValueError("max_pitch_rad must remain below the Euler singularity")

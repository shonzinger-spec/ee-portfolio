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
    # A steady difference between measured and predicted gravity means the
    # device is accelerating, not tilting. Vibration averages out first, a small
    # difference is ignored, and beyond that trust falls with its square. It
    # never reaches zero, so a wrong attitude is always corrected in the end.
    disturbance_filter_s: float = 0.3
    disturbance_floor_m_s2: float = 0.1
    disturbance_inflation: float = 1000.0
    min_dt_s: float = 1e-5
    max_dt_s: float = 0.10

    def __post_init__(self) -> None:
        for name, value in vars(self).items():
            if name in ("accel_magnitude_inflation", "disturbance_inflation"):
                continue
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")
        for name in ("accel_magnitude_inflation", "disturbance_inflation"):
            if not math.isfinite(getattr(self, name)) or getattr(self, name) < 0.0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if self.max_accel_variance_scale < 1.0:
            raise ValueError("max_accel_variance_scale must be at least 1")
        if self.max_dt_s <= self.min_dt_s:
            raise ValueError("max_dt_s must be greater than min_dt_s")

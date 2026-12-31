"""Deterministic six-axis flight-controller IMU simulation and EKF replay."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from .config import EKFConfig
from .filter import RollPitchEKF, gravity_measurement, roll_pitch, rotation, up_direction

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class SimulationConfig:
    sample_rate_hz: float = 100.0
    duration_s: float = 60.0
    seed: int = 20261214
    accel_noise_std_m_s2: float = 0.10
    gyro_noise_std_rad_s: float = 0.008
    vibration_frequency_hz: float = 27.0
    vibration_amplitude_m_s2: tuple[float, float, float] = (0.35, 0.85, 0.65)
    gyro_bias_rad_s: tuple[float, float, float] = (0.014, -0.010, 0.008)
    yaw_rate_rad_s: float = 0.12

    def __post_init__(self) -> None:
        if not math.isfinite(self.sample_rate_hz) or self.sample_rate_hz < 10.0:
            raise ValueError("sample_rate_hz must be finite and at least 10 Hz")
        if not math.isfinite(self.duration_s) or self.duration_s < 5.0:
            raise ValueError("duration_s must be finite and at least 5 seconds")
        if not math.isfinite(self.accel_noise_std_m_s2) or self.accel_noise_std_m_s2 < 0.0:
            raise ValueError("accel_noise_std_m_s2 must be finite and nonnegative")
        if not math.isfinite(self.gyro_noise_std_rad_s) or self.gyro_noise_std_rad_s < 0.0:
            raise ValueError("gyro_noise_std_rad_s must be finite and nonnegative")
        if (not math.isfinite(self.vibration_frequency_hz)
                or self.vibration_frequency_hz <= 0.0
                or self.vibration_frequency_hz >= self.sample_rate_hz / 2.0):
            raise ValueError("vibration_frequency_hz must be finite, positive, and below Nyquist")
        if len(self.vibration_amplitude_m_s2) != 3 or any(
            not math.isfinite(value) or value < 0.0 for value in self.vibration_amplitude_m_s2
        ):
            raise ValueError("vibration_amplitude_m_s2 must contain three finite nonnegative values")
        if len(self.gyro_bias_rad_s) != 3 or any(
            not math.isfinite(value) for value in self.gyro_bias_rad_s
        ):
            raise ValueError("gyro_bias_rad_s must contain three finite values")
        if not math.isfinite(self.yaw_rate_rad_s):
            raise ValueError("yaw_rate_rad_s must be finite")


@dataclass
class SimulationData:
    time_s: FloatArray
    truth_roll_rad: FloatArray
    truth_pitch_rad: FloatArray
    truth_yaw_rad: FloatArray
    gyro_rad_s: FloatArray
    accel_m_s2: FloatArray
    gyro_bias_rad_s: FloatArray


def generate_imu_data(config: SimulationConfig, ekf_config: EKFConfig) -> SimulationData:
    """Generate noisy body-frame gyro and accelerometer samples from known attitude."""
    dt_s = 1.0 / config.sample_rate_hz
    sample_count = int(round(config.duration_s * config.sample_rate_hz))
    time_s = np.arange(sample_count, dtype=np.float64) * dt_s
    roll_rad = 0.34 * np.sin(2.0 * math.pi * 0.11 * time_s) + 0.07 * np.sin(2.0 * math.pi * 0.53 * time_s)
    pitch_rad = 0.23 * np.sin(2.0 * math.pi * 0.073 * time_s + 0.4) + 0.05 * np.cos(2.0 * math.pi * 0.29 * time_s)
    yaw_rad = config.yaw_rate_rad_s * time_s
    roll_rate = (0.34 * 2.0 * math.pi * 0.11 * np.cos(2.0 * math.pi * 0.11 * time_s)
                 + 0.07 * 2.0 * math.pi * 0.53 * np.cos(2.0 * math.pi * 0.53 * time_s))
    pitch_rate = (0.23 * 2.0 * math.pi * 0.073 * np.cos(2.0 * math.pi * 0.073 * time_s + 0.4)
                  - 0.05 * 2.0 * math.pi * 0.29 * np.sin(2.0 * math.pi * 0.29 * time_s))
    sin_roll = np.sin(roll_rad)
    cos_roll = np.cos(roll_rad)
    sin_pitch = np.sin(pitch_rad)
    cos_pitch = np.cos(pitch_rad)
    body_gyro = np.column_stack((
        roll_rate - config.yaw_rate_rad_s * sin_pitch,
        pitch_rate * cos_roll + config.yaw_rate_rad_s * sin_roll * cos_pitch,
        -pitch_rate * sin_roll + config.yaw_rate_rad_s * cos_roll * cos_pitch,
    ))

    acceleration_truth = np.vstack([
        gravity_measurement(float(roll), float(pitch), ekf_config.gravity_m_s2)
        for roll, pitch in zip(roll_rad, pitch_rad, strict=True)
    ])
    random = np.random.default_rng(config.seed)
    bias = np.asarray(config.gyro_bias_rad_s, dtype=np.float64)
    gyro = body_gyro + bias + random.normal(0.0, config.gyro_noise_std_rad_s,
                                            size=body_gyro.shape)
    accel = acceleration_truth + random.normal(0.0, config.accel_noise_std_m_s2,
                                               size=acceleration_truth.shape)
    vibration_phase = 2.0 * math.pi * config.vibration_frequency_hz * time_s
    vibration = np.column_stack((
        config.vibration_amplitude_m_s2[0] * np.sin(vibration_phase),
        config.vibration_amplitude_m_s2[1] * np.cos(vibration_phase + 0.3),
        config.vibration_amplitude_m_s2[2] * np.sin(vibration_phase + 0.7),
    ))
    accel += vibration
    return SimulationData(time_s, roll_rad, pitch_rad, yaw_rad, gyro, accel, bias)


def accelerometer_tilt(accel_m_s2: FloatArray) -> FloatArray:
    """Return noisy accelerometer-only [roll, pitch]; dynamic acceleration is not rejected."""
    accel = np.asarray(accel_m_s2, dtype=np.float64)
    roll = np.arctan2(accel[:, 1], accel[:, 2])
    pitch = np.arctan2(-accel[:, 0], np.sqrt(accel[:, 1] ** 2 + accel[:, 2] ** 2))
    return np.column_stack((roll, pitch))


def gyro_only_attitude(gyro_rad_s: FloatArray, dt_s: float, initial_roll_pitch: FloatArray) -> FloatArray:
    """Integrate body rates from a known start, without any bias correction."""
    up = up_direction(*initial_roll_pitch)
    estimates = np.zeros((gyro_rad_s.shape[0], 2), dtype=np.float64)
    for index, gyro_sample in enumerate(gyro_rad_s):
        if index:
            up = rotation(-gyro_sample * dt_s) @ up
        estimates[index] = roll_pitch(up)
    return estimates


def replay_ekf(data: SimulationData, config: EKFConfig | None = None) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Run the EKF over the generated IMU stream; return angles, biases, and R scales."""
    sample_period_s = float(data.time_s[1] - data.time_s[0])
    ekf = RollPitchEKF(config)
    angles = np.zeros((len(data.time_s), 2), dtype=np.float64)
    biases = np.zeros((len(data.time_s), 3), dtype=np.float64)
    measurement_scales = np.ones(len(data.time_s), dtype=np.float64)
    for index, (gyro_sample, accel_sample) in enumerate(zip(data.gyro_rad_s, data.accel_m_s2, strict=True)):
        if index:
            ekf.predict(gyro_sample, sample_period_s)
        ekf.update_accelerometer(accel_sample)
        angles[index] = ekf.roll_pitch_rad
        biases[index] = ekf.bias
        measurement_scales[index] = ekf.last_diagnostics.measurement_variance_scale
    return angles, biases, measurement_scales


def angle_rmse(estimates_rad: FloatArray, truth_rad: FloatArray, start_index: int = 0) -> float:
    """RMS angle error, taking the short way round at +/-180 degrees."""
    errors = np.asarray(estimates_rad[start_index:], dtype=np.float64) - np.asarray(truth_rad[start_index:], dtype=np.float64)
    errors = (errors + math.pi) % (2.0 * math.pi) - math.pi
    return float(np.sqrt(np.mean(errors * errors)))


MANEUVERS = {
    "steady 0.3 g sideways for 5 s": dict(push_g=(0.0, 0.3, 0.0), push_s=(5.0, 10.0)),
    "steady 0.3 g sideways for 15 s": dict(push_g=(0.0, 0.3, 0.0), push_s=(5.0, 20.0)),
    "steady 0.3 g sideways for 30 s": dict(push_g=(0.0, 0.3, 0.0), push_s=(5.0, 35.0), duration_s=90.0),
    "steady 1 g forward for 5 s": dict(push_g=(1.0, 0.0, 0.0), push_s=(5.0, 10.0)),
    "steady 0.05 g sideways for 5 s": dict(push_g=(0.0, 0.05, 0.0), push_s=(5.0, 10.0)),
    "free fall for 3 s": dict(free_fall_s=(5.0, 8.0)),
    "full loop in pitch": dict(rate_rad_s=(0.0, math.pi / 2, 0.0), rate_s=(5.0, 9.0)),
    "full roll": dict(rate_rad_s=(math.pi, 0.0, 0.0), rate_s=(5.0, 7.0)),
    "starts upside down": dict(start=(math.pi, 0.0)),
}


def run_maneuver(start: tuple[float, float] = (0.1, 0.05), push_g=(0.0, 0.0, 0.0), push_s=(0.0, 0.0), free_fall_s=(0.0, 0.0),
                 rate_rad_s=(0.0, 0.0, 0.0), rate_s=(0.0, 0.0), duration_s: float = 40.0, seed: int = 5,
                 config: EKFConfig | None = None, sim: SimulationConfig | None = None) -> dict[str, FloatArray]:
    """Fly one maneuver and return tilt error and claimed uncertainty in degrees over time."""
    sim = sim or SimulationConfig()
    dt = 1.0 / sim.sample_rate_hz
    rng = np.random.default_rng(seed)
    ekf = RollPitchEKF(config)
    gravity = ekf.config.gravity_m_s2
    up = up_direction(*start)
    count = int(round(duration_s * sim.sample_rate_hz))
    error, claimed, accepted = np.zeros(count), np.zeros(count), np.zeros(count, dtype=bool)
    for k in range(count):
        t = k * dt
        rate = np.asarray(rate_rad_s) if rate_s[0] <= t < rate_s[1] else np.zeros(3)
        if k:
            up = rotation(-rate * dt) @ up
            ekf.predict(rate + np.asarray(sim.gyro_bias_rad_s) + rng.normal(0.0, sim.gyro_noise_std_rad_s, 3), dt)
        force = gravity * up
        if push_s[0] <= t < push_s[1]:
            force = force + gravity * np.asarray(push_g)
        if free_fall_s[0] <= t < free_fall_s[1]:
            force = np.zeros(3)
        phase = 2.0 * math.pi * sim.vibration_frequency_hz * t
        vibration = np.asarray(sim.vibration_amplitude_m_s2) * np.sin(phase + np.array([0.0, 1.9, 0.7]))
        accepted[k] = ekf.update_accelerometer(force + vibration + rng.normal(0.0, sim.accel_noise_std_m_s2, 3))
        error[k] = math.degrees(math.atan2(np.linalg.norm(np.cross(up, ekf.up)), float(up @ ekf.up)))
        claimed[k] = math.degrees(ekf.tilt_std_rad)
    return {"time_s": np.arange(count) * dt, "tilt_error_deg": error, "claimed_std_deg": claimed, "accepted": accepted,
            "bias_error_rad_s": ekf.bias - np.asarray(sim.gyro_bias_rad_s)}


def run_validation(sim_config: SimulationConfig | None = None,
                   ekf_config: EKFConfig | None = None) -> tuple[SimulationData, dict[str, float], FloatArray, FloatArray, FloatArray]:
    sim = sim_config or SimulationConfig()
    filter_config = ekf_config or EKFConfig()
    data = generate_imu_data(sim, filter_config)
    ekf_angles, estimated_biases, measurement_scales = replay_ekf(data, filter_config)
    raw_accel_angles = accelerometer_tilt(data.accel_m_s2)
    dt_s = 1.0 / sim.sample_rate_hz
    gyro_angles = gyro_only_attitude(data.gyro_rad_s, dt_s, (data.truth_roll_rad[0], data.truth_pitch_rad[0]))
    steady_start = int(5.0 * sim.sample_rate_hz)
    ekf_rmse = angle_rmse(ekf_angles[steady_start:],
                          np.column_stack((data.truth_roll_rad, data.truth_pitch_rad))[steady_start:])
    accel_rmse = angle_rmse(raw_accel_angles[steady_start:],
                            np.column_stack((data.truth_roll_rad, data.truth_pitch_rad))[steady_start:])
    gyro_rmse = angle_rmse(gyro_angles[steady_start:],
                           np.column_stack((data.truth_roll_rad, data.truth_pitch_rad))[steady_start:])
    metrics = {
        "duration_s": sim.duration_s,
        "sample_rate_hz": sim.sample_rate_hz,
        "samples": float(len(data.time_s)),
        "ekf_tilt_rmse_deg": math.degrees(ekf_rmse),
        "accelerometer_only_tilt_rmse_deg": math.degrees(accel_rmse),
        "gyro_only_tilt_rmse_deg": math.degrees(gyro_rmse),
        "gyro_bias_x_error_rad_s": float(estimated_biases[-1, 0] - data.gyro_bias_rad_s[0]),
        "gyro_bias_y_error_rad_s": float(estimated_biases[-1, 1] - data.gyro_bias_rad_s[1]),
        "gyro_bias_z_error_rad_s": float(estimated_biases[-1, 2] - data.gyro_bias_rad_s[2]),
        "mean_accel_variance_scale": float(np.mean(measurement_scales)),
        "max_accel_variance_scale": float(np.max(measurement_scales)),
    }
    return data, metrics, ekf_angles, estimated_biases, measurement_scales


def write_validation_outputs(output_dir: Path, sim_config: SimulationConfig | None = None,
                             ekf_config: EKFConfig | None = None) -> dict[str, float]:
    """Run one deterministic validation case and write CSV/JSON/PNG outputs."""
    import json
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    sim = sim_config or SimulationConfig()
    data, metrics, ekf_angles, estimated_biases, scales = run_validation(sim, ekf_config)
    gyro_angles = gyro_only_attitude(data.gyro_rad_s, 1.0 / sim.sample_rate_hz,
                                     (data.truth_roll_rad[0], data.truth_pitch_rad[0]))
    raw_accel = accelerometer_tilt(data.accel_m_s2)
    rows = np.column_stack((data.time_s, data.truth_roll_rad, data.truth_pitch_rad,
                            ekf_angles, gyro_angles, raw_accel, estimated_biases,
                            scales, np.linalg.norm(data.accel_m_s2, axis=1)))
    header = ("time_s,truth_roll_rad,truth_pitch_rad,ekf_roll_rad,ekf_pitch_rad,"
              "gyro_only_roll_rad,gyro_only_pitch_rad,accel_only_roll_rad,accel_only_pitch_rad,"
              "estimated_bias_x_rad_s,estimated_bias_y_rad_s,estimated_bias_z_rad_s,"
              "accel_variance_scale,accel_norm_m_s2")
    np.savetxt(output_dir / "attitude_trace.csv", rows, delimiter=",", header=header, comments="")
    with (output_dir / "validation.json").open("w", encoding="utf-8") as destination:
        json.dump(metrics, destination, indent=2, sort_keys=True)
        destination.write("\n")

    degrees = 180.0 / math.pi
    figure, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True, constrained_layout=True)
    axes[0].plot(data.time_s, data.truth_roll_rad * degrees, label="truth", linewidth=2)
    axes[0].plot(data.time_s, ekf_angles[:, 0] * degrees, label="EKF", linewidth=1)
    axes[0].plot(data.time_s, gyro_angles[:, 0] * degrees, label="gyro only", alpha=0.65)
    axes[0].plot(data.time_s, raw_accel[:, 0] * degrees, label="accelerometer only", alpha=0.5)
    axes[0].set_ylabel("Roll (deg)")
    axes[0].legend(ncol=4, fontsize=8)
    axes[1].plot(data.time_s, data.truth_pitch_rad * degrees, label="truth", linewidth=2)
    axes[1].plot(data.time_s, ekf_angles[:, 1] * degrees, label="EKF", linewidth=1)
    axes[1].plot(data.time_s, gyro_angles[:, 1] * degrees, label="gyro only", alpha=0.65)
    axes[1].plot(data.time_s, raw_accel[:, 1] * degrees, label="accelerometer only", alpha=0.5)
    axes[1].set_xlabel("Time (s)")
    axes[1].set_ylabel("Pitch (deg)")
    axes[1].grid(True, alpha=0.3)
    figure.savefig(output_dir / "attitude_estimate.png", dpi=150)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    axis.plot(data.time_s, scales, color="tab:purple")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Accelerometer variance scale")
    axis.set_title("Adaptive accelerometer trust under vibration")
    axis.grid(True, alpha=0.3)
    figure.savefig(output_dir / "measurement_weight.png", dpi=150)
    plt.close(figure)
    return metrics

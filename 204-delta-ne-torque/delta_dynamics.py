#!/usr/bin/env python3
"""Synthetic delta robot inverse-kinematics and Newton-Euler torque study."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class DeltaConfig:
    base_radius_m: float = 0.18
    platform_radius_m: float = 0.04
    upper_arm_length_m: float = 0.25
    lower_rod_length_m: float = 0.50
    upper_arm_mass_kg: float = 0.45
    moving_platform_mass_kg: float = 0.80
    upper_arm_joint_limits_rad: tuple[float, float] = (-0.15, 1.45)
    max_motor_torque_nm: float = 8.0
    initial_position_m: tuple[float, float, float] = (0.0, 0.0, -0.40)
    final_position_m: tuple[float, float, float] = (0.04, 0.025, -0.43)
    path_lateral_bow_m: float = 0.012
    samples: int = 401
    gravity_tilt_degrees: float = 20.0
    singularity_condition_limit: float = 300.0

    def validate(self) -> None:
        lengths = (self.base_radius_m, self.platform_radius_m,
                   self.upper_arm_length_m, self.lower_rod_length_m)
        if any(length <= 0.0 for length in lengths):
            raise ValueError("robot geometry lengths must be positive")
        if self.upper_arm_mass_kg <= 0.0 or self.moving_platform_mass_kg <= 0.0:
            raise ValueError("moving masses must be positive")
        low, high = self.upper_arm_joint_limits_rad
        if low >= high or self.max_motor_torque_nm <= 0.0:
            raise ValueError("invalid joint range or motor torque limit")
        if self.samples < 21 or self.singularity_condition_limit <= 1.0:
            raise ValueError("need at least 21 samples and a meaningful condition limit")


def inverse_kinematics(position_m: np.ndarray, config: DeltaConfig) -> np.ndarray:
    """Solve each radial-plane elbow/rod sphere intersection for joint angle."""
    position = np.asarray(position_m, dtype=float)
    if position.shape != (3,) or not np.all(np.isfinite(position)):
        raise ValueError("position must be a finite XYZ vector")
    angles = np.empty(3, dtype=float)
    for leg in range(3):
        azimuth = 2.0 * np.pi * leg / 3.0
        radial = np.array([np.cos(azimuth), np.sin(azimuth), 0.0])
        tangent = np.array([-np.sin(azimuth), np.cos(azimuth), 0.0])
        base = config.base_radius_m * radial
        platform_joint = position + config.platform_radius_m * radial
        offset = platform_joint - base
        pr = float(np.dot(offset, radial))
        pt = float(np.dot(offset, tangent))
        pz = float(offset[2])
        reach_radius = float(np.hypot(pr, pz))
        if reach_radius <= 1.0e-12:
            raise ValueError("singular delta leg geometry")
        cosine_argument = (
            config.upper_arm_length_m**2 + pr**2 + pt**2 + pz**2
            - config.lower_rod_length_m**2
        ) / (2.0 * config.upper_arm_length_m * reach_radius)
        if abs(cosine_argument) > 1.0 + 1.0e-10:
            raise ValueError("requested platform point is outside delta robot workspace")
        cosine_argument = float(np.clip(cosine_argument, -1.0, 1.0))
        phase = np.arctan2(-pz, pr)
        angle = phase - np.arccos(cosine_argument)
        low, high = config.upper_arm_joint_limits_rad
        if not low <= angle <= high:
            raise ValueError(f"leg {leg} angle {angle:.6f} rad violates joint limits")
        angles[leg] = angle
    return angles


def platform_trajectory(time_s: np.ndarray, duration_s: float,
                        config: DeltaConfig) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Smooth rest-to-rest pick motion with a lateral bow through the path."""
    times = np.asarray(time_s, dtype=float)
    if duration_s <= 0.0 or np.any(times < 0.0) or np.any(times > duration_s + 1e-9):
        raise ValueError("time samples must fit inside a positive path duration")
    u = np.clip(times / duration_s, 0.0, 1.0)
    s = 10*u**3 - 15*u**4 + 6*u**5
    ds = (30*u**2 - 60*u**3 + 30*u**4) / duration_s
    dds = (60*u - 180*u**2 + 120*u**3) / duration_s**2
    start = np.asarray(config.initial_position_m)
    finish = np.asarray(config.final_position_m)
    position = start[None, :] + s[:, None] * (finish - start)[None, :]
    velocity = ds[:, None] * (finish - start)[None, :]
    acceleration = dds[:, None] * (finish - start)[None, :]
    s_u = 30*u**2 - 60*u**3 + 30*u**4
    s_uu = 60*u - 180*u**2 + 120*u**3
    h = s * (1.0 - s)
    h_u = s_u * (1.0 - 2.0*s)
    h_uu = s_uu * (1.0 - 2.0*s) - 2.0*s_u**2
    wave = 2.0 * np.pi
    bow_shape = np.sin(wave*u) * h
    bow_first = (wave*np.cos(wave*u)*h + np.sin(wave*u)*h_u) / duration_s
    bow_second = (
        -wave**2*np.sin(wave*u)*h
        + 2.0*wave*np.cos(wave*u)*h_u
        + np.sin(wave*u)*h_uu
    ) / duration_s**2
    position[:, 1] += config.path_lateral_bow_m * bow_shape
    velocity[:, 1] += config.path_lateral_bow_m * bow_first
    acceleration[:, 1] += config.path_lateral_bow_m * bow_second
    return position, velocity, acceleration


def joint_jacobian(position_m: np.ndarray, config: DeltaConfig,
                   step_m: float = 1.0e-6) -> np.ndarray:
    """Central-difference inverse-kinematic Jacobian dq/dXYZ for validation."""
    jacobian = np.empty((3, 3), dtype=float)
    for axis in range(3):
        delta = np.zeros(3, dtype=float)
        delta[axis] = step_m
        jacobian[:, axis] = (
            inverse_kinematics(position_m + delta, config)
            - inverse_kinematics(position_m - delta, config)
        ) / (2.0 * step_m)
    return jacobian


def platform_reaction_forces(
    acceleration_m_s2: np.ndarray,
    payload_mass_kg: float,
    gravity_world_m_s2: np.ndarray,
    joint_angles_rad: np.ndarray,
    position_m: np.ndarray,
    config: DeltaConfig,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Newton force balance: solve axial lower-rod forces on the moving platform."""
    columns = np.empty((3, 3), dtype=float)
    for leg in range(3):
        azimuth = 2.0 * np.pi * leg / 3.0
        radial = np.array([np.cos(azimuth), np.sin(azimuth), 0.0])
        base = config.base_radius_m * radial
        elbow = base + config.upper_arm_length_m * (
            np.cos(joint_angles_rad[leg]) * radial
            - np.sin(joint_angles_rad[leg]) * np.array([0.0, 0.0, 1.0])
        )
        platform_joint = position_m + config.platform_radius_m * radial
        rod_vector = platform_joint - elbow
        rod_length = float(np.linalg.norm(rod_vector))
        if abs(rod_length - config.lower_rod_length_m) > 1.0e-8:
            raise RuntimeError("inverse-kinematic rod closure residual exceeded tolerance")
        columns[:, leg] = rod_vector / rod_length
    condition = float(np.linalg.cond(columns))
    if not np.isfinite(condition) or condition > config.singularity_condition_limit:
        raise ValueError(f"platform force matrix is ill-conditioned ({condition:.2f})")
    platform_mass = config.moving_platform_mass_kg + payload_mass_kg
    required_force = platform_mass * (acceleration_m_s2 - gravity_world_m_s2)
    axial_forces = np.linalg.solve(columns, -required_force)
    residual = float(np.linalg.norm(columns @ axial_forces + required_force))
    return axial_forces, columns, residual


def actuator_torque_profile(
    time_s: np.ndarray,
    duration_s: float,
    payload_mass_kg: float,
    gravity_world_m_s2: np.ndarray,
    config: DeltaConfig,
) -> dict[str, np.ndarray | float]:
    """Evaluate branch force recursion and rigid upper-arm Newton-Euler torques."""
    times = np.asarray(time_s, dtype=float)
    positions, velocities, accelerations = platform_trajectory(times, duration_s, config)
    angles = np.vstack([inverse_kinematics(position, config) for position in positions])
    joint_velocity = np.gradient(angles, times, axis=0, edge_order=2)
    joint_acceleration = np.gradient(joint_velocity, times, axis=0, edge_order=2)
    torques = np.zeros_like(angles)
    axial_history = np.zeros_like(angles)
    force_residuals = np.zeros(times.size)
    conditions = np.zeros(times.size)
    gravity = np.asarray(gravity_world_m_s2, dtype=float)

    for index, (position, acceleration, joint_angles) in enumerate(
        zip(positions, accelerations, angles)
    ):
        axial, rod_directions, residual = platform_reaction_forces(
            acceleration, payload_mass_kg, gravity, joint_angles, position, config
        )
        force_residuals[index] = residual
        axial_history[index] = axial
        for leg in range(3):
            azimuth = 2.0 * np.pi * leg / 3.0
            radial = np.array([np.cos(azimuth), np.sin(azimuth), 0.0])
            tangent = np.array([-np.sin(azimuth), np.cos(azimuth), 0.0])
            base = config.base_radius_m * radial
            arm_vector = config.upper_arm_length_m * (
                np.cos(joint_angles[leg]) * radial
                - np.sin(joint_angles[leg]) * np.array([0.0, 0.0, 1.0])
            )
            center_of_mass = 0.5 * arm_vector
            platform_joint = position + config.platform_radius_m * radial
            elbow = base + arm_vector
            lower_rod_direction = (platform_joint - elbow) / config.lower_rod_length_m
            force_on_arm = -axial[leg] * lower_rod_direction
            rod_moment = float(np.dot(np.cross(arm_vector, force_on_arm), tangent))
            gravity_moment = float(np.dot(
                np.cross(center_of_mass, config.upper_arm_mass_kg * gravity), tangent
            ))
            arm_inertia = config.upper_arm_mass_kg * config.upper_arm_length_m**2 / 3.0
            # N-E moment balance about motor axis: motor + rod + gravity = I*qdd.
            torques[index, leg] = (
                arm_inertia * joint_acceleration[index, leg]
                - rod_moment - gravity_moment
            )
        conditions[index] = np.linalg.cond(rod_directions)

    return {
        "time_s": times,
        "position_m": positions,
        "velocity_m_s": velocities,
        "acceleration_m_s2": accelerations,
        "joint_angle_rad": angles,
        "joint_velocity_rad_s": joint_velocity,
        "joint_acceleration_rad_s2": joint_acceleration,
        "axial_rod_force_n": axial_history,
        "actuator_torque_nm": torques,
        "force_residual_n": force_residuals,
        "condition_number": conditions,
        "max_abs_torque_nm": float(np.max(np.abs(torques))),
        "max_force_residual_n": float(np.max(force_residuals)),
        "max_condition_number": float(np.max(conditions)),
    }


def optimize_motion_duration(
    payload_mass_kg: float,
    gravity_world_m_s2: np.ndarray,
    config: DeltaConfig,
    *,
    robustness_gravity_vectors: tuple[np.ndarray, ...] = (),
    min_duration_s: float = 0.18,
    max_duration_s: float = 1.50,
    iterations: int = 18,
) -> tuple[float, dict[str, np.ndarray | float]]:
    """Find the shortest duration meeting the configured synthetic torque limit."""
    def evaluate(duration: float) -> tuple[dict[str, np.ndarray | float], float]:
        times = np.linspace(0.0, duration, config.samples)
        vectors = (gravity_world_m_s2, *robustness_gravity_vectors)
        profiles = [actuator_torque_profile(times, duration, payload_mass_kg,
                                            gravity, config) for gravity in vectors]
        worst_torque = max(float(profile["max_abs_torque_nm"]) for profile in profiles)
        return profiles[0], worst_torque

    fast, fast_worst = evaluate(min_duration_s)
    slow, slow_worst = evaluate(max_duration_s)
    if slow_worst > config.max_motor_torque_nm:
        raise ValueError("no feasible duration found before max_duration_s")
    if fast_worst <= config.max_motor_torque_nm:
        return min_duration_s, fast
    low, high = min_duration_s, max_duration_s
    best = slow
    for _ in range(iterations):
        middle = 0.5 * (low + high)
        candidate, candidate_worst = evaluate(middle)
        if candidate_worst <= config.max_motor_torque_nm:
            high = middle
            best = candidate
        else:
            low = middle
    return high, best


def gravity_vector(tilt_degrees: float) -> np.ndarray:
    """Rotate gravity about the world Y axis to model a tilted machine base."""
    angle = np.deg2rad(tilt_degrees)
    return np.array([9.81 * np.sin(angle), 0.0, -9.81 * np.cos(angle)])


def run_study(output_dir: Path) -> dict[str, object]:
    config = DeltaConfig()
    config.validate()
    output_dir.mkdir(parents=True, exist_ok=True)
    payload_masses = (0.5, 1.5, 3.0)
    gravity_cases = ((0.0, "level gravity"),
                     (config.gravity_tilt_degrees, "tilted gravity"))
    profiles: dict[str, dict[str, np.ndarray | float]] = {}
    rows: list[dict[str, float | str | bool]] = []

    for payload_mass in payload_masses:
        duration, profile = optimize_motion_duration(
            payload_mass,
            gravity_vector(0.0),
            config,
            robustness_gravity_vectors=(gravity_vector(config.gravity_tilt_degrees),),
        )
        for tilt, gravity_name in gravity_cases:
            key = f"payload_{payload_mass:.1f}kg_{gravity_name.replace(' ', '_')}"
            if tilt == 0.0:
                current_profile = profile
            else:
                times = np.linspace(0.0, duration, config.samples)
                current_profile = actuator_torque_profile(
                    times, duration, payload_mass, gravity_vector(tilt), config
                )
            profiles[key] = current_profile
            rows.append({
                "scenario": key,
                "payload_mass_kg": payload_mass,
                "gravity_tilt_degrees": tilt,
                "optimized_move_duration_s": duration,
                "peak_abs_joint_torque_nm": float(current_profile["max_abs_torque_nm"]),
                "max_force_balance_residual_n": float(current_profile["max_force_residual_n"]),
                "max_force_matrix_condition_number": float(current_profile["max_condition_number"]),
                "all_values_finite": bool(all(np.all(np.isfinite(value)) for value in
                                               current_profile.values() if isinstance(value, np.ndarray))),
                "torque_limit_met": float(current_profile["max_abs_torque_nm"])
                <= config.max_motor_torque_nm + 1e-8,
            })

    figure, axes = plt.subplots(2, 1, figsize=(10, 8), constrained_layout=True)
    for key, profile in profiles.items():
        torque = profile["actuator_torque_nm"]
        axes[0].plot(profile["time_s"], torque[:, 0], label=key)
    axes[0].set(xlabel="Time (s)", ylabel="Joint 1 feed-forward torque (N·m)",
                title="Delta robot Newton-Euler torque profiles")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=7, ncol=2)
    masses = [row["payload_mass_kg"] for row in rows]
    peaks = [row["peak_abs_joint_torque_nm"] for row in rows]
    colors = ["tab:blue" if row["gravity_tilt_degrees"] == 0 else "tab:orange" for row in rows]
    axes[1].scatter(masses, peaks, c=colors)
    axes[1].set(xlabel="Payload mass (kg)", ylabel="Peak absolute joint torque (N·m)",
                title="Payload and gravity-orientation sensitivity")
    axes[1].grid(True, alpha=0.3)
    figure.savefig(output_dir / "delta_torque_results.png", dpi=160)
    plt.close(figure)

    with (output_dir / "delta_torque_profiles.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["scenario", "time_s", "x_m", "y_m", "z_m",
                         "q1_rad", "q2_rad", "q3_rad", "tau1_nm", "tau2_nm", "tau3_nm",
                         "leg1_axial_n", "leg2_axial_n", "leg3_axial_n", "force_residual_n"])
        for key, profile in profiles.items():
            for index in range(len(profile["time_s"])):
                writer.writerow([
                    key, float(profile["time_s"][index]), *map(float, profile["position_m"][index]),
                    *map(float, profile["joint_angle_rad"][index]),
                    *map(float, profile["actuator_torque_nm"][index]),
                    *map(float, profile["axial_rod_force_n"][index]),
                    float(profile["force_residual_n"][index]),
                ])

    report: dict[str, object] = {
        "title": "Synthetic delta robot inverse dynamics and torque optimization",
        "scope_note": "Three-leg reduced Newton-Euler model; lower rods are massless; no machine hardware is validated.",
        "configuration": asdict(config),
        "equations": [
            "F_platform = (m_platform + m_payload) * (a_platform - g)",
            "U * lambda = -F_platform; columns of U are unit lower-rod directions",
            "tau_motor + tau_rod + tau_gravity = I_upper_arm * qdd",
        ],
        "optimization": {
            "objective": "minimum rest-to-rest motion duration satisfying the synthetic peak torque limit",
            "motor_torque_limit_nm": config.max_motor_torque_nm,
            "payload_masses_kg": payload_masses,
            "gravity_cases_degrees": [item[0] for item in gravity_cases],
        },
        "scenarios": rows,
        "validation": {
            "all_force_balance_residuals_below_1e-8_n": all(
                row["max_force_balance_residual_n"] < 1e-8 for row in rows
            ),
            "all_torque_limits_met": all(row["torque_limit_met"] for row in rows),
            "all_outputs_finite": all(row["all_values_finite"] for row in rows),
        },
    }
    (output_dir / "delta_torque_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    arguments = parser.parse_args()
    report = run_study(arguments.output_dir)
    for row in report["scenarios"]:
        print(f"{row['scenario']}: duration={row['optimized_move_duration_s']:.4f} s, "
              f"peak torque={row['peak_abs_joint_torque_nm']:.3f} N·m, "
              f"force residual={row['max_force_balance_residual_n']:.2e} N")
    print("Validation:", json.dumps(report["validation"], sort_keys=True))
    print(f"Artifacts: {arguments.output_dir / 'delta_torque_report.json'}, "
          f"{arguments.output_dir / 'delta_torque_profiles.csv'}, "
          f"{arguments.output_dir / 'delta_torque_results.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

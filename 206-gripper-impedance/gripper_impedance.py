#!/usr/bin/env python3
"""Synthetic force-limited gripper/tissue impedance-control simulation."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class ContactConfig:
    sample_period_s: float = 0.0005
    duration_s: float = 3.0
    jaw_mass_kg: float = 0.035
    actuator_velocity_time_constant_s: float = 0.004
    tissue_damping_n_s_m: float = 4.0
    tissue_contact_position_m: float = 0.004
    commanded_position_m: float = 0.012
    desired_force_n: float = 3.0
    force_limit_n: float = 5.0
    force_guard_trip_fraction: float = 0.88
    force_guard_release_fraction: float = 0.72
    force_sensor_time_constant_s: float = 0.002
    force_admittance_m_s_n: float = 0.0020
    maximum_velocity_m_s: float = 0.010
    guard_retract_velocity_m_s: float = 0.006
    stiffness_ramp_start_s: float = 0.8
    stiffness_ramp_end_s: float = 1.3
    high_frequency_cutoff_hz: float = 20.0

    def validate(self) -> None:
        positive = (self.sample_period_s, self.duration_s, self.jaw_mass_kg,
                    self.actuator_velocity_time_constant_s, self.force_limit_n,
                    self.force_sensor_time_constant_s, self.maximum_velocity_m_s)
        if any(value <= 0.0 for value in positive):
            raise ValueError("time constants, mass, force limit and velocity limit must be positive")
        if not 0.0 < self.desired_force_n < self.force_limit_n:
            raise ValueError("desired force must be positive and below the hard force limit")
        if not 0.0 < self.force_guard_release_fraction < self.force_guard_trip_fraction < 1.0:
            raise ValueError("force guard hysteresis fractions must be ordered inside (0, 1)")
        if not self.stiffness_ramp_start_s < self.stiffness_ramp_end_s < self.duration_s:
            raise ValueError("stiffness change must finish before the simulation ends")


@dataclass(frozen=True)
class TissueScenario:
    initial_stiffness_n_m: float
    final_stiffness_n_m: float
    label: str


def stiffness_profile(time_s: float | np.ndarray, scenario: TissueScenario,
                      config: ContactConfig) -> float | np.ndarray:
    """Smooth cubic stiffness change avoids a nonphysical force impulse."""
    time_values = np.asarray(time_s, dtype=float)
    u = np.clip(
        (time_values - config.stiffness_ramp_start_s)
        / (config.stiffness_ramp_end_s - config.stiffness_ramp_start_s),
        0.0, 1.0,
    )
    blend = u * u * (3.0 - 2.0 * u)
    value = scenario.initial_stiffness_n_m + blend * (
        scenario.final_stiffness_n_m - scenario.initial_stiffness_n_m
    )
    if np.ndim(time_s) == 0:
        return float(value)
    return value


def contact_force_n(position_m: float, velocity_m_s: float, stiffness_n_m: float,
                    config: ContactConfig) -> float:
    """Unilateral Kelvin-Voigt contact; tissue cannot pull the jaw inward."""
    penetration = max(0.0, position_m - config.tissue_contact_position_m)
    if penetration == 0.0:
        return 0.0
    return max(0.0, stiffness_n_m * penetration
               + config.tissue_damping_n_s_m * max(velocity_m_s, 0.0))


def simulate(config: ContactConfig, scenario: TissueScenario) -> tuple[dict[str, float | str | bool], dict[str, np.ndarray]]:
    config.validate()
    if scenario.initial_stiffness_n_m <= 0.0 or scenario.final_stiffness_n_m <= 0.0:
        raise ValueError("tissue stiffness must be positive")
    dt = config.sample_period_s
    count = int(round(config.duration_s / dt)) + 1
    times = np.arange(count) * dt
    data = {key: np.zeros(count, dtype=float) for key in (
        "time_s", "jaw_position_m", "jaw_velocity_m_s", "commanded_position_m",
        "tissue_stiffness_n_m", "true_contact_force_n", "measured_force_n",
        "desired_velocity_m_s", "guard_active",
    )}
    position_m = 0.0
    velocity_m_s = 0.0
    measured_force_n = 0.0
    guard_active = False
    peak_force = 0.0
    force_limit_violations = 0
    force_target_crossings = 0
    previous_error = config.desired_force_n

    for index, time_s in enumerate(times):
        stiffness = float(stiffness_profile(time_s, scenario, config))
        true_force = contact_force_n(position_m, velocity_m_s, stiffness, config)
        measured_force_n += dt / config.force_sensor_time_constant_s * (
            true_force - measured_force_n
        )

        if measured_force_n >= config.force_guard_trip_fraction * config.force_limit_n:
            guard_active = True
        elif measured_force_n <= config.force_guard_release_fraction * config.force_limit_n:
            guard_active = False

        if guard_active:
            desired_velocity = -config.guard_retract_velocity_m_s
        else:
            desired_velocity = config.force_admittance_m_s_n * (
                config.desired_force_n - measured_force_n
            )
            desired_velocity = float(np.clip(
                desired_velocity, -config.maximum_velocity_m_s, config.maximum_velocity_m_s
            ))
        if position_m >= config.commanded_position_m and desired_velocity > 0.0:
            desired_velocity = 0.0

        acceleration_m_s2 = (
            desired_velocity - velocity_m_s
        ) / config.actuator_velocity_time_constant_s
        # The actuator velocity state makes a finite-mass, damped jaw response.
        velocity_m_s += dt * acceleration_m_s2
        position_m += dt * velocity_m_s
        next_force = contact_force_n(
            position_m, velocity_m_s,
            float(stiffness_profile(time_s + dt, scenario, config)), config,
        )
        peak_force = max(peak_force, next_force)
        force_limit_violations += int(next_force > config.force_limit_n)
        force_error = measured_force_n - config.desired_force_n
        if force_error * previous_error < 0.0:
            force_target_crossings += 1
        previous_error = force_error

        data["time_s"][index] = time_s
        data["jaw_position_m"][index] = position_m
        data["jaw_velocity_m_s"][index] = velocity_m_s
        data["commanded_position_m"][index] = config.commanded_position_m
        data["tissue_stiffness_n_m"][index] = stiffness
        data["true_contact_force_n"][index] = next_force
        data["measured_force_n"][index] = measured_force_n
        data["desired_velocity_m_s"][index] = desired_velocity
        data["guard_active"][index] = float(guard_active)

    tail = times >= max(config.stiffness_ramp_end_s + 0.25, config.duration_s * 0.75)
    tail_force = data["true_contact_force_n"][tail]
    tail_force_rms = float(np.sqrt(np.mean((tail_force - config.desired_force_n) ** 2)))
    centered_force = tail_force - float(np.mean(tail_force))
    spectrum = np.fft.rfft(centered_force) / centered_force.size
    frequencies = np.fft.rfftfreq(centered_force.size, d=dt)
    weights = np.full(spectrum.size, 2.0)
    weights[0] = 1.0
    if centered_force.size % 2 == 0:
        weights[-1] = 1.0
    high_frequency_mask = frequencies >= config.high_frequency_cutoff_hz
    high_frequency_rms = float(np.sqrt(np.sum(
        weights[high_frequency_mask] * np.abs(spectrum[high_frequency_mask])**2
    )))
    summary: dict[str, float | str | bool] = {
        "scenario": scenario.label,
        "initial_stiffness_n_m": scenario.initial_stiffness_n_m,
        "final_stiffness_n_m": scenario.final_stiffness_n_m,
        "peak_true_force_n": peak_force,
        "tail_force_rms_error_n": tail_force_rms,
        "tail_high_frequency_force_rms_n": high_frequency_rms,
        "peak_abs_velocity_m_s": float(np.max(np.abs(data["jaw_velocity_m_s"]))),
        "final_position_m": float(position_m),
        "force_limit_violation_samples": int(force_limit_violations),
        "force_guard_active_samples": int(np.count_nonzero(data["guard_active"])),
        "force_target_crossings": int(force_target_crossings),
        "force_limit_respected": force_limit_violations == 0,
        "all_states_finite": bool(all(np.all(np.isfinite(values)) for values in data.values())),
    }
    return summary, data


def run_study(output_dir: Path) -> dict[str, object]:
    config = ContactConfig()
    scenarios = (
        TissueScenario(250.0, 600.0, "soft to medium tissue"),
        TissueScenario(700.0, 1800.0, "medium to firm tissue"),
        TissueScenario(1200.0, 4200.0, "firm to stiffer tissue"),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries: list[dict[str, float | str | bool]] = []
    traces: dict[str, dict[str, np.ndarray]] = {}
    for scenario in scenarios:
        summary, data = simulate(config, scenario)
        summaries.append(summary)
        traces[scenario.label] = data

    figure, axes = plt.subplots(2, 1, figsize=(10, 8), constrained_layout=True)
    for label, data in traces.items():
        axes[0].plot(data["time_s"], data["true_contact_force_n"], label=label)
        axes[1].plot(data["time_s"], data["jaw_position_m"] * 1000.0, label=label)
    axes[0].axhline(config.desired_force_n, color="black", linestyle="--", label="desired force")
    axes[0].axhline(config.force_limit_n, color="red", linestyle=":", label="force limit")
    axes[0].set(xlabel="Time (s)", ylabel="Contact force (N)", title="Synthetic tissue force response")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)
    axes[1].axhline(config.tissue_contact_position_m * 1000.0, color="black", linestyle="--",
                    label="initial contact position")
    axes[1].set(xlabel="Time (s)", ylabel="Jaw position (mm)", title="Gripper jaw motion")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(fontsize=8)
    figure.savefig(output_dir / "gripper_impedance_results.png", dpi=160)
    plt.close(figure)

    report: dict[str, object] = {
        "title": "Synthetic surgical-gripper impedance and force-control simulation",
        "scope_note": "Educational non-clinical contact model; no device or tissue data are validated.",
        "configuration": asdict(config),
        "controller": {
            "type": "force-admittance velocity command with position bound and hysteretic force guard",
            "force_reference_n": config.desired_force_n,
            "force_limit_n": config.force_limit_n,
            "force_guard_trip_n": config.force_guard_trip_fraction * config.force_limit_n,
            "force_guard_release_n": config.force_guard_release_fraction * config.force_limit_n,
        },
        "scenarios": summaries,
        "validation": {
            "all_force_limits_respected": all(row["force_limit_respected"] for row in summaries),
            "all_states_finite": all(row["all_states_finite"] for row in summaries),
            "no_high_frequency_hunting": all(
                row["tail_high_frequency_force_rms_n"] < 0.25 for row in summaries
            ),
        },
    }
    (output_dir / "gripper_impedance_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    arguments = parser.parse_args()
    report = run_study(arguments.output_dir)
    for row in report["scenarios"]:
        print(f"{row['scenario']}: peak force={row['peak_true_force_n']:.3f} N, "
              f"tail RMS error={row['tail_force_rms_error_n']:.3f} N, "
              f"high-frequency residual={row['tail_high_frequency_force_rms_n']:.4f} N, "
              f"guard trips={row['force_limit_violation_samples']}")
    print("Validation:", json.dumps(report["validation"], sort_keys=True))
    print(f"Artifacts: {arguments.output_dir / 'gripper_impedance_report.json'}, "
          f"{arguments.output_dir / 'gripper_impedance_results.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

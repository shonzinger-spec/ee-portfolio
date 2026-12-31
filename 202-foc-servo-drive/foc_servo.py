#!/usr/bin/env python3
"""Synthetic PMSM position servo with d-q FOC and cogging feed-forward."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass(frozen=True)
class DriveConfig:
    pole_pairs: int = 4
    phase_resistance_ohm: float = 0.40
    inductance_d_h: float = 0.0012
    inductance_q_h: float = 0.0012
    flux_linkage_wb: float = 0.040
    bus_voltage_v: float = 48.0
    max_current_a: float = 20.0
    max_voltage_v: float = 48.0 / np.sqrt(3.0)
    viscous_damping_nm_per_rad_s: float = 0.003
    position_kp_nm_per_rad: float = 8.0
    position_kd_nm_s_per_rad: float = 0.25
    position_ki_nm_per_rad_s: float = 200.0
    current_bandwidth_rad_s: float = 500.0
    current_anti_windup_gain: float = 1000.0
    sample_period_s: float = 1.0e-4
    position_loop_divider: int = 10
    screw_pitch_m_per_rev: float = 0.005
    move_start_s: float = 0.05
    move_end_s: float = 1.05
    simulation_end_s: float = 1.40
    target_position_rad: float = 2.0 * np.pi  # one full turn
    cogging_orders: tuple[int, ...] = (24, 48)
    cogging_amplitudes_nm: tuple[float, ...] = (0.035, 0.012)
    cogging_phases_rad: tuple[float, ...] = (0.2, -0.4)
    lookup_bins: int = 256
    # The stored table is never a perfect copy of the real disturbance.
    table_angle_error_deg: float = 1.0
    table_gain_error: float = 0.05

    def validate(self) -> None:
        for name, value in vars(self).items():
            if not np.all(np.isfinite(value)):
                raise ValueError(f"{name} must be finite")
        if min(self.position_kp_nm_per_rad, self.position_kd_nm_s_per_rad, self.position_ki_nm_per_rad_s,
               self.viscous_damping_nm_per_rad_s, self.current_anti_windup_gain) < 0.0:
            raise ValueError("gains and damping must be nonnegative")
        if self.current_bandwidth_rad_s * self.sample_period_s > 0.5:
            raise ValueError("current bandwidth is too high for the sample period")
        if self.pole_pairs <= 0 or self.sample_period_s <= 0.0:
            raise ValueError("pole pairs and sample period must be positive")
        if self.phase_resistance_ohm <= 0.0 or self.inductance_d_h <= 0.0 or self.inductance_q_h <= 0.0:
            raise ValueError("motor resistance and inductances must be positive")
        if self.bus_voltage_v <= 0.0 or self.max_current_a <= 0.0:
            raise ValueError("bus voltage and current limit must be positive")
        if not (0.0 < self.max_voltage_v <= self.bus_voltage_v):
            raise ValueError("voltage limit must be positive and no greater than the DC bus")
        if self.current_bandwidth_rad_s <= 0.0 or self.screw_pitch_m_per_rev <= 0.0:
            raise ValueError("current bandwidth and screw pitch must be positive")
        if self.position_loop_divider < 1 or self.lookup_bins < 8:
            raise ValueError("position divider must be positive and lookup table needs at least 8 bins")
        if not (len(self.cogging_orders) == len(self.cogging_amplitudes_nm)
                == len(self.cogging_phases_rad)):
            raise ValueError("cogging harmonic arrays must have equal lengths")
        if not (0.0 <= self.move_start_s < self.move_end_s < self.simulation_end_s):
            raise ValueError("move times must be ordered inside the simulation window")


@dataclass(frozen=True)
class Scenario:
    inertia_kg_m2: float
    compensation_enabled: bool
    label: str
    load_torque_nm: float = 0.0


def cogging_torque(theta_rad: float | np.ndarray, config: DriveConfig) -> float | np.ndarray:
    """Synthetic periodic load torque from the configured spatial harmonics."""
    theta = np.asarray(theta_rad, dtype=float)
    torque = np.zeros_like(theta)
    for order, amplitude, phase in zip(
        config.cogging_orders, config.cogging_amplitudes_nm, config.cogging_phases_rad
    ):
        torque += amplitude * np.sin(order * theta + phase)
    if np.ndim(theta_rad) == 0:
        return float(torque)
    return torque


def make_cogging_lookup(config: DriveConfig) -> np.ndarray:
    """Build one 2π-periodic table, with the configured angle and size errors."""
    angles = 2.0 * np.pi * np.arange(config.lookup_bins) / config.lookup_bins
    angles = angles + np.radians(config.table_angle_error_deg)
    return (1.0 + config.table_gain_error) * np.asarray(cogging_torque(angles, config), dtype=float)


def lookup_periodic(table: np.ndarray, theta_rad: float) -> float:
    """Linearly interpolate a periodic table, including the wrap interval."""
    if table.ndim != 1 or table.size < 2 or not np.all(np.isfinite(table)):
        raise ValueError("lookup table must be a finite one-dimensional array of length >= 2")
    phase = (theta_rad % (2.0 * np.pi)) * table.size / (2.0 * np.pi)
    lower = int(np.floor(phase)) % table.size
    fraction = phase - np.floor(phase)
    upper = (lower + 1) % table.size
    return float((1.0 - fraction) * table[lower] + fraction * table[upper])


def trajectory(time_s: float, config: DriveConfig) -> tuple[float, float, float]:
    """Quintic rest-to-rest position command with continuous velocity/acceleration."""
    if time_s <= config.move_start_s:
        return 0.0, 0.0, 0.0
    if time_s >= config.move_end_s:
        return config.target_position_rad, 0.0, 0.0
    duration = config.move_end_s - config.move_start_s
    u = (time_s - config.move_start_s) / duration
    scale = config.target_position_rad
    position = scale * (10.0*u**3 - 15.0*u**4 + 6.0*u**5)
    velocity = scale * (30.0*u**2 - 60.0*u**3 + 30.0*u**4) / duration
    acceleration = scale * (60.0*u - 180.0*u**2 + 120.0*u**3) / (duration**2)
    return position, velocity, acceleration


def pmsm_current_derivatives(
    id_a: float,
    iq_a: float,
    vd_v: float,
    vq_v: float,
    electrical_speed_rad_s: float,
    config: DriveConfig,
) -> tuple[float, float]:
    """Surface/interior PMSM d-q voltage equations in rotor coordinates."""
    did_dt = (
        vd_v - config.phase_resistance_ohm * id_a
        + electrical_speed_rad_s * config.inductance_q_h * iq_a
    ) / config.inductance_d_h
    diq_dt = (
        vq_v - config.phase_resistance_ohm * iq_a
        - electrical_speed_rad_s * (config.inductance_d_h * id_a + config.flux_linkage_wb)
    ) / config.inductance_q_h
    return did_dt, diq_dt


def electromagnetic_torque_nm(id_a: float, iq_a: float, config: DriveConfig) -> float:
    """PMSM torque: 3/2*p*[psi_f*iq + (Ld-Lq)*id*iq]."""
    return float(1.5 * config.pole_pairs * (
        config.flux_linkage_wb * iq_a
        + (config.inductance_d_h - config.inductance_q_h) * id_a * iq_a
    ))


def simulate(
    config: DriveConfig,
    scenario: Scenario,
) -> tuple[dict[str, float | str | bool], dict[str, np.ndarray]]:
    """Run discrete FOC control and forward-Euler PMSM/mechanical dynamics."""
    config.validate()
    if not np.isfinite(scenario.load_torque_nm):
        raise ValueError("load torque must be finite")
    if not 0.0 < scenario.inertia_kg_m2 < np.inf:
        raise ValueError("payload inertia must be positive")
    dt = config.sample_period_s
    sample_count = int(round(config.simulation_end_s / dt)) + 1
    times = np.arange(sample_count, dtype=float) * dt
    table = make_cogging_lookup(config)
    kt_nm_per_a = 1.5 * config.pole_pairs * config.flux_linkage_wb
    kp_d = config.current_bandwidth_rad_s * config.inductance_d_h
    kp_q = config.current_bandwidth_rad_s * config.inductance_q_h
    ki_current = config.current_bandwidth_rad_s * config.phase_resistance_ohm
    id_a = 0.0
    iq_a = 0.0
    omega_rad_s = 0.0
    theta_rad = 0.0
    id_integrator_v = 0.0
    iq_integrator_v = 0.0
    feedback_torque = 0.0
    position_integral_nm = 0.0
    outer_dt = dt * config.position_loop_divider
    saturation_samples = 0
    voltage_limited = False
    data = {name: np.zeros(sample_count) for name in (
        "time_s", "position_command_rad", "position_rad", "velocity_rad_s",
        "id_a", "iq_a", "iq_reference_a", "torque_electromagnetic_nm",
        "cogging_torque_nm", "cogging_feedforward_nm", "voltage_magnitude_v",
        "voltage_request_magnitude_v",
        "position_error_um",
    )}

    for index, time_s in enumerate(times):
        command_position, command_velocity, command_acceleration = trajectory(time_s, config)
        if index % config.position_loop_divider == 0:
            position_error = command_position - theta_rad
            feedback_torque = (
                scenario.inertia_kg_m2 * command_acceleration
                + config.viscous_damping_nm_per_rad_s * command_velocity
                + config.position_kp_nm_per_rad * position_error
                + config.position_kd_nm_s_per_rad * (command_velocity - omega_rad_s)
                + position_integral_nm
            )
            # Removes the error left by a steady load. It holds while the current or
            # voltage limit is reached and the error asks for still more.
            limited = voltage_limited or abs(feedback_torque) >= config.max_current_a * kt_nm_per_a
            if not (limited and position_error * feedback_torque > 0.0):
                position_integral_nm += config.position_ki_nm_per_rad_s * position_error * outer_dt
        # Look ahead by the current loop's delay, so the torque arrives on time.
        cogging_ff = (
            lookup_periodic(table, theta_rad + omega_rad_s / config.current_bandwidth_rad_s)
            if scenario.compensation_enabled else 0.0
        )
        iq_reference_a = float(np.clip(
            (feedback_torque + cogging_ff) / kt_nm_per_a, -config.max_current_a, config.max_current_a,
        ))

        electrical_speed_rad_s = config.pole_pairs * omega_rad_s
        # Id*=0, q-axis current follows the position-derived torque request.
        id_error = -id_a
        iq_error = iq_reference_a - iq_a
        vd_raw = kp_d * id_error + id_integrator_v - electrical_speed_rad_s * config.inductance_q_h * iq_a
        vq_raw = (kp_q * iq_error + iq_integrator_v
                  + electrical_speed_rad_s * (config.inductance_d_h * id_a + config.flux_linkage_wb))
        voltage_magnitude = float(np.hypot(vd_raw, vq_raw))
        voltage_limited = voltage_magnitude > config.max_voltage_v
        if voltage_limited:
            scale = config.max_voltage_v / voltage_magnitude
            vd = vd_raw * scale
            vq = vq_raw * scale
            saturation_samples += 1
        else:
            vd, vq = vd_raw, vq_raw
        id_integrator_v += dt * (
            ki_current * id_error + config.current_anti_windup_gain * (vd - vd_raw)
        )
        iq_integrator_v += dt * (
            ki_current * iq_error + config.current_anti_windup_gain * (vq - vq_raw)
        )

        did_dt, diq_dt = pmsm_current_derivatives(
            id_a, iq_a, vd, vq, electrical_speed_rad_s, config
        )
        torque_e = electromagnetic_torque_nm(id_a, iq_a, config)
        cogging_load = float(cogging_torque(theta_rad, config))
        domega_dt = (
            torque_e - cogging_load - scenario.load_torque_nm
            - config.viscous_damping_nm_per_rad_s * omega_rad_s
        ) / scenario.inertia_kg_m2

        # Record this instant before stepping, so command and position share one time.
        data["position_command_rad"][index] = command_position
        data["position_rad"][index] = theta_rad
        data["velocity_rad_s"][index] = omega_rad_s
        data["id_a"][index] = id_a
        data["iq_a"][index] = iq_a
        data["iq_reference_a"][index] = iq_reference_a
        data["torque_electromagnetic_nm"][index] = torque_e
        data["cogging_torque_nm"][index] = cogging_load
        data["cogging_feedforward_nm"][index] = cogging_ff
        data["voltage_magnitude_v"][index] = float(np.hypot(vd, vq))
        data["voltage_request_magnitude_v"][index] = voltage_magnitude
        data["position_error_um"][index] = (
            (command_position - theta_rad) * config.screw_pitch_m_per_rev
            / (2.0 * np.pi) * 1.0e6
        )

        # Semi-implicit Euler: update currents and speed before position.
        id_a += dt * did_dt
        iq_a += dt * diq_dt
        omega_rad_s += dt * domega_dt
        theta_rad += dt * omega_rad_s

    hold_mask = times >= (config.move_end_s + 0.10)
    error_um = data["position_error_um"][hold_mask]
    if error_um.size == 0:
        raise ValueError("simulation window is too short for hold metrics")
    moving = data["position_error_um"][(times >= config.move_start_s) & (times <= config.move_end_s)]
    summary: dict[str, float | str | bool] = {
        "scenario": scenario.label,
        "inertia_kg_m2": scenario.inertia_kg_m2,
        "compensation_enabled": scenario.compensation_enabled,
        "load_torque_nm": scenario.load_torque_nm,
        "moving_position_error_rms_um": float(np.sqrt(np.mean(moving**2))),
        "moving_position_error_peak_um": float(np.max(np.abs(moving))),
        "hold_position_error_rms_um": float(np.sqrt(np.mean(error_um**2))),
        "hold_position_error_peak_um": float(np.max(np.abs(error_um))),
        "move_final_error_um": float(data["position_error_um"][-1]),
        "peak_abs_iq_a": float(np.max(np.abs(data["iq_a"]))),
        "peak_abs_id_a": float(np.max(np.abs(data["id_a"]))),
        "max_voltage_magnitude_v": float(np.max(data["voltage_magnitude_v"])),
        "max_voltage_request_magnitude_v": float(np.max(data["voltage_request_magnitude_v"])),
        "voltage_saturation_fraction": float(saturation_samples / sample_count),
        "all_states_finite": bool(all(np.all(np.isfinite(values)) for values in data.values())),
    }
    data["time_s"] = times
    return summary, data


def run_study(output_dir: Path) -> dict[str, object]:
    config = DriveConfig()
    scenarios = [
        Scenario(0.0008, False, "light payload, no cogging feed-forward"),
        Scenario(0.0008, True, "light payload, cogging feed-forward"),
        Scenario(0.0030, False, "heavy payload, no cogging feed-forward"),
        Scenario(0.0030, True, "heavy payload, cogging feed-forward"),
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries: list[dict[str, float | str | bool]] = []
    traces: dict[str, dict[str, np.ndarray]] = {}
    for scenario in scenarios:
        summary, trace = simulate(config, scenario)
        summaries.append(summary)
        traces[scenario.label] = trace

    improvements = []
    for inertia in sorted({scenario.inertia_kg_m2 for scenario in scenarios}):
        off = next(row for row in summaries if row["inertia_kg_m2"] == inertia
                   and not row["compensation_enabled"])
        on = next(row for row in summaries if row["inertia_kg_m2"] == inertia
                  and row["compensation_enabled"])
        improvements.append({
            "inertia_kg_m2": inertia,
            "uncompensated_moving_rms_um": off["moving_position_error_rms_um"],
            "compensated_moving_rms_um": on["moving_position_error_rms_um"],
            "rms_reduction_fraction": 1.0 - float(on["moving_position_error_rms_um"])
            / max(float(off["moving_position_error_rms_um"]), 1e-12),
        })

    # How good must the table be, and does a steady load leave an error?
    sensitivity = []
    for angle_error, gain_error in ((0.0, 0.0), (1.0, 0.05), (2.0, 0.05), (3.0, 0.05), (5.0, 0.05)):
        table_config = replace(config, table_angle_error_deg=angle_error, table_gain_error=gain_error)
        row, _ = simulate(table_config, Scenario(0.0008, True, "table error"))
        sensitivity.append({
            "table_angle_error_deg": angle_error, "table_gain_error": gain_error,
            "moving_rms_um": row["moving_position_error_rms_um"],
            "rms_reduction_fraction": 1.0 - float(row["moving_position_error_rms_um"])
            / float(improvements[0]["uncompensated_moving_rms_um"]),
        })
    loaded, _ = simulate(config, Scenario(0.0008, True, "steady 0.2 N·m load", load_torque_nm=0.2))

    figure, axes = plt.subplots(2, 1, figsize=(10, 8), constrained_layout=True)
    colors = ("tab:blue", "tab:orange", "tab:green", "tab:red")
    for (label, trace), color in zip(traces.items(), colors):
        axes[0].plot(trace["time_s"], trace["position_error_um"], label=label, color=color)
    axes[0].axvline(config.move_end_s, color="black", linewidth=0.8, linestyle="--")
    axes[0].set(xlabel="Time (s)", ylabel="Position tracking error (µm)",
                title="One full turn: synthetic servo position tracking (screw-pitch conversion)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)
    for improvement, color in zip(improvements, ("tab:purple", "tab:brown")):
        axes[1].bar(
            [f"J={improvement['inertia_kg_m2']:.4f}\nwithout", f"J={improvement['inertia_kg_m2']:.4f}\nwith"],
            [improvement["uncompensated_moving_rms_um"], improvement["compensated_moving_rms_um"]],
            color=color,
        )
    axes[1].set(ylabel="RMS position error while moving (µm)",
                title="Cogging feed-forward comparison by payload inertia")
    axes[1].grid(True, axis="y", alpha=0.3)
    figure.savefig(output_dir / "foc_servo_results.png", dpi=160)
    plt.close(figure)

    with (output_dir / "foc_servo_traces.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["scenario", "time_s", "position_command_rad", "position_rad",
                         "position_error_um", "velocity_rad_s", "id_a", "iq_a",
                         "iq_reference_a", "torque_electromagnetic_nm",
                         "cogging_torque_nm", "cogging_feedforward_nm",
                         "voltage_magnitude_v", "voltage_request_magnitude_v"])
        for label, trace in traces.items():
            for index in range(len(trace["time_s"])):
                writer.writerow([label] + [float(trace[key][index]) for key in (
                    "time_s", "position_command_rad", "position_rad", "position_error_um",
                    "velocity_rad_s", "id_a", "iq_a", "iq_reference_a",
                    "torque_electromagnetic_nm", "cogging_torque_nm",
                    "cogging_feedforward_nm", "voltage_magnitude_v",
                    "voltage_request_magnitude_v",
                )])

    report: dict[str, object] = {
        "title": "Synthetic PMSM cascaded FOC servo study",
        "scope_note": "Simulation only; the micrometre metric is a screw-pitch coordinate conversion, not measured machine accuracy.",
        "configuration": asdict(config),
        "motor_torque_constant_nm_per_a": 1.5 * config.pole_pairs * config.flux_linkage_wb,
        "scenarios": summaries,
        "cogging_compensation_comparison": improvements,
        "table_error_sensitivity_light_payload": sensitivity,
        "steady_load_check": loaded,
        "validation": {
            "all_states_finite": all(bool(row["all_states_finite"]) for row in summaries),
            "currents_within_limit": all(
                float(row["peak_abs_iq_a"]) <= config.max_current_a + 1e-9
                and float(row["peak_abs_id_a"]) <= config.max_current_a + 1e-9
                for row in summaries
            ),
            "applied_voltages_within_limit": all(
                float(row["max_voltage_magnitude_v"]) <= config.max_voltage_v + 1e-9
                for row in summaries
            ),
            "compensation_reduces_moving_error_in_all_inertias": all(
                row["rms_reduction_fraction"] > 0.0 for row in improvements
            ),
        },
    }
    (output_dir / "foc_servo_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    arguments = parser.parse_args()
    report = run_study(arguments.output_dir)
    for row in report["scenarios"]:
        print(
            f"{row['scenario']}: moving RMS={row['moving_position_error_rms_um']:.3f} µm, "
            f"hold RMS={row['hold_position_error_rms_um']:.3f} µm, "
            f"peak |iq|={row['peak_abs_iq_a']:.3f} A, voltage sat="
            f"{row['voltage_saturation_fraction']:.3%}"
        )
    for row in report["cogging_compensation_comparison"]:
        print(f"J={row['inertia_kg_m2']:.4f} kg·m²: cogging map reduces moving RMS "
              f"by {row['rms_reduction_fraction']:.1%}")
    for row in report["table_error_sensitivity_light_payload"]:
        print(f"table off by {row['table_angle_error_deg']:.0f} deg, {row['table_gain_error']:.0%}: "
              f"moving RMS={row['moving_rms_um']:.3f} µm ({row['rms_reduction_fraction']:+.0%} reduction)")
    print(f"steady 0.2 N·m load: hold RMS={report['steady_load_check']['hold_position_error_rms_um']:.3f} µm")
    print("Validation:", json.dumps(report["validation"], sort_keys=True))
    print(f"Artifacts: {arguments.output_dir / 'foc_servo_report.json'}, "
          f"{arguments.output_dir / 'foc_servo_traces.csv'}, "
          f"{arguments.output_dir / 'foc_servo_results.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

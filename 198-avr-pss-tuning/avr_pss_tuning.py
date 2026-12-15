#!/usr/bin/env python3
"""Synthetic multi-operating-point AVR/PSS modal tuning study.

The reduced model is an electromechanical mode proxy on a 1500 MVA base,
not a generator-specific IEEE 421.5 model or a plant model. See README.md.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import differential_evolution
from scipy.integrate import solve_ivp


BASE_MVA = 1500.0
RATED_HZ = 60.0
OMEGA_BASE = 2.0 * np.pi * RATED_HZ


@dataclass(frozen=True)
class OperatingPoint:
    load_pu: float
    synchronizing_torque_pu_per_rad: float
    interarea_tie_torque_pu_per_rad: float
    area2_grid_torque_pu_per_rad: float
    excitation_torque_coupling: float
    name: str


@dataclass(frozen=True)
class PSSParameters:
    gain: float
    washout_seconds: float
    lead_seconds: float
    lag_seconds: float


def default_operating_points() -> list[OperatingPoint]:
    """Representative synthetic loading envelope on the stated machine base."""
    points = []
    for load_pu in (0.35, 0.50, 0.65, 0.80, 0.95):
        # The coefficients are declared study assumptions, not field data.
        synchronizing = 1.15 - 0.65 * load_pu
        tie_torque = 0.24 - 0.08 * load_pu
        area2_grid_torque = 0.10
        excitation_coupling = 0.70 + 0.80 * load_pu
        points.append(OperatingPoint(
            load_pu=load_pu,
            synchronizing_torque_pu_per_rad=synchronizing,
            interarea_tie_torque_pu_per_rad=tie_torque,
            area2_grid_torque_pu_per_rad=area2_grid_torque,
            excitation_torque_coupling=excitation_coupling,
            name=f"{load_pu:.2f} pu load",
        ))
    return points


def pss_state_space(parameters: PSSParameters) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Return washout-plus-lead-lag state space for speed input.

    G(s) = K * [s Tw / (1 + s Tw)] * [(1 + s Tlead) / (1 + s Tlag)].
    The product is realized as a second-order transfer function.
    """
    if (parameters.gain < 0.0 or parameters.washout_seconds <= 0.0
            or parameters.lead_seconds <= 0.0 or parameters.lag_seconds <= 0.0):
        raise ValueError("PSS gain must be nonnegative and all time constants positive")
    numerator = parameters.gain * np.polymul(
        [parameters.washout_seconds, 0.0], [parameters.lead_seconds, 1.0]
    )
    denominator = np.polymul(
        [parameters.washout_seconds, 1.0], [parameters.lag_seconds, 1.0]
    )
    # Controllable companion form avoids tf2ss's badly-conditioned warning
    # for the zero-gain baseline while representing the same rational block.
    leading_denominator = denominator[0]
    a1 = denominator[1] / leading_denominator
    a0 = denominator[2] / leading_denominator
    b2, b1, b0 = numerator / leading_denominator
    direct = float(b2)
    a_controller = np.array([[0.0, 1.0], [-a0, -a1]], dtype=float)
    b_controller = np.array([0.0, 1.0], dtype=float)
    c_controller = np.array([b0 - a0 * direct, b1 - a1 * direct], dtype=float)
    return a_controller, b_controller, c_controller, direct


def closed_loop_matrix(
    point: OperatingPoint,
    parameters: PSSParameters,
    *,
    inertia_seconds: float = 5.0,
    damping_pu: float = 0.12,
    avr_gain: float = 18.0,
    avr_time_seconds: float = 0.08,
    voltage_sensitivity: float = 0.0,
) -> np.ndarray:
    """Assemble the local electromechanical + AVR + PSS linearization.

    States are [area-1 angle/speed, area-2 angle/speed, AVR field, and two
    PSS states]. Both coherent areas connect to a stiff reference and to each
    other through a synthetic tie. PSS input is area-1 speed deviation.
    """
    if inertia_seconds <= 0.0 or avr_time_seconds <= 0.0:
        raise ValueError("inertia and AVR time constant must be positive")
    ac, bc, cc, dc = pss_state_space(parameters)
    matrix = np.zeros((5 + ac.shape[0], 5 + ac.shape[0]), dtype=float)
    delta_1, speed_1, delta_2, speed_2, field = 0, 1, 2, 3, 4
    area1_inertia = inertia_seconds
    area2_inertia = 4.0
    tie = point.interarea_tie_torque_pu_per_rad
    matrix[delta_1, speed_1] = OMEGA_BASE
    matrix[delta_2, speed_2] = OMEGA_BASE
    # 2H_i*d(speed_i)/dt includes damping and synchronizing power. Area 1's
    # field deviation raises its electrical output torque (negative sign).
    matrix[speed_1, delta_1] = -(point.synchronizing_torque_pu_per_rad + tie) / (2.0 * area1_inertia)
    matrix[speed_1, delta_2] = tie / (2.0 * area1_inertia)
    matrix[speed_1, speed_1] = -damping_pu / (2.0 * area1_inertia)
    matrix[speed_1, field] = -point.excitation_torque_coupling / (2.0 * area1_inertia)
    matrix[speed_2, delta_1] = tie / (2.0 * area2_inertia)
    matrix[speed_2, delta_2] = -(tie + point.area2_grid_torque_pu_per_rad) / (2.0 * area2_inertia)
    matrix[speed_2, speed_2] = -0.12 / (2.0 * area2_inertia)
    # AVR field channel and supplementary PSS torque channel. The latter is
    # a reduced equivalent of exciter-to-air-gap damping torque, avoiding a
    # claim that this toy model implements a specific excitation-system type.
    matrix[field, delta_1] = -avr_gain * voltage_sensitivity / avr_time_seconds
    matrix[field, field] = -1.0 / avr_time_seconds
    controller_start = 5
    matrix[speed_1, controller_start:] -= cc / (2.0 * area1_inertia)
    matrix[speed_1, speed_1] -= dc / (2.0 * area1_inertia)
    matrix[controller_start:, controller_start:] = ac
    matrix[controller_start:, speed_1] = bc
    return matrix


def modal_metrics(matrix: np.ndarray) -> list[dict[str, float]]:
    """Calculate eigenvalue frequency and damping for oscillatory modes."""
    eigenvalues = np.linalg.eigvals(matrix)
    if not np.all(np.isfinite(eigenvalues)):
        raise ValueError("state matrix produced non-finite eigenvalues")
    modes: list[dict[str, float]] = []
    for value in eigenvalues:
        if value.imag <= 1.0e-7:
            continue
        magnitude = abs(value)
        modes.append({
            "real_per_s": float(value.real),
            "imag_per_s": float(value.imag),
            "frequency_hz": float(value.imag / (2.0 * np.pi)),
            "damping_ratio": float(-value.real / magnitude),
        })
    return sorted(modes, key=lambda mode: mode["frequency_hz"])


def target_mode(
    matrix: np.ndarray, reference_frequency_hz: float | None = None
) -> dict[str, float]:
    modes = [mode for mode in modal_metrics(matrix)
             if 0.10 <= mode["frequency_hz"] <= 2.0]
    if not modes:
        raise ValueError("no oscillatory electromechanical proxy mode in 0.10–2.0 Hz band")
    if reference_frequency_hz is None:
        return min(modes, key=lambda mode: mode["frequency_hz"])
    return min(modes, key=lambda mode: abs(mode["frequency_hz"] - reference_frequency_hz))


def tuning_objective(vector: np.ndarray, points: list[OperatingPoint]) -> float:
    """Minimize worst-case low-frequency damping shortfall over the envelope.

    To avoid selecting a different pole as the target, the tracked mode must
    remain within 30% of its zero-PSS frequency at each operating point.
    """
    gain, lag, lead_lag_ratio = (float(x) for x in vector)
    lead = lag * lead_lag_ratio
    parameters = PSSParameters(gain, 10.0, lead, lag)
    worst_damping = 1.0
    for point in points:
        matrix = closed_loop_matrix(point, parameters)
        eigenvalues = np.linalg.eigvals(matrix)
        if np.max(eigenvalues.real) >= -1.0e-5:
            return 10.0 + float(np.max(eigenvalues.real))
        try:
            base_matrix = closed_loop_matrix(
                point, PSSParameters(0.0, 10.0, parameters.lead_seconds, parameters.lag_seconds)
            )
            base_mode = target_mode(base_matrix)
            mode = target_mode(matrix, base_mode["frequency_hz"])
        except ValueError:
            return 10.0
        frequency_ratio = mode["frequency_hz"] / base_mode["frequency_hz"]
        if not 0.70 <= frequency_ratio <= 1.30:
            return 2.0 + abs(frequency_ratio - 1.0)
        worst_damping = min(worst_damping, mode["damping_ratio"])
    return -worst_damping


def optimize_pss(points: list[OperatingPoint] | None = None) -> tuple[PSSParameters, dict[str, float]]:
    points = points or default_operating_points()
    result = differential_evolution(
        tuning_objective,
        bounds=((0.0, 8.0), (0.02, 0.70), (1.10, 10.0)),
        args=(points,),
        seed=198,
        popsize=7,
        maxiter=150,
        tol=1.0e-3,
        polish=True,
        workers=1,
    )
    if not result.success and not np.isfinite(result.fun):
        raise RuntimeError(f"PSS optimization failed: {result.message}")
    gain, lag, lead_lag_ratio = (float(x) for x in result.x)
    lead = lag * lead_lag_ratio
    parameters = PSSParameters(gain, 10.0, lead, lag)
    return parameters, {
        "objective": float(result.fun),
        "evaluations": int(result.nfev),
        "success": bool(result.success),
        "message": str(result.message),
    }


def response_trace(
    point: OperatingPoint,
    parameters: PSSParameters,
    *,
    duration_seconds: float = 12.0,
    samples: int = 2401,
) -> tuple[np.ndarray, np.ndarray]:
    matrix = closed_loop_matrix(point, parameters)
    times = np.linspace(0.0, duration_seconds, samples)
    initial = np.zeros(matrix.shape[0], dtype=float)
    initial[0] = np.deg2rad(0.5)
    initial[2] = -np.deg2rad(0.5)
    result = solve_ivp(
        lambda _time, state: matrix @ state,
        (times[0], times[-1]),
        initial,
        t_eval=times,
        rtol=1.0e-8,
        atol=1.0e-10,
    )
    if not result.success or not np.all(np.isfinite(result.y)):
        raise RuntimeError(f"small-disturbance response failed: {result.message}")
    return times, np.rad2deg(result.y[0])


def run_study(output_dir: Path) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    points = default_operating_points()
    tuned, optimizer = optimize_pss(points)
    baseline = PSSParameters(0.0, tuned.washout_seconds, tuned.lead_seconds, tuned.lag_seconds)
    rows = []
    for point in points:
        before = target_mode(closed_loop_matrix(point, baseline))
        after = target_mode(
            closed_loop_matrix(point, tuned), before["frequency_hz"]
        )
        rows.append({
            **asdict(point),
            "baseline_mode": before,
            "tuned_mode": after,
            "damping_improvement": after["damping_ratio"] - before["damping_ratio"],
        })

    center = points[len(points) // 2]
    times, angle_before = response_trace(center, baseline)
    _, angle_after = response_trace(center, tuned)
    figure, axes = plt.subplots(2, 1, figsize=(9, 7), constrained_layout=True)
    loads = [point.load_pu for point in points]
    baseline_damping = [row["baseline_mode"]["damping_ratio"] for row in rows]
    tuned_damping = [row["tuned_mode"]["damping_ratio"] for row in rows]
    axes[0].plot(loads, baseline_damping, "o--", label="AVR only")
    axes[0].plot(loads, tuned_damping, "o-", label="AVR + tuned PSS")
    axes[0].set(xlabel="Loading (pu of 1500 MVA base)", ylabel="Target-mode damping ratio",
                title="Synthetic operating-envelope modal screen")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()
    axes[1].plot(times, angle_before, label="AVR only")
    axes[1].plot(times, angle_after, label="AVR + tuned PSS")
    axes[1].set(xlabel="Time (s)", ylabel="Area-1 rotor-angle deviation (degrees)",
                title=f"Illustrative 0.5° initial deviation at {center.load_pu:.2f} pu load")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    figure.savefig(output_dir / "avr_pss_tuning.png", dpi=160)
    plt.close(figure)

    report: dict[str, object] = {
        "title": "Synthetic reduced-order AVR/PSS tuning study",
        "scope_note": "Educational synthetic two-area inter-area-like mode proxy; not a plant or grid model.",
        "machine_base_mva": BASE_MVA,
        "rated_frequency_hz": RATED_HZ,
        "model": {
            "inertia_seconds": 5.0,
            "damping_pu": 0.12,
            "avr_gain": 18.0,
            "avr_time_seconds": 0.08,
            "voltage_sensitivity": 0.0,
            "equations": [
                "d(delta_i)/dt = 2*pi*60*speed_deviation_i, i in {1,2}",
                "2H1*d(speed1)/dt = -D1*speed1 -(K1+Kt)*delta1 + Kt*delta2 - Ke*field",
                "2H2*d(speed2)/dt = -D2*speed2 + Kt*delta1 -(K2+Kt)*delta2",
                "Ta*d(field)/dt = -field - Ka*Kv*delta1",
                "2H1*d(speed1)/dt includes -PSS_torque(speed1)",
                "PSS(s) = K*(s*Tw/(1+s*Tw))*((1+s*Tlead)/(1+s*Tlag))",
            ],
        },
        "tuned_pss": asdict(tuned),
        "optimizer": optimizer,
        "operating_points": rows,
        "validation": {
            "all_closed_loop_eigenvalues_stable": all(
                max(np.linalg.eigvals(closed_loop_matrix(point, tuned)).real) < 0.0
                for point in points
            ),
            "all_target_modes_improved": all(row["damping_improvement"] > 0.0 for row in rows),
            "all_mode_frequency_shifts_within_30_percent": all(
                0.70 <= row["tuned_mode"]["frequency_hz"] / row["baseline_mode"]["frequency_hz"] <= 1.30
                for row in rows
            ),
            "small_signal_response_finite": bool(
                np.all(np.isfinite(angle_before)) and np.all(np.isfinite(angle_after))
            ),
        },
    }
    (output_dir / "avr_pss_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    arguments = parser.parse_args()
    report = run_study(arguments.output_dir)
    print(f"Machine base: {report['machine_base_mva']:.0f} MVA")
    print("Optimized PSS parameters:", json.dumps(report["tuned_pss"], sort_keys=True))
    for row in report["operating_points"]:
        print(
            f"{row['name']}: damping {row['baseline_mode']['damping_ratio']:.4f} -> "
            f"{row['tuned_mode']['damping_ratio']:.4f}; target mode "
            f"{row['tuned_mode']['frequency_hz']:.3f} Hz"
        )
    print("Validation:", json.dumps(report["validation"], sort_keys=True))
    print(f"Artifacts: {arguments.output_dir / 'avr_pss_report.json'}, "
          f"{arguments.output_dir / 'avr_pss_tuning.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

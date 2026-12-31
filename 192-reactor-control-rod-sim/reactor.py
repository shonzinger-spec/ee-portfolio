"""Educational six-group reactor point-kinetics and sampled rod-control model."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import solve_ivp
from scipy.linalg import solve_discrete_are
from scipy.signal import cont2discrete


@dataclass(frozen=True)
class ReactorConfig:
    # Representative U-235 thermal-fission six-group values (not a plant core).
    beta_groups: tuple[float, ...] = (0.0002145, 0.0014235, 0.0012740, 0.0025675, 0.0007475, 0.0002730)
    lambda_groups_s: tuple[float, ...] = (0.0124, 0.0305, 0.111, 0.301, 1.14, 3.01)
    prompt_generation_s: float = 1.0e-4
    fuel_tau_s: float = 5.0
    coolant_tau_s: float = 18.0
    fuel_gain_k_per_pu: float = 200.0
    coolant_gain_k_per_pu: float = 40.0
    fuel_coolant_coupling: float = 0.7
    fuel_feedback_per_k: float = 8.0e-6
    coolant_feedback_per_k: float = 1.5e-5
    rod_worth_reactivity_per_pu: float = 0.012
    rod_min_pu: float = -0.8
    rod_max_pu: float = 0.8
    rod_rate_limit_pu_s: float = 0.10
    rod_step_pu: float = 0.002
    control_period_s: float = 0.05
    rest_band_pu: float = 0.004  # the rod rests while flux is this close to target
    load_rejection_time_s: float = 3.0
    target_power_after_rejection_pu: float = 0.80
    duration_s: float = 30.0

    @property
    def beta(self) -> float:
        return float(sum(self.beta_groups))

    @property
    def window_count(self) -> int:
        return int(round(self.duration_s / self.control_period_s))


def validate(config: ReactorConfig) -> None:
    if len(config.beta_groups) != 6 or len(config.lambda_groups_s) != 6:
        raise ValueError("the model requires six delayed-neutron groups")
    scalars = (
        "prompt_generation_s", "fuel_tau_s", "coolant_tau_s", "fuel_gain_k_per_pu",
        "coolant_gain_k_per_pu", "fuel_coolant_coupling", "fuel_feedback_per_k",
        "coolant_feedback_per_k", "rod_worth_reactivity_per_pu", "rod_min_pu", "rod_max_pu",
        "rod_rate_limit_pu_s", "rod_step_pu", "control_period_s", "load_rejection_time_s",
        "target_power_after_rejection_pu", "duration_s", "rest_band_pu",
    )
    if any(not np.isfinite(x) for x in (*config.beta_groups, *config.lambda_groups_s)) or any(
        not np.isfinite(getattr(config, name)) for name in scalars
    ):
        raise ValueError("all model parameters must be finite")
    if any(not np.isfinite(x) or x <= 0 for x in config.beta_groups):
        raise ValueError("all delayed group fractions must be finite and positive")
    if any(not np.isfinite(x) or x <= 0 for x in config.lambda_groups_s):
        raise ValueError("all precursor decay constants must be finite and positive")
    if not 0 < config.beta < 0.02:
        raise ValueError("total delayed fraction must be in (0, 0.02)")
    positive = (
        "prompt_generation_s", "fuel_tau_s", "coolant_tau_s", "fuel_gain_k_per_pu",
        "coolant_gain_k_per_pu", "rod_worth_reactivity_per_pu", "rod_rate_limit_pu_s",
        "rod_step_pu", "control_period_s", "duration_s",
    )
    for name in positive:
        value = getattr(config, name)
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
    if not np.isfinite(config.fuel_coolant_coupling) or config.fuel_coolant_coupling < 0:
        raise ValueError("fuel_coolant_coupling must be finite and nonnegative")
    if config.fuel_feedback_per_k < 0 or config.coolant_feedback_per_k < 0:
        raise ValueError("temperature feedback coefficients must be nonnegative magnitudes")
    if config.rest_band_pu < 0:
        raise ValueError("rest band must be nonnegative")
    if not config.rod_min_pu < 0 < config.rod_max_pu:
        raise ValueError("rod travel must straddle the nominal position")
    if config.rod_rate_limit_pu_s * config.control_period_s < config.rod_step_pu:
        raise ValueError("rod rate and control period must permit at least one actuator step")
    if config.target_power_after_rejection_pu <= 0 or config.target_power_after_rejection_pu >= 1:
        raise ValueError("post-event target must be between zero and nominal power")
    if config.load_rejection_time_s <= 0 or config.load_rejection_time_s >= config.duration_s:
        raise ValueError("load_rejection_time_s must fall inside the simulation")
    ratio = config.duration_s / config.control_period_s
    if abs(ratio - round(ratio)) > 1e-9:
        raise ValueError("duration_s must be an integer multiple of control_period_s")


def equilibrium_precursors(config: ReactorConfig, power_pu: float = 1.0) -> np.ndarray:
    """Return precursor concentrations satisfying dC_i/dt=0 at power_pu."""
    validate(config)
    return np.asarray(config.beta_groups) * power_pu / (
        config.prompt_generation_s * np.asarray(config.lambda_groups_s)
    )


def kinetics_rhs(
    time_s: float,
    state: np.ndarray,
    config: ReactorConfig,
    rod_position_pu: float,
) -> np.ndarray:
    """Six-group point kinetics plus two lumped temperature deviations."""
    power = max(float(state[0]), 1e-10)
    precursor = state[1:7]
    fuel_delta_k, coolant_delta_k = state[7:9]
    rho_feedback = (
        config.rod_worth_reactivity_per_pu * rod_position_pu
        - config.fuel_feedback_per_k * fuel_delta_k
        - config.coolant_feedback_per_k * coolant_delta_k
    )
    beta_groups = np.asarray(config.beta_groups)
    lambdas = np.asarray(config.lambda_groups_s)
    dp = ((rho_feedback - config.beta) / config.prompt_generation_s) * power
    dp += float(np.dot(lambdas, precursor)) / 1.0
    dc = beta_groups * power / config.prompt_generation_s - lambdas * precursor
    dfuel = (config.fuel_gain_k_per_pu * (power - 1.0) - fuel_delta_k) / config.fuel_tau_s
    dcoolant = (
        config.coolant_gain_k_per_pu * (power - 1.0)
        + config.fuel_coolant_coupling * (fuel_delta_k - coolant_delta_k)
        - coolant_delta_k
    ) / config.coolant_tau_s
    return np.concatenate(([dp], dc, [dfuel, dcoolant]))


def linearized_lqi_gain(config: ReactorConfig) -> np.ndarray:
    """Design discrete LQI feedback around the nominal critical equilibrium."""
    validate(config)
    beta_groups = np.asarray(config.beta_groups)
    lambdas = np.asarray(config.lambda_groups_s)
    a = np.zeros((10, 10), dtype=float)
    b = np.zeros((10, 1), dtype=float)
    a[0, 0] = -config.beta / config.prompt_generation_s
    a[0, 1:7] = beta_groups / config.prompt_generation_s
    a[0, 7] = -config.fuel_feedback_per_k * 100.0 / config.prompt_generation_s
    a[0, 8] = -config.coolant_feedback_per_k * 100.0 / config.prompt_generation_s
    a[0, 9] = config.rod_worth_reactivity_per_pu / config.prompt_generation_s
    for i, decay in enumerate(lambdas):
        a[i + 1, 0] = decay
        a[i + 1, i + 1] = -decay
    a[7, 0] = config.fuel_gain_k_per_pu / (100.0 * config.fuel_tau_s)
    a[7, 7] = -1.0 / config.fuel_tau_s
    a[8, 0] = config.coolant_gain_k_per_pu / (100.0 * config.coolant_tau_s)
    a[8, 7] = config.fuel_coolant_coupling / config.coolant_tau_s
    a[8, 8] = -(config.fuel_coolant_coupling + 1.0) / config.coolant_tau_s
    b[9, 0] = 1.0  # input is normalized rod velocity (pu/s)
    ad, bd, _, _, _ = cont2discrete((a, b, np.eye(10), np.zeros((10, 1))), config.control_period_s)

    augmented_a = np.eye(11)
    augmented_a[:10, :10] = ad
    augmented_a[10, 0] = -config.control_period_s  # integral of target minus power
    augmented_b = np.zeros((11, 1))
    augmented_b[:10, :] = bd
    q = np.diag([300.0] + [0.6] * 6 + [0.08, 0.15, 8.0, 1200.0])
    r = np.asarray([[0.8]])
    p = solve_discrete_are(augmented_a, augmented_b, q, r)
    gain = np.linalg.solve(r + augmented_b.T @ p @ augmented_b, augmented_b.T @ p @ augmented_a)
    if not np.all(np.isfinite(gain)):
        raise RuntimeError("LQI design produced non-finite feedback gains")
    return gain


def normalized_state(state: np.ndarray, rod_position_pu: float, config: ReactorConfig) -> np.ndarray:
    nominal_precursors = equilibrium_precursors(config)
    return np.concatenate((
        [state[0] - 1.0],
        (state[1:7] - nominal_precursors) / nominal_precursors,
        [state[7] / 100.0, state[8] / 100.0, rod_position_pu],
    ))


def target_state(power_target_pu: float, rod_position_pu: float, config: ReactorConfig) -> np.ndarray:
    delta_power = power_target_pu - 1.0
    fuel = config.fuel_gain_k_per_pu * delta_power
    coolant = (
        config.coolant_gain_k_per_pu * delta_power + config.fuel_coolant_coupling * fuel
    ) / (config.fuel_coolant_coupling + 1.0)
    required_rod = (
        config.fuel_feedback_per_k * fuel + config.coolant_feedback_per_k * coolant
    ) / config.rod_worth_reactivity_per_pu
    nominal_rod = float(np.clip(required_rod, config.rod_min_pu, config.rod_max_pu))
    nominal_precursors = equilibrium_precursors(config, power_target_pu)
    return np.concatenate((
        [power_target_pu - 1.0],
        (nominal_precursors - equilibrium_precursors(config)) / equilibrium_precursors(config),
        [fuel / 100.0, coolant / 100.0, nominal_rod],
    ))


def _move_stepper(
    rod_position_pu: float,
    fractional_steps: float,
    requested_velocity_pu_s: float,
    config: ReactorConfig,
) -> tuple[float, float]:
    velocity = float(np.clip(requested_velocity_pu_s, -config.rod_rate_limit_pu_s, config.rod_rate_limit_pu_s))
    accumulated = fractional_steps + velocity * config.control_period_s / config.rod_step_pu
    requested_steps = int(np.trunc(accumulated))
    next_fraction = accumulated - requested_steps
    max_steps = int(np.floor(config.rod_rate_limit_pu_s * config.control_period_s / config.rod_step_pu + 1e-12))
    whole_steps = int(np.clip(requested_steps, -max_steps, max_steps))
    new_position = rod_position_pu + whole_steps * config.rod_step_pu
    new_position = float(np.clip(new_position, config.rod_min_pu, config.rod_max_pu))
    if new_position in (config.rod_min_pu, config.rod_max_pu):
        next_fraction = 0.0
    return new_position, next_fraction


def simulate(config: ReactorConfig | None = None, controller_enabled: bool = True) -> tuple[list[dict[str, float]], dict[str, Any]]:
    config = config or ReactorConfig()
    validate(config)
    gain = linearized_lqi_gain(config) if controller_enabled else np.zeros((1, 11))
    state = np.concatenate(([1.0], equilibrium_precursors(config), [0.0, 0.0]))
    rod = 0.0
    fractional_steps = 0.0
    integral_error = 0.0
    rows: list[dict[str, float]] = []
    dt = config.control_period_s
    event_index = int(np.ceil(config.load_rejection_time_s / dt - 1e-9))
    for k in range(config.window_count + 1):
        time_s = k * dt
        target = 1.0 if k < event_index else config.target_power_after_rejection_pu
        # Each row is the state at its own time, before the rod moves again.
        rows.append(_record(time_s, target, state, rod, config))
        if k == config.window_count:
            break
        if controller_enabled:
            error = target - float(state[0])
            if abs(error) <= config.rest_band_pu:
                fractional_steps = 0.0
            else:
                error_state = normalized_state(state, rod, config) - target_state(target, rod, config)
                velocity = -float((gain @ np.concatenate((error_state, [integral_error]))).item())
                # Anti-windup: stop integrating while the drive is at full speed or
                # at the end of its travel and the error asks for still more.
                at_limit = abs(velocity) >= config.rod_rate_limit_pu_s or (
                    rod <= config.rod_min_pu if velocity < 0 else rod >= config.rod_max_pu)
                if not (at_limit and error * velocity > 0):
                    integral_error += error * dt
                rod, fractional_steps = _move_stepper(rod, fractional_steps, velocity, config)
        result = solve_ivp(
            lambda t, y: kinetics_rhs(t, y, config, rod),
            (time_s, time_s + dt),
            state,
            method="Radau",
            rtol=2e-7,
            atol=1e-9,
            max_step=dt / 5.0,
        )
        if not result.success or not np.all(np.isfinite(result.y[:, -1])):
            raise RuntimeError(f"transient integration failed at t={time_s:.6f}s: {result.message}")
        state = result.y[:, -1]
        if state[0] <= 0 or state[0] > 20:
            raise RuntimeError(f"normalized neutron flux left the supported model range at t={time_s+dt:.6f}s")
    summary = summarize(rows, config, controller_enabled)
    return rows, summary


def _record(time_s: float, target: float, state: np.ndarray, rod: float, config: ReactorConfig) -> dict[str, float]:
    rho = (
        config.rod_worth_reactivity_per_pu * rod
        - config.fuel_feedback_per_k * state[7]
        - config.coolant_feedback_per_k * state[8]
    )
    return {
        "time_s": float(time_s),
        "target_power_pu": float(target),
        "neutron_flux_pu": float(state[0]),
        "fuel_temperature_delta_k": float(state[7]),
        "coolant_temperature_delta_k": float(state[8]),
        "rod_position_pu": float(rod),
        "reactivity": float(rho),
    }


def summarize(rows: list[dict[str, float]], config: ReactorConfig, controller_enabled: bool) -> dict[str, Any]:
    event_idx = next(i for i, r in enumerate(rows) if r["target_power_pu"] != 1.0)
    post = rows[event_idx:]
    error = [abs(r["neutron_flux_pu"] - r["target_power_pu"]) for r in post]
    settling_idx = next((i for i in range(len(error)) if all(e <= 0.02 for e in error[i:])), None)
    return {
        "controller_enabled": bool(controller_enabled),
        "load_rejection_time_s": config.load_rejection_time_s,
        "target_power_after_rejection_pu": config.target_power_after_rejection_pu,
        "peak_flux_after_event_pu": max(r["neutron_flux_pu"] for r in post),
        "minimum_flux_after_event_pu": min(r["neutron_flux_pu"] for r in post),
        "max_abs_tracking_error_after_event_pu": max(error),
        "settling_time_after_event_s": None if settling_idx is None else settling_idx * config.control_period_s,
        "peak_abs_reactivity": max(abs(r["reactivity"]) for r in rows),
        "peak_abs_fuel_delta_k": max(abs(r["fuel_temperature_delta_k"]) for r in rows),
        "peak_abs_coolant_delta_k": max(abs(r["coolant_temperature_delta_k"]) for r in rows),
        "max_abs_rod_position_pu": max(abs(r["rod_position_pu"]) for r in rows),
        "rod_steps_in_last_10_s": int(sum(
            a["rod_position_pu"] != b["rod_position_pu"]
            for a, b in zip(rows, rows[1:]) if b["time_s"] > config.duration_s - 10.0)),
        "sample_count": len(rows),
        "limitations": [
            "normalized educational point-kinetics model, not a reactor-specific simulator",
            "six-group U-235 data are representative, not selected for a real core",
            "two lumped thermal states omit spatial and detailed coolant hydraulics",
            "stepper actuator is a rate/travel/quantization proxy, not an electromagnetic drive model",
            "not suitable for plant control, licensing, safety analysis, or operator guidance",
        ],
    }


def run_experiment(config: ReactorConfig | None = None) -> tuple[list[dict[str, float]], dict[str, Any]]:
    cfg = config or ReactorConfig()
    rows_controlled, controlled = simulate(cfg, controller_enabled=True)
    rows_hold, hold = simulate(cfg, controller_enabled=False)
    return rows_controlled, {"controlled": controlled, "rod_held_comparison": hold, "parameters": asdict(cfg)}


def write_outputs(out_dir: Path, rows: list[dict[str, float]], summary: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "transient.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    fig, axes = plt.subplots(3, 1, figsize=(9, 8), sharex=True, constrained_layout=True)
    time = [r["time_s"] for r in rows]
    axes[0].plot(time, [r["neutron_flux_pu"] for r in rows], label="controlled flux", color="#176b87")
    axes[0].plot(time, [r["target_power_pu"] for r in rows], "--", label="target", color="#b64b3b")
    axes[0].set_ylabel("Normalized flux")
    axes[0].legend()
    axes[1].plot(time, [r["rod_position_pu"] for r in rows], color="#7564a7")
    axes[1].set_ylabel("Rod position (pu)")
    axes[2].plot(time, [r["fuel_temperature_delta_k"] for r in rows], label="fuel")
    axes[2].plot(time, [r["coolant_temperature_delta_k"] for r in rows], label="coolant")
    axes[2].set_ylabel("Temperature deviation (K)")
    axes[2].set_xlabel("Time (s)")
    axes[2].legend()
    for ax in axes:
        ax.axvline(summary["controlled"]["load_rejection_time_s"], color="#555", linestyle=":", linewidth=1)
        ax.grid(alpha=0.25)
    fig.suptitle("Synthetic six-group point-kinetics control transient")
    fig.savefig(out_dir / "control_transient.svg")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args(argv)
    try:
        rows, summary = run_experiment()
        write_outputs(args.out, rows, summary)
    except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
        parser.error(str(exc))
    controlled = summary["controlled"]
    print(
        f"controlled: settling={controlled['settling_time_after_event_s']} s, "
        f"peak flux={controlled['peak_flux_after_event_pu']:.3f} pu, "
        f"max |rho|={controlled['peak_abs_reactivity']:.5f}"
    )
    print(f"Wrote {args.out / 'transient.csv'}, {args.out / 'summary.json'}, {args.out / 'control_transient.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

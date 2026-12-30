"""Separated synthetic PK/PD plant, delayed monitor, controller and safety latch.

All infusion and concentration values use arbitrary normalized units. The model
is intentionally unsuitable for patient care or real dosing calculations.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    dt_s: float
    duration_s: float
    target_bis: float
    kp_command_per_bis: float
    ki_command_per_bis_s: float
    max_command: float
    command_slew_per_s: float
    watchdog_s: float                 # oldest measurement the supervisor accepts
    monitor_delay_s: float
    monitor_noise_sd: float
    central_clearance_per_s: float
    central_to_peripheral_per_s: float
    peripheral_to_central_per_s: float
    effect_site_equilibration_per_s: float
    normalized_input_gain: float
    pd_ec50_au: float
    pd_hill: float
    pd_max_effect_bis: float
    sensitivity_scale: float
    max_integrated_input_au_s: float
    sensor_dropout_start_s: float | None
    sensor_dropout_end_s: float | None
    rng_seed: int
    # Supervisor checks on readings that arrive on time but cannot be trusted or are too low.
    frozen_limit_s: float | None      # longest run of identical noisy readings
    low_bis_limit: float
    low_bis_time_s: float
    sensor_freeze_start_s: float | None = None

    def __post_init__(self) -> None:
        values = [self.dt_s, self.duration_s, self.target_bis,
                  self.kp_command_per_bis, self.ki_command_per_bis_s,
                  self.max_command, self.command_slew_per_s, self.watchdog_s,
                  self.monitor_delay_s, self.monitor_noise_sd,
                  self.central_clearance_per_s, self.central_to_peripheral_per_s,
                  self.peripheral_to_central_per_s, self.effect_site_equilibration_per_s,
                  self.normalized_input_gain, self.pd_ec50_au, self.pd_hill,
                  self.pd_max_effect_bis, self.sensitivity_scale,
                  self.max_integrated_input_au_s, self.low_bis_limit, self.low_bis_time_s]
        if not np.isfinite(values).all():
            raise ValueError("configuration must be finite")
        if min(self.dt_s, self.duration_s, self.max_command, self.command_slew_per_s,
               self.watchdog_s, self.central_clearance_per_s,
               self.central_to_peripheral_per_s, self.peripheral_to_central_per_s,
               self.effect_site_equilibration_per_s, self.normalized_input_gain,
               self.pd_ec50_au, self.pd_hill, self.sensitivity_scale,
               self.max_integrated_input_au_s, self.low_bis_time_s) <= 0:
            raise ValueError("time, plant, output, and safety limits must be positive")
        if self.ki_command_per_bis_s < 0 or self.kp_command_per_bis < 0 or self.monitor_noise_sd < 0:
            raise ValueError("gains and noise must be nonnegative")
        if not 0 < self.target_bis < 100 or not 0 < self.pd_max_effect_bis < 100:
            raise ValueError("synthetic BIS settings must lie inside (0, 100)")
        delay_samples = self.monitor_delay_s / self.dt_s
        if self.monitor_delay_s < 0 or not np.isclose(delay_samples, round(delay_samples), atol=1e-9):
            raise ValueError("monitor delay must be nonnegative and sample aligned")
        if not 0 < self.low_bis_limit < self.target_bis:
            raise ValueError("low BIS limit must lie between zero and the target")
        if self.frozen_limit_s is not None and not (
                np.isfinite(self.frozen_limit_s) and self.frozen_limit_s > 0 and self.monitor_noise_sd > 0):
            raise ValueError("the frozen-reading check needs a positive limit and a noisy monitor")
        if self.sensor_freeze_start_s is not None and not 0 <= self.sensor_freeze_start_s <= self.duration_s:
            raise ValueError("monitor freeze must start within the simulation")
        dropout_values = (self.sensor_dropout_start_s, self.sensor_dropout_end_s)
        if (dropout_values[0] is None) != (dropout_values[1] is None):
            raise ValueError("dropout start and end must both be configured or both be null")
        if dropout_values[0] is not None:
            start, end = dropout_values
            if not (0 <= start < end <= self.duration_s):
                raise ValueError("dropout interval must be ordered within simulation duration")


@dataclass(frozen=True)
class Scenario:
    name: str
    config: Config


# Noise can carry a genuine reading slightly past the ends of the 0-100 scale. Rejecting
# those would discard half of the readings near 100, so only values well outside are invalid.
READING_MARGIN_BIS = 10.0


def bis_from_effect_site(ce_au: float, cfg: Config) -> float:
    """Dimensionless Hill-response BIS surrogate (not a validated PD model)."""
    ce = max(0.0, ce_au) * cfg.sensitivity_scale
    ce_power = ce ** cfg.pd_hill
    ec_power = cfg.pd_ec50_au ** cfg.pd_hill
    effect = ce_power / (ce_power + ec_power) if ce_power + ec_power > 0 else 0.0
    return float(100.0 - cfg.pd_max_effect_bis * effect)


def simulate(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    n = int(round(cfg.duration_s / cfg.dt_s)) + 1
    t = np.arange(n) * cfg.dt_s
    delay = int(round(cfg.monitor_delay_s / cfg.dt_s))
    rng = np.random.default_rng(cfg.rng_seed)

    central = 0.0
    peripheral = 0.0
    effect_site = 0.0
    command = 0.0
    integral = 0.0
    cumulative_input = 0.0
    last_measured_step = 0            # when the newest accepted reading was taken
    previous_reading: float | None = None
    unchanged_steps = 0
    low_steps = 0
    latched = False
    latch_reason: str | None = None
    latch_time: float | None = None
    invalid_count = 0

    central_trace = np.zeros(n)
    peripheral_trace = np.zeros(n)
    effect_trace = np.zeros(n)
    true_bis = np.zeros(n)
    measured_bis = np.full(n, np.nan)
    monitor_valid = np.ones(n, dtype=bool)
    command_trace = np.zeros(n)
    cumulative_trace = np.zeros(n)
    latched_trace = np.zeros(n, dtype=bool)
    reason_trace = np.full(n, "", dtype=object)

    for k, now in enumerate(t):
        true_bis[k] = bis_from_effect_site(effect_site, cfg)
        delayed_idx = max(0, k - delay)
        measured = true_bis[delayed_idx] + rng.normal(0.0, cfg.monitor_noise_sd)
        if (cfg.sensor_freeze_start_s is not None and now >= cfg.sensor_freeze_start_s
                and previous_reading is not None):
            measured = previous_reading   # still marked valid and current, but stuck
        dropout = (cfg.sensor_dropout_start_s is not None
                   and cfg.sensor_dropout_start_s <= now < cfg.sensor_dropout_end_s)
        valid = not dropout and np.isfinite(measured) and (
            -READING_MARGIN_BIS <= measured <= 100.0 + READING_MARGIN_BIS)
        monitor_valid[k] = valid
        if valid:
            unchanged_steps = unchanged_steps + 1 if measured == previous_reading else 0
            previous_reading = measured
            measured = float(np.clip(measured, 0.0, 100.0))
            measured_bis[k] = measured
            last_measured_step = delayed_idx
            low_steps = low_steps + 1 if measured < cfg.low_bis_limit else 0
        else:
            invalid_count += 1

        # Age counts from the moment of measurement, so transport delay is included.
        stale = (k - last_measured_step) * cfg.dt_s > cfg.watchdog_s + 1e-9
        if not latched and stale:
            latched, latch_reason, latch_time = True, "BIS monitor stale or invalid", float(now)
        if (not latched and cfg.frozen_limit_s is not None
                and unchanged_steps * cfg.dt_s >= cfg.frozen_limit_s - 1e-9):
            latched, latch_reason, latch_time = True, "BIS reading frozen", float(now)
        if not latched and low_steps * cfg.dt_s >= cfg.low_bis_time_s - 1e-9:
            latched, latch_reason, latch_time = True, "BIS below low limit", float(now)
        if not latched and cumulative_input >= cfg.max_integrated_input_au_s:
            latched, latch_reason, latch_time = True, "normalized cumulative-input limit", float(now)

        if latched:
            command = 0.0  # fail-safe stops further normalized input and remains latched
            integral = 0.0
        elif valid:
            error = measured - cfg.target_bis
            candidate_integral = integral + cfg.ki_command_per_bis_s * error * cfg.dt_s
            candidate_raw = cfg.kp_command_per_bis * error + candidate_integral
            winds_further = ((candidate_raw > cfg.max_command and error > 0)
                             or (candidate_raw < 0 and error < 0))
            if not winds_further:
                integral = candidate_integral
            desired = float(np.clip(cfg.kp_command_per_bis * error + integral, 0, cfg.max_command))
            max_step = cfg.command_slew_per_s * cfg.dt_s
            command = float(np.clip(desired, command - max_step, command + max_step))

        # Record the states that produced this row's BIS, then advance them.
        central_trace[k] = central
        peripheral_trace[k] = peripheral
        effect_trace[k] = effect_site
        central_dot = (cfg.normalized_input_gain * command
                       - (cfg.central_clearance_per_s + cfg.central_to_peripheral_per_s) * central
                       + cfg.peripheral_to_central_per_s * peripheral)
        peripheral_dot = (cfg.central_to_peripheral_per_s * central
                          - cfg.peripheral_to_central_per_s * peripheral)
        effect_dot = cfg.effect_site_equilibration_per_s * (central - effect_site)
        central = max(0.0, central + cfg.dt_s * central_dot)
        peripheral = max(0.0, peripheral + cfg.dt_s * peripheral_dot)
        effect_site = max(0.0, effect_site + cfg.dt_s * effect_dot)
        cumulative_input += command * cfg.dt_s

        command_trace[k] = command
        cumulative_trace[k] = cumulative_input
        latched_trace[k] = latched
        reason_trace[k] = latch_reason or ""

    last_window = t >= max(0.0, cfg.duration_s - 2.0)
    finite_measurements = measured_bis[np.isfinite(measured_bis)]
    return {
        "scenario": scenario.name,
        "target_bis": cfg.target_bis,
        "sensor_dropout_start_s": cfg.sensor_dropout_start_s,
        "sensor_dropout_end_s": cfg.sensor_dropout_end_s,
        "sensor_freeze_start_s": cfg.sensor_freeze_start_s,
        "final_true_bis": float(true_bis[-1]),
        "final_central_au": float(central_trace[-1]),
        "final_effect_site_au": float(effect_trace[-1]),
        "mean_true_bis_last_2s": float(np.mean(true_bis[last_window])),
        "minimum_true_bis": float(np.min(true_bis)),
        "maximum_command_normalized": float(np.max(command_trace)),
        "maximum_command_slew_per_s": float(np.max(np.abs(np.diff(command_trace))) / cfg.dt_s),
        "maximum_cumulative_input_au_s": float(np.max(cumulative_trace)),
        "latched": latched,
        "latch_reason": latch_reason,
        "latch_time_s": latch_time,
        "invalid_monitor_samples": invalid_count,
        "mean_measured_bis": float(np.mean(finite_measurements)) if len(finite_measurements) else None,
        "time_s": t,
        "central_au": central_trace,
        "peripheral_au": peripheral_trace,
        "effect_site_au": effect_trace,
        "true_bis": true_bis,
        "measured_bis": measured_bis,
        "monitor_valid": monitor_valid,
        "command_normalized": command_trace,
        "cumulative_input_au_s": cumulative_trace,
        "latched_trace": latched_trace,
        "reason_trace": reason_trace,
    }


def load_scenario(path: str | Path) -> Scenario:
    data = json.loads(Path(path).read_text())
    return Scenario(str(data["name"]), Config(**data["config"]))

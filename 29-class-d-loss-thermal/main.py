#!/usr/bin/env python3
"""Deterministic validation for a synthetic Class-D loss/thermal model."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from class_d_amp.model import (
    AmplifierConfig,
    DeviceParameters,
    FilterParameters,
    ThermalParameters,
    SimulationResult,
    simulate_amplifier,
    sweep_loads,
    sweep_output_levels,
)


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    description: str
    passed: bool
    detail: str


class ValidationError(RuntimeError):
    """Raised when a deterministic model check fails."""


def relative_error(actual: float, expected: float) -> float:
    """Return scale-safe absolute relative error."""
    return abs(actual - expected) / max(abs(expected), 1e-15)


def _record(
    results: list[CheckResult],
    metrics: dict[str, int | float | str],
    check_id: str,
    description: str,
    passed: bool,
    detail: str,
) -> None:
    results.append(CheckResult(check_id, description, passed, detail))
    metrics[f"{check_id.lower()}_passed"] = int(passed)


def run_checks() -> tuple[list[CheckResult], dict[str, int | float | str]]:
    """Run every named deterministic validation check."""
    results: list[CheckResult] = []
    metrics: dict[str, int | float | str] = {}
    config = AmplifierConfig()
    baseline = simulate_amplifier(config)

    pwm_ok = baseline.pwm_levels == (-1, 0, 1)
    pwm_ok = pwm_ok and baseline.high_side_turn_on_transitions > 0
    pwm_ok = pwm_ok and baseline.low_side_turn_on_transitions > 0
    _record(
        results,
        metrics,
        "P01",
        "three-level PWM uses positive, zero, and negative states",
        pwm_ok,
        f"levels={baseline.pwm_levels}",
    )
    metrics["pwm_levels"] = len(baseline.pwm_levels)

    rms_ok = (
        baseline.high_side_rms_current_a > 0.0
        and baseline.low_side_rms_current_a > 0.0
    )
    _record(
        results,
        metrics,
        "P02",
        "both half-bridge devices carry nonzero RMS current",
        rms_ok,
        (
            f"high={baseline.high_side_rms_current_a:.6f} A, "
            f"low={baseline.low_side_rms_current_a:.6f} A"
        ),
    )
    metrics["high_side_rms_current_a"] = baseline.high_side_rms_current_a
    metrics["low_side_rms_current_a"] = baseline.low_side_rms_current_a

    zero_level = simulate_amplifier(replace(config, input_amplitude=0.0))
    zero_losses = (
        zero_level.losses.gate_drive_w,
        zero_level.losses.mosfet_conduction_w,
        zero_level.losses.switching_eoss_w,
        zero_level.losses.output_capacitance_w,
        zero_level.losses.inductor_copper_w,
        zero_level.losses.inductor_core_w,
        zero_level.losses.capacitor_esr_w,
    )
    zero_ok = abs(zero_level.output_power_w) <= 1e-15
    zero_ok = zero_ok and all(abs(value) <= 1e-15 for value in zero_losses)
    _record(
        results,
        metrics,
        "P03",
        "zero input produces zero output and zero loss",
        zero_ok,
        f"output={zero_level.output_power_w:.12f} W",
    )
    metrics["zero_input_output_power_w"] = zero_level.output_power_w

    sine_ok = baseline.output_power_w > 0.0 and baseline.output_rms_v > 0.0
    sine_ok = sine_ok and math.isfinite(baseline.output_thd_percent)
    _record(
        results,
        metrics,
        "P04",
        "sine input produces finite positive AC output",
        sine_ok,
        f"output_rms={baseline.output_rms_v:.6f} V",
    )
    metrics["output_rms_v"] = baseline.output_rms_v
    metrics["output_power_w"] = baseline.output_power_w

    duty_sum = (
        baseline.high_side_conduction_duty_factor
        + baseline.low_side_conduction_duty_factor
        + baseline.zero_state_lossless_clamp_duty_factor
    )
    state_partition_ok = math.isclose(duty_sum, 1.0, rel_tol=0.0, abs_tol=1e-12)
    state_partition_ok = state_partition_ok and (
        baseline.zero_state_lossless_clamp_conduction_interval_rms_current_a > 0.0
    )
    _record(
        results,
        metrics,
        "P05",
        "three switch-state duty factors partition one analysis cycle",
        state_partition_ok,
        (
            f"high={baseline.high_side_conduction_duty_factor:.6f}, "
            f"low={baseline.low_side_conduction_duty_factor:.6f}, "
            f"lossless_clamp={baseline.zero_state_lossless_clamp_duty_factor:.6f}"
        ),
    )
    metrics["zero_state_lossless_clamp_duty_factor"] = (
        baseline.zero_state_lossless_clamp_duty_factor
    )
    metrics["zero_state_lossless_clamp_conduction_interval_rms_current_a"] = (
        baseline.zero_state_lossless_clamp_conduction_interval_rms_current_a
    )

    loss_names = (
        "gate_drive_w",
        "mosfet_conduction_w",
        "switching_eoss_w",
        "output_capacitance_w",
        "inductor_copper_w",
        "inductor_core_w",
        "capacitor_esr_w",
    )
    aggregate_values = tuple(
        getattr(baseline.losses, name) for name in loss_names
    )
    device_values = (
        baseline.losses.high_side.conduction_w,
        baseline.losses.low_side.conduction_w,
        baseline.losses.high_side.gate_drive_w,
        baseline.losses.low_side.gate_drive_w,
        baseline.losses.high_side.eoss_w,
        baseline.losses.low_side.eoss_w,
        baseline.losses.high_side.output_capacitance_w,
        baseline.losses.low_side.output_capacitance_w,
    )
    non_negative_ok = all(value >= 0.0 for value in aggregate_values + device_values)
    _record(
        results,
        metrics,
        "L01",
        "every aggregate and per-device loss bucket is non-negative",
        non_negative_ok,
        f"aggregate_buckets={len(loss_names)}, device_buckets={len(device_values)}",
    )
    metrics["loss_bucket_count"] = len(loss_names) + len(device_values)

    sums_match = (
        math.isclose(
            baseline.losses.gate_drive_w,
            baseline.losses.high_side.gate_drive_w
            + baseline.losses.low_side.gate_drive_w,
            rel_tol=1e-12,
            abs_tol=1e-15,
        )
        and math.isclose(
            baseline.losses.mosfet_conduction_w,
            baseline.losses.high_side.conduction_w
            + baseline.losses.low_side.conduction_w,
            rel_tol=1e-12,
            abs_tol=1e-15,
        )
        and math.isclose(
            baseline.losses.switching_eoss_w,
            baseline.losses.high_side.eoss_w
            + baseline.losses.low_side.eoss_w,
            rel_tol=1e-12,
            abs_tol=1e-15,
        )
        and math.isclose(
            baseline.losses.output_capacitance_w,
            baseline.losses.high_side.output_capacitance_w
            + baseline.losses.low_side.output_capacitance_w,
            rel_tol=1e-12,
            abs_tol=1e-15,
        )
    )
    _record(
        results,
        metrics,
        "L02",
        "aggregate losses equal the explicit high- and low-side sums",
        sums_match,
        f"total_loss={baseline.losses.total_w:.9f} W",
    )

    expected_total = sum(aggregate_values)
    total_matches = math.isclose(
        baseline.losses.total_w,
        expected_total,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "L03",
        "loss bucket sum equals the reported total loss",
        total_matches,
        f"total_w={baseline.losses.total_w:.9f}",
    )
    metrics["total_loss_w"] = baseline.losses.total_w

    period_s = 1.0 / config.audio_frequency_hz
    expected_high_gate = (
        config.device.total_gate_charge_coulomb
        * config.device.gate_drive_voltage_v
        * baseline.high_side_turn_on_transitions
        / period_s
    )
    expected_low_gate = (
        config.device.total_gate_charge_coulomb
        * config.device.gate_drive_voltage_v
        * baseline.low_side_turn_on_transitions
        / period_s
    )
    gate_matches = (
        relative_error(baseline.losses.high_side.gate_drive_w, expected_high_gate)
        <= 1e-12
        and relative_error(baseline.losses.low_side.gate_drive_w, expected_low_gate)
        <= 1e-12
    )
    _record(
        results,
        metrics,
        "L04",
        "gate-drive loss follows Qg, Vdrive, and turn-on rate",
        gate_matches,
        f"gate_supply_w={baseline.losses.gate_drive_w:.9f}",
    )
    metrics["gate_supply_power_w"] = baseline.losses.gate_drive_w

    expected_high_eoss = (
        config.device.eoss_per_transition_j
        * (
            baseline.high_side_turn_on_transitions
            + baseline.high_side_turn_off_transitions
        )
        / period_s
    )
    expected_low_eoss = (
        config.device.eoss_per_transition_j
        * (
            baseline.low_side_turn_on_transitions
            + baseline.low_side_turn_off_transitions
        )
        / period_s
    )
    eoss_matches = (
        relative_error(baseline.losses.high_side.eoss_w, expected_high_eoss)
        <= 1e-12
        and relative_error(baseline.losses.low_side.eoss_w, expected_low_eoss)
        <= 1e-12
    )
    _record(
        results,
        metrics,
        "L05",
        "per-device Eoss loss follows transition count and energy",
        eoss_matches,
        f"eoss_w={baseline.losses.switching_eoss_w:.9f}",
    )
    metrics["switching_eoss_w"] = baseline.losses.switching_eoss_w

    expected_high_cout = (
        0.5
        * config.device.high_side_output_capacitance_f
        * config.device.dc_bus_voltage_v**2
        * (
            baseline.high_side_turn_on_transitions
            + baseline.high_side_turn_off_transitions
        )
        / period_s
    )
    expected_low_cout = (
        0.5
        * config.device.low_side_output_capacitance_f
        * config.device.dc_bus_voltage_v**2
        * (
            baseline.low_side_turn_on_transitions
            + baseline.low_side_turn_off_transitions
        )
        / period_s
    )
    capacitance_matches = (
        relative_error(
            baseline.losses.high_side.output_capacitance_w,
            expected_high_cout,
        )
        <= 1e-12
        and relative_error(
            baseline.losses.low_side.output_capacitance_w,
            expected_low_cout,
        )
        <= 1e-12
    )
    _record(
        results,
        metrics,
        "L06",
        "per-device output-capacitance loss follows transition count",
        capacitance_matches,
        f"output_cout_w={baseline.losses.output_capacitance_w:.9f}",
    )
    metrics["output_capacitance_loss_w"] = baseline.losses.output_capacitance_w

    expected_core_proxy = (
        config.filter.core_loss_coefficient
        * config.device.switching_frequency_hz
        ** config.filter.core_frequency_exponent
        * baseline.core_flux_density_t**config.filter.core_flux_exponent
        * config.filter.core_volume_m3
    )
    core_matches = relative_error(
        baseline.core_loss_proxy_w,
        expected_core_proxy,
    ) <= 1e-12
    core_matches = core_matches and baseline.core_converged
    core_matches = core_matches and baseline.core_flux_density_t > 0.0
    _record(
        results,
        metrics,
        "L07",
        "empirical core-loss proxy follows flux, frequency, and volume",
        core_matches,
        (
            f"core_loss_w={baseline.core_loss_proxy_w:.9f}, "
            f"flux_t={baseline.core_flux_density_t:.9f}"
        ),
    )
    metrics["core_loss_w"] = baseline.core_equivalent_loss_w
    metrics["core_flux_density_t"] = baseline.core_flux_density_t
    metrics["core_ripple_current_a"] = baseline.core_ripple_current_a
    metrics["peak_inductor_current_a"] = baseline.peak_inductor_current_a
    metrics["core_iterations"] = baseline.core_iterations

    passive_ok = (
        baseline.losses.inductor_copper_w > 0.0
        and baseline.losses.capacitor_esr_w > 0.0
    )
    _record(
        results,
        metrics,
        "L08",
        "inductor copper and capacitor ESR losses are positive",
        passive_ok,
        (
            f"copper_w={baseline.losses.inductor_copper_w:.9f}, "
            f"esr_w={baseline.losses.capacitor_esr_w:.9f}"
        ),
    )
    metrics["inductor_copper_w"] = baseline.losses.inductor_copper_w
    metrics["capacitor_esr_w"] = baseline.losses.capacitor_esr_w

    expected_high_conduction = (
        baseline.thermal.high_side_hot_rds_on_ohm
        * baseline.high_side_conduction_interval_rms_current_a**2
        * baseline.high_side_conduction_duty_factor
    )
    expected_low_conduction = (
        baseline.thermal.low_side_hot_rds_on_ohm
        * baseline.low_side_conduction_interval_rms_current_a**2
        * baseline.low_side_conduction_duty_factor
    )
    conduction_duty_ok = math.isclose(
        baseline.losses.high_side.conduction_w,
        expected_high_conduction,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    conduction_duty_ok = conduction_duty_ok and math.isclose(
        baseline.losses.low_side.conduction_w,
        expected_low_conduction,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "L09",
        "device conduction loss includes the measured conduction duty",
        conduction_duty_ok,
        (
            f"high={baseline.losses.high_side.conduction_w:.9f} W, "
            f"low={baseline.losses.low_side.conduction_w:.9f} W"
        ),
    )
    metrics["mosfet_conduction_w"] = baseline.losses.mosfet_conduction_w
    metrics["high_side_conduction_duty_factor"] = (
        baseline.high_side_conduction_duty_factor
    )
    metrics["low_side_conduction_duty_factor"] = (
        baseline.low_side_conduction_duty_factor
    )

    no_esr = simulate_amplifier(
        replace(
            config,
            filter=replace(config.filter, esr_ohm=0.0),
        )
    )
    esr_dynamics_ok = no_esr.losses.capacitor_esr_w == 0.0
    esr_dynamics_ok = esr_dynamics_ok and not math.isclose(
        no_esr.output_power_w,
        baseline.output_power_w,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "L10",
        "capacitor ESR changes both filter dynamics and dissipation",
        esr_dynamics_ok,
        (
            f"esr_output_w={baseline.output_power_w:.9f}, "
            f"zero_esr_output_w={no_esr.output_power_w:.9f}"
        ),
    )

    expected_inductor_copper = (
        config.filter.series_resistance_ohm
        * baseline.inductor_rms_current_a**2
    )
    copper_matches = math.isclose(
        baseline.losses.inductor_copper_w,
        expected_inductor_copper,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "L11",
        "inductor copper loss follows resistance times RMS current squared",
        copper_matches,
        f"copper_w={baseline.losses.inductor_copper_w:.9f}",
    )
    metrics["inductor_rms_current_a"] = baseline.inductor_rms_current_a

    expected_capacitor_esr = (
        config.filter.esr_ohm * baseline.capacitor_rms_current_a**2
    )
    esr_matches = math.isclose(
        baseline.losses.capacitor_esr_w,
        expected_capacitor_esr,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "L12",
        "capacitor ESR loss follows resistance times RMS current squared",
        esr_matches,
        f"esr_w={baseline.losses.capacitor_esr_w:.9f}",
    )
    metrics["capacitor_rms_current_a"] = baseline.capacitor_rms_current_a

    ledger_ok = baseline.energy_closure_passed
    ledger_ok = ledger_ok and abs(baseline.ledger_residual_w) <= (
        config.energy_closure_tolerance_relative
        * max(abs(baseline.total_input_power_w), 1.0)
    )
    ledger_ok = ledger_ok and (
        abs(baseline.loss_bucket_reconciliation_residual_w) <= 1e-9
    )
    _record(
        results,
        metrics,
        "E01",
        "independent source input, losses, output, and energy close the ledger",
        ledger_ok,
        f"ledger_residual_w={baseline.ledger_residual_w:.12f}",
    )
    metrics["ledger_residual_w"] = baseline.ledger_residual_w
    metrics["loss_bucket_reconciliation_residual_w"] = (
        baseline.loss_bucket_reconciliation_residual_w
    )
    metrics["energy_residual_percent"] = baseline.energy_residual_percent

    filter_residual_ok = baseline.energy_residual_percent < 1.0
    _record(
        results,
        metrics,
        "E02",
        "independent filter energy residual stays below one percent",
        filter_residual_ok,
        f"filter_residual_percent={baseline.energy_residual_percent:.6f}",
    )
    metrics["filter_energy_residual_percent"] = baseline.energy_residual_percent

    high_events = (
        baseline.high_side_turn_on_transitions
        + baseline.high_side_turn_off_transitions
    )
    low_events = (
        baseline.low_side_turn_on_transitions
        + baseline.low_side_turn_off_transitions
    )
    expected_source_conduction = (
        baseline.thermal.high_side_hot_rds_on_ohm
        * baseline.high_side_rms_current_a**2
        + baseline.thermal.low_side_hot_rds_on_ohm
        * baseline.low_side_rms_current_a**2
    )
    expected_source_transition = (
        config.device.eoss_per_transition_j
        * (high_events + low_events)
        / period_s
        + 0.5
        * config.device.dc_bus_voltage_v**2
        * (
            config.device.high_side_output_capacitance_f
            * high_events
            / period_s
            + config.device.low_side_output_capacitance_f
            * low_events
            / period_s
        )
    )
    expected_dc_bus_input = (
        baseline.ideal_bridge_port_power_w
        + expected_source_conduction
        + expected_source_transition
    )
    source_reconciles = math.isclose(
        baseline.source_side_conduction_w,
        expected_source_conduction,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    source_reconciles = source_reconciles and math.isclose(
        baseline.source_side_transition_w,
        expected_source_transition,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    source_reconciles = source_reconciles and math.isclose(
        baseline.dc_bus_input_w,
        expected_dc_bus_input,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    source_reconciles = source_reconciles and math.isclose(
        baseline.total_input_power_w,
        baseline.dc_bus_input_w + baseline.gate_supply_power_w,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "E03",
        "source-side bus input reconciles waveform and event equations",
        source_reconciles,
        f"dc_bus_input_w={baseline.dc_bus_input_w:.12f}",
    )
    metrics["dc_bus_input_w"] = baseline.dc_bus_input_w
    metrics["source_side_conduction_w"] = baseline.source_side_conduction_w
    metrics["source_side_transition_w"] = baseline.source_side_transition_w

    thermal_ok = baseline.thermal.converged
    thermal_ok = thermal_ok and baseline.thermal.iterations < config.thermal.maximum_iterations
    thermal_ok = thermal_ok and (
        baseline.thermal.fixed_point_residual_c
        <= config.thermal.convergence_tolerance_c
    )
    _record(
        results,
        metrics,
        "T01",
        "temperature-dependent loss fixed point converges",
        thermal_ok,
        (
            f"iterations={baseline.thermal.iterations}, "
            f"residual_c={baseline.thermal.fixed_point_residual_c:.12f}"
        ),
    )
    metrics["thermal_iterations"] = baseline.thermal.iterations
    metrics["thermal_residual_c"] = baseline.thermal.fixed_point_residual_c

    ambient_c = config.thermal.ambient_temperature_c
    thermal_order_ok = (
        baseline.thermal.high_junction_temperature_c
        >= baseline.thermal.case_temperature_c
        >= ambient_c
    )
    thermal_order_ok = thermal_order_ok and (
        baseline.thermal.low_junction_temperature_c
        >= baseline.thermal.case_temperature_c
        >= ambient_c
    )
    thermal_order_ok = thermal_order_ok and (
        baseline.thermal.driver_temperature_c >= ambient_c
        and baseline.thermal.inductor_temperature_c >= ambient_c
    )
    _record(
        results,
        metrics,
        "T02",
        "junction, case, driver, inductor, and ambient order correctly",
        thermal_order_ok,
        (
            f"high_junction_c={baseline.thermal.high_junction_temperature_c:.6f}, "
            f"low_junction_c={baseline.thermal.low_junction_temperature_c:.6f}"
        ),
    )
    metrics["high_junction_temperature_c"] = (
        baseline.thermal.high_junction_temperature_c
    )
    metrics["low_junction_temperature_c"] = (
        baseline.thermal.low_junction_temperature_c
    )
    metrics["case_temperature_c"] = baseline.thermal.case_temperature_c

    hot_config = replace(
        config,
        device=replace(
            config.device,
            rds_temperature_coefficient_per_c=0.020,
        ),
    )
    hot = simulate_amplifier(hot_config)
    feedback_ok = (
        hot.thermal.high_side_hot_rds_on_ohm
        > baseline.thermal.high_side_hot_rds_on_ohm
    )
    feedback_ok = feedback_ok and (
        hot.thermal.low_side_hot_rds_on_ohm
        > baseline.thermal.low_side_hot_rds_on_ohm
    )
    feedback_ok = feedback_ok and (
        hot.thermal.high_junction_temperature_c
        > baseline.thermal.high_junction_temperature_c
    )
    _record(
        results,
        metrics,
        "T03",
        "a larger Rds-on temperature coefficient feeds back into heat",
        feedback_ok,
        (
            f"baseline_rds_mohm="
            f"{baseline.thermal.high_side_hot_rds_on_ohm * 1000:.6f}, "
            f"hot_rds_mohm={hot.thermal.high_side_hot_rds_on_ohm * 1000:.6f}"
        ),
    )
    metrics["hot_rds_on_mohm"] = (
        hot.thermal.high_side_hot_rds_on_ohm * 1000.0
    )

    warm_config = replace(
        config,
        thermal=replace(
            config.thermal,
            ambient_temperature_c=ambient_c + 10.0,
        ),
    )
    warm = simulate_amplifier(warm_config)
    ambient_feedback_ok = (
        warm.thermal.high_junction_temperature_c
        > baseline.thermal.high_junction_temperature_c
    )
    ambient_feedback_ok = ambient_feedback_ok and (
        warm.thermal.low_junction_temperature_c
        > baseline.thermal.low_junction_temperature_c
    )
    _record(
        results,
        metrics,
        "T04",
        "a higher ambient temperature raises both junction temperatures",
        ambient_feedback_ok,
        (
            f"baseline_high_c="
            f"{baseline.thermal.high_junction_temperature_c:.6f}, "
            f"warm_high_c={warm.thermal.high_junction_temperature_c:.6f}"
        ),
    )

    effective_case_path = 1.0 / (
        1.0 / config.thermal.case_to_ambient_c_per_w
        + 1.0 / config.thermal.ambient_convection_c_per_w
    )
    high_thermal_loss_w = (
        baseline.losses.high_side.conduction_w
        + baseline.losses.high_side.eoss_w
        + baseline.losses.high_side.output_capacitance_w
    )
    low_thermal_loss_w = (
        baseline.losses.low_side.conduction_w
        + baseline.losses.low_side.eoss_w
        + baseline.losses.low_side.output_capacitance_w
    )
    expected_case_temperature_c = ambient_c + (
        high_thermal_loss_w + low_thermal_loss_w
    ) * effective_case_path
    expected_high_junction_c = (
        expected_case_temperature_c
        + high_thermal_loss_w * config.thermal.junction_to_case_c_per_w
    )
    expected_low_junction_c = (
        expected_case_temperature_c
        + low_thermal_loss_w * config.thermal.junction_to_case_c_per_w
    )
    thermal_topology_ok = math.isclose(
        baseline.thermal.effective_case_to_ambient_c_per_w,
        effective_case_path,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    thermal_topology_ok = thermal_topology_ok and math.isclose(
        baseline.thermal.case_temperature_c,
        expected_case_temperature_c,
        rel_tol=1e-12,
        abs_tol=1e-6,
    )
    thermal_topology_ok = thermal_topology_ok and math.isclose(
        baseline.thermal.high_junction_temperature_c,
        expected_high_junction_c,
        rel_tol=1e-12,
        abs_tol=1e-6,
    )
    thermal_topology_ok = thermal_topology_ok and math.isclose(
        baseline.thermal.low_junction_temperature_c,
        expected_low_junction_c,
        rel_tol=1e-12,
        abs_tol=1e-6,
    )
    _record(
        results,
        metrics,
        "T05",
        "case path and per-device junction equations match the thermal model",
        thermal_topology_ok,
        (
            f"effective_case_path_c_per_w="
            f"{baseline.thermal.effective_case_to_ambient_c_per_w:.9f}"
        ),
    )
    metrics["effective_case_to_ambient_c_per_w"] = (
        baseline.thermal.effective_case_to_ambient_c_per_w
    )

    loads = sweep_loads(config, [4.0, 8.0, 16.0])
    load_powers = [result.output_power_w for result in loads]
    load_order = all(
        load_powers[index] > load_powers[index + 1]
        for index in range(len(load_powers) - 1)
    )
    _record(
        results,
        metrics,
        "S01",
        "load sweep output power falls as resistance rises",
        load_order,
        ", ".join(
            f"{result.config.load_resistance_ohm:.1f}ohm="
            f"{result.output_power_w:.6f}W"
            for result in loads
        ),
    )
    metrics["load_sweep_cases"] = len(loads)

    levels = sweep_output_levels(config, [0.2, 0.4, 0.6, 0.8])
    level_powers = [result.output_power_w for result in levels]
    level_order = all(
        level_powers[index] < level_powers[index + 1]
        for index in range(len(level_powers) - 1)
    )
    _record(
        results,
        metrics,
        "S02",
        "output-level sweep power rises with input amplitude",
        level_order,
        ", ".join(
            f"{result.config.input_amplitude:.1f}={result.output_power_w:.6f}W"
            for result in levels
        ),
    )
    metrics["level_sweep_cases"] = len(levels)

    finite_fields = (
        baseline.output_rms_v,
        baseline.output_power_w,
        baseline.total_input_power_w,
        baseline.efficiency_percent,
        baseline.output_thd_percent,
        baseline.output_dc_offset_v,
        baseline.thermal.high_junction_temperature_c,
        baseline.thermal.low_junction_temperature_c,
    )
    finite_ok = all(math.isfinite(value) for value in finite_fields)
    _record(
        results,
        metrics,
        "Q01",
        "all headline model results are finite",
        finite_ok,
        f"efficiency_percent={baseline.efficiency_percent:.6f}",
    )
    metrics["efficiency_percent"] = baseline.efficiency_percent
    metrics["output_thd_percent"] = baseline.output_thd_percent
    metrics["output_dc_offset_v"] = baseline.output_dc_offset_v
    metrics["total_input_power_w"] = baseline.total_input_power_w

    invalid_amplitude_rejected = False
    try:
        replace(config, input_amplitude=1.1)
    except ValueError:
        invalid_amplitude_rejected = True
    _record(
        results,
        metrics,
        "Q02",
        "invalid normalized input amplitude is rejected",
        invalid_amplitude_rejected,
        "input_amplitude=1.1 raises ValueError",
    )

    invalid_ratio_rejected = False
    try:
        replace(
            config,
            device=replace(config.device, switching_frequency_hz=100_500.0),
        )
    except ValueError:
        invalid_ratio_rejected = True
    _record(
        results,
        metrics,
        "Q03",
        "a non-integer carrier-to-audio ratio is rejected",
        invalid_ratio_rejected,
        "switching/audio=100.5 raises ValueError",
    )

    no_core = simulate_amplifier(
        replace(
            config,
            filter=replace(config.filter, core_loss_coefficient=0.0),
        )
    )
    no_core_ok = no_core.losses.inductor_core_w == 0.0
    no_core_ok = no_core_ok and (
        no_core.core_equivalent_resistance_ohm == 0.0
    )
    _record(
        results,
        metrics,
        "Q04",
        "zero core coefficient removes the core-loss bucket",
        no_core_ok,
        f"zero_coefficient_core_loss_w={no_core.losses.inductor_core_w:.9f}",
    )

    event_balance_ok = (
        abs(
            baseline.high_side_turn_on_transitions
            - baseline.high_side_turn_off_transitions
        )
        <= 1
    )
    event_balance_ok = event_balance_ok and (
        abs(
            baseline.low_side_turn_on_transitions
            - baseline.low_side_turn_off_transitions
        )
        <= 1
    )
    _record(
        results,
        metrics,
        "Q05",
        "each device has balanced turn-on and turn-off events",
        event_balance_ok,
        (
            f"high={baseline.high_side_turn_on_transitions}/"
            f"{baseline.high_side_turn_off_transitions}, "
            f"low={baseline.low_side_turn_on_transitions}/"
            f"{baseline.low_side_turn_off_transitions}"
        ),
    )
    metrics["high_side_transitions"] = (
        baseline.high_side_turn_on_transitions
        + baseline.high_side_turn_off_transitions
    )
    metrics["low_side_transitions"] = (
        baseline.low_side_turn_on_transitions
        + baseline.low_side_turn_off_transitions
    )

    no_gate = simulate_amplifier(
        replace(
            config,
            device=replace(config.device, total_gate_charge_coulomb=0.0),
        )
    )
    no_gate_ok = no_gate.losses.gate_drive_w == 0.0
    no_gate_ok = no_gate_ok and no_gate.gate_supply_power_w == 0.0
    _record(
        results,
        metrics,
        "Q06",
        "zero gate charge removes the gate-drive supply loss",
        no_gate_ok,
        f"zero_charge_gate_w={no_gate.losses.gate_drive_w:.9f}",
    )

    expected_efficiency = (
        100.0
        * baseline.output_power_w
        / baseline.total_input_power_w
        if baseline.total_input_power_w > 0.0
        else 0.0
    )
    efficiency_matches = math.isclose(
        baseline.efficiency_percent,
        expected_efficiency,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "Q07",
        "simulated efficiency equals output power divided by total input",
        efficiency_matches,
        f"efficiency_percent={baseline.efficiency_percent:.6f}",
    )

    expected_storage_rate = (
        baseline.final_stored_energy_j - baseline.initial_stored_energy_j
    ) * config.audio_frequency_hz
    storage_matches = math.isclose(
        baseline.energy_storage_rate_w,
        expected_storage_rate,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )
    _record(
        results,
        metrics,
        "Q08",
        "LC stored-energy rate follows the endpoint energy change",
        storage_matches,
        f"energy_storage_rate_w={baseline.energy_storage_rate_w:.12f}",
    )
    metrics["energy_storage_rate_w"] = baseline.energy_storage_rate_w

    fine = simulate_amplifier(
        replace(config, oversample_per_switch=2 * config.oversample_per_switch)
    )
    integration_convergence_ok = (
        abs(fine.energy_residual_w) < abs(baseline.energy_residual_w)
    )
    _record(
        results,
        metrics,
        "Q09",
        "doubling integration resolution reduces the filter energy residual",
        integration_convergence_ok,
        (
            f"baseline_residual_w={baseline.energy_residual_w:.12f}, "
            f"fine_residual_w={fine.energy_residual_w:.12f}"
        ),
    )
    metrics["fine_filter_energy_residual_w"] = fine.energy_residual_w

    minimum_oversampling = simulate_amplifier(
        replace(config, oversample_per_switch=16)
    )
    minimum_oversampling_ok = minimum_oversampling.output_power_w > 0.0
    minimum_oversampling_ok = minimum_oversampling_ok and math.isfinite(
        minimum_oversampling.output_thd_percent
    )
    minimum_oversampling_ok = minimum_oversampling_ok and (
        minimum_oversampling.output_thd_fundamental_bin == 1
    )
    _record(
        results,
        metrics,
        "Q10",
        "minimum permitted oversampling produces a valid finite result",
        minimum_oversampling_ok,
        (
            f"oversample=16, "
            f"output_power_w={minimum_oversampling.output_power_w:.9f}"
        ),
    )

    thd_metadata_ok = baseline.output_thd_fundamental_bin == 1
    thd_metadata_ok = thd_metadata_ok and (
        0 < baseline.output_thd_harmonic_count <= 9
    )
    thd_metadata_ok = thd_metadata_ok and math.isfinite(
        baseline.output_thd_percent
    )
    thd_metadata_ok = thd_metadata_ok and baseline.output_thd_percent >= 0.0
    _record(
        results,
        metrics,
        "Q11",
        "THD uses the audio fundamental and a Nyquist-safe harmonic set",
        thd_metadata_ok,
        (
            f"fundamental_bin={baseline.output_thd_fundamental_bin}, "
            f"harmonics={baseline.output_thd_harmonic_count}, "
            f"thd_percent={baseline.output_thd_percent:.6f}"
        ),
    )
    metrics["output_thd_fundamental_bin"] = (
        baseline.output_thd_fundamental_bin
    )
    metrics["output_thd_harmonic_count"] = baseline.output_thd_harmonic_count

    invalid_integer_fields_rejected = True
    invalid_integer_inputs = (
        {"oversample_per_switch": 16.0},
        {"transient_audio_cycles": 4.0},
        {"oversample_per_switch": True},
    )
    for invalid_values in invalid_integer_inputs:
        try:
            replace(config, **invalid_values)
        except ValueError:
            continue
        invalid_integer_fields_rejected = False
    _record(
        results,
        metrics,
        "Q12",
        "integer-valued configuration fields reject floats and bools",
        invalid_integer_fields_rejected,
        "oversample=16.0, transient=4.0, and bool inputs raise ValueError",
    )

    return results, metrics


def generate_figures(
    config: AmplifierConfig,
    baseline: SimulationResult,
) -> list[Path]:
    """Generate deterministic loss, sweep, and thermal figures."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir = Path(__file__).resolve().parent / "docs" / "img"
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    loss_names = [
        "Gate drive",
        "MOSFET conduction",
        "Eoss",
        "Output C",
        "Inductor copper",
        "Inductor core",
        "Capacitor ESR",
    ]
    loss_values = [
        baseline.losses.gate_drive_w,
        baseline.losses.mosfet_conduction_w,
        baseline.losses.switching_eoss_w,
        baseline.losses.output_capacitance_w,
        baseline.losses.inductor_copper_w,
        baseline.losses.inductor_core_w,
        baseline.losses.capacitor_esr_w,
    ]
    figure, axis = plt.subplots(figsize=(9.0, 5.2))
    axis.bar(loss_names, loss_values, color="#3973ac")
    axis.set_ylabel("Power (W)")
    axis.set_title("Synthetic Class-D loss buckets")
    axis.tick_params(axis="x", rotation=28)
    figure.tight_layout()
    loss_path = output_dir / "loss_breakdown.png"
    figure.savefig(loss_path, dpi=150)
    plt.close(figure)
    written.append(loss_path)

    loads = sweep_loads(config, [4.0, 8.0, 16.0])
    levels = sweep_output_levels(config, [0.2, 0.4, 0.6, 0.8])
    figure, axes = plt.subplots(1, 2, figsize=(10.0, 4.4))
    axes[0].plot(
        [result.config.load_resistance_ohm for result in loads],
        [result.output_power_w for result in loads],
        marker="o",
    )
    axes[0].set_xlabel("Load resistance (ohm)")
    axes[0].set_ylabel("Output power (W)")
    axes[0].set_title("Load sweep")
    axes[1].plot(
        [result.config.input_amplitude for result in levels],
        [result.output_power_w for result in levels],
        marker="o",
    )
    axes[1].set_xlabel("Normalized input amplitude")
    axes[1].set_ylabel("Output power (W)")
    axes[1].set_title("Output-level sweep")
    figure.suptitle("Synthetic model sweeps (simulated, open source)")
    figure.tight_layout()
    sweep_path = output_dir / "sweeps.png"
    figure.savefig(sweep_path, dpi=150)
    plt.close(figure)
    written.append(sweep_path)

    figure, axes = plt.subplots(1, 2, figsize=(10.0, 4.4))
    axes[0].plot(
        [result.config.load_resistance_ohm for result in loads],
        [result.efficiency_percent for result in loads],
        marker="o",
    )
    axes[0].set_xlabel("Load resistance (ohm)")
    axes[0].set_ylabel("Simulated efficiency (%)")
    axes[0].set_title("Efficiency versus load")
    axes[1].plot(
        [result.config.input_amplitude for result in levels],
        [result.efficiency_percent for result in levels],
        marker="o",
    )
    axes[1].set_xlabel("Normalized input amplitude")
    axes[1].set_ylabel("Simulated efficiency (%)")
    axes[1].set_title("Efficiency versus output level")
    figure.suptitle("Synthetic model efficiency (simulated, open source)")
    figure.tight_layout()
    efficiency_path = output_dir / "efficiency_sweep.png"
    figure.savefig(efficiency_path, dpi=150)
    plt.close(figure)
    written.append(efficiency_path)

    figure, axis = plt.subplots(figsize=(8.0, 4.8))
    axis.plot(
        [result.config.load_resistance_ohm for result in loads],
        [result.thermal.high_junction_temperature_c for result in loads],
        marker="o",
        label="High-side junction",
    )
    axis.plot(
        [result.config.load_resistance_ohm for result in loads],
        [result.thermal.low_junction_temperature_c for result in loads],
        marker="s",
        label="Low-side junction",
    )
    axis.set_xlabel("Load resistance (ohm)")
    axis.set_ylabel("Temperature (C)")
    axis.set_title("Synthetic thermal feedback")
    axis.legend()
    figure.tight_layout()
    thermal_path = output_dir / "thermal_feedback.png"
    figure.savefig(thermal_path, dpi=150)
    plt.close(figure)
    written.append(thermal_path)

    return written


def print_configuration(config: AmplifierConfig) -> None:
    """Print every synthetic parameter and the implemented model equations."""
    print("configuration (synthetic assumptions):")
    print(
        "  bus: "
        f"dc_bus_voltage_v={config.device.dc_bus_voltage_v} V "
        "(rail-to-rail; rails are +/-Vbus/2)"
    )
    print(
        "  switching: "
        f"switching_frequency_hz={config.device.switching_frequency_hz} Hz"
    )
    print(
        "  devices: "
        f"rds_on_25c_ohm={config.device.rds_on_25c_ohm}, "
        f"rds_temperature_coefficient_per_c="
        f"{config.device.rds_temperature_coefficient_per_c}"
    )
    print(
        "  gate drive: "
        f"total_gate_charge_coulomb={config.device.total_gate_charge_coulomb} C, "
        f"gate_drive_voltage_v={config.device.gate_drive_voltage_v} V"
    )
    print(
        "  device losses: "
        f"eoss_per_transition_j={config.device.eoss_per_transition_j} J, "
        f"high_side_output_capacitance_f="
        f"{config.device.high_side_output_capacitance_f} F, "
        f"low_side_output_capacitance_f="
        f"{config.device.low_side_output_capacitance_f} F"
    )
    print(
        "  filter: "
        f"inductance_h={config.filter.inductance_h} H, "
        f"series_resistance_ohm={config.filter.series_resistance_ohm} ohm, "
        f"capacitance_f={config.filter.capacitance_f} F, "
        f"esr_ohm={config.filter.esr_ohm} ohm"
    )
    print(
        "  core proxy: "
        f"turns={config.filter.turns}, "
        f"core_area_m2={config.filter.core_area_m2} m^2, "
        f"core_volume_m3={config.filter.core_volume_m3} m^3, "
        f"core_loss_coefficient={config.filter.core_loss_coefficient}"
    )
    print(
        "  core exponents: "
        f"core_frequency_exponent={config.filter.core_frequency_exponent}, "
        f"core_flux_exponent={config.filter.core_flux_exponent}"
    )
    print(
        "  thermal: "
        f"ambient_temperature_c={config.thermal.ambient_temperature_c} C, "
        f"junction_to_case_c_per_w="
        f"{config.thermal.junction_to_case_c_per_w}, "
        f"case_to_ambient_c_per_w="
        f"{config.thermal.case_to_ambient_c_per_w}, "
        f"ambient_convection_c_per_w="
        f"{config.thermal.ambient_convection_c_per_w}, "
        f"driver_to_ambient_c_per_w="
        f"{config.thermal.driver_to_ambient_c_per_w}, "
        f"inductor_to_ambient_c_per_w="
        f"{config.thermal.inductor_to_ambient_c_per_w}, "
        f"convergence_tolerance_c={config.thermal.convergence_tolerance_c}, "
        f"maximum_iterations={config.thermal.maximum_iterations}"
    )
    print(
        "  solver: "
        f"core_loss_iteration_limit={config.core_loss_iteration_limit}, "
        f"core_loss_relative_tolerance={config.core_loss_relative_tolerance}, "
        f"energy_closure_tolerance_relative="
        f"{config.energy_closure_tolerance_relative}"
    )
    print(
        "  waveform and load: "
        f"load_resistance_ohm={config.load_resistance_ohm} ohm, "
        f"audio_frequency_hz={config.audio_frequency_hz} Hz, "
        f"input_amplitude={config.input_amplitude}, "
        f"oversample_per_switch={config.oversample_per_switch}, "
        f"transient_audio_cycles={config.transient_audio_cycles}, "
        f"carrier_phase_offset={config.carrier_phase_offset}"
    )
    print("model equations (implemented exactly as shown):")
    print("  bridge rails = +Vbus/2 and -Vbus/2; Vbus is rail-to-rail")
    print("  v_switch = state * Vbus/2")
    print("  Rds(T) = Rds25 * (1 + alpha * (T - 25 C))")
    print("  P_cond = Rds(T) * I_rms,conduction^2 * conduction_duty")
    print("  P_gate = Qg * Vdrive * gate_on_rate")
    print("  P_Eoss = Eoss_per_transition * transition_rate")
    print("  P_Cout = 0.5 * Cout * Vbus^2 * transition_rate")
    print("  B_pk-pk = L * DeltaI / (turns * core_area)")
    print("  P_core = k_core * f_switch^frequency_exponent * B^flux_exponent * core_volume")
    print("  i_C = (R_load * i_L - v_C) / (R_load + R_ESR)")
    print("  v_out = v_C + R_ESR * i_C")
    print("  L * di_L/dt = v_switch - R_series,total * i_L - v_out")
    print("  C * dv_C/dt = i_C")
    print("  R_series,total = R_copper + R_core,equivalent")
    print("  P_bridge_ideal = mean(v_switch * i_L) over one audio cycle")
    print("  P_bus = P_bridge_ideal + P_cond,source + P_Eoss,source + P_Cout,source")
    print("  P_total_input = P_bus + P_gate")
    print("  ledger residual = P_total_input - P_output - P_losses - dE_LC/dt")
    print("  R_case,ambient,effective = 1 / (1/R_case_ambient + 1/R_conv)")
    print("  T_case = T_ambient + (P_high_device + P_low_device) * R_case,ambient,effective")
    print("  T_junction = T_case + P_device * R_junction_case")
    print("  THD = sqrt(sum(h=2..10, V_h^2)) / V_1")
    print("  zero PWM state: abstract lossless clamp carries i_L and adds no device loss")


def print_report(
    results: list[CheckResult],
    metrics: dict[str, int | float | str],
) -> None:
    """Print the deterministic check table and machine-readable metrics."""
    print("Class-D amplifier loss and thermal calculator - deterministic validation")
    print("configuration: synthetic half-bridge, LC filter, and thermal assumptions")
    print("model scope: reduced-order simulation; no hardware or vendor-device data")
    sections = {
        "P": "[1] PWM, half-bridge, and waveform checks",
        "L": "[2] Explicit loss-bucket and device-accounting checks",
        "E": "[3] Independent energy-ledger checks",
        "T": "[4] Thermal fixed-point checks",
        "S": "[5] Parametric sweep checks",
        "Q": "[6] Boundary and configuration checks",
    }
    current_section = ""
    for result in results:
        section = sections[result.check_id[0]]
        if section != current_section:
            print(section)
            current_section = section
        status = "PASS" if result.passed else "FAIL"
        print(
            f"  {result.check_id} {result.description:<58s} "
            f"{result.detail:<48s} {status}"
        )
    for key, value in metrics.items():
        print(f"METRIC {key} {value}")
    passed_count = sum(result.passed for result in results)
    print(f"{passed_count}/{len(results)} checks passed")
    if passed_count != len(results):
        raise ValidationError(f"{len(results) - passed_count} validation checks failed")


def main() -> int:
    config = AmplifierConfig()
    results, metrics = run_checks()
    print_configuration(config)
    print_report(results, metrics)
    figure_paths = generate_figures(config, simulate_amplifier(config))
    for path in figure_paths:
        print(f"FIGURE {path.relative_to(Path(__file__).resolve().parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

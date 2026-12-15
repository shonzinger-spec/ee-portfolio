"""Focused unit and regression tests for the synthetic Class-D model."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from class_d_amp import (
    AmplifierConfig,
    DeviceParameters,
    FilterParameters,
    ThermalParameters,
    simulate_amplifier,
    sweep_loads,
    sweep_output_levels,
)
from class_d_amp import model as model_module


@pytest.fixture(scope="module")
def config() -> AmplifierConfig:
    return AmplifierConfig()


@pytest.fixture(scope="module")
def baseline(config: AmplifierConfig):
    return simulate_amplifier(config)


@pytest.fixture(scope="module")
def scenarios(config: AmplifierConfig):
    return {
        "zero": simulate_amplifier(replace(config, input_amplitude=0.0)),
        "hot": simulate_amplifier(
            replace(
                config,
                device=replace(
                    config.device,
                    rds_temperature_coefficient_per_c=0.020,
                ),
            )
        ),
        "warm": simulate_amplifier(
            replace(
                config,
                thermal=replace(
                    config.thermal,
                    ambient_temperature_c=config.thermal.ambient_temperature_c + 10.0,
                ),
            )
        ),
        "no_core": simulate_amplifier(
            replace(
                config,
                filter=replace(config.filter, core_loss_coefficient=0.0),
            )
        ),
        "loads": sweep_loads(config, [4.0, 8.0, 16.0]),
        "levels": sweep_output_levels(config, [0.2, 0.4, 0.6, 0.8]),
    }


def test_default_configuration_is_self_consistent(config: AmplifierConfig) -> None:
    ratio = config.device.switching_frequency_hz / config.audio_frequency_hz
    assert ratio == config.switch_cycles_per_audio_cycle
    assert config.switch_cycles_per_audio_cycle == 100
    assert config.oversample_per_switch % 2 == 0


def test_nonpositive_load_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="load resistance"):
        replace(config, load_resistance_ohm=0.0)


def test_nonpositive_audio_frequency_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="audio frequency"):
        replace(config, audio_frequency_hz=0.0)


def test_out_of_range_amplitude_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="input amplitude"):
        replace(config, input_amplitude=1.01)


def test_odd_oversample_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="even"):
        replace(config, oversample_per_switch=17)


def test_short_transient_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="transient"):
        replace(config, transient_audio_cycles=3)


def test_noninteger_oversample_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="integer"):
        replace(config, oversample_per_switch=16.0)


def test_noninteger_transient_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="integer"):
        replace(config, transient_audio_cycles=4.0)


def test_boolean_integer_fields_are_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="integer"):
        replace(config, oversample_per_switch=True)
    with pytest.raises(ValueError, match="integer"):
        replace(config, transient_audio_cycles=True)


def test_noninteger_carrier_ratio_is_rejected(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="integer multiple"):
        replace(
            config,
            device=replace(config.device, switching_frequency_hz=100_500.0),
        )


def test_negative_device_parameter_is_rejected() -> None:
    with pytest.raises(ValueError, match="eoss"):
        DeviceParameters(eoss_per_transition_j=-1.0)


def test_negative_filter_parameter_is_rejected() -> None:
    with pytest.raises(ValueError, match="esr"):
        FilterParameters(esr_ohm=-0.1)


def test_negative_thermal_parameter_is_rejected() -> None:
    with pytest.raises(ValueError, match="junction"):
        ThermalParameters(junction_to_case_c_per_w=-0.1)


def test_simulate_rejects_wrong_config_type() -> None:
    with pytest.raises(TypeError, match="AmplifierConfig"):
        simulate_amplifier(object())  # type: ignore[arg-type]


def test_pwm_contains_all_three_levels(baseline) -> None:
    assert baseline.pwm_levels == (-1, 0, 1)


def test_both_devices_have_positive_rms_current(baseline) -> None:
    assert baseline.high_side_rms_current_a > 0.0
    assert baseline.low_side_rms_current_a > 0.0
    assert baseline.peak_inductor_current_a > max(
        baseline.high_side_rms_current_a,
        baseline.low_side_rms_current_a,
    )


def test_zero_input_has_zero_output_and_losses(scenarios) -> None:
    zero = scenarios["zero"]
    assert zero.output_power_w == 0.0
    assert zero.output_rms_v == 0.0
    assert zero.losses.total_w == 0.0
    assert zero.losses.gate_drive_w == 0.0
    assert zero.losses.mosfet_conduction_w == 0.0
    assert zero.losses.switching_eoss_w == 0.0
    assert zero.losses.output_capacitance_w == 0.0
    assert zero.losses.inductor_core_w == 0.0


def test_nonzero_input_has_positive_output(baseline) -> None:
    assert baseline.output_power_w > 0.0
    assert baseline.output_rms_v > 0.0
    assert baseline.total_input_power_w > 0.0


def test_simulation_is_deterministic(config: AmplifierConfig, baseline) -> None:
    repeated = simulate_amplifier(config)
    assert repeated == baseline


def test_all_loss_buckets_are_nonnegative(baseline) -> None:
    values = (
        baseline.losses.gate_drive_w,
        baseline.losses.mosfet_conduction_w,
        baseline.losses.switching_eoss_w,
        baseline.losses.output_capacitance_w,
        baseline.losses.inductor_copper_w,
        baseline.losses.inductor_core_w,
        baseline.losses.capacitor_esr_w,
        baseline.losses.high_side.conduction_w,
        baseline.losses.low_side.conduction_w,
        baseline.losses.high_side.gate_drive_w,
        baseline.losses.low_side.gate_drive_w,
        baseline.losses.high_side.eoss_w,
        baseline.losses.low_side.eoss_w,
        baseline.losses.high_side.output_capacitance_w,
        baseline.losses.low_side.output_capacitance_w,
    )
    assert all(value >= 0.0 for value in values)


def test_aggregate_losses_equal_device_sums(baseline) -> None:
    assert math.isclose(
        baseline.losses.gate_drive_w,
        baseline.losses.high_side.gate_drive_w
        + baseline.losses.low_side.gate_drive_w,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.mosfet_conduction_w,
        baseline.losses.high_side.conduction_w
        + baseline.losses.low_side.conduction_w,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.switching_eoss_w,
        baseline.losses.high_side.eoss_w
        + baseline.losses.low_side.eoss_w,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.output_capacitance_w,
        baseline.losses.high_side.output_capacitance_w
        + baseline.losses.low_side.output_capacitance_w,
        rel_tol=1e-12,
    )


def test_total_loss_equals_bucket_sum(baseline) -> None:
    expected = (
        baseline.losses.gate_drive_w
        + baseline.losses.mosfet_conduction_w
        + baseline.losses.switching_eoss_w
        + baseline.losses.output_capacitance_w
        + baseline.losses.inductor_copper_w
        + baseline.losses.inductor_core_w
        + baseline.losses.capacitor_esr_w
    )
    assert math.isclose(baseline.losses.total_w, expected, rel_tol=1e-12)


def test_each_device_total_equals_its_buckets(baseline) -> None:
    for device in (baseline.losses.high_side, baseline.losses.low_side):
        expected = (
            device.conduction_w
            + device.gate_drive_w
            + device.eoss_w
            + device.output_capacitance_w
        )
        assert math.isclose(device.total_w, expected, rel_tol=1e-12)


def test_gate_drive_follows_equation(config: AmplifierConfig, baseline) -> None:
    period_s = 1.0 / config.audio_frequency_hz
    expected_high = (
        config.device.total_gate_charge_coulomb
        * config.device.gate_drive_voltage_v
        * baseline.high_side_turn_on_transitions
        / period_s
    )
    expected_low = (
        config.device.total_gate_charge_coulomb
        * config.device.gate_drive_voltage_v
        * baseline.low_side_turn_on_transitions
        / period_s
    )
    assert math.isclose(
        baseline.losses.high_side.gate_drive_w,
        expected_high,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.low_side.gate_drive_w,
        expected_low,
        rel_tol=1e-12,
    )


def test_eoss_follows_transition_equation(config: AmplifierConfig, baseline) -> None:
    period_s = 1.0 / config.audio_frequency_hz
    high_events = (
        baseline.high_side_turn_on_transitions
        + baseline.high_side_turn_off_transitions
    )
    low_events = (
        baseline.low_side_turn_on_transitions
        + baseline.low_side_turn_off_transitions
    )
    assert math.isclose(
        baseline.losses.high_side.eoss_w,
        config.device.eoss_per_transition_j * high_events / period_s,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.low_side.eoss_w,
        config.device.eoss_per_transition_j * low_events / period_s,
        rel_tol=1e-12,
    )


def test_output_capacitance_follows_transition_equation(
    config: AmplifierConfig,
    baseline,
) -> None:
    period_s = 1.0 / config.audio_frequency_hz
    high_events = (
        baseline.high_side_turn_on_transitions
        + baseline.high_side_turn_off_transitions
    )
    low_events = (
        baseline.low_side_turn_on_transitions
        + baseline.low_side_turn_off_transitions
    )
    expected_high = (
        0.5
        * config.device.high_side_output_capacitance_f
        * config.device.dc_bus_voltage_v**2
        * high_events
        / period_s
    )
    expected_low = (
        0.5
        * config.device.low_side_output_capacitance_f
        * config.device.dc_bus_voltage_v**2
        * low_events
        / period_s
    )
    assert math.isclose(
        baseline.losses.high_side.output_capacitance_w,
        expected_high,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.low_side.output_capacitance_w,
        expected_low,
        rel_tol=1e-12,
    )


def test_core_loss_follows_empirical_law(config: AmplifierConfig, baseline) -> None:
    expected = (
        config.filter.core_loss_coefficient
        * config.device.switching_frequency_hz
        ** config.filter.core_frequency_exponent
        * baseline.core_flux_density_t**config.filter.core_flux_exponent
        * config.filter.core_volume_m3
    )
    assert math.isclose(baseline.core_loss_proxy_w, expected, rel_tol=1e-12)
    assert baseline.core_flux_density_t > 0.0
    assert baseline.core_converged


def test_zero_core_coefficient_removes_core_loss(scenarios) -> None:
    no_core = scenarios["no_core"]
    assert no_core.losses.inductor_core_w == 0.0
    assert no_core.core_loss_proxy_w == 0.0
    assert no_core.core_equivalent_resistance_ohm == 0.0


def test_energy_ledger_closes(baseline) -> None:
    assert baseline.energy_closure_passed
    assert abs(baseline.ledger_residual_w) <= (
        baseline.config.energy_closure_tolerance_relative
        * max(abs(baseline.total_input_power_w), 1.0)
    )


def test_ledger_residual_matches_filter_residual(baseline) -> None:
    assert math.isclose(
        baseline.ledger_residual_w,
        baseline.energy_residual_w,
        rel_tol=1e-12,
        abs_tol=1e-12,
    )
    assert abs(baseline.loss_bucket_reconciliation_residual_w) <= 1e-9
    assert baseline.energy_residual_percent < 1.0


def test_thermal_fixed_point_converges(config: AmplifierConfig, baseline) -> None:
    assert baseline.thermal.converged
    assert baseline.thermal.iterations < config.thermal.maximum_iterations
    assert (
        baseline.thermal.fixed_point_residual_c
        <= config.thermal.convergence_tolerance_c
    )


def test_thermal_temperatures_are_ordered(config: AmplifierConfig, baseline) -> None:
    ambient = config.thermal.ambient_temperature_c
    assert baseline.thermal.high_junction_temperature_c >= baseline.thermal.case_temperature_c
    assert baseline.thermal.low_junction_temperature_c >= baseline.thermal.case_temperature_c
    assert baseline.thermal.case_temperature_c >= ambient
    assert baseline.thermal.driver_temperature_c >= ambient
    assert baseline.thermal.inductor_temperature_c >= ambient


def test_rds_temperature_coefficient_feeds_back(scenarios) -> None:
    baseline = simulate_amplifier(AmplifierConfig())
    hot = scenarios["hot"]
    assert hot.thermal.high_side_hot_rds_on_ohm > baseline.thermal.high_side_hot_rds_on_ohm
    assert hot.thermal.low_side_hot_rds_on_ohm > baseline.thermal.low_side_hot_rds_on_ohm
    assert (
        hot.thermal.high_junction_temperature_c
        > baseline.thermal.high_junction_temperature_c
    )


def test_ambient_temperature_feeds_back(scenarios) -> None:
    baseline = simulate_amplifier(AmplifierConfig())
    warm = scenarios["warm"]
    assert (
        warm.thermal.high_junction_temperature_c
        > baseline.thermal.high_junction_temperature_c
    )
    assert (
        warm.thermal.low_junction_temperature_c
        > baseline.thermal.low_junction_temperature_c
    )


def test_load_sweep_has_expected_direction(scenarios) -> None:
    powers = [result.output_power_w for result in scenarios["loads"]]
    assert powers[0] > powers[1] > powers[2]


def test_output_level_sweep_has_expected_direction(scenarios) -> None:
    powers = [result.output_power_w for result in scenarios["levels"]]
    assert powers[0] < powers[1] < powers[2] < powers[3]


def test_sweeps_reject_empty_lists(config: AmplifierConfig) -> None:
    with pytest.raises(ValueError, match="load"):
        sweep_loads(config, [])
    with pytest.raises(ValueError, match="input amplitude"):
        sweep_output_levels(config, [])


def test_result_serialization_contains_headline_fields(baseline) -> None:
    payload = baseline.as_dict()
    assert payload["pwm_levels"] == [-1, 0, 1]
    assert payload["losses"]["total_w"] == baseline.losses.total_w
    assert payload["thermal"]["converged"] is True
    assert payload["energy_closure_passed"] is True


def test_headline_quality_metrics_are_finite(baseline) -> None:
    values = (
        baseline.output_thd_percent,
        baseline.output_dc_offset_v,
        baseline.efficiency_percent,
        baseline.energy_residual_w,
    )
    assert all(math.isfinite(value) for value in values)


def test_transition_counts_are_balanced(baseline) -> None:
    assert abs(
        baseline.high_side_turn_on_transitions
        - baseline.high_side_turn_off_transitions
    ) <= 1
    assert abs(
        baseline.low_side_turn_on_transitions
        - baseline.low_side_turn_off_transitions
    ) <= 1


def test_conduction_loss_includes_measured_duty_factor(baseline) -> None:
    expected_high = (
        baseline.thermal.high_side_hot_rds_on_ohm
        * baseline.high_side_conduction_interval_rms_current_a**2
        * baseline.high_side_conduction_duty_factor
    )
    expected_low = (
        baseline.thermal.low_side_hot_rds_on_ohm
        * baseline.low_side_conduction_interval_rms_current_a**2
        * baseline.low_side_conduction_duty_factor
    )
    assert math.isclose(
        baseline.losses.high_side.conduction_w,
        expected_high,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.losses.low_side.conduction_w,
        expected_low,
        rel_tol=1e-12,
    )


def test_state_duties_partition_and_zero_state_uses_abstract_clamp(
    baseline,
) -> None:
    duty_sum = (
        baseline.high_side_conduction_duty_factor
        + baseline.low_side_conduction_duty_factor
        + baseline.zero_state_lossless_clamp_duty_factor
    )
    assert math.isclose(duty_sum, 1.0, rel_tol=0.0, abs_tol=1e-12)
    assert baseline.zero_state_lossless_clamp_duty_factor > 0.0
    assert baseline.zero_state_lossless_clamp_conduction_interval_rms_current_a > 0.0


def test_source_side_input_reconciles_independent_equations(
    config: AmplifierConfig,
    baseline,
) -> None:
    period_s = 1.0 / config.audio_frequency_hz
    high_events = (
        baseline.high_side_turn_on_transitions
        + baseline.high_side_turn_off_transitions
    )
    low_events = (
        baseline.low_side_turn_on_transitions
        + baseline.low_side_turn_off_transitions
    )
    expected_conduction = (
        baseline.thermal.high_side_hot_rds_on_ohm
        * baseline.high_side_rms_current_a**2
        + baseline.thermal.low_side_hot_rds_on_ohm
        * baseline.low_side_rms_current_a**2
    )
    expected_transition = (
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
    assert math.isclose(
        baseline.source_side_conduction_w,
        expected_conduction,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.source_side_transition_w,
        expected_transition,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.dc_bus_input_w,
        baseline.ideal_bridge_port_power_w
        + expected_conduction
        + expected_transition,
        rel_tol=1e-12,
    )


def test_thd_uses_audio_fundamental_bin(baseline) -> None:
    assert baseline.output_thd_fundamental_bin == 1
    assert baseline.output_thd_harmonic_count == 9
    assert baseline.output_thd_percent >= 0.0


def test_pure_audio_sine_has_zero_reported_thd(config: AmplifierConfig) -> None:
    samples_per_audio_cycle = (
        config.switch_cycles_per_audio_cycle * config.oversample_per_switch
    )
    total_samples = (
        config.transient_audio_cycles + 1
    ) * samples_per_audio_cycle
    trace = np.zeros(total_samples, dtype=np.float64)
    final_slice = model_module._final_audio_slice(config)
    sample_index = np.arange(samples_per_audio_cycle, dtype=np.float64)
    trace[final_slice] = np.sin(
        2.0 * math.pi * sample_index / samples_per_audio_cycle
    )
    thd_percent, fundamental_bin, harmonic_count = (
        model_module._output_thd_analysis(config, trace)
    )
    assert thd_percent < 1e-12
    assert fundamental_bin == 1
    assert harmonic_count == 9


def test_minimum_permitted_oversampling_is_supported(
    config: AmplifierConfig,
) -> None:
    result = simulate_amplifier(replace(config, oversample_per_switch=16))
    assert result.output_power_w > 0.0
    assert math.isfinite(result.output_thd_percent)
    assert result.output_thd_fundamental_bin == 1


def test_capacitor_esr_changes_filter_dynamics(
    config: AmplifierConfig,
    baseline,
) -> None:
    no_esr = simulate_amplifier(
        replace(config, filter=replace(config.filter, esr_ohm=0.0))
    )
    assert no_esr.losses.capacitor_esr_w == 0.0
    assert not math.isclose(
        no_esr.output_power_w,
        baseline.output_power_w,
        rel_tol=1e-12,
        abs_tol=1e-15,
    )


def test_thermal_case_path_is_parallel_and_case_equation_matches(
    config: AmplifierConfig,
    baseline,
) -> None:
    expected_path = 1.0 / (
        1.0 / config.thermal.case_to_ambient_c_per_w
        + 1.0 / config.thermal.ambient_convection_c_per_w
    )
    assert math.isclose(
        baseline.thermal.effective_case_to_ambient_c_per_w,
        expected_path,
        rel_tol=1e-12,
    )
    high_heat = (
        baseline.losses.high_side.conduction_w
        + baseline.losses.high_side.eoss_w
        + baseline.losses.high_side.output_capacitance_w
    )
    low_heat = (
        baseline.losses.low_side.conduction_w
        + baseline.losses.low_side.eoss_w
        + baseline.losses.low_side.output_capacitance_w
    )
    expected_case = config.thermal.ambient_temperature_c + (
        high_heat + low_heat
    ) * expected_path
    assert math.isclose(
        baseline.thermal.case_temperature_c,
        expected_case,
        rel_tol=1e-12,
        abs_tol=1e-6,
    )


def test_doubling_oversampling_reduces_filter_residual(
    config: AmplifierConfig,
    baseline,
) -> None:
    fine = simulate_amplifier(
        replace(config, oversample_per_switch=2 * config.oversample_per_switch)
    )
    assert abs(fine.energy_residual_w) < abs(baseline.energy_residual_w)


def test_inductor_copper_loss_reconstructs_from_rms_current(
    config: AmplifierConfig,
    baseline,
) -> None:
    expected = (
        config.filter.series_resistance_ohm
        * baseline.inductor_rms_current_a**2
    )
    assert math.isclose(
        baseline.losses.inductor_copper_w,
        expected,
        rel_tol=1e-12,
    )


def test_capacitor_esr_loss_reconstructs_from_rms_current(
    config: AmplifierConfig,
    baseline,
) -> None:
    expected = config.filter.esr_ohm * baseline.capacitor_rms_current_a**2
    assert math.isclose(
        baseline.losses.capacitor_esr_w,
        expected,
        rel_tol=1e-12,
    )


def test_core_ripple_and_peak_use_boundary_currents(
    config: AmplifierConfig,
    baseline,
) -> None:
    trace = model_module._simulate_electrical(
        config,
        baseline.core_equivalent_resistance_ohm,
    )
    final_slice = model_module._final_audio_slice(config)
    boundaries = trace.inductor_boundary_current_a[
        final_slice.start : final_slice.stop + 1
    ]
    ripple_values = []
    for cycle_index in range(config.switch_cycles_per_audio_cycle):
        cycle_start = cycle_index * config.oversample_per_switch
        cycle_end = cycle_start + config.oversample_per_switch
        cycle_currents = boundaries[cycle_start : cycle_end + 1]
        ripple_values.append(
            float(np.max(cycle_currents) - np.min(cycle_currents))
        )
    expected_ripple = float(np.mean(ripple_values))
    assert math.isclose(
        baseline.core_ripple_current_a,
        expected_ripple,
        rel_tol=1e-12,
    )
    assert math.isclose(
        baseline.peak_inductor_current_a,
        float(np.max(np.abs(boundaries))),
        rel_tol=1e-12,
    )


def test_analysis_window_uses_equal_carrier_phase_boundaries(
    config: AmplifierConfig,
) -> None:
    trace = model_module._simulate_electrical(config, 0.0)
    final_slice = model_module._final_audio_slice(config)
    assert final_slice.start % config.oversample_per_switch == 0
    assert final_slice.stop % config.oversample_per_switch == 0
    assert trace.inductor_boundary_current_a.size == trace.switch_states.size + 1
    assert trace.capacitor_boundary_voltage_v.size == trace.switch_states.size + 1


def test_bridge_power_uses_interval_average_current(
    config: AmplifierConfig,
    baseline,
) -> None:
    trace = model_module._simulate_electrical(
        config,
        baseline.core_equivalent_resistance_ohm,
    )
    final_slice = model_module._final_audio_slice(config)
    expected = float(
        np.mean(
            trace.switch_voltage_v[final_slice]
            * trace.inductor_interval_average_current_a[final_slice]
        )
    )
    assert math.isclose(
        baseline.ideal_bridge_port_power_w,
        expected,
        rel_tol=1e-12,
    )

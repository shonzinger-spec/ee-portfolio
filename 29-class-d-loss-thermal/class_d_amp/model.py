"""Deterministic synthetic Class-D half-bridge loss and thermal model.

The model is a reduced-order educational simulator.  It uses a three-level
unipolar PWM waveform across symmetric split rails at +/-Vbus/2, an explicit
LC/ESR output-filter state equation, an empirical inductor-core-loss proxy
represented by an equivalent series resistance, and a fixed-point
junction-temperature solve.  It does not use vendor-device data, measured
amplifier data, or hardware safety ratings.
"""

from __future__ import annotations

import math
import operator
from dataclasses import asdict, dataclass, replace

import numpy as np


def _validated_integer(value: object, name: str) -> int:
    """Return an integer index value while rejecting bools and floats."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, not bool")
    try:
        return operator.index(value)
    except TypeError as exc:
        raise ValueError(f"{name} must be an integer") from exc


@dataclass(frozen=True)
class DeviceParameters:
    """Synthetic half-bridge MOSFET and gate-driver parameters."""

    dc_bus_voltage_v: float = 48.0
    switching_frequency_hz: float = 100_000.0
    rds_on_25c_ohm: float = 0.018
    rds_temperature_coefficient_per_c: float = 0.004
    total_gate_charge_coulomb: float = 18e-9
    gate_drive_voltage_v: float = 10.0
    eoss_per_transition_j: float = 20e-6
    high_side_output_capacitance_f: float = 5e-9
    low_side_output_capacitance_f: float = 5e-9

    def __post_init__(self) -> None:
        positive_values = {
            "dc_bus_voltage_v": self.dc_bus_voltage_v,
            "switching_frequency_hz": self.switching_frequency_hz,
            "rds_on_25c_ohm": self.rds_on_25c_ohm,
            "gate_drive_voltage_v": self.gate_drive_voltage_v,
        }
        for name, value in positive_values.items():
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")
        non_negative_values = {
            "rds_temperature_coefficient_per_c": (
                self.rds_temperature_coefficient_per_c
            ),
            "total_gate_charge_coulomb": self.total_gate_charge_coulomb,
            "eoss_per_transition_j": self.eoss_per_transition_j,
            "high_side_output_capacitance_f": (
                self.high_side_output_capacitance_f
            ),
            "low_side_output_capacitance_f": self.low_side_output_capacitance_f,
        }
        for name, value in non_negative_values.items():
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and non-negative")


@dataclass(frozen=True)
class FilterParameters:
    """Synthetic LC output filter and empirical core-loss parameters."""

    inductance_h: float = 47e-6
    series_resistance_ohm: float = 0.08
    capacitance_f: float = 47e-6
    esr_ohm: float = 0.03
    turns: int = 12
    core_area_m2: float = 25e-6
    core_volume_m3: float = 2.5e-6
    core_loss_coefficient: float = 1.0e-2
    core_frequency_exponent: float = 1.6
    core_flux_exponent: float = 2.0

    def __post_init__(self) -> None:
        positive_values = {
            "inductance_h": self.inductance_h,
            "capacitance_f": self.capacitance_f,
            "core_area_m2": self.core_area_m2,
            "core_volume_m3": self.core_volume_m3,
            "core_frequency_exponent": self.core_frequency_exponent,
            "core_flux_exponent": self.core_flux_exponent,
        }
        for name, value in positive_values.items():
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")
        non_negative_values = {
            "series_resistance_ohm": self.series_resistance_ohm,
            "esr_ohm": self.esr_ohm,
            "core_loss_coefficient": self.core_loss_coefficient,
        }
        for name, value in non_negative_values.items():
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and non-negative")
        turns = _validated_integer(self.turns, "turns")
        object.__setattr__(self, "turns", turns)
        if turns <= 0:
            raise ValueError("turns must be a positive integer")


@dataclass(frozen=True)
class ThermalParameters:
    """Synthetic thermal-network parameters in degrees Celsius and watts."""

    ambient_temperature_c: float = 25.0
    junction_to_case_c_per_w: float = 1.5
    case_to_ambient_c_per_w: float = 2.0
    ambient_convection_c_per_w: float = 0.2
    driver_to_ambient_c_per_w: float = 8.0
    inductor_to_ambient_c_per_w: float = 6.0
    convergence_tolerance_c: float = 1e-6
    maximum_iterations: int = 100

    def __post_init__(self) -> None:
        if not math.isfinite(self.ambient_temperature_c):
            raise ValueError("ambient temperature must be finite")
        for name in (
            "junction_to_case_c_per_w",
            "case_to_ambient_c_per_w",
            "ambient_convection_c_per_w",
            "driver_to_ambient_c_per_w",
            "inductor_to_ambient_c_per_w",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and non-negative")
        if (
            not math.isfinite(self.convergence_tolerance_c)
            or self.convergence_tolerance_c <= 0.0
        ):
            raise ValueError("thermal convergence tolerance must be positive")
        maximum_iterations = _validated_integer(
            self.maximum_iterations,
            "maximum thermal iterations",
        )
        object.__setattr__(self, "maximum_iterations", maximum_iterations)
        if maximum_iterations <= 0:
            raise ValueError("maximum thermal iterations must be a positive integer")


@dataclass(frozen=True)
class AmplifierConfig:
    """Complete synthetic Class-D amplifier screening configuration."""

    device: DeviceParameters = DeviceParameters()
    filter: FilterParameters = FilterParameters()
    thermal: ThermalParameters = ThermalParameters()
    load_resistance_ohm: float = 8.0
    audio_frequency_hz: float = 1_000.0
    input_amplitude: float = 0.6
    oversample_per_switch: int = 32
    transient_audio_cycles: int = 8
    carrier_phase_offset: float = 0.0
    core_loss_iteration_limit: int = 12
    core_loss_relative_tolerance: float = 1e-6
    energy_closure_tolerance_relative: float = 1e-2

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.load_resistance_ohm)
            or self.load_resistance_ohm <= 0.0
        ):
            raise ValueError("load resistance must be finite and positive")
        if (
            not math.isfinite(self.audio_frequency_hz)
            or self.audio_frequency_hz <= 0.0
        ):
            raise ValueError("audio frequency must be finite and positive")
        if (
            not math.isfinite(self.input_amplitude)
            or not 0.0 <= self.input_amplitude <= 1.0
        ):
            raise ValueError("input amplitude must be from 0 to 1")
        oversample_per_switch = _validated_integer(
            self.oversample_per_switch,
            "samples per switch period",
        )
        object.__setattr__(
            self,
            "oversample_per_switch",
            oversample_per_switch,
        )
        if oversample_per_switch < 16:
            raise ValueError("at least 16 samples per switch period are required")
        if oversample_per_switch % 2 != 0:
            raise ValueError("samples per switch period must be even")
        transient_audio_cycles = _validated_integer(
            self.transient_audio_cycles,
            "transient audio cycles",
        )
        object.__setattr__(
            self,
            "transient_audio_cycles",
            transient_audio_cycles,
        )
        if transient_audio_cycles < 4:
            raise ValueError("at least 4 transient audio cycles are required")
        if transient_audio_cycles > 64:
            raise ValueError("at most 64 transient audio cycles are supported")
        if (
            not math.isfinite(self.carrier_phase_offset)
            or not 0.0 <= self.carrier_phase_offset < 1.0
        ):
            raise ValueError("carrier phase offset must be from 0 to less than 1")
        core_loss_iteration_limit = _validated_integer(
            self.core_loss_iteration_limit,
            "core loss iteration limit",
        )
        object.__setattr__(
            self,
            "core_loss_iteration_limit",
            core_loss_iteration_limit,
        )
        if not 1 <= core_loss_iteration_limit <= 100:
            raise ValueError("core loss iteration limit must be from 1 to 100")
        for name in (
            "core_loss_relative_tolerance",
            "energy_closure_tolerance_relative",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")

        ratio = self.device.switching_frequency_hz / self.audio_frequency_hz
        if not math.isclose(ratio, round(ratio), rel_tol=0.0, abs_tol=1e-9):
            raise ValueError(
                "switching frequency must be an integer multiple of audio frequency"
            )
        if int(round(ratio)) < 8:
            raise ValueError("at least 8 switch cycles per audio cycle are required")

    @property
    def switch_cycles_per_audio_cycle(self) -> int:
        """Integer carrier cycles represented during one audio cycle."""
        return int(round(self.device.switching_frequency_hz / self.audio_frequency_hz))


@dataclass(frozen=True)
class DeviceLossBreakdown:
    """Losses attributed to one synthetic switching device."""

    conduction_w: float
    gate_drive_w: float
    eoss_w: float
    output_capacitance_w: float

    @property
    def total_w(self) -> float:
        return (
            self.conduction_w
            + self.gate_drive_w
            + self.eoss_w
            + self.output_capacitance_w
        )

    def as_dict(self) -> dict[str, float]:
        result = {key: float(value) for key, value in asdict(self).items()}
        result["total_w"] = self.total_w
        return result


@dataclass(frozen=True)
class LossBreakdown:
    """Non-negative power-loss buckets with explicit per-device accounting."""

    high_side: DeviceLossBreakdown
    low_side: DeviceLossBreakdown
    inductor_copper_w: float
    inductor_core_w: float
    capacitor_esr_w: float

    @property
    def gate_drive_w(self) -> float:
        return self.high_side.gate_drive_w + self.low_side.gate_drive_w

    @property
    def mosfet_conduction_w(self) -> float:
        return self.high_side.conduction_w + self.low_side.conduction_w

    @property
    def switching_eoss_w(self) -> float:
        return self.high_side.eoss_w + self.low_side.eoss_w

    @property
    def output_capacitance_w(self) -> float:
        return (
            self.high_side.output_capacitance_w
            + self.low_side.output_capacitance_w
        )

    @property
    def total_w(self) -> float:
        return (
            self.gate_drive_w
            + self.mosfet_conduction_w
            + self.switching_eoss_w
            + self.output_capacitance_w
            + self.inductor_copper_w
            + self.inductor_core_w
            + self.capacitor_esr_w
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "gate_drive_w": self.gate_drive_w,
            "mosfet_conduction_w": self.mosfet_conduction_w,
            "switching_eoss_w": self.switching_eoss_w,
            "output_capacitance_w": self.output_capacitance_w,
            "inductor_copper_w": self.inductor_copper_w,
            "inductor_core_w": self.inductor_core_w,
            "capacitor_esr_w": self.capacitor_esr_w,
            "total_w": self.total_w,
            "high_side": self.high_side.as_dict(),
            "low_side": self.low_side.as_dict(),
        }


@dataclass(frozen=True)
class ThermalResult:
    """Converged synthetic thermal-network state."""

    high_junction_temperature_c: float
    low_junction_temperature_c: float
    case_temperature_c: float
    driver_temperature_c: float
    inductor_temperature_c: float
    high_side_hot_rds_on_ohm: float
    low_side_hot_rds_on_ohm: float
    effective_case_to_ambient_c_per_w: float
    iterations: int
    converged: bool
    fixed_point_residual_c: float

    def as_dict(self) -> dict[str, float | int | bool]:
        return asdict(self)


@dataclass(frozen=True)
class SimulationResult:
    """Complete result of one deterministic amplifier simulation."""

    config: AmplifierConfig
    pwm_levels: tuple[int, ...]
    output_rms_v: float
    output_power_w: float
    ideal_bridge_port_power_w: float
    source_side_conduction_w: float
    source_side_transition_w: float
    dc_bus_input_w: float
    gate_supply_power_w: float
    total_input_power_w: float
    efficiency_percent: float
    losses: LossBreakdown
    thermal: ThermalResult
    energy_residual_w: float
    energy_residual_percent: float
    initial_stored_energy_j: float
    final_stored_energy_j: float
    energy_storage_rate_w: float
    ledger_residual_w: float
    loss_bucket_reconciliation_residual_w: float
    energy_closure_passed: bool
    output_thd_percent: float
    output_thd_fundamental_bin: int
    output_thd_harmonic_count: int
    output_dc_offset_v: float
    core_loss_proxy_w: float
    core_equivalent_loss_w: float
    core_equivalent_resistance_ohm: float
    core_flux_density_t: float
    core_iterations: int
    core_converged: bool
    high_side_turn_on_transitions: int
    high_side_turn_off_transitions: int
    low_side_turn_on_transitions: int
    low_side_turn_off_transitions: int
    high_side_rms_current_a: float
    low_side_rms_current_a: float
    high_side_conduction_interval_rms_current_a: float
    low_side_conduction_interval_rms_current_a: float
    high_side_conduction_duty_factor: float
    low_side_conduction_duty_factor: float
    zero_state_lossless_clamp_conduction_interval_rms_current_a: float
    zero_state_lossless_clamp_duty_factor: float
    inductor_rms_current_a: float
    capacitor_rms_current_a: float
    core_ripple_current_a: float
    peak_inductor_current_a: float

    def as_dict(self) -> dict[str, object]:
        return {
            "pwm_levels": list(self.pwm_levels),
            "output_rms_v": self.output_rms_v,
            "output_power_w": self.output_power_w,
            "ideal_bridge_port_power_w": self.ideal_bridge_port_power_w,
            "source_side_conduction_w": self.source_side_conduction_w,
            "source_side_transition_w": self.source_side_transition_w,
            "dc_bus_input_w": self.dc_bus_input_w,
            "gate_supply_power_w": self.gate_supply_power_w,
            "total_input_power_w": self.total_input_power_w,
            "efficiency_percent": self.efficiency_percent,
            "losses": self.losses.as_dict(),
            "thermal": self.thermal.as_dict(),
            "energy_residual_w": self.energy_residual_w,
            "energy_residual_percent": self.energy_residual_percent,
            "initial_stored_energy_j": self.initial_stored_energy_j,
            "final_stored_energy_j": self.final_stored_energy_j,
            "energy_storage_rate_w": self.energy_storage_rate_w,
            "ledger_residual_w": self.ledger_residual_w,
            "loss_bucket_reconciliation_residual_w": (
                self.loss_bucket_reconciliation_residual_w
            ),
            "energy_closure_passed": self.energy_closure_passed,
            "output_thd_percent": self.output_thd_percent,
            "output_thd_fundamental_bin": self.output_thd_fundamental_bin,
            "output_thd_harmonic_count": self.output_thd_harmonic_count,
            "output_dc_offset_v": self.output_dc_offset_v,
            "core_loss_proxy_w": self.core_loss_proxy_w,
            "core_equivalent_loss_w": self.core_equivalent_loss_w,
            "core_equivalent_resistance_ohm": (
                self.core_equivalent_resistance_ohm
            ),
            "core_flux_density_t": self.core_flux_density_t,
            "core_iterations": self.core_iterations,
            "core_converged": self.core_converged,
            "high_side_turn_on_transitions": (
                self.high_side_turn_on_transitions
            ),
            "high_side_turn_off_transitions": (
                self.high_side_turn_off_transitions
            ),
            "low_side_turn_on_transitions": self.low_side_turn_on_transitions,
            "low_side_turn_off_transitions": self.low_side_turn_off_transitions,
            "high_side_rms_current_a": self.high_side_rms_current_a,
            "low_side_rms_current_a": self.low_side_rms_current_a,
            "high_side_conduction_interval_rms_current_a": (
                self.high_side_conduction_interval_rms_current_a
            ),
            "low_side_conduction_interval_rms_current_a": (
                self.low_side_conduction_interval_rms_current_a
            ),
            "high_side_conduction_duty_factor": (
                self.high_side_conduction_duty_factor
            ),
            "low_side_conduction_duty_factor": (
                self.low_side_conduction_duty_factor
            ),
            "zero_state_lossless_clamp_conduction_interval_rms_current_a": (
                self.zero_state_lossless_clamp_conduction_interval_rms_current_a
            ),
            "zero_state_lossless_clamp_duty_factor": (
                self.zero_state_lossless_clamp_duty_factor
            ),
            "inductor_rms_current_a": self.inductor_rms_current_a,
            "capacitor_rms_current_a": self.capacitor_rms_current_a,
            "core_ripple_current_a": self.core_ripple_current_a,
            "peak_inductor_current_a": self.peak_inductor_current_a,
        }


@dataclass
class _ElectricalTrace:
    switch_states: np.ndarray
    switch_voltage_v: np.ndarray
    inductor_interval_average_current_a: np.ndarray
    output_voltage_v: np.ndarray
    capacitor_voltage_v: np.ndarray
    bridge_port_power_w: np.ndarray
    inductor_boundary_current_a: np.ndarray
    capacitor_boundary_voltage_v: np.ndarray


def _pwm_state(reference: float, carrier_phase: float) -> int:
    """Return a three-level unipolar PWM state: +1, 0, or -1."""
    if reference >= 0.0:
        return 1 if carrier_phase < reference else 0
    return -1 if carrier_phase < -reference else 0


def _rk4_filter_step(
    inductor_current_a: float,
    capacitor_voltage_v: float,
    switch_voltage_v: float,
    total_series_resistance_ohm: float,
    time_step_s: float,
    config: AmplifierConfig,
) -> tuple[float, float, float, float]:
    """Advance the physical LC/ESR filter and return RK4 interval averages.

    The capacitor state is its internal voltage.  The output-node voltage is
    ``v_capacitor + ESR * i_capacitor`` so ESR changes both the dynamics and
    the dissipation instead of being a loss-only afterthought.
    """
    inductance_h = config.filter.inductance_h
    capacitance_f = config.filter.capacitance_f
    load_resistance_ohm = config.load_resistance_ohm
    capacitor_esr_ohm = config.filter.esr_ohm

    def stage(
        current_a: float,
        capacitor_voltage_v: float,
    ) -> tuple[float, float, float, float]:
        capacitor_current_a = (
            load_resistance_ohm * current_a - capacitor_voltage_v
        ) / (load_resistance_ohm + capacitor_esr_ohm)
        output_voltage_v = (
            capacitor_voltage_v + capacitor_esr_ohm * capacitor_current_a
        )
        current_derivative = (
            switch_voltage_v
            - output_voltage_v
            - total_series_resistance_ohm * current_a
        ) / inductance_h
        capacitor_voltage_derivative = capacitor_current_a / capacitance_f
        return (
            current_derivative,
            capacitor_voltage_derivative,
            capacitor_current_a,
            output_voltage_v,
        )

    k1_current, k1_capacitor, _k1_cap_current, _k1_output = stage(
        inductor_current_a,
        capacitor_voltage_v,
    )
    stage2_current = inductor_current_a + 0.5 * time_step_s * k1_current
    stage2_capacitor = capacitor_voltage_v + 0.5 * time_step_s * k1_capacitor
    k2_current, k2_capacitor, _k2_cap_current, _k2_output = stage(
        stage2_current,
        stage2_capacitor,
    )
    stage3_current = inductor_current_a + 0.5 * time_step_s * k2_current
    stage3_capacitor = capacitor_voltage_v + 0.5 * time_step_s * k2_capacitor
    k3_current, k3_capacitor, _k3_cap_current, _k3_output = stage(
        stage3_current,
        stage3_capacitor,
    )
    stage4_current = inductor_current_a + time_step_s * k3_current
    stage4_capacitor = capacitor_voltage_v + time_step_s * k3_capacitor
    k4_current, k4_capacitor, _k4_cap_current, _k4_output = stage(
        stage4_current,
        stage4_capacitor,
    )

    next_current = inductor_current_a + time_step_s * (
        k1_current + 2.0 * k2_current + 2.0 * k3_current + k4_current
    ) / 6.0
    next_capacitor_voltage = capacitor_voltage_v + time_step_s * (
        k1_capacitor + 2.0 * k2_capacitor + 2.0 * k3_capacitor + k4_capacitor
    ) / 6.0
    average_current_a = (
        inductor_current_a
        + 2.0 * stage2_current
        + 2.0 * stage3_current
        + stage4_current
    ) / 6.0
    average_capacitor_voltage_v = (
        capacitor_voltage_v
        + 2.0 * stage2_capacitor
        + 2.0 * stage3_capacitor
        + stage4_capacitor
    ) / 6.0
    return (
        next_current,
        next_capacitor_voltage,
        average_current_a,
        average_capacitor_voltage_v,
    )


def _simulate_electrical(
    config: AmplifierConfig,
    core_equivalent_resistance_ohm: float,
) -> _ElectricalTrace:
    """Simulate PWM switching and the LC/ESR output filter."""
    oversample = config.oversample_per_switch
    # One extra audio cycle supplies the equal-phase endpoint at the end of
    # the analysed cycle without reusing a different carrier phase.
    switch_cycles = (
        config.switch_cycles_per_audio_cycle
        * (config.transient_audio_cycles + 1)
    )
    total_steps = switch_cycles * oversample
    time_step_s = 1.0 / (
        config.device.switching_frequency_hz * config.oversample_per_switch
    )
    total_series_resistance_ohm = (
        config.filter.series_resistance_ohm + core_equivalent_resistance_ohm
    )

    switch_states = np.zeros(total_steps, dtype=np.int8)
    switch_voltages = np.zeros(total_steps, dtype=np.float64)
    inductor_currents = np.zeros(total_steps, dtype=np.float64)
    output_voltages = np.zeros(total_steps, dtype=np.float64)
    capacitor_voltages = np.zeros(total_steps, dtype=np.float64)
    bridge_port_powers = np.zeros(total_steps, dtype=np.float64)
    inductor_boundaries = np.zeros(total_steps + 1, dtype=np.float64)
    capacitor_boundaries = np.zeros(total_steps + 1, dtype=np.float64)

    inductor_current_a = 0.0
    capacitor_voltage_v = 0.0

    for step_index in range(total_steps):
        time_s = step_index * time_step_s
        carrier_phase = (
            step_index % oversample
        ) / oversample + config.carrier_phase_offset
        carrier_phase %= 1.0
        reference = config.input_amplitude * math.sin(
            2.0 * math.pi * config.audio_frequency_hz * time_s
        )
        switch_state = _pwm_state(reference, carrier_phase)
        switch_voltage_v = switch_state * config.device.dc_bus_voltage_v / 2.0

        (
            next_current,
            next_capacitor_voltage,
            average_current,
            average_capacitor_voltage,
        ) = _rk4_filter_step(
            inductor_current_a,
            capacitor_voltage_v,
            switch_voltage_v,
            total_series_resistance_ohm,
            time_step_s,
            config,
        )
        average_capacitor_current = (
            config.load_resistance_ohm * average_current
            - average_capacitor_voltage
        ) / (config.load_resistance_ohm + config.filter.esr_ohm)
        average_output_voltage = (
            average_capacitor_voltage
            + config.filter.esr_ohm * average_capacitor_current
        )

        switch_states[step_index] = switch_state
        switch_voltages[step_index] = switch_voltage_v
        inductor_currents[step_index] = average_current
        capacitor_voltages[step_index] = average_capacitor_voltage
        output_voltages[step_index] = average_output_voltage
        bridge_port_powers[step_index] = switch_voltage_v * average_current
        inductor_boundaries[step_index + 1] = next_current
        capacitor_boundaries[step_index + 1] = next_capacitor_voltage

        inductor_current_a = next_current
        capacitor_voltage_v = next_capacitor_voltage

    return _ElectricalTrace(
        switch_states=switch_states,
        switch_voltage_v=switch_voltages,
        inductor_interval_average_current_a=inductor_currents,
        output_voltage_v=output_voltages,
        capacitor_voltage_v=capacitor_voltages,
        bridge_port_power_w=bridge_port_powers,
        inductor_boundary_current_a=inductor_boundaries,
        capacitor_boundary_voltage_v=capacitor_boundaries,
    )


def _final_audio_slice(config: AmplifierConfig) -> slice:
    samples_per_audio_cycle = (
        config.switch_cycles_per_audio_cycle * config.oversample_per_switch
    )
    start = (config.transient_audio_cycles - 1) * samples_per_audio_cycle
    return slice(start, start + samples_per_audio_cycle)


def _average_boundary_ripple_per_switch_cycle(
    config: AmplifierConfig,
    boundary_current_trace: np.ndarray,
) -> float:
    """Return mean per-switch-cycle ripple from sampled boundary currents."""
    final_slice = _final_audio_slice(config)
    final_boundaries = boundary_current_trace[
        final_slice.start : final_slice.stop + 1
    ]
    ripple_values: list[float] = []
    for cycle_index in range(config.switch_cycles_per_audio_cycle):
        cycle_start = cycle_index * config.oversample_per_switch
        cycle_end = cycle_start + config.oversample_per_switch
        cycle_currents = final_boundaries[cycle_start : cycle_end + 1]
        ripple_values.append(
            float(np.max(cycle_currents) - np.min(cycle_currents))
        )
    return float(np.mean(ripple_values)) if ripple_values else 0.0


def _core_loss_proxy(
    config: AmplifierConfig,
    ripple_current_a: float,
) -> tuple[float, float]:
    """Return proxy core loss and peak-to-peak flux density swing."""
    flux_density_t = (
        config.filter.inductance_h
        * ripple_current_a
        / (config.filter.turns * config.filter.core_area_m2)
    )
    core_loss_w = (
        config.filter.core_loss_coefficient
        * config.device.switching_frequency_hz
        ** config.filter.core_frequency_exponent
        * flux_density_t**config.filter.core_flux_exponent
        * config.filter.core_volume_m3
    )
    return core_loss_w, flux_density_t


def _device_event_counts(
    switch_states: np.ndarray,
    previous_state: int,
) -> tuple[int, int, int, int]:
    """Count high/low turn-on and turn-off events."""
    previous_high = int(previous_state == 1)
    previous_low = int(previous_state == -1)
    high_turn_on = 0
    high_turn_off = 0
    low_turn_on = 0
    low_turn_off = 0

    for state_value in switch_states:
        high = int(state_value == 1)
        low = int(state_value == -1)
        if high != previous_high:
            if high:
                high_turn_on += 1
            else:
                high_turn_off += 1
        if low != previous_low:
            if low:
                low_turn_on += 1
            else:
                low_turn_off += 1
        previous_high = high
        previous_low = low

    return high_turn_on, high_turn_off, low_turn_on, low_turn_off


def _device_gate_drive_power(
    gate_charge_c: float,
    gate_drive_voltage_v: float,
    gate_on_rate_hz: float,
) -> float:
    """Return one device's gate-drive supply power."""
    return gate_charge_c * gate_drive_voltage_v * gate_on_rate_hz


def _device_eoss_power(
    eoss_per_transition_j: float,
    transition_rate_hz: float,
) -> float:
    """Return one device's Eoss transition loss."""
    return eoss_per_transition_j * transition_rate_hz


def _device_output_capacitance_power(
    output_capacitance_f: float,
    dc_bus_voltage_v: float,
    transition_rate_hz: float,
) -> float:
    """Return one device's output-capacitance charging loss."""
    return (
        0.5
        * output_capacitance_f
        * dc_bus_voltage_v**2
        * transition_rate_hz
    )


def _inductor_copper_loss_w(
    series_resistance_ohm: float,
    inductor_current_a: np.ndarray,
) -> float:
    """Return mean inductor copper loss from RMS current."""
    return float(
        series_resistance_ohm * np.mean(inductor_current_a**2)
    )


def _capacitor_esr_loss_w(
    capacitor_esr_ohm: float,
    capacitor_current_a: np.ndarray,
) -> float:
    """Return mean capacitor ESR loss from RMS current."""
    return float(
        capacitor_esr_ohm * np.mean(capacitor_current_a**2)
    )


def _duty_weighted_conduction_loss(
    hot_rds_on_ohm: float,
    conduction_interval_rms_current_a: float,
    conduction_duty_factor: float,
) -> float:
    """Return one device's duty-weighted conduction loss."""
    return (
        hot_rds_on_ohm
        * conduction_interval_rms_current_a**2
        * conduction_duty_factor
    )


def _source_bus_input_power_w(
    config: AmplifierConfig,
    ideal_bridge_port_power_w: float,
    high_side_rms_current_a: float,
    low_side_rms_current_a: float,
    high_transition_rate_hz: float,
    low_transition_rate_hz: float,
    high_side_hot_rds_on_ohm: float,
    low_side_hot_rds_on_ohm: float,
) -> tuple[float, float, float]:
    """Return bus input power from the source-side accounting path.

    The source path deliberately recomputes conduction and transition power
    from waveform/event quantities.  It does not read the reported loss
    buckets, so a missing or miscomputed bucket remains visible in the full
    ledger residual.
    """
    source_side_conduction_w = (
        high_side_hot_rds_on_ohm * high_side_rms_current_a**2
        + low_side_hot_rds_on_ohm * low_side_rms_current_a**2
    )
    source_side_eoss_w = (
        config.device.eoss_per_transition_j
        * (high_transition_rate_hz + low_transition_rate_hz)
    )
    source_side_output_capacitance_w = (
        0.5
        * config.device.dc_bus_voltage_v**2
        * (
            config.device.high_side_output_capacitance_f
            * high_transition_rate_hz
            + config.device.low_side_output_capacitance_f
            * low_transition_rate_hz
        )
    )
    source_side_transition_w = (
        source_side_eoss_w + source_side_output_capacitance_w
    )
    dc_bus_input_w = (
        ideal_bridge_port_power_w
        + source_side_conduction_w
        + source_side_transition_w
    )
    return (
        dc_bus_input_w,
        source_side_conduction_w,
        source_side_transition_w,
    )


def _case_to_ambient_path_c_per_w(config: AmplifierConfig) -> float:
    """Return the parallel case-path and ambient-convection resistance."""
    conductances = 0.0
    for resistance in (
        config.thermal.case_to_ambient_c_per_w,
        config.thermal.ambient_convection_c_per_w,
    ):
        if resistance > 0.0:
            conductances += 1.0 / resistance
    if conductances == 0.0:
        return 0.0
    return 1.0 / conductances


def _hot_rds_on(
    rds_on_25c_ohm: float,
    temperature_coefficient_per_c: float,
    junction_temperature_c: float,
) -> float:
    """Return the linear temperature-adjusted MOSFET resistance."""
    return rds_on_25c_ohm * (
        1.0
        + temperature_coefficient_per_c
        * (junction_temperature_c - 25.0)
    )


def _energy_storage_rate(
    config: AmplifierConfig,
    initial_current_a: float,
    final_current_a: float,
    initial_capacitor_voltage_v: float,
    final_capacitor_voltage_v: float,
) -> float:
    """Return the LC stored-energy change per audio cycle."""
    initial_energy_j = (
        0.5 * config.filter.inductance_h * initial_current_a**2
        + 0.5 * config.filter.capacitance_f * initial_capacitor_voltage_v**2
    )
    final_energy_j = (
        0.5 * config.filter.inductance_h * final_current_a**2
        + 0.5 * config.filter.capacitance_f * final_capacitor_voltage_v**2
    )
    return (
        final_energy_j - initial_energy_j
    ) * config.audio_frequency_hz


def _efficiency_percent(output_power_w: float, total_input_power_w: float) -> float:
    """Return simulated-model efficiency, or zero for a non-positive input."""
    if total_input_power_w <= 0.0:
        return 0.0
    return 100.0 * output_power_w / total_input_power_w


def _audio_fundamental_bin(
    config: AmplifierConfig,
    sample_count: int,
) -> int:
    """Return the audio-fundamental FFT bin for one complete audio cycle."""
    if sample_count <= 0:
        raise ValueError("sample_count must be positive")
    # The analysis window is exactly one audio cycle, so the audio fundamental
    # is bin 1 regardless of the integer switching/audio carrier ratio.
    return 1


def _output_thd_analysis(
    config: AmplifierConfig,
    output_voltage_v: np.ndarray,
) -> tuple[float, int, int]:
    """Calculate audio THD and its FFT-bin metadata from one audio cycle."""
    final_voltage = output_voltage_v[_final_audio_slice(config)]
    sample_count = final_voltage.size
    spectrum = np.fft.rfft(final_voltage)
    fundamental_bin = _audio_fundamental_bin(config, sample_count)
    fundamental_magnitude = 2.0 * abs(spectrum[fundamental_bin]) / sample_count
    maximum_harmonic = min(
        10,
        (spectrum.size - 1) // fundamental_bin,
    )
    if fundamental_magnitude <= 1e-15:
        return 0.0, fundamental_bin, max(0, maximum_harmonic - 1)
    harmonic_energy = 0.0
    for harmonic in range(2, maximum_harmonic + 1):
        harmonic_energy += (
            2.0 * abs(spectrum[harmonic * fundamental_bin]) / sample_count
        ) ** 2
    thd_percent = 100.0 * math.sqrt(harmonic_energy) / fundamental_magnitude
    return thd_percent, fundamental_bin, max(0, maximum_harmonic - 1)


def _solve_thermal(
    config: AmplifierConfig,
    high_side_current_squared_a2: float,
    low_side_current_squared_a2: float,
    high_side_eoss_w: float,
    low_side_eoss_w: float,
    high_side_output_capacitance_w: float,
    low_side_output_capacitance_w: float,
    gate_drive_loss_w: float,
    inductor_loss_w: float,
) -> ThermalResult:
    """Solve both temperature-dependent Rds-on fixed points."""
    ambient_temperature_c = config.thermal.ambient_temperature_c
    case_path_c_per_w = _case_to_ambient_path_c_per_w(config)
    high_junction_temperature_c = ambient_temperature_c
    low_junction_temperature_c = ambient_temperature_c
    iterations = 0
    converged = False
    residual_c = math.inf

    for iterations in range(1, config.thermal.maximum_iterations + 1):
        high_rds_on_ohm = _hot_rds_on(
            config.device.rds_on_25c_ohm,
            config.device.rds_temperature_coefficient_per_c,
            high_junction_temperature_c,
        )
        low_rds_on_ohm = _hot_rds_on(
            config.device.rds_on_25c_ohm,
            config.device.rds_temperature_coefficient_per_c,
            low_junction_temperature_c,
        )
        high_conduction_loss_w = high_rds_on_ohm * high_side_current_squared_a2
        low_conduction_loss_w = low_rds_on_ohm * low_side_current_squared_a2
        high_device_loss_w = (
            high_conduction_loss_w
            + high_side_eoss_w
            + high_side_output_capacitance_w
        )
        low_device_loss_w = (
            low_conduction_loss_w
            + low_side_eoss_w
            + low_side_output_capacitance_w
        )
        case_temperature_c = ambient_temperature_c + (
            high_device_loss_w + low_device_loss_w
        ) * case_path_c_per_w
        next_high_junction_temperature_c = (
            case_temperature_c
            + high_device_loss_w * config.thermal.junction_to_case_c_per_w
        )
        next_low_junction_temperature_c = (
            case_temperature_c
            + low_device_loss_w * config.thermal.junction_to_case_c_per_w
        )
        residual_c = max(
            abs(next_high_junction_temperature_c - high_junction_temperature_c),
            abs(next_low_junction_temperature_c - low_junction_temperature_c),
        )
        if residual_c <= config.thermal.convergence_tolerance_c:
            high_junction_temperature_c = next_high_junction_temperature_c
            low_junction_temperature_c = next_low_junction_temperature_c
            converged = True
            break
        high_junction_temperature_c = next_high_junction_temperature_c
        low_junction_temperature_c = next_low_junction_temperature_c

    high_rds_on_ohm = _hot_rds_on(
        config.device.rds_on_25c_ohm,
        config.device.rds_temperature_coefficient_per_c,
        high_junction_temperature_c,
    )
    low_rds_on_ohm = _hot_rds_on(
        config.device.rds_on_25c_ohm,
        config.device.rds_temperature_coefficient_per_c,
        low_junction_temperature_c,
    )
    high_conduction_loss_w = high_rds_on_ohm * high_side_current_squared_a2
    low_conduction_loss_w = low_rds_on_ohm * low_side_current_squared_a2
    high_device_loss_w = (
        high_conduction_loss_w
        + high_side_eoss_w
        + high_side_output_capacitance_w
    )
    low_device_loss_w = (
        low_conduction_loss_w
        + low_side_eoss_w
        + low_side_output_capacitance_w
    )
    case_temperature_c = ambient_temperature_c + (
        high_device_loss_w + low_device_loss_w
    ) * case_path_c_per_w
    driver_temperature_c = (
        ambient_temperature_c
        + gate_drive_loss_w * config.thermal.driver_to_ambient_c_per_w
    )
    inductor_temperature_c = (
        ambient_temperature_c
        + inductor_loss_w * config.thermal.inductor_to_ambient_c_per_w
    )
    return ThermalResult(
        high_junction_temperature_c=high_junction_temperature_c,
        low_junction_temperature_c=low_junction_temperature_c,
        case_temperature_c=case_temperature_c,
        driver_temperature_c=driver_temperature_c,
        inductor_temperature_c=inductor_temperature_c,
        high_side_hot_rds_on_ohm=high_rds_on_ohm,
        low_side_hot_rds_on_ohm=low_rds_on_ohm,
        effective_case_to_ambient_c_per_w=case_path_c_per_w,
        iterations=iterations,
        converged=converged,
        fixed_point_residual_c=residual_c,
    )


def simulate_amplifier(
    config: AmplifierConfig = AmplifierConfig(),
) -> SimulationResult:
    """Run the deterministic Class-D loss and thermal simulation."""
    if not isinstance(config, AmplifierConfig):
        raise TypeError("config must be an AmplifierConfig")

    core_equivalent_resistance_ohm = 0.0
    core_converged = False
    core_iteration = 0
    trace: _ElectricalTrace | None = None

    for core_iteration in range(1, config.core_loss_iteration_limit + 1):
        trace = _simulate_electrical(config, core_equivalent_resistance_ohm)
        final_slice = _final_audio_slice(config)
        final_current = trace.inductor_interval_average_current_a[final_slice]
        current_squared_average_a2 = float(np.mean(final_current**2))
        ripple_current_a = _average_boundary_ripple_per_switch_cycle(
            config,
            trace.inductor_boundary_current_a,
        )
        core_proxy_w, _flux_density_t = _core_loss_proxy(config, ripple_current_a)
        if current_squared_average_a2 <= 1e-18:
            next_core_resistance_ohm = 0.0
        else:
            next_core_resistance_ohm = core_proxy_w / current_squared_average_a2
        relative_change = abs(
            next_core_resistance_ohm - core_equivalent_resistance_ohm
        ) / max(next_core_resistance_ohm, 1e-18)
        core_equivalent_resistance_ohm = next_core_resistance_ohm
        if relative_change <= config.core_loss_relative_tolerance:
            core_converged = True
            break

    if trace is None:
        raise RuntimeError("core-loss iteration did not produce an electrical trace")

    # Recompute with the converged equivalent resistance so the trace and loss
    # ledger describe the same circuit.
    trace = _simulate_electrical(config, core_equivalent_resistance_ohm)
    final_slice = _final_audio_slice(config)
    final_current = trace.inductor_interval_average_current_a[final_slice]
    final_voltage = trace.output_voltage_v[final_slice]
    final_states = trace.switch_states[final_slice]
    previous_state = int(trace.switch_states[final_slice.start - 1])

    current_squared_average_a2 = float(np.mean(final_current**2))
    ripple_current_a = _average_boundary_ripple_per_switch_cycle(
        config,
        trace.inductor_boundary_current_a,
    )
    core_proxy_w, core_flux_density_t = _core_loss_proxy(config, ripple_current_a)
    core_equivalent_loss_w = (
        core_equivalent_resistance_ohm * current_squared_average_a2
    )

    (
        high_turn_on,
        high_turn_off,
        low_turn_on,
        low_turn_off,
    ) = _device_event_counts(final_states, previous_state)
    period_s = 1.0 / config.audio_frequency_hz
    high_transition_rate_hz = (high_turn_on + high_turn_off) / period_s
    low_transition_rate_hz = (low_turn_on + low_turn_off) / period_s
    high_gate_on_rate_hz = high_turn_on / period_s
    low_gate_on_rate_hz = low_turn_on / period_s

    high_gate_drive_w = _device_gate_drive_power(
        config.device.total_gate_charge_coulomb,
        config.device.gate_drive_voltage_v,
        high_gate_on_rate_hz,
    )
    low_gate_drive_w = _device_gate_drive_power(
        config.device.total_gate_charge_coulomb,
        config.device.gate_drive_voltage_v,
        low_gate_on_rate_hz,
    )
    high_eoss_w = _device_eoss_power(
        config.device.eoss_per_transition_j,
        high_transition_rate_hz,
    )
    low_eoss_w = _device_eoss_power(
        config.device.eoss_per_transition_j,
        low_transition_rate_hz,
    )
    high_output_capacitance_w = _device_output_capacitance_power(
        config.device.high_side_output_capacitance_f,
        config.device.dc_bus_voltage_v,
        high_transition_rate_hz,
    )
    low_output_capacitance_w = _device_output_capacitance_power(
        config.device.low_side_output_capacitance_f,
        config.device.dc_bus_voltage_v,
        low_transition_rate_hz,
    )

    high_mask = final_states == 1
    low_mask = final_states == -1
    zero_mask = final_states == 0
    sample_count = int(final_current.size)
    high_duty_factor = float(np.count_nonzero(high_mask) / sample_count)
    low_duty_factor = float(np.count_nonzero(low_mask) / sample_count)
    zero_duty_factor = float(np.count_nonzero(zero_mask) / sample_count)
    high_conduction_interval_rms_current_a = (
        float(np.sqrt(np.mean(final_current[high_mask] ** 2)))
        if np.any(high_mask)
        else 0.0
    )
    low_conduction_interval_rms_current_a = (
        float(np.sqrt(np.mean(final_current[low_mask] ** 2)))
        if np.any(low_mask)
        else 0.0
    )
    zero_state_lossless_clamp_conduction_interval_rms_current_a = (
        float(np.sqrt(np.mean(final_current[zero_mask] ** 2)))
        if np.any(zero_mask)
        else 0.0
    )
    # These are whole-window mean squares.  The conduction-interval RMS above
    # is multiplied by duty before it enters the loss and thermal equations.
    high_current_squared_a2 = float(
        np.mean(final_current**2 * high_mask.astype(np.float64))
    )
    low_current_squared_a2 = float(
        np.mean(final_current**2 * low_mask.astype(np.float64))
    )

    ideal_bridge_port_power_w = float(
        np.mean(trace.bridge_port_power_w[final_slice])
    )
    output_power_w = float(np.mean(final_voltage**2) / config.load_resistance_ohm)
    output_rms_v = float(np.sqrt(np.mean(final_voltage**2)))
    inductor_rms_current_a = math.sqrt(current_squared_average_a2)
    inductor_copper_loss_w = _inductor_copper_loss_w(
        config.filter.series_resistance_ohm,
        final_current,
    )
    capacitor_current_a = (
        final_current - final_voltage / config.load_resistance_ohm
    )
    capacitor_rms_current_a = float(
        np.sqrt(np.mean(capacitor_current_a**2))
    )
    capacitor_esr_loss_w = _capacitor_esr_loss_w(
        config.filter.esr_ohm,
        capacitor_current_a,
    )
    initial_current_a = float(
        trace.inductor_boundary_current_a[final_slice.start]
    )
    final_current_boundary_a = float(
        trace.inductor_boundary_current_a[final_slice.stop]
    )
    initial_capacitor_voltage_v = float(
        trace.capacitor_boundary_voltage_v[final_slice.start]
    )
    final_capacitor_voltage_v = float(
        trace.capacitor_boundary_voltage_v[final_slice.stop]
    )
    initial_stored_energy_j = (
        0.5 * config.filter.inductance_h * initial_current_a**2
        + 0.5 * config.filter.capacitance_f * initial_capacitor_voltage_v**2
    )
    final_stored_energy_j = (
        0.5 * config.filter.inductance_h * final_current_boundary_a**2
        + 0.5 * config.filter.capacitance_f * final_capacitor_voltage_v**2
    )
    energy_storage_rate_w = _energy_storage_rate(
        config,
        initial_current_a,
        final_current_boundary_a,
        initial_capacitor_voltage_v,
        final_capacitor_voltage_v,
    )

    energy_residual_w = (
        ideal_bridge_port_power_w
        - output_power_w
        - inductor_copper_loss_w
        - core_equivalent_loss_w
        - capacitor_esr_loss_w
        - energy_storage_rate_w
    )
    energy_residual_percent = (
        100.0
        * abs(energy_residual_w)
        / max(abs(ideal_bridge_port_power_w), 1e-12)
    )

    thermal = _solve_thermal(
        config=config,
        high_side_current_squared_a2=high_current_squared_a2,
        low_side_current_squared_a2=low_current_squared_a2,
        high_side_eoss_w=high_eoss_w,
        low_side_eoss_w=low_eoss_w,
        high_side_output_capacitance_w=high_output_capacitance_w,
        low_side_output_capacitance_w=low_output_capacitance_w,
        gate_drive_loss_w=high_gate_drive_w + low_gate_drive_w,
        inductor_loss_w=inductor_copper_loss_w + core_equivalent_loss_w,
    )
    high_conduction_loss_w = _duty_weighted_conduction_loss(
        thermal.high_side_hot_rds_on_ohm,
        high_conduction_interval_rms_current_a,
        high_duty_factor,
    )
    low_conduction_loss_w = _duty_weighted_conduction_loss(
        thermal.low_side_hot_rds_on_ohm,
        low_conduction_interval_rms_current_a,
        low_duty_factor,
    )

    losses = LossBreakdown(
        high_side=DeviceLossBreakdown(
            conduction_w=high_conduction_loss_w,
            gate_drive_w=high_gate_drive_w,
            eoss_w=high_eoss_w,
            output_capacitance_w=high_output_capacitance_w,
        ),
        low_side=DeviceLossBreakdown(
            conduction_w=low_conduction_loss_w,
            gate_drive_w=low_gate_drive_w,
            eoss_w=low_eoss_w,
            output_capacitance_w=low_output_capacitance_w,
        ),
        inductor_copper_w=inductor_copper_loss_w,
        inductor_core_w=core_equivalent_loss_w,
        capacitor_esr_w=capacitor_esr_loss_w,
    )
    # Source-side integration is intentionally a separate path from the
    # loss-side bucket accounting above.  A miscounted bucket must show up in
    # the ledger residual instead of cancelling algebraically.
    (
        dc_bus_input_w,
        source_side_conduction_w,
        source_side_transition_w,
    ) = _source_bus_input_power_w(
        config=config,
        ideal_bridge_port_power_w=ideal_bridge_port_power_w,
        high_side_rms_current_a=math.sqrt(high_current_squared_a2),
        low_side_rms_current_a=math.sqrt(low_current_squared_a2),
        high_transition_rate_hz=high_transition_rate_hz,
        low_transition_rate_hz=low_transition_rate_hz,
        high_side_hot_rds_on_ohm=thermal.high_side_hot_rds_on_ohm,
        low_side_hot_rds_on_ohm=thermal.low_side_hot_rds_on_ohm,
    )
    source_side_gate_drive_w = (
        config.device.total_gate_charge_coulomb
        * config.device.gate_drive_voltage_v
        * (high_gate_on_rate_hz + low_gate_on_rate_hz)
    )
    total_input_power_w = dc_bus_input_w + source_side_gate_drive_w
    efficiency_percent = _efficiency_percent(
        output_power_w,
        total_input_power_w,
    )
    ledger_residual_w = (
        total_input_power_w
        - output_power_w
        - losses.total_w
        - energy_storage_rate_w
    )
    loss_bucket_reconciliation_residual_w = (
        ledger_residual_w - energy_residual_w
    )
    ledger_closure_passed = (
        abs(ledger_residual_w)
        <= config.energy_closure_tolerance_relative
        * max(abs(total_input_power_w), 1.0)
    )
    filter_closure_passed = (
        abs(energy_residual_w)
        <= config.energy_closure_tolerance_relative
        * max(abs(ideal_bridge_port_power_w), 1.0)
    )
    energy_closure_passed = ledger_closure_passed and filter_closure_passed

    high_rms_current_a = float(np.sqrt(high_current_squared_a2))
    low_rms_current_a = float(np.sqrt(low_current_squared_a2))
    analysis_boundary_current_a = trace.inductor_boundary_current_a[
        final_slice.start : final_slice.stop + 1
    ]
    peak_inductor_current_a = float(
        np.max(np.abs(analysis_boundary_current_a))
    )
    (
        output_thd_percent,
        output_thd_fundamental_bin,
        output_thd_harmonic_count,
    ) = _output_thd_analysis(config, trace.output_voltage_v)

    return SimulationResult(
        config=config,
        pwm_levels=tuple(int(value) for value in np.unique(final_states)),
        output_rms_v=output_rms_v,
        output_power_w=output_power_w,
        ideal_bridge_port_power_w=ideal_bridge_port_power_w,
        source_side_conduction_w=source_side_conduction_w,
        source_side_transition_w=source_side_transition_w,
        dc_bus_input_w=dc_bus_input_w,
        gate_supply_power_w=source_side_gate_drive_w,
        total_input_power_w=total_input_power_w,
        efficiency_percent=efficiency_percent,
        losses=losses,
        thermal=thermal,
        energy_residual_w=energy_residual_w,
        energy_residual_percent=energy_residual_percent,
        initial_stored_energy_j=initial_stored_energy_j,
        final_stored_energy_j=final_stored_energy_j,
        energy_storage_rate_w=energy_storage_rate_w,
        ledger_residual_w=ledger_residual_w,
        loss_bucket_reconciliation_residual_w=(
            loss_bucket_reconciliation_residual_w
        ),
        energy_closure_passed=energy_closure_passed,
        output_thd_percent=output_thd_percent,
        output_thd_fundamental_bin=output_thd_fundamental_bin,
        output_thd_harmonic_count=output_thd_harmonic_count,
        output_dc_offset_v=float(np.mean(final_voltage)),
        core_loss_proxy_w=core_proxy_w,
        core_equivalent_loss_w=core_equivalent_loss_w,
        core_equivalent_resistance_ohm=core_equivalent_resistance_ohm,
        core_flux_density_t=core_flux_density_t,
        core_iterations=core_iteration,
        core_converged=core_converged,
        high_side_turn_on_transitions=high_turn_on,
        high_side_turn_off_transitions=high_turn_off,
        low_side_turn_on_transitions=low_turn_on,
        low_side_turn_off_transitions=low_turn_off,
        high_side_rms_current_a=high_rms_current_a,
        low_side_rms_current_a=low_rms_current_a,
        high_side_conduction_interval_rms_current_a=(
            high_conduction_interval_rms_current_a
        ),
        low_side_conduction_interval_rms_current_a=(
            low_conduction_interval_rms_current_a
        ),
        high_side_conduction_duty_factor=high_duty_factor,
        low_side_conduction_duty_factor=low_duty_factor,
        zero_state_lossless_clamp_conduction_interval_rms_current_a=(
            zero_state_lossless_clamp_conduction_interval_rms_current_a
        ),
        zero_state_lossless_clamp_duty_factor=zero_duty_factor,
        inductor_rms_current_a=inductor_rms_current_a,
        capacitor_rms_current_a=capacitor_rms_current_a,
        core_ripple_current_a=ripple_current_a,
        peak_inductor_current_a=peak_inductor_current_a,
    )


def sweep_loads(
    config: AmplifierConfig,
    load_resistances_ohm: list[float],
) -> list[SimulationResult]:
    """Run the same waveform model at each requested load resistance."""
    if not load_resistances_ohm:
        raise ValueError("at least one load resistance is required")
    return [
        simulate_amplifier(replace(config, load_resistance_ohm=load_ohm))
        for load_ohm in load_resistances_ohm
    ]


def sweep_output_levels(
    config: AmplifierConfig,
    input_amplitudes: list[float],
) -> list[SimulationResult]:
    """Run the same waveform model at each requested normalized input level."""
    if not input_amplitudes:
        raise ValueError("at least one input amplitude is required")
    return [
        simulate_amplifier(replace(config, input_amplitude=amplitude))
        for amplitude in input_amplitudes
    ]

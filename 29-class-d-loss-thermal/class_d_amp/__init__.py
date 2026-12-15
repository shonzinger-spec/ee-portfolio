"""Synthetic Class-D amplifier loss and thermal screening model."""

from .model import (
    AmplifierConfig,
    DeviceLossBreakdown,
    DeviceParameters,
    FilterParameters,
    LossBreakdown,
    SimulationResult,
    ThermalParameters,
    ThermalResult,
    simulate_amplifier,
    sweep_loads,
    sweep_output_levels,
)

__all__ = [
    "AmplifierConfig",
    "DeviceLossBreakdown",
    "DeviceParameters",
    "FilterParameters",
    "LossBreakdown",
    "SimulationResult",
    "ThermalParameters",
    "ThermalResult",
    "simulate_amplifier",
    "sweep_loads",
    "sweep_output_levels",
]

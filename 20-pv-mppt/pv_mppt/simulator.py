"""Averaged four-switch buck-boost converter with P&O, IncCond and peak-scan MPPT."""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .mppt import PeakScan, incremental_conductance_direction, perturb_observe_direction
from .pv import PVConfig, array_current, string_voltage


@dataclass(frozen=True)
class ConverterConfig:
    inductance_h: float = 0.005
    input_capacitance_f: float = 0.020
    output_capacitance_f: float = 0.050
    load_resistance_ohm: float = 15.0
    inductor_resistance_ohm: float = 0.08
    efficiency: float = 0.96
    duty_min: float = 0.05
    duty_max: float = 0.90
    voltage_kp: float = 0.003
    voltage_ki: float = 0.010
    mppt_voltage_step_v: float = 0.8
    sample_period_s: float = 0.10


def shading_profile(time_s):
    """Return deterministic moving-cloud irradiance for three series substrings."""
    if time_s < 4.0:
        return np.array([1000.0, 1000.0, 1000.0])
    if time_s < 8.0:
        return np.array([1000.0, 480.0, 1000.0])
    if time_s < 12.0:
        return np.array([720.0, 260.0, 900.0])
    return np.array([950.0, 780.0, 500.0])



@lru_cache(maxsize=32)
def _lookup_curve(irradiance_key, pv_config):
    profile = np.asarray(irradiance_key, dtype=float)
    open_circuit_voltage = string_voltage(0.0, profile, pv_config)
    voltage_grid = np.linspace(0.0, open_circuit_voltage, 161)
    current_grid = np.array([array_current(voltage, profile, pv_config)
                             for voltage in voltage_grid])
    return voltage_grid, current_grid


def simulate_controller(algorithm, duration_s=16.0, dt_s=0.002,
                        pv_config=PVConfig(), converter_config=ConverterConfig(),
                        profile=shading_profile):
    """Run one tracker. "scan" is P&O with a voltage sweep after each sudden power change.

    `profile` maps time to the irradiance of each substring and must be piecewise constant.
    """
    if algorithm not in ("po", "inccond", "scan"):
        raise ValueError("algorithm must be 'po', 'inccond' or 'scan'")
    count = int(round(duration_s / dt_s)) + 1
    time = np.linspace(0.0, duration_s, count)
    voltage_pv = np.zeros(count)
    current_pv = np.zeros(count)
    voltage_out = np.zeros(count)
    current_inductor = np.zeros(count)
    duty_trace = np.zeros(count)
    reference_trace = np.zeros(count)
    irradiance_trace = np.zeros((count, pv_config.substring_count))
    power = np.zeros(count)

    irradiance_trace[0] = profile(time[0])
    voc_start = string_voltage(0.0, irradiance_trace[0], pv_config)
    low_reference, high_reference = 0.08 * voc_start, 0.94 * voc_start
    scan = PeakScan(low_reference, high_reference,
                    1.25 * pv_config.reference_photocurrent_a) if algorithm == "scan" else None
    lookup = {tuple(irradiance_trace[0]): _lookup_curve(tuple(irradiance_trace[0]), pv_config)}
    voltage_pv[0] = 0.76 * voc_start
    current_grid = lookup[tuple(irradiance_trace[0])][1]
    voltage_grid = lookup[tuple(irradiance_trace[0])][0]
    current_pv[0] = np.interp(voltage_pv[0], voltage_grid, current_grid,
                              left=current_grid[0], right=0.0)
    voltage_out[0] = 48.0
    duty_trace[0] = np.clip(voltage_out[0] / (voltage_pv[0] + voltage_out[0]),
                            converter_config.duty_min, converter_config.duty_max)
    current_inductor[0] = max(current_pv[0] / duty_trace[0], 0.1)
    reference_trace[0] = voltage_pv[0]
    power[0] = voltage_pv[0] * current_pv[0]

    ref_voltage = reference_trace[0]
    previous_voltage = voltage_pv[0]
    previous_current = current_pv[0]
    previous_power = power[0]
    direction = 1
    integral = 0.0
    sample_stride = max(1, int(round(converter_config.sample_period_s / dt_s)))

    for index in range(1, count):
        now = time[index]
        irradiance_trace[index] = profile(now)
        v_pv = voltage_pv[index - 1]
        i_l = current_inductor[index - 1]
        v_out = voltage_out[index - 1]
        profile_key = tuple(irradiance_trace[index])
        if profile_key not in lookup:
            lookup[profile_key] = _lookup_curve(profile_key, pv_config)
        voltage_grid, current_grid = lookup[profile_key]
        i_pv = np.interp(max(v_pv, 0.0), voltage_grid, current_grid,
                         left=current_grid[0], right=0.0)
        measured_power = max(v_pv, 0.0) * i_pv
        if index % sample_stride == 0:
            swept = scan.update(v_pv, measured_power, previous_power) if scan else None
            if swept is not None:
                ref_voltage = swept
            elif algorithm in ("po", "scan"):
                direction = perturb_observe_direction(previous_power, measured_power, direction)
            else:
                direction = incremental_conductance_direction(
                    max(previous_voltage, 1e-6), previous_current,
                    v_pv - previous_voltage, i_pv - previous_current)
            if swept is None:
                ref_voltage += direction * converter_config.mppt_voltage_step_v
            ref_voltage = np.clip(ref_voltage, low_reference, high_reference)
            previous_voltage = v_pv
            previous_current = i_pv
            previous_power = measured_power
        feedforward = v_out / max(v_out + max(v_pv, 1.0), 1.0)
        error = v_pv - ref_voltage
        integral = np.clip(integral + converter_config.voltage_ki * error * dt_s,
                           -0.20, 0.20)
        duty = float(np.clip(feedforward + converter_config.voltage_kp * error + integral,
                             converter_config.duty_min, converter_config.duty_max))

        # Averaged non-inverting buck-boost model: L di/dt = D*Vin -(1-D)*Vout - R*i.
        d_inductor = (duty * v_pv - (1.0 - duty) * v_out
                      - converter_config.inductor_resistance_ohm * i_l) / converter_config.inductance_h
        d_vpv = (i_pv - duty * i_l) / converter_config.input_capacitance_f
        d_vout = ((1.0 - duty) * i_l * converter_config.efficiency
                  - v_out / converter_config.load_resistance_ohm) / converter_config.output_capacitance_f
        current_inductor[index] = np.clip(i_l + dt_s * d_inductor, 0.0, 30.0)
        voltage_pv[index] = np.clip(v_pv + dt_s * d_vpv, 0.0, 1.05 * voc_start)
        voltage_out[index] = np.clip(v_out + dt_s * d_vout, 0.0, 100.0)
        current_pv[index] = i_pv
        power[index] = max(v_pv, 0.0) * i_pv
        duty_trace[index] = duty
        reference_trace[index] = ref_voltage

    return {
        "time_s": time, "voltage_pv_v": voltage_pv, "current_pv_a": current_pv,
        "power_pv_w": power, "voltage_out_v": voltage_out,
        "inductor_current_a": current_inductor, "duty": duty_trace,
        "reference_voltage_v": reference_trace,
        "irradiance_w_m2": irradiance_trace,
    }

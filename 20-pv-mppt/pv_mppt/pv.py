"""Single-diode PV substring string model with ideal bypass-diode clamp."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PVConfig:
    substring_count: int = 3
    reference_irradiance_w_m2: float = 1000.0
    reference_photocurrent_a: float = 5.0
    open_circuit_voltage_v: float = 21.0
    diode_voltage_scale_v: float = 1.2
    series_resistance_ohm: float = 0.10
    shunt_resistance_ohm: float = 300.0
    bypass_drop_v: float = 0.50

    def __post_init__(self):
        if self.substring_count < 1 or min(
            self.reference_irradiance_w_m2, self.reference_photocurrent_a,
            self.open_circuit_voltage_v, self.diode_voltage_scale_v,
            self.series_resistance_ohm, self.shunt_resistance_ohm,
            self.bypass_drop_v,
        ) <= 0:
            raise ValueError("PV parameters must be positive and include a substring")

    @property
    def saturation_current_a(self):
        iph = self.reference_photocurrent_a
        voc = self.open_circuit_voltage_v
        return (iph - voc / self.shunt_resistance_ohm) / np.expm1(
            voc / self.diode_voltage_scale_v)


def substring_voltage(current_a, irradiance_w_m2, config=PVConfig()):
    """Invert the single-diode equation; clamp reverse substring voltage by bypass.

    I = Iph - I0*(exp((V + I*Rs)/a)-1) - (V + I*Rs)/Rsh.
    Bisection avoids fragile Newton steps near the knee and under shade.
    """
    if irradiance_w_m2 < 0 or current_a < 0:
        raise ValueError("current and irradiance must be nonnegative")
    iph = config.reference_photocurrent_a * irradiance_w_m2 / config.reference_irradiance_w_m2
    i0 = config.saturation_current_a
    low = -config.bypass_drop_v
    # Open-circuit voltage rises with irradiance; twice the reference value always bounds it.
    high = 2.0 * config.open_circuit_voltage_v

    def residual(voltage):
        junction_v = voltage + current_a * config.series_resistance_ohm
        exponent = np.clip(junction_v / config.diode_voltage_scale_v, -80.0, 80.0)
        return iph - i0 * np.expm1(exponent) - junction_v / config.shunt_resistance_ohm - current_a

    if residual(low) < 0.0:
        return -config.bypass_drop_v
    if residual(high) > 0.0:
        raise ValueError("irradiance is outside the range of the voltage solver")
    for _ in range(32):
        middle = 0.5 * (low + high)
        if residual(middle) > 0.0:
            low = middle
        else:
            high = middle
    return max(-config.bypass_drop_v, 0.5 * (low + high))


def string_voltage(current_a, irradiance_by_substring, config=PVConfig()):
    irradiances = np.asarray(irradiance_by_substring, dtype=float)
    if irradiances.shape != (config.substring_count,) or not np.all(np.isfinite(irradiances)):
        raise ValueError("irradiance profile must have one finite value per substring")
    if np.any(irradiances < 0):
        raise ValueError("irradiance cannot be negative")
    return float(sum(substring_voltage(current_a, irradiance, config)
                     for irradiance in irradiances))


def array_current(voltage_v, irradiance_by_substring, config=PVConfig()):
    """Find string current at voltage using monotonic bisection over current."""
    if voltage_v < 0 or not np.isfinite(voltage_v):
        raise ValueError("array voltage must be finite and nonnegative")
    irradiances = np.asarray(irradiance_by_substring, dtype=float)
    if irradiances.shape != (config.substring_count,) or not np.all(np.isfinite(irradiances)):
        raise ValueError("irradiance profile must have one finite value per substring")
    if np.any(irradiances < 0):
        raise ValueError("irradiance cannot be negative")
    if voltage_v >= string_voltage(0.0, irradiances, config):
        return 0.0
    upper = max(config.reference_photocurrent_a
                * float(np.max(irradiances)) / config.reference_irradiance_w_m2, 1e-9)
    low = 0.0
    for _ in range(32):
        middle = 0.5 * (low + upper)
        if string_voltage(middle, irradiances, config) > voltage_v:
            low = middle
        else:
            upper = middle
    return 0.5 * (low + upper)


def power_curve(irradiance_by_substring, voltage_grid_v, config=PVConfig()):
    voltage = np.asarray(voltage_grid_v, dtype=float)
    current = np.array([array_current(v, irradiance_by_substring, config) for v in voltage])
    return current, voltage * current


def highest_peak_power(irradiance_by_substring, config=PVConfig(), points=1500):
    """Highest point of the whole power curve, found by sweeping string current."""
    limit = config.reference_photocurrent_a * float(np.max(irradiance_by_substring)) / config.reference_irradiance_w_m2
    return max(current * string_voltage(current, irradiance_by_substring, config)
               for current in np.linspace(0.0, limit, points))

"""Low-loss distributed-parameter line transient and two-ended locator."""
from dataclasses import dataclass

import numpy as np
from scipy.signal import correlate, correlation_lags


@dataclass(frozen=True)
class LineConfig:
    length_km: float = 200.0
    inductance_h_per_km: float = 2.0e-3
    capacitance_f_per_km: float = 12.5e-9
    resistance_ohm_per_km: float = 0.03
    conductance_s_per_km: float = 0.0
    fundamental_hz: float = 60.0
    sample_rate_hz: float = 5.0e6
    record_duration_s: float = 1.35e-3
    pulse_sigma_s: float = 1.5e-6
    surge_voltage_v: float = 25000.0
    noise_std_a: float = 0.35

    def __post_init__(self):
        if min(self.length_km, self.inductance_h_per_km,
               self.capacitance_f_per_km, self.sample_rate_hz,
               self.record_duration_s, self.pulse_sigma_s,
               self.surge_voltage_v) <= 0:
            raise ValueError("line and sampling parameters must be positive")
        if self.resistance_ohm_per_km < 0 or self.conductance_s_per_km < 0:
            raise ValueError("line losses cannot be negative")
        if self.noise_std_a < 0:
            raise ValueError("noise standard deviation cannot be negative")
        if self.sample_rate_hz < 1.0e6:
            raise ValueError("sample rate is too low for the intended location resolution")

    @property
    def wave_velocity_m_s(self):
        inductance_h_m = self.inductance_h_per_km / 1000.0
        capacitance_f_m = self.capacitance_f_per_km / 1000.0
        return 1.0 / np.sqrt(inductance_h_m * capacitance_f_m)

    @property
    def characteristic_impedance_ohm(self):
        inductance_h_m = self.inductance_h_per_km / 1000.0
        capacitance_f_m = self.capacitance_f_per_km / 1000.0
        return float(np.sqrt(inductance_h_m / capacitance_f_m))

    @property
    def attenuation_neper_per_km(self):
        zc = self.characteristic_impedance_ohm
        return 0.5 * (self.resistance_ohm_per_km / zc
                      + self.conductance_s_per_km * zc)


def _gaussian_pulse(time_s, center_s, sigma_s):
    return np.exp(-0.5 * ((time_s - center_s) / sigma_s) ** 2)


def simulate_fault(distance_km, fault_resistance_ohm=12000.0,
                   clock_skew_b_s=0.0, config=LineConfig(), seed=2026):
    """Simulate noisy two-terminal incident waves from one high-Z fault.

    Endpoint current references point from each terminal toward the fault. The
    line uses distributed L'/C' to set wave speed and Z0, with low-loss
    R'/G'-based attenuation. Pulse broadening is a simple synthetic channel
    approximation rather than a frequency-dependent telegrapher-equation solve.
    """
    if not 0.0 < distance_km < config.length_km:
        raise ValueError("fault distance must lie inside the line")
    if fault_resistance_ohm <= 0:
        raise ValueError("fault resistance must be positive")
    if not np.isfinite(clock_skew_b_s):
        raise ValueError("clock skew must be finite")
    sample_count = int(round(config.record_duration_s * config.sample_rate_hz))
    time_s = np.arange(sample_count, dtype=float) / config.sample_rate_hz
    velocity_km_s = config.wave_velocity_m_s / 1000.0
    arrival_a_s = distance_km / velocity_km_s
    arrival_b_s = (config.length_km - distance_km) / velocity_km_s + clock_skew_b_s
    sigma_a = config.pulse_sigma_s * np.sqrt(1.0 + distance_km / config.length_km)
    sigma_b = config.pulse_sigma_s * np.sqrt(
        1.0 + (config.length_km - distance_km) / config.length_km)
    source_current_a = config.surge_voltage_v / fault_resistance_ohm
    amplitude_a = source_current_a * np.exp(-config.attenuation_neper_per_km * distance_km)
    amplitude_b = source_current_a * np.exp(
        -config.attenuation_neper_per_km * (config.length_km - distance_km))
    rng = np.random.default_rng(seed)
    signal_a = amplitude_a * _gaussian_pulse(time_s, arrival_a_s, sigma_a)
    signal_b = amplitude_b * _gaussian_pulse(time_s, arrival_b_s, sigma_b)
    signal_a += rng.normal(0.0, config.noise_std_a, sample_count)
    signal_b += rng.normal(0.0, config.noise_std_a, sample_count)
    voltage_a = signal_a * config.characteristic_impedance_ohm
    voltage_b = signal_b * config.characteristic_impedance_ohm
    return {"time_s": time_s, "current_a": signal_a, "current_b": signal_b,
            "voltage_a_v": voltage_a, "voltage_b_v": voltage_b,
            "true_distance_km": distance_km,
            "arrival_a_s": arrival_a_s, "arrival_b_s": arrival_b_s,
            "fault_resistance_ohm": fault_resistance_ohm}


def matched_filter_arrival(signal, sample_rate_hz, pulse_sigma_s):
    """Estimate Gaussian wavefront center with matched correlation and peak fit."""
    values = np.asarray(signal, dtype=float)
    if values.ndim != 1 or len(values) < 8 or not np.all(np.isfinite(values)):
        raise ValueError("signal must be a finite one-dimensional record")
    if sample_rate_hz <= 0 or pulse_sigma_s <= 0:
        raise ValueError("sample rate and pulse width must be positive")
    half_width = max(4, int(round(6.0 * pulse_sigma_s * sample_rate_hz)))
    sample_offsets = np.arange(-half_width, half_width + 1) / sample_rate_hz
    template = np.exp(-0.5 * (sample_offsets / pulse_sigma_s) ** 2)
    template -= np.mean(template)
    corr = correlate(values - np.mean(values), template, mode="full", method="fft")
    lags = correlation_lags(len(values), len(template), mode="full")
    magnitude = np.abs(corr)
    peak_index = int(np.argmax(magnitude))
    fractional_sample = 0.0
    if 0 < peak_index < len(magnitude) - 1:
        left, center, right = magnitude[peak_index - 1:peak_index + 2]
        denominator = left - 2.0 * center + right
        if abs(denominator) > 1e-15:
            fractional_sample = float(np.clip(0.5 * (left - right) / denominator, -1.0, 1.0))
    arrival_index = lags[peak_index] + half_width + fractional_sample
    residual_std = float(np.std(values - np.mean(values)))
    quality = float(magnitude[peak_index] / max(residual_std, 1e-12))
    return float(arrival_index / sample_rate_hz), quality


def locate_fault(signal_a, signal_b, config=LineConfig(), clock_offset_correction_b_s=0.0):
    arrival_a_s, quality_a = matched_filter_arrival(
        signal_a, config.sample_rate_hz, config.pulse_sigma_s * np.sqrt(1.5))
    arrival_b_s, quality_b = matched_filter_arrival(
        signal_b, config.sample_rate_hz, config.pulse_sigma_s * np.sqrt(1.5))
    corrected_b_s = arrival_b_s - clock_offset_correction_b_s
    distance_m = (config.length_km * 1000.0
                  + config.wave_velocity_m_s * (arrival_a_s - corrected_b_s)) / 2.0
    distance_km = distance_m / 1000.0
    return {"arrival_a_s": arrival_a_s, "arrival_b_s": corrected_b_s,
            "distance_km": float(distance_km),
            "distance_inside_line": 0.0 <= distance_km <= config.length_km,
            "quality_a": quality_a, "quality_b": quality_b}

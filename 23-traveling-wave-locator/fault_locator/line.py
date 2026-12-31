"""Low-loss distributed-parameter line transient and two-ended locator."""
from dataclasses import dataclass

import numpy as np
from scipy.signal import correlate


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
    terminal_reflection: float = -0.5  # voltage reflection where the line meets a low-impedance bus

    def __post_init__(self):
        if not all(np.isfinite(v) for v in vars(self).values()):
            raise ValueError("every setting must be a finite number")
        if min(self.length_km, self.inductance_h_per_km,
               self.capacitance_f_per_km, self.sample_rate_hz,
               self.record_duration_s, self.pulse_sigma_s,
               self.surge_voltage_v) <= 0:
            raise ValueError("line and sampling parameters must be positive")
        if self.resistance_ohm_per_km < 0 or self.conductance_s_per_km < 0:
            raise ValueError("line losses cannot be negative")
        if self.noise_std_a < 0:
            raise ValueError("noise standard deviation cannot be negative")
        if not -1.0 < self.terminal_reflection < 1.0:
            raise ValueError("terminal reflection must be between -1 and 1")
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


def _arrivals(distance_km, other_km, fault_resistance_ohm, config):
    """Path length and incident voltage (relative to the launched wave) of each wave at one terminal."""
    z = config.characteristic_impedance_ohm
    gamma = config.terminal_reflection
    through = 2 * fault_resistance_ohm / (2 * fault_resistance_ohm + z)  # a wave passing the fault
    back = -z / (2 * fault_resistance_ohm + z)                           # a wave bouncing off it
    length = distance_km + other_km
    return [(distance_km, 1.0),
            (3 * distance_km, gamma * back),
            (other_km + length, gamma * through),
            (distance_km + 2 * length, gamma ** 2 * through ** 2)]


def simulate_fault(distance_km, fault_resistance_ohm=12000.0,
                   clock_skew_b_s=0.0, config=LineConfig(), seed=2026):
    """Simulate noisy two-terminal records from one high-resistance fault.

    The fault connects a source behind its resistance to the two halves of the
    line in parallel, so each half receives half the current. Waves then travel
    outward, partly reflect at each terminal, and pass or bounce off the fault.
    Later multiple reflections are left out. Pulse broadening is a simple
    approximation rather than a frequency-dependent telegrapher-equation solve.
    """
    if not 0.0 < distance_km < config.length_km:
        raise ValueError("fault distance must lie inside the line")
    if not 0 < fault_resistance_ohm < np.inf:
        raise ValueError("fault resistance must be positive and finite")
    if not np.isfinite(clock_skew_b_s):
        raise ValueError("clock skew must be finite")
    velocity_km_s = config.wave_velocity_m_s / 1000.0
    last_first_arrival = max(distance_km / velocity_km_s, (config.length_km - distance_km) / velocity_km_s + clock_skew_b_s)
    if config.record_duration_s < last_first_arrival + 10 * config.pulse_sigma_s:
        raise ValueError("record is too short to hold the first arrival at both terminals")
    sample_count = int(round(config.record_duration_s * config.sample_rate_hz))
    time_s = np.arange(sample_count, dtype=float) / config.sample_rate_hz
    z = config.characteristic_impedance_ohm
    launched_a = config.surge_voltage_v / (fault_resistance_ohm + z / 2) / 2
    rng = np.random.default_rng(seed)
    result = {"time_s": time_s, "true_distance_km": distance_km, "fault_resistance_ohm": fault_resistance_ohm,
              "launched_current_a": launched_a}
    for name, near, far, skew in (("a", distance_km, config.length_km - distance_km, 0.0),
                                  ("b", config.length_km - distance_km, distance_km, clock_skew_b_s)):
        incident = np.zeros(sample_count)
        for path_km, factor in _arrivals(near, far, fault_resistance_ohm, config):
            sigma = config.pulse_sigma_s * np.sqrt(1.0 + path_km / config.length_km)
            incident += (factor * launched_a * np.exp(-config.attenuation_neper_per_km * path_km)
                         * _gaussian_pulse(time_s, path_km / velocity_km_s + skew, sigma))
        # At the terminal the current is incident minus reflected, the voltage incident plus reflected.
        current = incident * (1 - config.terminal_reflection)
        voltage = incident * (1 + config.terminal_reflection) * z
        result[f"arrival_{name}_s"] = near / velocity_km_s + skew
        result[f"current_{name}"] = current + rng.normal(0.0, config.noise_std_a, sample_count)
        result[f"voltage_{name}_v"] = voltage + rng.normal(0.0, config.noise_std_a * z, sample_count)
    return result


DETECTION_SIGMA = 6.0


def matched_filter_arrival(signal, sample_rate_hz, pulse_sigma_s):
    """Time of the first pulse standing clear of the noise, and its signal-to-noise ratio.

    Returns (None, ratio) when nothing exceeds six times the noise.
    """
    values = np.asarray(signal, dtype=float)
    if values.ndim != 1 or len(values) < 8 or not np.all(np.isfinite(values)):
        raise ValueError("signal must be a finite one-dimensional record")
    if not (0 < sample_rate_hz < np.inf and 0 < pulse_sigma_s < np.inf):
        raise ValueError("sample rate and pulse width must be positive")
    half_width = max(4, int(round(6.0 * pulse_sigma_s * sample_rate_hz)))
    sample_offsets = np.arange(-half_width, half_width + 1) / sample_rate_hz
    template = np.exp(-0.5 * (sample_offsets / pulse_sigma_s) ** 2)
    magnitude = np.abs(correlate(values - np.median(values), template, mode="same", method="fft"))
    # The median of |noise| is 0.6745 standard deviations and ignores the few samples holding pulses.
    noise = float(np.median(magnitude)) / 0.6745
    highest = float(magnitude.max())
    ratio = highest / noise if noise > 1e-9 * highest else np.inf
    if highest == 0 or ratio < DETECTION_SIGMA:
        return None, 0.0 if highest == 0 else float(ratio)
    # Take the first pulse, not the largest: echoes and interference come later.
    # The small floor keeps the skirts of a noise-free pulse from counting.
    first = int(np.argmax(magnitude >= max(DETECTION_SIGMA * noise, 1e-3 * highest)))
    peak = first + int(np.argmax(magnitude[first:first + half_width + 1]))
    fraction = 0.0
    if 0 < peak < len(magnitude) - 1:
        left, center, right = magnitude[peak - 1:peak + 2]
        curvature = left - 2.0 * center + right
        if curvature < 0:
            fraction = float(np.clip(0.5 * (left - right) / curvature, -0.5, 0.5))
    return float((peak + fraction) / sample_rate_hz), float(magnitude[peak] / noise) if noise > 0 else np.inf


def locate_fault(signal_a, signal_b, config=LineConfig(), clock_offset_correction_b_s=0.0):
    """Locate the fault, or say why it cannot be located."""
    if not np.isfinite(clock_offset_correction_b_s):
        raise ValueError("clock correction must be finite")
    width = config.pulse_sigma_s * np.sqrt(1.5)
    arrival_a_s, quality_a = matched_filter_arrival(signal_a, config.sample_rate_hz, width)
    arrival_b_s, quality_b = matched_filter_arrival(signal_b, config.sample_rate_hz, width)
    result = {"located": False, "reason": "", "arrival_a_s": arrival_a_s, "arrival_b_s": arrival_b_s,
              "distance_km": None, "error_per_percent_speed_m": None, "quality_a": quality_a, "quality_b": quality_b}
    missing = [name for name, arrival in (("A", arrival_a_s), ("B", arrival_b_s)) if arrival is None]
    if missing:
        return {**result, "reason": "no pulse above the noise at terminal " + " and ".join(missing)}
    corrected_b_s = arrival_b_s - clock_offset_correction_b_s
    offset_m = config.wave_velocity_m_s * (arrival_a_s - corrected_b_s) / 2.0
    distance_km = config.length_km / 2.0 + offset_m / 1000.0
    result["arrival_b_s"] = corrected_b_s
    if not 0.0 <= distance_km <= config.length_km:
        return {**result, "reason": "arrival times do not fit a fault on this line"}
    # The answer scales with the assumed wave speed, measured from the middle of the line.
    return {**result, "located": True, "distance_km": float(distance_km),
            "error_per_percent_speed_m": float(abs(offset_m) * 0.01)}

"""Averaged peak-current-mode synchronous buck small-signal model."""
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class BuckConfig:
    input_voltage_v: float = 48.0
    output_voltage_v: float = 30.0
    duty_ratio: float = 0.6354166666666666
    load_resistance_ohm: float = 3.0
    inductance_h: float = 500e-6
    inductor_dcr_ohm: float = 0.05
    capacitance_f: float = 470e-6
    capacitor_esr_ohm: float = 0.03
    switching_frequency_hz: float = 50000.0
    current_sense_gain_v_per_a: float = 0.02
    slope_compensation_factor: float = 1.5
    pi_kp_v_per_v: float = 0.0004
    pi_ki_v_per_v_s: float = 0.08

    def __post_init__(self):
        if min(self.input_voltage_v, self.output_voltage_v, self.duty_ratio,
               self.load_resistance_ohm, self.inductance_h, self.capacitance_f,
               self.switching_frequency_hz, self.current_sense_gain_v_per_a) <= 0:
            raise ValueError("power stage ratings must be positive")
        if not 0 < self.duty_ratio < 1 or self.duty_ratio > 0.95:
            raise ValueError("duty ratio must be in (0, 0.95]")
        if self.inductor_dcr_ohm < 0 or self.capacitor_esr_ohm < 0:
            raise ValueError("parasitic resistances cannot be negative")
        if self.slope_compensation_factor < 0 or self.pi_kp_v_per_v < 0 or self.pi_ki_v_per_v_s < 0:
            raise ValueError("compensation and PI gains cannot be negative")


def slope_compensation(config=BuckConfig()):
    """Return inductor slopes, minimum artificial ramp, selected ramp, and modulator gain.

    For D > 0.5, the peak-current-mode stability criterion requires an added
    down-slope of at least (m2-m1)/2 in the sensed-current domain. Convert that
    ramp to comparator volts using the current-sense gain. Modulator gain is
    fs divided by the summed comparator ramp slopes, in duty per control volt.
    """
    m1_a_per_s = (config.input_voltage_v - config.output_voltage_v) / config.inductance_h
    m2_a_per_s = config.output_voltage_v / config.inductance_h
    minimum_a_per_s = max(0.0, (m2_a_per_s - m1_a_per_s) / 2.0)
    added_a_per_s = minimum_a_per_s * config.slope_compensation_factor
    sensed_rising_v_per_s = config.current_sense_gain_v_per_a * m1_a_per_s
    artificial_v_per_s = config.current_sense_gain_v_per_a * added_a_per_s
    modulator_gain_duty_per_v = config.switching_frequency_hz / max(
        sensed_rising_v_per_s + artificial_v_per_s, 1e-12)
    return {
        "inductor_rise_slope_a_per_s": m1_a_per_s,
        "inductor_fall_slope_a_per_s": m2_a_per_s,
        "minimum_compensation_a_per_s": minimum_a_per_s,
        "selected_compensation_a_per_s": added_a_per_s,
        "artificial_ramp_v_per_s": artificial_v_per_s,
        "modulator_gain_duty_per_v": modulator_gain_duty_per_v,
    }


def linearize(config=BuckConfig()):
    """Return state-space control-to-output model with state [iL, vC].

    Capacitor ESR is retained by solving vout = vC + rC*iC and iC=iL-vout/R.
    Inductor DCR is included in the inductor state equation. The independent
    input is duty perturbation around the configured operating point.
    """
    denominator = config.load_resistance_ohm + config.capacitor_esr_ohm
    vout_from_i = (config.capacitor_esr_ohm * config.load_resistance_ohm
                   / denominator)
    vout_from_vc = config.load_resistance_ohm / denominator
    a = np.array([
        [-(vout_from_i + config.inductor_dcr_ohm) / config.inductance_h,
         -vout_from_vc / config.inductance_h],
        [(1.0 - vout_from_i / config.load_resistance_ohm) / config.capacitance_f,
         -(vout_from_vc / config.load_resistance_ohm) / config.capacitance_f],
    ])
    b_duty = np.array([[config.input_voltage_v / config.inductance_h], [0.0]])
    c = np.array([[vout_from_i, vout_from_vc]])
    d = np.array([[0.0]])
    return {"A": a, "B_duty": b_duty, "C": c, "D": d,
            "output_from_inductor_current": vout_from_i,
            "output_from_capacitor_voltage": vout_from_vc,
            "natural_frequency_hz": float(1.0 / (2 * np.pi * np.sqrt(
                config.inductance_h * config.capacitance_f))),
            "damping_resistance_ohm": config.load_resistance_ohm}


def plant_response(frequency_hz, config=BuckConfig()):
    model = linearize(config)
    omega = 2.0 * np.pi * np.asarray(frequency_hz, dtype=float)
    response = np.empty(omega.shape, dtype=complex)
    for index, value in np.ndenumerate(omega):
        resolvent = 1j * value * np.eye(2) - model["A"]
        response[index] = (model["C"] @ np.linalg.solve(resolvent, model["B_duty"]))[0, 0]
    return response


def frequency_response(frequency_hz, config=BuckConfig()):
    frequency = np.asarray(frequency_hz, dtype=float)
    if frequency.ndim != 1 or np.any(frequency <= 0) or not np.all(np.isfinite(frequency)):
        raise ValueError("frequency vector must be finite, positive, and one-dimensional")
    modulator = slope_compensation(config)["modulator_gain_duty_per_v"]
    plant = plant_response(frequency, config)
    controller = config.pi_kp_v_per_v + config.pi_ki_v_per_v_s / (1j * 2 * np.pi * frequency)
    loop = modulator * controller * plant
    closed = loop / (1.0 + loop)
    return {"frequency_hz": frequency, "plant": plant,
            "open_loop": loop, "closed_loop": closed}



def closed_loop_response(frequency_hz, config=BuckConfig()):
    """Reference-to-output transfer response under unity feedback."""
    return frequency_response(frequency_hz, config)["closed_loop"]


def _crossing_frequency(frequency, magnitude, target):
    indices = np.flatnonzero((magnitude[:-1] - target) * (magnitude[1:] - target) <= 0)
    if not indices.size:
        return None
    index = int(indices[0])
    y0, y1 = np.log(max(magnitude[index], 1e-300)), np.log(max(magnitude[index + 1], 1e-300))
    x0, x1 = np.log(frequency[index]), np.log(frequency[index + 1])
    target_log = np.log(target)
    if abs(y1 - y0) < 1e-15:
        return float(frequency[index])
    return float(np.exp(x0 + (target_log - y0) * (x1 - x0) / (y1 - y0)))


def loop_stability(config=BuckConfig(), points=5000):
    low = max(0.1, config.switching_frequency_hz / 1e6)
    high = config.switching_frequency_hz / 2.0
    frequency = np.logspace(np.log10(low), np.log10(high), points)
    response = frequency_response(frequency, config)
    loop = response["open_loop"]
    magnitude = np.abs(loop)
    phase_deg = np.unwrap(np.angle(loop)) * 180.0 / np.pi
    crossover = _crossing_frequency(frequency, magnitude, 1.0)
    if crossover is None:
        phase_margin = None
    else:
        phase_at_cross = float(np.interp(np.log(crossover), np.log(frequency), phase_deg))
        phase_margin = 180.0 + phase_at_cross
    phase_cross = _crossing_frequency(frequency, -phase_deg, 180.0)
    if phase_cross is None:
        gain_margin_db = float("inf")
    else:
        gain_at_phase = float(np.interp(np.log(phase_cross), np.log(frequency),
                                        20 * np.log10(np.maximum(magnitude, 1e-300))))
        gain_margin_db = -gain_at_phase
    return {"frequency_hz": frequency, "open_loop": loop,
            "gain_crossover_hz": crossover, "phase_margin_deg": phase_margin,
            "phase_crossover_hz": phase_cross, "gain_margin_db": gain_margin_db}


def simulate_reference_step(config=BuckConfig(), step_v=0.01,
                            duration_s=0.08, sample_count=2000):
    """Integrate linear closed-loop response to a small reference step."""
    model = linearize(config)
    modulator = slope_compensation(config)["modulator_gain_duty_per_v"]
    a = model["A"]
    b = model["B_duty"]
    c = model["C"]
    kp = config.pi_kp_v_per_v
    ki = config.pi_ki_v_per_v_s
    closed_a = np.block([
        [a - b * modulator * kp @ c, b * modulator * ki],
        [-c, np.zeros((1, 1))],
    ])
    reference_b = np.vstack([b * modulator * kp, [[1.0]]])
    def rhs(_time, state):
        return (closed_a @ state + reference_b[:, 0] * step_v)
    time = np.linspace(0.0, duration_s, sample_count)
    result = solve_ivp(rhs, (0.0, duration_s), np.zeros(3), t_eval=time,
                       rtol=1e-7, atol=1e-9, max_step=duration_s / sample_count)
    if not result.success:
        raise RuntimeError(result.message)
    output = (c @ result.y[:2]).ravel()
    return {"time_s": time, "output_deviation_v": output,
            "inductor_current_deviation_a": result.y[0],
            "capacitor_voltage_deviation_v": result.y[1],
            "controller_integral_v_s": result.y[2]}

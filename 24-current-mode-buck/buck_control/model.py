"""Peak-current-mode synchronous buck: small-signal model and switching simulation."""
from dataclasses import dataclass
import math

import numpy as np
from scipy.linalg import expm


@dataclass(frozen=True)
class BuckConfig:
    input_voltage_v: float = 48.0
    output_voltage_v: float = 30.0
    load_resistance_ohm: float = 3.0
    inductance_h: float = 500e-6
    inductor_dcr_ohm: float = 0.05
    capacitance_f: float = 470e-6
    capacitor_esr_ohm: float = 0.03
    switching_frequency_hz: float = 50000.0
    current_sense_gain_v_per_a: float = 0.02
    slope_compensation_factor: float = 3.0
    pi_kp_v_per_v: float = 0.13
    pi_ki_v_per_v_s: float = 250.0
    compensator_pole_hz: float = 11000.0  # near the capacitor ESR zero; keeps ripple out of the comparator

    def __post_init__(self):
        for name, value in vars(self).items():
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
        if min(self.input_voltage_v, self.output_voltage_v,
               self.load_resistance_ohm, self.inductance_h, self.capacitance_f,
               self.switching_frequency_hz, self.current_sense_gain_v_per_a, self.compensator_pole_hz) <= 0:
            raise ValueError("power stage ratings must be positive")
        if self.inductor_dcr_ohm < 0 or self.capacitor_esr_ohm < 0:
            raise ValueError("parasitic resistances cannot be negative")
        if self.slope_compensation_factor < 0 or self.pi_kp_v_per_v < 0 or self.pi_ki_v_per_v_s < 0:
            raise ValueError("compensation and PI gains cannot be negative")
        if self.duty_ratio > 0.95:
            raise ValueError("this output voltage needs a duty ratio above 0.95")

    @property
    def load_current_a(self):
        return self.output_voltage_v / self.load_resistance_ohm

    @property
    def duty_ratio(self):
        """Duty that holds the output voltage, including the inductor's resistance."""
        return (self.output_voltage_v + self.inductor_dcr_ohm * self.load_current_a) / self.input_voltage_v


def slope_compensation(config=BuckConfig()):
    """Inductor slopes, added ramp, modulator gain, and damping at half the switching frequency.

    Above 50% duty, peak current control needs an added ramp of more than
    (m2 - m1) / 2 or each current error grows from cycle to cycle. At exactly
    that ramp the error neither grows nor shrinks, so a real design needs more.
    """
    drop = config.inductor_dcr_ohm * config.load_current_a
    rise = (config.input_voltage_v - config.output_voltage_v - drop) / config.inductance_h
    fall = (config.output_voltage_v + drop) / config.inductance_h
    minimum = max(0.0, (fall - rise) / 2.0)
    added = minimum * config.slope_compensation_factor
    sense = config.current_sense_gain_v_per_a
    damping = (1.0 + added / rise) * (1.0 - config.duty_ratio) - 0.5
    return {
        "inductor_rise_slope_a_per_s": rise,
        "inductor_fall_slope_a_per_s": fall,
        "minimum_compensation_a_per_s": minimum,
        "selected_compensation_a_per_s": added,
        "artificial_ramp_v_per_s": sense * added,
        "modulator_gain_duty_per_v": config.switching_frequency_hz / (sense * (rise + added)),
        # A current error is multiplied by this every cycle; its size must be below 1.
        "cycle_error_ratio": -(fall - added) / (rise + added),
        "half_frequency_q": 1.0 / (math.pi * damping) if damping > 1e-12 else float("inf"),
    }


def linearize(config=BuckConfig()):
    """Power stage with state [inductor current, capacitor voltage].

    Inputs are duty and extra load current. Capacitor ESR is kept by solving
    vout = vC + rC * iC with iC = iL - vout / R - extra load.
    """
    total = config.load_resistance_ohm + config.capacitor_esr_ohm
    from_i = config.capacitor_esr_ohm * config.load_resistance_ohm / total
    from_v = config.load_resistance_ohm / total
    a = np.array([
        [-(from_i + config.inductor_dcr_ohm) / config.inductance_h, -from_v / config.inductance_h],
        [(1.0 - from_i / config.load_resistance_ohm) / config.capacitance_f,
         -(from_v / config.load_resistance_ohm) / config.capacitance_f],
    ])
    return {"A": a, "B_duty": np.array([[config.input_voltage_v / config.inductance_h], [0.0]]),
            "B_load": np.array([[from_i / config.inductance_h], [-from_v / config.capacitance_f]]),
            "C": np.array([[from_i, from_v]]), "D_load": -from_i}


def frequency_response(frequency_hz, config=BuckConfig()):
    """Responses with the current loop closed, including its once-per-cycle sampling.

    Duty follows d = Fm (vc - Ri He iL + kr vout) (R. B. Ridley's model), where
    He = 1 - s T/2 + (s T/pi)^2 stands for sampling the current once per cycle
    and kr for the effect of the output voltage on the current slope.
    """
    frequency = np.asarray(frequency_hz, dtype=float)
    if frequency.ndim != 1 or np.any(frequency <= 0) or not np.all(np.isfinite(frequency)):
        raise ValueError("frequency vector must be finite, positive, and one-dimensional")
    model = linearize(config)
    s = 2j * np.pi * frequency
    states = np.linalg.solve(s[:, None, None] * np.eye(2) - model["A"], model["B_duty"][None, :, :])
    current = states[:, 0, 0]
    output = (model["C"] @ states)[:, 0, 0]
    period = 1.0 / config.switching_frequency_hz
    gain = slope_compensation(config)["modulator_gain_duty_per_v"]
    sampling = 1.0 - s * period / 2.0 + (s * period / np.pi) ** 2
    kr = period * config.current_sense_gain_v_per_a / (2.0 * config.inductance_h)
    current_loop = gain * (config.current_sense_gain_v_per_a * sampling * current - kr * output)
    plant = gain * output / (1.0 + current_loop)
    controller = ((config.pi_kp_v_per_v + config.pi_ki_v_per_v_s / s)
                  / (1.0 + frequency * 1j / config.compensator_pole_hz))
    loop = controller * plant
    return {"frequency_hz": frequency, "duty_to_output": output, "control_to_output": plant,
            "open_loop": loop, "closed_loop": loop / (1.0 + loop)}


def loop_stability(config=BuckConfig(), points=20000):
    """Worst margins over every crossing up to half the switching frequency."""
    frequency = np.logspace(0, np.log10(config.switching_frequency_hz / 2.0), points)
    loop = frequency_response(frequency, config)["open_loop"]
    size = np.log(np.abs(loop))
    phase = np.degrees(np.unwrap(np.angle(loop)))
    phase += 360.0 * np.round((-90.0 - phase[0]) / 360.0)  # an integrator starts near -90 degrees

    def crossings(values):
        k = np.flatnonzero(np.sign(values[:-1]) != np.sign(values[1:]))
        return k, values[k] / (values[k] - values[k + 1])

    k, part = crossings(size)
    gain_crossings = [(float(frequency[i] * (frequency[i + 1] / frequency[i]) ** p),
                       float(180.0 + phase[i] + p * (phase[i + 1] - phase[i]))) for i, p in zip(k, part)]
    k, part = crossings(phase + 180.0)
    phase_crossings = [(float(frequency[i]), float(-20 * np.log10(np.e) * (size[i] + p * (size[i + 1] - size[i]))))
                       for i, p in zip(k, part)]
    worst_gain = min(gain_crossings, key=lambda c: c[1], default=(None, None))
    worst_phase = min(phase_crossings, key=lambda c: c[1], default=(None, float("inf")))
    return {"frequency_hz": frequency, "open_loop": loop, "phase_deg": phase,
            "gain_crossings_hz": [c[0] for c in gain_crossings],
            "gain_crossover_hz": worst_gain[0], "phase_margin_deg": worst_gain[1],
            "phase_crossover_hz": worst_phase[0], "gain_margin_db": worst_phase[1],
            "smallest_distance_to_minus_one": float(np.abs(1.0 + loop).min())}


def averaged_load_step(config=BuckConfig(), step_a=1.0, duration_s=0.005, sample_count=2001):
    """Output change for a sudden extra load current, from the averaged model without sampling."""
    model, gain = linearize(config), slope_compensation(config)["modulator_gain_duty_per_v"]
    sense, pole = config.current_sense_gain_v_per_a, 2 * np.pi * config.compensator_pole_hz
    kr = sense / (2.0 * config.inductance_h * config.switching_frequency_hz)
    c, b = model["C"][0], model["B_duty"][:, 0]
    # States: current, capacitor voltage, controller integral, control voltage.
    a = np.zeros((4, 4))
    a[:2, :2] = model["A"] + gain * np.outer(b, kr * c - sense * np.array([1.0, 0.0]))
    a[:2, 3] = gain * b
    a[2, :2] = -config.pi_ki_v_per_v_s * c
    a[3] = pole * np.r_[-config.pi_kp_v_per_v * c, 1.0, -1.0]
    direct = model["D_load"] * step_a
    drive = np.r_[model["B_load"][:, 0] * step_a + gain * b * kr * direct,
                  -config.pi_ki_v_per_v_s * direct, -pole * config.pi_kp_v_per_v * direct]
    time = np.linspace(0.0, duration_s, sample_count)
    step = expm(np.block([[a, drive[:, None]], [np.zeros((1, 5))]]) * time[1])
    state, output = np.r_[np.zeros(4), 1.0], np.empty(sample_count)
    for k in range(sample_count):
        output[k] = c @ state[:2] + direct
        state = step @ state
    return {"time_s": time, "output_deviation_v": output}


def switching_simulation(config=BuckConfig(), duration_s=0.02, extra_load_a=lambda t: 0.0,
                         reference_v=lambda t: 0.0, substeps=200, maximum_duty=0.95):
    """Simulate every switching cycle; returns one averaged row per cycle.

    The switch turns on at each clock edge and off when sensed current plus the
    added ramp reaches the control voltage. This uses none of the averaged
    model, so it checks it independently. extra_load_a and reference_v are
    changes from the operating point, held through each cycle.
    """
    if not math.isfinite(duration_s) or duration_s <= 0 or substeps < 20:
        raise ValueError("duration must be positive and substeps at least 20")
    model, period = linearize(config), 1.0 / config.switching_frequency_hz
    sense, pole = config.current_sense_gain_v_per_a, 2 * np.pi * config.compensator_pole_hz
    ramp = slope_compensation(config)["artificial_ramp_v_per_s"]
    c, dt = model["C"][0], period / substeps
    kp, ki = config.pi_kp_v_per_v, config.pi_ki_v_per_v_s
    # State: current, capacitor voltage, integral, control voltage, then constants switch, load, reference.
    a = np.zeros((7, 7))
    a[:2, :2], a[:2, 4], a[:2, 5] = model["A"], model["B_duty"][:, 0], model["B_load"][:, 0]
    error = np.r_[-c, 0.0, 0.0, 0.0, -model["D_load"], 1.0]
    a[2] = ki * error
    a[3] = pole * (kp * error + np.eye(7)[2] - np.eye(7)[3])
    advance = expm(a * dt)
    duty, vo, io = config.duty_ratio, config.output_voltage_v, config.load_current_a
    rise = slope_compensation(config)["inductor_rise_slope_a_per_s"]
    valley = io - rise * duty * period / 2.0
    peak_control = sense * (valley + rise * duty * period) + ramp * duty * period
    x = np.array([valley, vo, peak_control, peak_control, 1.0, 0.0, vo])
    cycles = int(round(duration_s / period))
    rows = np.zeros((cycles, 4))
    for n in range(cycles):
        start = n * period
        x[4], x[5], x[6] = 1.0, extra_load_a(start), vo + reference_v(start)
        on_time, total = maximum_duty * period, 0.0
        for j in range(substeps):
            before = x
            x = advance @ x
            if before[4]:
                gap_before = before[3] - sense * before[0] - ramp * j * dt
                gap = x[3] - sense * x[0] - ramp * (j + 1) * dt
                if gap <= 0 or (j + 1) * dt >= on_time:
                    part = min(max(gap_before / (gap_before - gap), 0.0), 1.0) if gap <= 0 else 1.0
                    part = max(min(part, (on_time - j * dt) / dt), 0.0)
                    on_time = (j + part) * dt
                    middle = before + part * (x - before)
                    middle[4] = 0.0
                    left = (1.0 - part) * dt * a
                    x = middle + left @ (middle + 0.5 * left @ middle)
            total += c @ (before[:2] + x[:2]) / 2.0 + model["D_load"] * x[5]
        rows[n] = start + period / 2.0, total / substeps, on_time / period, x[0]
    return {"time_s": rows[:, 0], "output_v": rows[:, 1], "duty": rows[:, 2], "valley_current_a": rows[:, 3]}

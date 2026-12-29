"""Illustrative equivalent-circuit cell with lumped thermal/reaction dynamics."""
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class CellConfig:
    capacity_ah: float = 3.0
    resistance_ohm: float = 0.035
    r_polarization_ohm: float = 0.012
    c_polarization_f: float = 2400.0
    thermal_capacity_j_k: float = 55.0
    thermal_resistance_k_w: float = 3.0
    ambient_c: float = 25.0
    reaction_preexponential_s: float = 2.0e4
    reaction_activation_j_mol: float = 85000.0
    reaction_heat_j: float = 180000.0
    gas_constant_j_mol_k: float = 8.314462618
    max_temp_c: float = 250.0

    def __post_init__(self):
        if not np.all(np.isfinite(list(vars(self).values()))):
            raise ValueError("parameters must be finite")
        if any(value <= 0 for value in (
            self.capacity_ah, self.resistance_ohm, self.r_polarization_ohm,
            self.c_polarization_f, self.thermal_capacity_j_k,
            self.thermal_resistance_k_w, self.reaction_preexponential_s,
            self.reaction_activation_j_mol, self.reaction_heat_j,
            self.gas_constant_j_mol_k, self.max_temp_c,
        )):
            raise ValueError("physical parameters must be positive")
        if self.ambient_c <= -273.15:
            raise ValueError("ambient temperature must exceed absolute zero")


def ocv_v(soc: float) -> float:
    """Piecewise-linear illustrative OCV curve for SOC in [0, 1]."""
    if not 0.0 <= soc <= 1.0:
        raise ValueError("SOC must lie in [0, 1]")
    return float(np.interp(soc, [0, .05, .2, .5, .8, .95, 1],
                           [3.0, 3.25, 3.45, 3.68, 3.9, 4.08, 4.2]))


def simulate(time_s, current_a, config=CellConfig(), initial_soc=0.8,
             initial_temp_c=25.0):
    """Simulate a cell under piecewise-constant current.

    Positive current means discharge; negative current means charge. The input
    arrays define sample times and current held from each sample to the next.
    Integration stops when the cell reaches the temperature limit, empties on
    discharge or fills on charge.
    This model is illustrative and does not provide safety certification.
    """
    time = np.asarray(time_s, dtype=float)
    current = np.asarray(current_a, dtype=float)
    if (time.ndim != 1 or current.shape != time.shape or len(time) < 2
            or not np.all(np.isfinite(time)) or not np.all(np.isfinite(current))
            or np.any(np.diff(time) <= 0)):
        raise ValueError("time/current must be finite, equal-length increasing 1-D arrays")
    if not 0.0 <= initial_soc <= 1.0:
        raise ValueError("initial SOC must lie in [0, 1]")
    if not np.isfinite(initial_temp_c) or initial_temp_c <= -273.15:
        raise ValueError("initial temperature must exceed absolute zero")
    if initial_temp_c >= config.max_temp_c:
        raise ValueError("initial temperature must be below the temperature limit")

    def rhs(t, state):
        soc, v_rc, temp_c, reacted = state
        index = min(np.searchsorted(time, t, side="right") - 1, len(time) - 1)
        amps = float(current[max(index, 0)])
        temp_k = max(temp_c + 273.15, 1.0)
        remaining = max(0.0, 1.0 - reacted)
        reaction_rate = (config.reaction_preexponential_s
                         * np.exp(-config.reaction_activation_j_mol /
                                  (config.gas_constant_j_mol_k * temp_k))
                         * remaining)
        # Lumped ohmic + polarization dissipation and first-order heat loss.
        heat_w = amps**2 * config.resistance_ohm + v_rc**2 / config.r_polarization_ohm
        dtemp = (heat_w + reaction_rate * config.reaction_heat_j
                 - (temp_c - config.ambient_c) / config.thermal_resistance_k_w
                 ) / config.thermal_capacity_j_k
        dsoc = -amps / (config.capacity_ah * 3600.0)
        dv_rc = (amps * config.r_polarization_ohm - v_rc) / (
            config.r_polarization_ohm * config.c_polarization_f)
        return [dsoc, dv_rc, dtemp, reaction_rate]

    def thermal_limit_event(_t, state):
        return config.max_temp_c - state[2]

    # The small margin keeps a full or empty cell at rest from counting as a crossing.
    def empty_event(_t, state):
        return state[0] + 1e-9

    def full_event(_t, state):
        return 1.0 + 1e-9 - state[0]

    events = (thermal_limit_event, empty_event, full_event)
    for event in events:
        event.terminal = True
        event.direction = -1
    solution = solve_ivp(
        rhs, (time[0], time[-1]), [initial_soc, 0.0, initial_temp_c, 0.0],
        t_eval=time, events=events, rtol=1e-7, atol=1e-9,
        max_step=max(float(np.min(np.diff(time))), 1e-4), dense_output=True,
    )
    if not solution.success:
        raise RuntimeError(solution.message)

    output_time = solution.t
    output_state = solution.y
    crossings = [float(times[0]) for times in solution.t_events if len(times)]
    if crossings:
        # Include the exact threshold crossing, even between profile samples.
        crossing_time = min(crossings)
        crossing_state = solution.sol(crossing_time)[:, None]
        if not np.isclose(output_time[-1], crossing_time):
            output_time = np.append(output_time, crossing_time)
            output_state = np.column_stack([output_state, crossing_state])
    soc, polarization, temp_c, reacted = output_state
    soc = np.clip(soc, 0.0, 1.0)      # removes the event margin
    voltage = np.array([ocv_v(float(value)) for value in soc])
    sample_indices = np.clip(np.searchsorted(time, output_time, side="right") - 1,
                             0, len(current) - 1)
    voltage -= current[sample_indices] * config.resistance_ohm + polarization
    status = np.full(output_time.shape, "normal", dtype="U16")
    status[(soc <= 0.0) | (soc >= 1.0)] = "soc_limit"
    status[temp_c >= config.max_temp_c - 1e-6] = "thermal_limit"
    return {
        "time_s": output_time.copy(), "soc": soc.copy(), "voltage_v": voltage,
        "temperature_c": temp_c.copy(),
        "reaction_fraction": np.clip(reacted, 0.0, 1.0), "status": status,
    }

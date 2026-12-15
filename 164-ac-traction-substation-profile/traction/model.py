"""Single-phase traction loads coupled to a three-phase source equivalent."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

PAIR_ENDPOINTS = {"AB": (0, 1), "BC": (1, 2), "CA": (2, 0)}


@dataclass(frozen=True)
class PowerSegment:
    start_s: float
    end_s: float
    power_mw: float  # positive traction, negative regeneration, zero coast

    def validate(self) -> None:
        if not all(math.isfinite(v) for v in (self.start_s, self.end_s, self.power_mw)) or self.start_s < 0 or self.end_s <= self.start_s:
            raise ValueError("power segment must have finite, increasing non-negative times")


@dataclass(frozen=True)
class Train:
    name: str
    initial_position_km: float
    speed_m_s: float
    start_s: float
    power_segments: tuple[PowerSegment, ...]

    def validate(self, duration_s: float, track_length_km: float) -> None:
        if not self.name or not all(math.isfinite(v) for v in (self.initial_position_km, self.speed_m_s, self.start_s)):
            raise ValueError("train fields must be finite and name non-empty")
        if not 0 <= self.initial_position_km <= track_length_km or self.speed_m_s < 0 or not 0 <= self.start_s < duration_s:
            raise ValueError("train must start on the corridor and move forward")
        if not self.power_segments:
            raise ValueError("train needs a power schedule")
        for seg in self.power_segments:
            seg.validate()
        ordered = sorted(self.power_segments, key=lambda x: x.start_s)
        if ordered[0].start_s != 0:
            raise ValueError("train power profile must start at elapsed time zero")
        if not math.isclose(ordered[-1].end_s, duration_s - self.start_s, abs_tol=1e-8):
            raise ValueError("train power schedule must cover the simulation after its start time")
        if any(not math.isclose(a.end_s, b.start_s, abs_tol=1e-8) for a, b in zip(ordered, ordered[1:])):
            raise ValueError("train power segments must be contiguous")


@dataclass(frozen=True)
class Config:
    duration_s: float = 900.0
    dt_s: float = 5.0
    track_length_km: float = 30.0
    substation_positions_km: tuple[float, ...] = (0.0, 15.0, 30.0)
    substation_phase_pairs: tuple[str, ...] = ("AB", "BC", "CA")
    grid_line_voltage_v: float = 110_000.0
    traction_voltage_v: float = 25_000.0
    grid_source_impedance_ohm: complex = 0.08 + 0.80j
    transformer_impedance_ohm_secondary: complex = 0.05 + 0.40j
    catenary_loop_impedance_ohm_per_km: complex = 0.09 + 0.24j
    power_factor: float = 0.95
    max_load_iterations: int = 20
    trains: tuple[Train, ...] = ()

    def validate(self) -> None:
        scalar_pos = (self.duration_s, self.dt_s, self.track_length_km, self.grid_line_voltage_v,
                      self.traction_voltage_v, self.power_factor)
        if not all(math.isfinite(v) and v > 0 for v in scalar_pos):
            raise ValueError("duration, step, length, voltages and power factor must be positive and finite")
        if self.power_factor > 1 or not math.isclose(self.duration_s / self.dt_s,
                                                     round(self.duration_s / self.dt_s), abs_tol=1e-9):
            raise ValueError("power factor <= 1 and duration must be an integer multiple of dt")
        if self.max_load_iterations < 1 or len(self.substation_positions_km) != len(self.substation_phase_pairs):
            raise ValueError("each substation needs one phase pair and at least one load iteration")
        if not self.substation_positions_km or any(not 0 <= x <= self.track_length_km for x in self.substation_positions_km):
            raise ValueError("substations must be placed on the corridor")
        if any(pair not in PAIR_ENDPOINTS for pair in self.substation_phase_pairs):
            raise ValueError("phase pair must be AB, BC, or CA")
        for z in (self.grid_source_impedance_ohm, self.transformer_impedance_ohm_secondary,
                  self.catenary_loop_impedance_ohm_per_km):
            if not (math.isfinite(z.real) and math.isfinite(z.imag) and z.real >= 0):
                raise ValueError("impedances must be finite with non-negative resistance")
        if not self.trains:
            raise ValueError("at least one moving train is required")
        for train in self.trains:
            train.validate(self.duration_s, self.track_length_km)


def phase_currents_from_pair_loads(pair_power_va: dict[str, complex], phase_voltage_v: np.ndarray) -> np.ndarray:
    """Aggregate single-phase loads into three phase currents; each pair current flows a→b."""
    if phase_voltage_v.shape != (3,) or not np.isfinite(phase_voltage_v).all():
        raise ValueError("phase_voltage_v must contain three finite complex phase voltages")
    current = np.zeros(3, dtype=np.complex128)
    for pair, power in pair_power_va.items():
        if pair not in PAIR_ENDPOINTS or not (math.isfinite(power.real) and math.isfinite(power.imag)):
            raise ValueError("pair loads must have a valid phase pair and finite complex power")
        a, b = PAIR_ENDPOINTS[pair]
        vll = phase_voltage_v[a] - phase_voltage_v[b]
        if abs(vll) < 1:
            raise FloatingPointError("phase-pair voltage collapsed")
        iab = np.conjugate(power / vll)
        current[a] += iab
        current[b] -= iab
    return current


def calculate_vuf_pct(phase_voltage_v: np.ndarray) -> float:
    if phase_voltage_v.shape != (3,) or not np.isfinite(phase_voltage_v).all():
        raise ValueError("three finite phase voltages are required")
    a = np.exp(2j * np.pi / 3)
    v1 = (phase_voltage_v[0] + a*phase_voltage_v[1] + a*a*phase_voltage_v[2]) / 3
    v2 = (phase_voltage_v[0] + a*a*phase_voltage_v[1] + a*phase_voltage_v[2]) / 3
    return 100.0 * abs(v2) / max(abs(v1), 1e-12)


def solve_catenary_voltage(source_voltage_v: complex, power_w: float, power_factor: float,
                           path_impedance_ohm: complex, *, max_iterations: int = 100) -> tuple[complex, complex]:
    """Solve V=Vs−ZI for a single-phase constant-PF constant-power load by damped iteration."""
    if abs(source_voltage_v) < 1 or power_factor <= 0 or power_factor > 1 or not math.isfinite(power_w):
        raise ValueError("invalid source voltage, power factor, or load power")
    if abs(power_w) < 1e-9:
        return source_voltage_v, 0j
    q = abs(power_w) * math.tan(math.acos(power_factor))
    apparent = complex(power_w, q)
    v = source_voltage_v
    for _ in range(max_iterations):
        if abs(v) < 0.5 * abs(source_voltage_v):
            raise FloatingPointError("constant-power catenary solve reached a low-voltage condition")
        current = np.conjugate(apparent / v)
        candidate = source_voltage_v - path_impedance_ohm * current
        updated = 0.65*candidate + 0.35*v
        if abs(updated - v) < max(1e-4, abs(source_voltage_v)*1e-10):
            return updated, np.conjugate(apparent / updated)
        v = updated
    raise RuntimeError("catenary constant-power voltage iteration did not converge")


def _segment_power(train: Train, time_s: float) -> float:
    elapsed = time_s - train.start_s
    if elapsed < 0:
        return 0.0
    for seg in train.power_segments:
        if seg.start_s <= elapsed < seg.end_s:
            return seg.power_mw * 1e6
    return 0.0


def _source_phase_voltages(config: Config) -> np.ndarray:
    phase_rms = config.grid_line_voltage_v / math.sqrt(3)
    return phase_rms * np.array([1.0, np.exp(-2j*np.pi/3), np.exp(2j*np.pi/3)])


def run(config: Config) -> dict[str, np.ndarray]:
    config.validate()
    times = np.arange(int(round(config.duration_s/config.dt_s)) + 1) * config.dt_s
    n_t, n_train, n_sub = len(times), len(config.trains), len(config.substation_positions_km)
    source_phases = _source_phase_voltages(config)
    phase_v = np.tile(source_phases, (n_t, 1)).astype(np.complex128)
    phase_i = np.zeros((n_t, 3), dtype=np.complex128)
    vuf = np.zeros(n_t)
    position = np.zeros((n_t, n_train))
    assigned_sub = np.zeros((n_t, n_train), dtype=np.int64)
    train_power = np.zeros((n_t, n_train))
    pantograph_v = np.zeros((n_t, n_train))
    pantograph_sag = np.zeros((n_t, n_train))
    substation_power = np.zeros((n_t, n_sub), dtype=np.complex128)
    sub_positions = np.asarray(config.substation_positions_km)

    for k, t in enumerate(times):
        x = np.array([min(config.track_length_km, tr.initial_position_km +
                          tr.speed_m_s * max(0.0, t - tr.start_s) / 1000.0) for tr in config.trains])
        pos_ids = np.argmin(np.abs(x[:, None] - sub_positions[None, :]), axis=1)
        powers = np.array([_segment_power(tr, t) for tr in config.trains])
        position[k] = x
        assigned_sub[k] = pos_ids
        train_power[k] = powers
        grid = source_phases.copy()
        final_train_v = np.full(n_train, config.traction_voltage_v, dtype=np.float64)
        final_station_s = np.zeros(n_sub, dtype=np.complex128)
        for _ in range(config.max_load_iterations):
            station_s = np.zeros(n_sub, dtype=np.complex128)
            train_v = np.full(n_train, config.traction_voltage_v, dtype=np.float64)
            for ti, tr in enumerate(config.trains):
                si = int(pos_ids[ti])
                pair = config.substation_phase_pairs[si]
                a, b = PAIR_ENDPOINTS[pair]
                primary_ll = abs(grid[a] - grid[b])
                secondary_source = config.traction_voltage_v * primary_ll / config.grid_line_voltage_v
                distance_km = abs(x[ti] - sub_positions[si])
                zpath = config.transformer_impedance_ohm_secondary + config.catenary_loop_impedance_ohm_per_km * distance_km
                vload, iload = solve_catenary_voltage(secondary_source, float(powers[ti]), config.power_factor,
                                                       zpath, max_iterations=100)
                train_v[ti] = abs(vload)
                if abs(powers[ti]) > 0:
                    s_load = complex(powers[ti], abs(powers[ti])*math.tan(math.acos(config.power_factor)))
                    station_s[si] += s_load + abs(iload)**2*zpath
            pair_loads: dict[str, complex] = {}
            for i, pair in enumerate(config.substation_phase_pairs):
                pair_loads[pair] = pair_loads.get(pair, 0j) + station_s[i]
            currents = phase_currents_from_pair_loads(pair_loads, grid)
            new_grid = source_phases - config.grid_source_impedance_ohm * currents
            if np.max(np.abs(new_grid-grid)) < 1e-3:
                grid = new_grid
                final_train_v, final_station_s = train_v, station_s
                break
            grid = 0.5*grid + 0.5*new_grid
            final_train_v, final_station_s = train_v, station_s
        else:
            raise RuntimeError(f"grid coupling did not converge at t={t:g} s")
        # Recompute current from converged traction powers for the PCC phase profile.
        pair_loads: dict[str, complex] = {}
        for i, pair in enumerate(config.substation_phase_pairs):
            pair_loads[pair] = pair_loads.get(pair, 0j) + final_station_s[i]
        currents = phase_currents_from_pair_loads(pair_loads, grid)
        grid = source_phases - config.grid_source_impedance_ohm * currents
        phase_v[k] = grid
        phase_i[k] = currents
        vuf[k] = calculate_vuf_pct(grid)
        substation_power[k] = final_station_s
        pantograph_v[k] = final_train_v
        pantograph_sag[k] = (config.traction_voltage_v - final_train_v) / config.traction_voltage_v * 100.0

    return {"time_s": times, "phase_voltage_v": phase_v, "phase_current_a": phase_i,
            "vuf_pct": vuf, "train_position_km": position, "train_substation_index": assigned_sub,
            "train_power_w": train_power, "pantograph_voltage_v": pantograph_v,
            "pantograph_sag_pct": pantograph_sag, "substation_power_va": substation_power}

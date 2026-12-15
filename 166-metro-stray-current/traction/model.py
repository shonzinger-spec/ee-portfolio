"""Quasi-static DC stray-current model for a synthetic metro depot."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve


@dataclass(frozen=True)
class Segment:
    start_s: float
    end_s: float
    current_a: float


@dataclass(frozen=True)
class Train:
    name: str
    initial_km: float
    speed_m_s: float
    start_s: float
    schedule: tuple[Segment, ...]

    def validate(self, duration_s: float, length_km: float) -> None:
        vals = (self.initial_km, self.speed_m_s, self.start_s)
        if not self.name or not all(math.isfinite(v) for v in vals):
            raise ValueError("train name and motion fields must be finite")
        if not 0 <= self.initial_km <= length_km or not 0 <= self.start_s < duration_s:
            raise ValueError("train must start on the depot track")
        if not self.schedule:
            raise ValueError("train needs a current schedule")
        ordered = sorted(self.schedule, key=lambda seg: seg.start_s)
        if ordered[0].start_s != 0 or not math.isclose(ordered[-1].end_s, duration_s-self.start_s):
            raise ValueError("train schedule must span its active interval")
        for i, seg in enumerate(ordered):
            if not all(math.isfinite(x) for x in (seg.start_s, seg.end_s, seg.current_a)) or seg.end_s <= seg.start_s:
                raise ValueError("schedule segments need finite values and increasing times")
            if i and not math.isclose(ordered[i-1].end_s, seg.start_s):
                raise ValueError("train schedule segments must be contiguous")


@dataclass(frozen=True)
class Config:
    duration_s: float = 300.0
    dt_s: float = 5.0
    length_km: float = 1.0
    nx: int = 41
    soil_ny: int = 11
    soil_width_m: float = 10.0
    soil_resistivity_ohm_m: float = 100.0
    soil_effective_depth_m: float = 2.0
    rail_resistance_ohm_per_km: float = 0.025
    rebar_resistance_ohm_per_km: float = 0.01
    rail_concrete_resistance_ohm_per_cell: float = 300.0
    rebar_soil_resistance_ohm_per_cell: float = 8.0
    rebar_cross_tie_resistance_ohm: float = 0.02
    soil_remote_resistance_ohm_per_node: float = 1800.0
    station_return_resistance_ohm: float = 0.03
    mesh_ground_rod_resistance_ohm: float = 1.5
    train_return_points_km: tuple[float, ...] = (0.0, 1.0)
    trains: tuple[Train, ...] = ()

    def validate(self) -> None:
        positive = (self.duration_s, self.dt_s, self.length_km, self.soil_width_m,
                    self.soil_resistivity_ohm_m, self.soil_effective_depth_m,
                    self.rail_resistance_ohm_per_km, self.rebar_resistance_ohm_per_km,
                    self.rail_concrete_resistance_ohm_per_cell,
                    self.rebar_soil_resistance_ohm_per_cell, self.rebar_cross_tie_resistance_ohm,
                    self.soil_remote_resistance_ohm_per_node, self.station_return_resistance_ohm,
                    self.mesh_ground_rod_resistance_ohm)
        if not all(math.isfinite(v) and v > 0 for v in positive):
            raise ValueError("simulation and resistance parameters must be positive and finite")
        if self.nx < 3 or self.soil_ny < 3 or not math.isclose(self.duration_s/self.dt_s,
                                                               round(self.duration_s/self.dt_s), abs_tol=1e-9):
            raise ValueError("grid dimensions must be >= 3 and duration an integer multiple of dt")
        if not self.train_return_points_km or any(not 0 <= x <= self.length_km for x in self.train_return_points_km):
            raise ValueError("return stations must lie on the depot track")
        if not self.trains:
            raise ValueError("at least one moving train is required")
        for train in self.trains:
            train.validate(self.duration_s, self.length_km)


def _stamp_edge(rows: list[int], cols: list[int], data: list[float], a: int, b: int, resistance: float) -> None:
    g = 1.0 / resistance
    rows.extend((a, b, a, b))
    cols.extend((a, b, b, a))
    data.extend((g, g, -g, -g))


def solve_step(config: Config, time_s: float) -> dict[str, np.ndarray | float]:
    """Solve one DC step; all conductors couple through an explicit soil grid."""
    config.validate()
    nx, ny = config.nx, config.soil_ny
    dx_km = config.length_km / (nx - 1)
    dx_m = dx_km * 1000.0
    dy_m = config.soil_width_m / (ny - 1)
    n_rail = nx
    n_rebar = 2 * nx
    soil_base = n_rail + n_rebar
    n_soil = nx * ny
    n = soil_base + n_soil
    rail_idx = np.arange(nx)
    bar0 = n_rail + np.arange(nx)
    bar1 = n_rail + nx + np.arange(nx)
    soil_idx = lambda ix, iy: soil_base + ix * ny + iy
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []
    rhs = np.zeros(n)

    for i in range(nx - 1):
        _stamp_edge(rows, cols, data, int(rail_idx[i]), int(rail_idx[i+1]), config.rail_resistance_ohm_per_km * dx_km)
        for bar in (bar0, bar1):
            _stamp_edge(rows, cols, data, int(bar[i]), int(bar[i+1]), config.rebar_resistance_ohm_per_km * dx_km)
    for i in range(nx):
        _stamp_edge(rows, cols, data, int(bar0[i]), int(bar1[i]), config.rebar_cross_tie_resistance_ohm)
        # Concrete provides leakage from each running rail to its local steel mesh.
        _stamp_edge(rows, cols, data, int(rail_idx[i]), int(bar0[i]), config.rail_concrete_resistance_ohm_per_cell * 2)
        _stamp_edge(rows, cols, data, int(rail_idx[i]), int(bar1[i]), config.rail_concrete_resistance_ohm_per_cell * 2)
        for bar in (bar0, bar1):
            iy = 0 if bar is bar0 else ny - 1
            _stamp_edge(rows, cols, data, int(bar[i]), soil_idx(i, iy), config.rebar_soil_resistance_ohm_per_cell)
    # Homogeneous 2-D soil slab: finite-volume resistances in the longitudinal and lateral directions.
    for ix in range(nx):
        for iy in range(ny):
            node = soil_idx(ix, iy)
            if ix + 1 < nx:
                resistance = config.soil_resistivity_ohm_m * dx_m / (config.soil_effective_depth_m * dy_m)
                _stamp_edge(rows, cols, data, node, soil_idx(ix+1, iy), resistance)
            if iy + 1 < ny:
                resistance = config.soil_resistivity_ohm_m * dy_m / (config.soil_effective_depth_m * dx_m)
                _stamp_edge(rows, cols, data, node, soil_idx(ix, iy+1), resistance)
            # Reference each soil control volume weakly to remote earth.
            rows.append(node); cols.append(node); data.append(1.0/config.soil_remote_resistance_ohm_per_node)
    for x_km in config.train_return_points_km:
        ix = int(round(x_km / dx_km))
        rows.append(int(rail_idx[ix])); cols.append(int(rail_idx[ix])); data.append(1.0/config.station_return_resistance_ohm)
        for bar in (bar0, bar1):
            rows.append(int(bar[ix])); cols.append(int(bar[ix])); data.append(1.0/config.mesh_ground_rod_resistance_ohm)

    pos_km = []
    active_current = []
    for train in config.trains:
        x = min(config.length_km, max(0.0, train.initial_km + train.speed_m_s * max(0.0, time_s-train.start_s)/1000.0))
        elapsed = time_s - train.start_s
        current = 0.0
        if elapsed >= 0:
            current = next((seg.current_a for seg in train.schedule if seg.start_s <= elapsed < seg.end_s), 0.0)
        ix = int(round(x / dx_km))
        rhs[ix] += current
        pos_km.append(x)
        active_current.append(current)

    matrix = coo_matrix((data, (rows, cols)), shape=(n, n)).tocsr()
    voltage = spsolve(matrix, rhs)
    if not np.isfinite(voltage).all():
        raise FloatingPointError("depot grounding network solve produced non-finite potentials")
    rail_v = voltage[:n_rail]
    rebar_v = np.vstack((voltage[bar0], voltage[bar1])).T
    soil_v = voltage[soil_base:].reshape(nx, ny)
    rail_leak = (rail_v - rebar_v.mean(axis=1)) / config.rail_concrete_resistance_ohm_per_cell
    # Positive outward current from reinforcement into soil is an anodic exposure proxy.
    rebar_to_soil = np.zeros(nx)
    for i in range(nx):
        rebar_to_soil[i] = sum((rebar_v[i, b] - soil_v[i, iy]) / config.rebar_soil_resistance_ohm_per_cell
                               for b, iy in ((0, 0), (1, ny-1)))
    source_a = float(sum(active_current))
    station_return_a = float(sum(rail_v[round(x/dx_km)]/config.station_return_resistance_ohm
                                 for x in config.train_return_points_km))
    leakage_a = float(np.sum(rail_leak))
    return {"rail_voltage_v": rail_v, "rebar_voltage_v": rebar_v,
            "soil_potential_v": soil_v, "rail_leakage_a_per_cell": rail_leak,
            "rebar_to_soil_a_per_cell": rebar_to_soil, "train_position_km": np.asarray(pos_km),
            "train_current_a": np.asarray(active_current), "source_current_a": source_a,
            "station_return_current_a": station_return_a, "total_rail_leakage_a": leakage_a,
            "x_km": np.linspace(0.0, config.length_km, nx),
            "y_m": np.linspace(-config.soil_width_m/2, config.soil_width_m/2, ny)}


def run(config: Config) -> dict[str, np.ndarray]:
    config.validate()
    times = np.arange(int(round(config.duration_s/config.dt_s)) + 1) * config.dt_s
    steps = [solve_step(config, float(t)) for t in times]
    array_keys = ("rail_voltage_v", "rebar_voltage_v", "soil_potential_v", "rail_leakage_a_per_cell",
                  "rebar_to_soil_a_per_cell", "train_position_km", "train_current_a")
    result = {key: np.stack([np.asarray(step[key]) for step in steps]) for key in array_keys}
    result.update({"time_s": times, "x_km": np.asarray(steps[0]["x_km"]), "y_m": np.asarray(steps[0]["y_m"]),
                   "source_current_a": np.array([step["source_current_a"] for step in steps]),
                   "station_return_current_a": np.array([step["station_return_current_a"] for step in steps]),
                   "total_rail_leakage_a": np.array([step["total_rail_leakage_a"] for step in steps])})
    return result

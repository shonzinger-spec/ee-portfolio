"""DC stray current of a metro track: rail, reinforcement and soil as one resistor network.

Everything is given per length or per area, so the answer does not depend on how finely the track is divided.
The running rails are not earthed: what the trains push into them, the substations take out again.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
import json
import math
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu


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

    def position_km(self, time_s: float, length_km: float) -> float:
        """A train that reaches the end of the track stops there."""
        return min(length_km, max(0.0, self.initial_km + self.speed_m_s * max(0.0, time_s - self.start_s) / 1000))

    def current_a(self, time_s: float) -> float:
        elapsed = time_s - self.start_s
        return next((s.current_a for s in self.schedule if s.start_s <= elapsed < s.end_s), 0.0)

    def validate(self, duration_s: float, length_km: float) -> None:
        if not self.name or not all(_number(v) for v in (self.initial_km, self.speed_m_s, self.start_s)):
            raise ValueError("train name and motion fields must be finite")
        if not 0 <= self.initial_km <= length_km or not 0 <= self.start_s < duration_s:
            raise ValueError("train must start on the track and within the simulated time")
        end = 0.0
        for s in self.schedule:
            if not all(_number(v) for v in (s.start_s, s.end_s, s.current_a)) or s.end_s <= s.start_s or not math.isclose(s.start_s, end, abs_tol=1e-9):
                raise ValueError("train schedule must be finite, in order and without gaps")
            end = s.end_s
        if not math.isclose(end, duration_s - self.start_s):
            raise ValueError("train schedule must span its active interval")


@dataclass(frozen=True)
class Config:
    duration_s: float
    dt_s: float
    length_km: float
    trains: tuple[Train, ...]
    substations_km: tuple[float, ...]
    nx: int = 81
    soil_ny: int = 11
    soil_width_m: float = 10.0
    soil_effective_depth_m: float = 2.0
    soil_resistivity_ohm_m: float = 100.0
    soil_remote_earth_ohm_m2: float = 45000.0  # one square metre of the modelled soil to distant earth
    rail_ohm_per_km: float = 0.025  # both running rails together
    rail_insulation_ohm_km: float = 7.5  # one kilometre of track to the reinforcement
    rebar_ohm_per_km: float = 0.01  # each of the two bar groups
    rebar_soil_ohm_km: float = 0.2  # one kilometre of each bar group to the soil
    ground_rod_ohm: float = 1.5  # from each bar group to distant earth, at every substation

    def validate(self) -> None:
        for f in fields(self):
            if f.name not in ("trains", "substations_km", "nx", "soil_ny") and (not _number(getattr(self, f.name)) or getattr(self, f.name) <= 0):
                raise ValueError(f"{f.name} must be a positive number")
        for name in ("nx", "soil_ny"):
            if isinstance(getattr(self, name), bool) or not isinstance(getattr(self, name), int) or getattr(self, name) < 3:
                raise ValueError(f"{name} must be a whole number of at least 3")
        if not math.isclose(self.duration_s / self.dt_s, round(self.duration_s / self.dt_s), abs_tol=1e-9):
            raise ValueError("duration_s must be a multiple of dt_s")
        s = self.substations_km
        if not s or not all(_number(x) and 0 <= x <= self.length_km for x in s) or any(b <= a for a, b in zip(s, s[1:])):
            raise ValueError("substations_km must lie on the track, in order and without repeats")
        if not self.trains or len({t.name for t in self.trains}) != len(self.trains):
            raise ValueError("at least one train is required, each with its own name")
        for train in self.trains:
            train.validate(self.duration_s, self.length_km)


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load(path: str | Path) -> Config:
    raw = json.loads(Path(path).read_text())
    raw["substations_km"] = tuple(raw["substations_km"])
    raw["trains"] = tuple(Train(**{**t, "schedule": tuple(Segment(**s) for s in t["schedule"])}) for t in raw["trains"])
    return Config(**raw)


def substation_shares(x_km: float, substations_km: tuple[float, ...]) -> np.ndarray:
    """A train is fed by the substations on either side, the nearer one giving more; outside them, by the last one."""
    return np.array([np.interp(x_km, substations_km, row) for row in np.eye(len(substations_km))])


class Network:
    """The fixed resistor network, factorised once."""

    def __init__(self, c: Config) -> None:
        c.validate()
        self.config, nx, ny = c, c.nx, c.soil_ny
        self.x_km, self.y_m = np.linspace(0, c.length_km, nx), np.linspace(-c.soil_width_m / 2, c.soil_width_m / 2, ny)
        # Each node stands for the track around it: half as much at the two ends.
        self.cell_m, self.strip_m = _cells(self.x_km * 1000), _cells(self.y_m)
        self.rail, self.bars = np.arange(nx), np.arange(nx, 3 * nx).reshape(2, nx)
        self.soil = np.arange(3 * nx, 3 * nx + nx * ny).reshape(nx, ny)
        self.size = 3 * nx + nx * ny
        self.edges: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        dx, dy, km = self.x_km[1] * 1000, c.soil_width_m / (ny - 1), self.cell_m / 1000
        self._join(self.rail[:-1], self.rail[1:], 1000 / (c.rail_ohm_per_km * dx))
        for bar, side in zip(self.bars, (0, -1)):
            self._join(bar[:-1], bar[1:], 1000 / (c.rebar_ohm_per_km * dx))
            self._join(self.rail, bar, km / (2 * c.rail_insulation_ohm_km))
            self._join(bar, self.soil[:, side], km / c.rebar_soil_ohm_km)
        sheet = c.soil_effective_depth_m / c.soil_resistivity_ohm_m
        self._join(self.soil[:-1], self.soil[1:], sheet * self.strip_m[None, :] / dx)
        self._join(self.soil[:, :-1], self.soil[:, 1:], sheet * self.cell_m[:, None] / dy)
        earth = np.zeros(self.size)
        earth[self.soil] = np.outer(self.cell_m, self.strip_m) / c.soil_remote_earth_ohm_m2
        for x in c.substations_km:
            for bar in self.bars:
                earth[bar] += self.spread(x) / c.ground_rod_ohm
        self.earth = earth
        a, b, g = (np.concatenate(v) for v in zip(*self.edges))
        n = np.arange(self.size)
        matrix = coo_matrix((np.concatenate([g, g, -g, -g, earth]), (np.concatenate([a, b, a, b, n]), np.concatenate([a, b, b, a, n]))))
        self.solver = splu(matrix.tocsc())

    def _join(self, a: np.ndarray, b: np.ndarray, conductance: np.ndarray | float) -> None:
        self.edges.append((a.ravel(), b.ravel(), np.broadcast_to(conductance, a.shape).ravel().astype(float)))

    def spread(self, x_km: float) -> np.ndarray:
        """A point between two nodes, shared between them by distance."""
        where = x_km / self.x_km[1]
        i = min(int(where), len(self.x_km) - 2)
        out = np.zeros(len(self.x_km))
        out[i], out[i + 1] = 1 - (where - i), where - i
        return out


def _cells(x: np.ndarray) -> np.ndarray:
    return np.gradient(x) * np.r_[.5, np.ones(len(x) - 2), .5]


def run(config: Config) -> dict[str, np.ndarray]:
    net = Network(config)
    c, nx = config, config.nx
    t = np.arange(round(c.duration_s / c.dt_s) + 1) * c.dt_s
    position = np.array([[tr.position_km(s, c.length_km) for tr in c.trains] for s in t])
    current = np.array([[tr.current_a(s) for tr in c.trains] for s in t])
    drawn = np.array([sum(i * substation_shares(x, c.substations_km) for x, i in zip(px, pi)) for px, pi in zip(position, current)])
    source = np.zeros((net.size, len(t)))
    for k in range(len(t)):
        source[:nx, k] = sum(i * net.spread(x) for x, i in zip(position[k], current[k])) - sum(i * net.spread(x) for x, i in zip(c.substations_km, drawn[k]))
    v = net.solver.solve(source).T
    rail, bars = v[:, net.rail], np.stack([v[:, b] for b in net.bars], axis=2)
    soil = v[:, net.soil]
    leak = (rail - bars.mean(axis=2)) / (c.rail_insulation_ohm_km * 1000)
    steel = (bars - soil[:, :, [0, -1]]).sum(axis=2) / (c.rebar_soil_ohm_km * 1000)
    return {"time_s": t, "x_km": net.x_km, "y_m": net.y_m, "train_position_km": position, "train_current_a": current,
            "substation_current_a": drawn, "rail_voltage_v": rail, "rebar_voltage_v": bars, "soil_potential_v": soil,
            "rail_leakage_a_per_m": leak, "steel_to_soil_a_per_m": steel, "cell_m": net.cell_m,
            "stray_current_a": np.maximum(leak, 0) @ net.cell_m, "returning_current_a": np.maximum(-leak, 0) @ net.cell_m,
            "rod_current_a": np.array([[net.spread(x) @ b.sum(axis=1) / c.ground_rod_ohm for x in c.substations_km] for b in bars]),
            "earth_current_a": v @ net.earth}


def cases(config: Config) -> dict[str, Config]:
    """The same traffic on a worn track, and with one substation out of service."""
    out = {"as built": config, "insulation ten times worse": replace(config, rail_insulation_ohm_km=config.rail_insulation_ohm_km / 10)}
    if len(config.substations_km) > 1:
        out["last substation off"] = replace(config, substations_km=config.substations_km[:-1])
    return out


def steel_charge(result: dict) -> np.ndarray:
    """Charge in C per metre of track that left the reinforcement into the soil. Current flowing back in does not undo it."""
    out = np.maximum(result["steel_to_soil_a_per_m"], 0)
    return np.trapezoid(out, result["time_s"], axis=0)


def summarise(config: Config, r: dict) -> dict:
    charge, k = steel_charge(r), int(np.argmax(r["stray_current_a"]))
    return {"maximum_rail_potential_v": float(r["rail_voltage_v"].max()), "minimum_rail_potential_v": float(r["rail_voltage_v"].min()),
            "maximum_stray_current_a": float(r["stray_current_a"][k]), "time_of_maximum_s": float(r["time_s"][k]),
            "average_leakage_at_maximum_ma_per_m": float(r["stray_current_a"][k] / config.length_km),
            "largest_local_leakage_ma_per_m": float(1000 * np.abs(r["rail_leakage_a_per_m"]).max()),
            "largest_steel_to_soil_ua_per_m": float(1e6 * r["steel_to_soil_a_per_m"].max()),
            "largest_ground_rod_current_ma": float(1000 * np.abs(r["rod_current_a"]).max()),
            "most_exposed_steel_km": float(r["x_km"][charge.argmax()]), "most_exposed_steel_charge_uc_per_m": float(1e6 * charge.max()),
            "smallest_substation_current_a": float(r["substation_current_a"].min()),
            "largest_imbalance_a": float(np.abs(r["stray_current_a"] - r["returning_current_a"]).max())}

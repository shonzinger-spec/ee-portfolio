"""Frequency-domain lumped PDN model; not a field solver or board extractor."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from scipy.signal import find_peaks


def _number(value: Any, name: str, zero_allowed: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or value == 0 and not zero_allowed:
        raise ValueError(f"{name} must be a {'non-negative' if zero_allowed else 'positive'} number")


@dataclass(frozen=True)
class Capacitor:
    name: str
    capacitance_f: float
    esr_ohm: float
    esl_h: float
    mount_loop_h: float = 0.0
    count: int = 1
    layer: str = "unspecified"

    def __post_init__(self) -> None:
        if not self.name or not self.layer:
            raise ValueError("capacitor name and layer must be non-empty")
        for item in ("capacitance_f", "esr_ohm", "esl_h", "mount_loop_h"):
            _number(getattr(self, item), f"{self.name}: {item}", item in ("esl_h", "mount_loop_h"))
        if isinstance(self.count, bool) or not isinstance(self.count, int) or self.count < 1:
            raise ValueError(f"{self.name}: count must be a whole number of at least 1")


@dataclass(frozen=True)
class Network:
    capacitors: tuple[Capacitor, ...]
    plane_esr_ohm: float
    plane_loop_h: float
    plane_capacitance_f: float
    regulator_ohm: float | None = None  # output resistance and inductance of the voltage regulator; None: left out
    regulator_h: float = 0.0
    f_min_hz: float = 1e3
    f_max_hz: float = 1e9
    points_per_decade: int = 200
    target_impedance_ohm: float | None = None
    peak_prominence_db: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "capacitors", tuple(self.capacitors))
        if not self.capacitors:
            raise ValueError("network needs at least one decoupling capacitor")
        names = [c.name for c in self.capacitors] + ["plane", "regulator"]
        if len(set(names)) != len(names):
            raise ValueError("capacitor names must be unique, and not 'plane' or 'regulator'")
        for item in fields(self)[1:]:
            value = getattr(self, item.name)
            if value is not None or item.name not in ("regulator_ohm", "target_impedance_ohm"):
                _number(value, item.name, item.name in ("plane_loop_h", "regulator_h"))
        if self.f_max_hz <= self.f_min_hz or self.f_max_hz > 1e9:
            raise ValueError("require 0 < f_min < f_max <= 1 GHz")
        if self.points_per_decade < 50:
            raise ValueError("points_per_decade must be at least 50")


def impedance(frequency_hz: np.ndarray, resistance_ohm: float, inductance_h: float, capacitance_f: float = math.inf) -> np.ndarray:
    """Series RLC impedance for positive frequencies. Without a capacitance it is a resistor and an inductor."""
    w = 2 * np.pi * np.asarray(frequency_hz, dtype=float)
    return resistance_ohm + 1j * (w * inductance_h - 1 / (w * capacitance_f))


def branches(network: Network, f: np.ndarray) -> dict[str, np.ndarray]:
    """Impedance of each parallel path."""
    paths = {c.name: impedance(f, c.esr_ohm, c.esl_h + c.mount_loop_h, c.capacitance_f) / c.count for c in network.capacitors}
    paths["plane"] = impedance(f, network.plane_esr_ohm, network.plane_loop_h, network.plane_capacitance_f)
    if network.regulator_ohm is not None:
        paths["regulator"] = impedance(f, network.regulator_ohm, network.regulator_h)
    return paths


def total(network: Network, f: np.ndarray) -> np.ndarray:
    return 1 / sum(1 / z for z in branches(network, np.asarray(f, dtype=float)).values())


def size_at(network: Network, frequency_hz: float) -> float:
    return float(np.abs(total(network, np.ravel(frequency_hz)))[0])


def find_resonance_peaks(network: Network, f: np.ndarray, size: np.ndarray) -> list[dict[str, Any]]:
    """Maxima that rise at least the given number of dB above the higher of the two valleys beside them."""
    db = 20 * np.log10(size)
    places, info = find_peaks(db, prominence=network.peak_prominence_db)
    peaks = []
    for i, height in zip(places, info["prominences"]):
        fine = minimize_scalar(lambda x: -size_at(network, np.exp(x)), bounds=(math.log(f[i - 1]), math.log(f[i + 1])),
                               method="bounded", options={"xatol": 1e-9})
        at, value = math.exp(fine.x), -float(fine.fun)
        # Two paths fight each other here: one acts as an inductor, the other as a capacitor.
        flow = {name: float((1 / z[0]).imag) for name, z in branches(network, np.array([at])).items()}
        peaks.append({"frequency_hz": at, "impedance_ohm": value, "prominence_db": float(height + 20 * math.log10(value / size[i])),
                      "inductive_side": min(flow, key=flow.get), "capacitive_side": max(flow, key=flow.get),
                      "over_target": None if network.target_impedance_ohm is None else value > network.target_impedance_ohm})
    return peaks


def bands_over_target(network: Network, f: np.ndarray, size: np.ndarray, peaks: list[dict]) -> list[dict[str, float]]:
    """Frequency ranges in which the impedance is above the target, with the worst value in each."""
    target = network.target_impedance_ohm
    if target is None:
        return []
    grid = np.unique(np.concatenate([f, [p["frequency_hz"] for p in peaks]]))  # so that no narrow peak is lost between steps
    size = np.abs(total(network, grid))
    over = np.concatenate([[False], size > target, [False]])
    edge = lambda a, b: float(brentq(lambda x: size_at(network, x) - target, float(grid[a]), float(grid[b])))
    result = []
    for start, stop in zip(np.flatnonzero(~over[:-1] & over[1:]), np.flatnonzero(over[:-1] & ~over[1:])):
        worst = start + int(np.argmax(size[start:stop]))
        result.append({"from_hz": float(grid[0]) if start == 0 else edge(start - 1, start), "to_hz": float(grid[-1]) if stop == len(grid) else edge(stop - 1, stop),
                       "worst_ohm": float(size[worst]), "worst_at_hz": float(grid[worst])})
    return result


def analyze(network: Network) -> dict[str, Any]:
    decades = math.log10(network.f_max_hz / network.f_min_hz)
    f = np.geomspace(network.f_min_hz, network.f_max_hz, math.ceil(decades * network.points_per_decade) + 1)
    z = total(network, f)
    peaks = find_resonance_peaks(network, f, np.abs(z))
    return {"frequency_hz": f, "impedance_ohm": np.abs(z), "impedance_complex": z, "branch_impedances": branches(network, f),
            "peaks": peaks, "bands_over_target": bands_over_target(network, f, np.abs(z), peaks)}


def summary(name: str, network: Network, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "claim_boundary": "User-specified lumped values only; not geometry extraction, a distributed plane solver, or sign-off PI/EMI analysis.",
        "sample_count": len(result["frequency_hz"]),
        "peaks": result["peaks"],
        "target_impedance_ohm": network.target_impedance_ohm,
        "bands_over_target": result["bands_over_target"],
        "target_met": None if network.target_impedance_ohm is None else not result["bands_over_target"],
        "network": asdict(network),
    }


def load_network(path: str | Path) -> tuple[str, Network]:
    data = json.loads(Path(path).read_text())
    name = str(data.pop("name"))
    return name, Network(tuple(Capacitor(**c) for c in data.pop("capacitors")), **data)

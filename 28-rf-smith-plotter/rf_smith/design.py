"""Quasi-static microstrip calculation and ideal matching with one or two parts."""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np

C0 = 299_792_458.0
SINGLE_PART_TOLERANCE = 1e-9  # a part this small, compared with the target, is left out


def microstrip_impedance(width_m: float, height_m: float, epsilon_r: float) -> dict[str, float]:
    """Hammerstad and Jensen's quasi-static formulas for zero metal thickness."""
    if not all(math.isfinite(v) and v > 0 for v in (width_m, height_m, epsilon_r)) or epsilon_r < 1:
        raise ValueError("width, substrate height, and relative permittivity must be positive; epsilon_r >= 1")
    u = width_m / height_m
    a = (1 + math.log((u**4 + (u / 52) ** 2) / (u**4 + 0.432)) / 49 + math.log(1 + (u / 18.1) ** 3) / 18.7)
    b = 0.564 * ((epsilon_r - 0.9) / (epsilon_r + 3)) ** 0.053
    eeff = (epsilon_r + 1) / 2 + (epsilon_r - 1) / 2 * (1 + 10 / u) ** (-a * b)
    shape = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / u) ** 0.7528))
    in_air = 59.9585 * math.log(shape / u + math.sqrt(1 + 4 / u**2))
    return {"z0_ohm": in_air / math.sqrt(eeff), "epsilon_eff": eeff, "width_height_ratio": u,
            "phase_velocity_m_s": C0 / math.sqrt(eeff)}


def _series_element(reactance: float, frequency_hz: float) -> dict[str, float | str]:
    omega = 2 * math.pi * frequency_hz
    if reactance > 0:
        return {"type": "inductor", "value_h": reactance / omega}
    return {"type": "capacitor", "value_f": -1 / (omega * reactance)}


def _shunt_element(susceptance: float, frequency_hz: float) -> dict[str, float | str]:
    omega = 2 * math.pi * frequency_hz
    if susceptance > 0:
        return {"type": "capacitor", "value_f": susceptance / omega}
    return {"type": "inductor", "value_h": -1 / (omega * susceptance)}


def part_reactance(part: dict[str, Any], frequency_hz: float) -> float:
    omega = 2 * math.pi * frequency_hz
    return omega * part["value_h"] if part["type"] == "inductor" else -1 / (omega * part["value_f"])


def add_part(impedance, place: str, reactance):
    """Impedance after a series or shunt part."""
    return impedance + 1j * reactance if place == "series" else 1 / (1 / impedance + 1 / (1j * reactance))


def match_load(load_ohm: complex, frequency_hz: float, target_ohm: float = 50.0) -> dict[str, Any]:
    """Every ideal match with at most two parts. Any load with resistance has at least one."""
    if not (math.isfinite(load_ohm.real) and math.isfinite(load_ohm.imag) and load_ohm.real > 0):
        raise ValueError("load impedance must have finite positive real part")
    if not math.isfinite(frequency_hz) or frequency_hz <= 0 or not math.isfinite(target_ohm) or target_ohm <= 0:
        raise ValueError("frequency and target resistance must be positive and finite")
    small = SINGLE_PART_TOLERANCE
    candidates: list[list[tuple[str, float]]] = []  # parts as (place, reactance or susceptance)
    r, x = load_ohm.real, load_ohm.imag
    if r <= target_ohm * (1 + small):
        # Series part first: reach the circle of conductance 1/target, then cancel the susceptance.
        reach = math.sqrt(max(0.0, r * (target_ohm - r)))
        for middle in (-reach, reach):
            candidates.append([("series", middle - x), ("shunt", middle / (r * target_ohm))])
    admittance = 1 / load_ohm
    g, b = admittance.real, admittance.imag
    if g * target_ohm <= 1 + small:
        # Shunt part first: reach resistance = target, then cancel the reactance.
        reach = math.sqrt(max(0.0, g * (1 / target_ohm - g)))
        for middle in (-reach, reach):
            candidates.append([("shunt", middle - b), ("series", middle * target_ohm / g)])
    solutions: dict[tuple, dict[str, Any]] = {}
    for candidate in candidates:
        scale = {"series": 1 / target_ohm, "shunt": target_ohm}
        parts = [(place, value) for place, value in candidate if abs(value) * scale[place] > small]
        solution: dict[str, Any] = {"topology": "_then_".join(place for place, _ in parts) or "direct_match"}
        if len(parts) == 1:
            solution["topology"] += "_only"
        z = complex(load_ohm)
        trajectory = [z]
        for place, value in parts:
            solution[place] = (_series_element if place == "series" else _shunt_element)(value, frequency_hz)
            z = add_part(z, place, part_reactance(solution[place], frequency_hz))
            trajectory.append(z)
        solution["trajectory_ohm"] = [[p.real, p.imag] for p in trajectory]
        solution["final_ohm"] = [z.real, z.imag]
        if abs(z - target_ohm) > 1e-6 * target_ohm:
            raise ArithmeticError("a calculated match does not reach the target")
        solutions.setdefault((solution["topology"], *(f"{value:.9e}" for _, value in parts)), solution)
    ordered = sorted(solutions.values(), key=lambda s: len(s["trajectory_ohm"]))
    return {"load_ohm": [r, x], "target_ohm": target_ohm, "frequency_hz": frequency_hz, "solutions": ordered}


def part_order(solution: dict[str, Any]) -> list[str]:
    return [place for place in solution["topology"].replace("_only", "").split("_then_") if place in ("series", "shunt")]


def reflection_at(solution: dict[str, Any], match: dict[str, Any], frequency_hz, scale: tuple[float, ...] = (1.0, 1.0)):
    """|reflection| at other frequencies, with each part's value multiplied by scale.

    The load is taken as a resistor in series with one inductor or capacitor
    that gives its stated impedance at the design frequency.
    """
    frequency = np.asarray(frequency_hz, dtype=float)
    ratio = frequency / match["frequency_hz"]
    r, x = match["load_ohm"]
    z = r + 1j * (x * ratio if x >= 0 else x / ratio)
    for place, factor in zip(part_order(solution), scale):
        part = dict(solution[place])
        key = "value_h" if part["type"] == "inductor" else "value_f"
        part[key] *= factor
        z = add_part(z, place, part_reactance(part, frequency))
    return np.abs(gamma(z, match["target_ohm"]))


def describe_sensitivity(solution: dict[str, Any], match: dict[str, Any], limit: float = 0.1,
                         tolerance: float = 0.05) -> dict[str, float]:
    """Frequency range with |reflection| below limit, and the worst value when parts are off by tolerance."""
    center = match["frequency_hz"]
    edges = []
    for far in (0.2, 5.0):
        ratios = np.geomspace(1.0, far, 20001)
        above = np.flatnonzero(reflection_at(solution, match, center * ratios) > limit)
        edges.append(float(center * ratios[above[0]]) if above.size else float(center * far))
    worst = max(float(reflection_at(solution, match, center, scale))
                for scale in itertools.product((1 - tolerance, 1 + tolerance), repeat=2))
    return {"reflection_limit": limit, "low_edge_hz": edges[0], "high_edge_hz": edges[1],
            "part_tolerance": tolerance, "worst_reflection_with_tolerance": worst}


def gamma(z_ohm, reference_ohm: float):
    return (z_ohm - reference_ohm) / (z_ohm + reference_ohm)

"""Quasi-static microstrip calculation and ideal two-element L matching."""

from __future__ import annotations

import cmath
import math
from typing import Any

C0 = 299_792_458.0


def microstrip_impedance(width_m: float, height_m: float, epsilon_r: float) -> dict[str, float]:
    """Wheeler narrow/wide-strip quasi-static approximation, zero metal thickness."""
    if not all(math.isfinite(v) and v > 0 for v in (width_m, height_m, epsilon_r)) or epsilon_r < 1:
        raise ValueError("width, substrate height, and relative permittivity must be positive; epsilon_r >= 1")
    u = width_m / height_m
    if u <= 3.3:
        z0 = 60 / math.sqrt(epsilon_r) * math.log(8 / u + u / 4)
    else:
        z0 = 120 * math.pi / (math.sqrt(epsilon_r) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    eeff = (epsilon_r + 1) / 2 + (epsilon_r - 1) / (2 * math.sqrt(1 + 12 / u))
    if u < 1:
        eeff += 0.04 * (1 - u) ** 2
    return {"z0_ohm": z0, "epsilon_eff": eeff, "width_height_ratio": u,
            "phase_velocity_m_s": C0 / math.sqrt(eeff)}


def _parallel(z: complex, susceptance: float) -> complex:
    return 1 / (1 / z + 1j * susceptance)


def _series(z: complex, reactance: float) -> complex:
    return z + 1j * reactance


def _series_element(value: float, frequency_hz: float, kind: str) -> dict[str, float | str]:
    omega = 2 * math.pi * frequency_hz
    if kind == "inductor":
        return {"type": kind, "value_h": value / omega}
    return {"type": kind, "value_f": -1 / (omega * value)}


def _shunt_element(susceptance: float, frequency_hz: float) -> dict[str, float | str]:
    omega = 2 * math.pi * frequency_hz
    if susceptance > 0:
        return {"type": "capacitor", "value_f": susceptance / omega}
    return {"type": "inductor", "value_h": -1 / (omega * susceptance)}


def match_load(load_ohm: complex, frequency_hz: float, target_ohm: float = 50.0) -> dict[str, Any]:
    """Search ideal L networks; return all exact positive-valued solutions."""
    if not (math.isfinite(load_ohm.real) and math.isfinite(load_ohm.imag) and load_ohm.real > 0):
        raise ValueError("load impedance must have finite positive real part")
    if not math.isfinite(frequency_hz) or frequency_hz <= 0 or not math.isfinite(target_ohm) or target_ohm <= 0:
        raise ValueError("frequency and target resistance must be positive and finite")
    r, x = load_ohm.real, load_ohm.imag
    solutions: list[dict[str, Any]] = []
    if abs(load_ohm - target_ohm) < 1e-12:
        solutions.append({"topology": "direct_match", "trajectory_ohm": [[load_ohm.real, load_ohm.imag]],
                          "final_ohm": [target_ohm, 0.0]})
    # Series reactance first, then shunt susceptance at the transformed load.
    if r <= target_ohm:
        for sign in (-1, 1):
            x_prime = sign * math.sqrt(max(0.0, r * (target_ohm - r)))
            xs = x_prime - x
            # With x'^2 = r(Z0 - r), Y_mid = (r - j x') / (r Z0): the shunt must cancel -x'/(r Z0).
            for b in (x_prime / (r * target_ohm),):
                z_mid = _series(load_ohm, xs)
                z_final = _parallel(z_mid, b)
                if xs == 0 or b == 0:
                    continue
                solutions.append({"topology": "series_then_shunt", "series": _series_element(xs, frequency_hz, "inductor" if xs > 0 else "capacitor"),
                                  "shunt": _shunt_element(b, frequency_hz),
                                  "trajectory_ohm": [[z.real, z.imag] for z in (load_ohm, z_mid, z_final)],
                                  "final_ohm": [z_final.real, z_final.imag]})
    # Shunt susceptance first, then series reactance (useful for R > target).
    g = r / (r * r + x * x)
    if g <= 1 / target_ohm:
        yimag = -x / (r * r + x * x)
        bmag = math.sqrt(max(0.0, g / target_ohm - g * g))
        for sign in (-1, 1):
            b = sign * bmag - yimag
            if b == 0:
                continue
            z_mid = _parallel(load_ohm, b)
            xmag = math.sqrt(max(0.0, z_mid.real * (target_ohm - z_mid.real)))
            for sign_x in (-1, 1):
                xs = sign_x * xmag - z_mid.imag
                if xs == 0:
                    continue
                z_final = _series(z_mid, xs)
                solutions.append({"topology": "shunt_then_series", "shunt": _shunt_element(b, frequency_hz),
                                  "series": _series_element(xs, frequency_hz, "inductor" if xs > 0 else "capacitor"),
                                  "trajectory_ohm": [[z.real, z.imag] for z in (load_ohm, z_mid, z_final)],
                                  "final_ohm": [z_final.real, z_final.imag]})
    valid = [s for s in solutions if abs(complex(*s["final_ohm"]) - target_ohm) < 1e-6]
    # Remove duplicate solutions from the branch intersection.
    unique: dict[tuple[str, str, float, float], dict[str, Any]] = {}
    for solution in valid:
        parts = []
        for part in (solution.get("series"), solution.get("shunt")):
            if part:
                val = part.get("value_h", part.get("value_f", 0.0))
                parts.append((part["type"], round(float(val), 15)))
        key = (solution["topology"], *(str(v) for v in parts))
        unique[key] = solution
    return {"status": "feasible" if unique else "infeasible", "load_ohm": [r, x],
            "target_ohm": target_ohm, "frequency_hz": frequency_hz, "solutions": list(unique.values())}


def gamma(z_ohm: complex, reference_ohm: float) -> complex:
    return (z_ohm - reference_ohm) / (z_ohm + reference_ohm)


def smith_coordinates(z_ohm: complex, reference_ohm: float) -> complex:
    return gamma(z_ohm, reference_ohm)


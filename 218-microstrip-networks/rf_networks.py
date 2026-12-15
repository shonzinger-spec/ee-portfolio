"""Closed-form quasi-static microstrip network models (not an EM solver)."""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

C0 = 299_792_458.0
ETA0 = 376.730313668


@dataclass(frozen=True)
class Substrate:
    er: float = 3.48
    height_m: float = 0.508e-3
    zref_ohm: float = 50.0
    def validate(self):
        if self.er < 1 or self.height_m <= 0 or self.zref_ohm <= 0:
            raise ValueError("substrate er >= 1 and positive height/reference impedance required")


def _microstrip_a(u: float) -> float:
    return 1 + math.log((u**4 + (u / 52)**2) / (u**4 + 0.432)) / 49 + math.log(1 + (u / 18.1)**3) / 18.7


def _microstrip_b(er: float) -> float:
    return 0.564 * ((er - 0.9) / (er + 3)) ** 0.053


def single_microstrip(width_over_height: float, er: float) -> tuple[float, float]:
    """Return (Z0 ohm, effective relative permittivity), zero-thickness fit."""
    u = width_over_height
    if u <= 0 or er < 1 or not math.isfinite(u + er):
        raise ValueError("normalized width must be positive and er >= 1")
    eps_eff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-_microstrip_a(u) * _microstrip_b(er))
    f1 = 6 + (2 * math.pi - 6) * math.exp(-(30.666 / u) ** 0.7528)
    z_air = 60 * math.log(f1 / u + math.sqrt(1 + (2 / u) ** 2))
    return z_air / math.sqrt(eps_eff), eps_eff


def coupled_microstrip(width_over_height: float, gap_over_height: float,
                       er: float) -> tuple[float, float, float, float]:
    """Hammerstad-Jensen even/odd Z and eps effective parameters."""
    u, g = width_over_height, gap_over_height
    if not (0.1 <= u <= 10 and g > 0.01 and er > 1):
        raise ValueError("coupled-line fit valid here only for 0.1<=w/h<=10, s/h>0.01, er>1")
    z_single, _ = single_microstrip(u, er)
    z_air = z_single * math.sqrt(single_microstrip(u, er)[1])
    psi = 1 + g / 1.45 + g**2.09 / 3.95
    alpha = 0.5 * math.exp(-g)
    m = 0.2175 + (4.113 + (20.36 / g) ** 6) ** (-0.251) + math.log(g**10 / (1 + (g / 13.8) ** 10)) / 323
    phi_e = 0.8645 * u**0.172 / (psi * (alpha * u**m + (1 - alpha) * u**(-m)))
    a, b = _microstrip_a(u), _microstrip_b(er)
    mu = g * math.exp(-g) + u * (20 + g**2) / (10 + g**2)
    fe = (1 + 10 / mu) ** (-a * b)
    eps_e = (er + 1) / 2 + (er - 1) / 2 * fe
    ze_air = z_air / (1 - z_air * phi_e / ETA0)
    ze = ze_air / math.sqrt(eps_e)

    theta = 1.729 + 1.175 * math.log(1 + 0.627 / (g + 0.327 * g**2.17))
    beta = (0.2306 + math.log(g**10 / (1 + (g / 3.73) ** 10)) / 301.8
            + math.log(1 + 0.646 * g**1.175) / 5.3)
    n = (1 / 17.7 + math.exp(-6.424 - 0.76 * math.log(g) - (g / 0.23) ** 5)) * math.log((10 + 68.3 * g**2) / (1 + 32.5 * g**3.093))
    phi_o = phi_e - theta / psi * math.exp(beta * u**n * math.log(u))
    p = math.exp(-0.745 * g**0.295) / math.cosh(g**0.68)
    q = math.exp(-1.366 - g)
    r = 1 + 0.15 * (1 - math.exp(1 - (er - 1)**2 / 8.2) / (1 + g**-6))
    fo1 = 1 - math.exp(-0.179 * g**0.15 - 0.328 * g**r / math.log(math.e + (g / 7)**2.8))
    fo = fo1 * math.exp(p * math.log(u) + q * math.sin(math.pi * math.log(u) / math.log(10)))
    f_odd = fo * (1 + 10 / u) ** (-a * b)
    eps_o = (er + 1) / 2 + (er - 1) / 2 * f_odd
    zo_air = z_air / (1 - z_air * phi_o / ETA0)
    zo = zo_air / math.sqrt(eps_o)
    if min(ze, zo, eps_e, eps_o) <= 0 or not np.isfinite([ze, zo, eps_e, eps_o]).all():
        raise ValueError("coupled-line equations produced nonphysical parameters")
    return ze, zo, eps_e, eps_o


def _line_s(zc: float, theta: float, zref: float) -> np.ndarray:
    a = d = np.cos(theta)
    b = 1j * zc * np.sin(theta)
    c = 1j * np.sin(theta) / zc
    denom = a + b / zref + c * zref + d
    return np.array([[(a + b / zref - c * zref - d) / denom, 2 / denom],
                     [2 / denom, (-a + b / zref - c * zref + d) / denom]], dtype=complex)


def coupled_line_s(frequency_hz: float, center_hz: float, width_over_height: float,
                   gap_over_height: float, substrate: Substrate, length_factor: float = 1.0) -> np.ndarray:
    """Ideal matched TEM coupled-line S matrix using geometry-derived k and eps.

    Port order is input, through, coupled, isolated. The model deliberately assumes
    equal even/odd phase velocities and ideal terminations; see README limitations.
    """
    ze, zo, eps_e, eps_o = coupled_microstrip(width_over_height, gap_over_height, substrate.er)
    zsys = math.sqrt(ze * zo)
    k = min(0.999999, abs((ze - zo) / (ze + zo)))
    length = C0 / (4 * center_hz * math.sqrt((eps_e + eps_o) / 2)) * length_factor
    theta = 2 * math.pi * frequency_hz * length * math.sqrt((eps_e + eps_o) / 2) / C0
    denominator = math.sqrt(1 - k*k) * math.cos(theta) + 1j * math.sin(theta)
    through = math.sqrt(1 - k*k) / denominator
    coupled = 1j * k * math.sin(theta) / denominator
    # System-impedance mismatch is reported separately in the optimizer score;
    # this canonical TEM S matrix is matched to sqrt(Zeven*Zodd).
    _ = zsys, substrate.zref_ohm
    return np.array([[0, through, coupled, 0],
                     [through, 0, 0, coupled],
                     [coupled, 0, 0, through],
                     [0, coupled, through, 0]], dtype=complex)


def _width_for_z(target_ohm: float, er: float) -> float:
    low, high = 0.05, 15.0
    for _ in range(80):
        mid = (low + high) / 2
        z, _ = single_microstrip(mid, er)
        if z > target_ohm:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def wilkinson_s(frequency_hz: float, center_hz: float, width_over_height: float,
                substrate: Substrate, isolation_ohm: float = 100.0,
                length_factor: float = 1.0) -> np.ndarray:
    """Lossless 3-port Wilkinson Y-network, port 0 input, ports 1/2 outputs."""
    zc, eps_eff = single_microstrip(width_over_height, substrate.er)
    length = C0 / (4 * center_hz * math.sqrt(eps_eff)) * length_factor
    theta = 2 * math.pi * frequency_hz * length * math.sqrt(eps_eff) / C0
    sine = np.sin(theta)
    if abs(sine) < 1e-12:
        raise ValueError("frequency is at a transmission-line singularity")
    y11 = -1j * np.cos(theta) / (zc * sine)
    y12 = 1j / (zc * sine)
    y = np.zeros((3, 3), dtype=complex)
    for output in (1, 2):
        y[0, 0] += y11; y[output, output] += y11
        y[0, output] += y12; y[output, 0] += y12
    conductance = 1 / isolation_ohm
    y[1, 1] += conductance; y[2, 2] += conductance
    y[1, 2] -= conductance; y[2, 1] -= conductance
    identity = np.eye(3, dtype=complex)
    z_y = substrate.zref_ohm * y
    return np.linalg.solve(identity + z_y, identity - z_y)


def optimize_networks(substrate: Substrate = Substrate(), center_hz: float = 2.4e9,
                      points: int = 61) -> dict:
    """Grid-search geometries against center targets, then report band metrics."""
    substrate.validate()
    freqs = np.linspace(0.7 * center_hz, 1.3 * center_hz, points)
    target_k = 10 ** (-10 / 20)
    candidates = []
    for u in np.linspace(0.35, 2.5, 22):
        for g in np.geomspace(0.025, 2.0, 32):
            for lf in (0.96, 1.0, 1.04):
                s = coupled_line_s(center_hz, center_hz, u, g, substrate, lf)
                ze, zo, _, _ = coupled_microstrip(u, g, substrate.er)
                zsys = math.sqrt(ze * zo)
                score = (10 * abs(s[0, 0])**2 + 5 * (abs(s[2, 0]) - target_k)**2
                         + 2 * (abs(s[1, 0]) - math.sqrt(1 - target_k**2))**2
                         + 4 * abs(s[3, 0])**2 + 0.02 * ((zsys / substrate.zref_ohm) - 1)**2)
                candidates.append((float(score), float(u), float(g), float(lf)))
    coupler = min(candidates)
    ce, co, ceps, oeps = coupled_microstrip(coupler[1], coupler[2], substrate.er)

    target_w = _width_for_z(math.sqrt(2) * substrate.zref_ohm, substrate.er)
    div_candidates = []
    for u in target_w * np.linspace(0.88, 1.12, 11):
        for lf in np.linspace(0.94, 1.06, 7):
            for resistor in np.linspace(90, 110, 9):
                s = wilkinson_s(center_hz, center_hz, u, substrate, resistor, lf)
                score = (8 * abs(s[0, 0])**2 + 6 * (abs(s[1, 0]) - 1 / math.sqrt(2))**2
                         + 6 * (abs(s[2, 0]) - 1 / math.sqrt(2))**2 + 5 * abs(s[1, 2])**2
                         + 4 * (abs(s[1, 0]) - abs(s[2, 0]))**2)
                div_candidates.append((float(score), float(u), float(lf), float(resistor)))
    divider = min(div_candidates)

    c_rows, w_rows = [], []
    for f in freqs:
        sc = coupled_line_s(f, center_hz, coupler[1], coupler[2], substrate, coupler[3])
        sw = wilkinson_s(f, center_hz, divider[1], substrate, divider[3], divider[2])
        c_rows.append({"frequency_hz": float(f), "s11_db": None, "through_db": _db(sc[1,0]),
                       "coupled_db": _db(sc[2,0]), "isolated_db": None,
                       "directivity_db": None, "coupling_error_db": _db(sc[2,0]) + 10,
                       "system_impedance_ohm": math.sqrt(ce * co)})
        w_rows.append({"frequency_hz": float(f), "s11_db": _db(sw[0,0]),
                       "output1_db": _db(sw[1,0]), "output2_db": _db(sw[2,0]),
                       "balance_db": _db(sw[1,0]) - _db(sw[2,0]),
                       "isolation_db": _db(sw[1,2])})
    return {"substrate": {"er": substrate.er, "height_m": substrate.height_m,
                          "zref_ohm": substrate.zref_ohm}, "center_hz": center_hz,
            "frequency_hz": freqs, "coupler_design": {"score": coupler[0], "width_over_height": coupler[1],
                "gap_over_height": coupler[2], "length_factor": coupler[3],
                "even_impedance_ohm": ce, "odd_impedance_ohm": co,
                "system_impedance_ohm": math.sqrt(ce * co),
                "even_eps_eff": ceps, "odd_eps_eff": oeps},
            "divider_design": {"score": divider[0], "width_over_height": divider[1],
                "length_factor": divider[2], "isolation_ohm": divider[3]},
            "coupler_rows": c_rows, "divider_rows": w_rows}


def _db(value: complex) -> float:
    return 20 * math.log10(max(abs(value), 1e-15))

"""Frequency-domain WPT model at 85 kHz.

Disclosed simulation values:
  L1 = L2 = 200 uH pads, R1 = R2 = 0.1 ohm winding resistance,
  LF = 50 uH LCC filter inductor, Vdc = 400 V (inverter fundamental
  VS1 = 4/pi * Vdc), load RL = battery reflected resistance.
  M = k * sqrt(L1 L2).

SS topology:  Vs - L1 - C1 - gnd, coupled to L2 - C2 - R2 - RL loop.
  Tuning: C1 = 1/(w^2 L1), C2 = 1/(w^2 L2).
LCC primary + series secondary:
  Vs - LF - nodeA; CAp nodeA-gnd; CF nodeA-nodeB; L1+R1 nodeB-gnd;
  secondary loop L2 - C2 - R2 - RL with mutual jwM.
  Tuning: CF = 1/(w^2 LF), CAp = 1/(w^2 (LF+L1)), C2 = 1/(w^2 L2).
"""

from __future__ import annotations

import numpy as np

F0 = 85e3                    # operating frequency [Hz]
W0 = 2 * np.pi * F0
L1 = 200e-6                  # primary pad inductance [H]
L2 = 200e-6                  # secondary pad inductance [H]
LF = 50e-6                   # LCC filter inductance [H]
R1 = 2.0                     # primary winding + pad loss [ohm]
R2 = 0.5                     # secondary winding + pad loss [ohm]
VDC = 400.0                  # inverter DC bus [V]
VS1 = 4.0 / np.pi * VDC      # fundamental of square-wave output [V]


def mutual(k: float, l1: float = L1, l2: float = L2) -> float:
    return k * np.sqrt(l1 * l2)


def c_ss1(w: float = W0, l1: float = L1) -> float:
    return 1.0 / (w ** 2 * l1)


def c_ss2(w: float = W0, l2: float = L2) -> float:
    return 1.0 / (w ** 2 * l2)


def c_lcc_f(w: float = W0, lf: float = LF) -> float:
    return 1.0 / (w ** 2 * lf)


def c_lcc_p(w: float = W0, lf: float = LF, l1: float = L1) -> float:
    return 1.0 / (w ** 2 * (lf + l1))


def c_lcc2(w: float = W0, l2: float = L2) -> float:
    return 1.0 / (w ** 2 * l2)


def solve_ss(k: float, c1: float, c2: float, rl: float,
             w: float = W0, vs: float = VS1) -> dict:
    """Two-mesh SS solve.  Returns currents, powers, efficiency."""
    m = mutual(k)
    z1 = 1j * w * L1 + 1.0 / (1j * w * c1) + R1
    z2 = 1j * w * L2 + 1.0 / (1j * w * c2) + R2 + rl
    a = np.array([[z1, -1j * w * m], [-1j * w * m, z2]], dtype=complex)
    i1, i2 = np.linalg.solve(a, np.array([vs, 0.0]))
    p_in = float(np.real(vs * np.conj(i1)))
    p_out = float(abs(i2) ** 2 * rl)
    return {"i1": i1, "i2": i2, "p_in": p_in, "p_out": p_out,
            "eff": p_out / p_in if p_in > 0 else 0.0}


def solve_lcc(k: float, cf: float, cp: float, c2: float, rl: float,
              w: float = W0, vs: float = VS1) -> dict:
    """Nodal LCC-primary + series-secondary solve (V1, V2, I2)."""
    m = mutual(k)
    zlf = 1j * w * LF
    zcf = 1.0 / (1j * w * cf)
    zcp = 1.0 / (1j * w * cp)
    zcoil = 1j * w * L1 + R1
    z2 = 1j * w * L2 + 1.0 / (1j * w * c2) + R2 + rl
    # unknowns x = [V1, V2, I2]
    # node1: (vs-V1)/zlf = V1/zcp + (V1-V2)/zcf
    # node2: (V1-V2)/zcf = (V2 - jwM I2)/zcoil
    # sec:   -jwM*(V2 - jwM I2)/zcoil + z2 I2 = 0
    a = np.array([
        [1.0 / zlf + 1.0 / zcp + 1.0 / zcf, -1.0 / zcf, 0.0],
        [-1.0 / zcf, 1.0 / zcf + 1.0 / zcoil, 1j * w * m / zcoil],
        [0.0, -1j * w * m / zcoil, z2 + (w * m) ** 2 / zcoil],
    ], dtype=complex)
    b = np.array([vs / zlf, 0.0, 0.0])
    v1, v2, i2 = np.linalg.solve(a, b)
    i_in = (vs - v1) / zlf
    p_in = float(np.real(vs * np.conj(i_in)))
    p_out = float(abs(i2) ** 2 * rl)
    return {"v1": v1, "v2": v2, "i2": i2, "p_in": p_in, "p_out": p_out,
            "eff": p_out / p_in if p_in > 0 else 0.0}


def sweep_k(topology: str, rl: float, ks=(0.1, 0.2, 0.3, 0.4, 0.5)) -> dict:
    out = {"k": [], "eff": [], "p_out": []}
    for k in ks:
        if topology == "ss":
            r = solve_ss(k, c_ss1(), c_ss2(), rl)
        else:
            r = solve_lcc(k, c_lcc_f(), c_lcc_p(), c_lcc2(), rl)
        out["k"].append(k)
        out["eff"].append(r["eff"])
        out["p_out"].append(r["p_out"])
    return out


def sweep_cap(topology: str, which: str, rl: float, k: float,
              factors=(0.8, 0.9, 1.0, 1.1, 1.2)) -> dict:
    """(eff, p_out) vs tuning cap scaled by `factors` around nominal."""
    out = {"factor": [], "eff": [], "p_out": []}
    for f in factors:
        if topology == "ss":
            c1 = c_ss1() * (f if which == "c1" else 1.0)
            c2 = c_ss2() * (f if which == "c2" else 1.0)
            r = solve_ss(k, c1, c2, rl)
        else:
            cf = c_lcc_f() * (f if which == "cf" else 1.0)
            cp = c_lcc_p() * (f if which == "cp" else 1.0)
            c2 = c_lcc2() * (f if which == "c2" else 1.0)
            r = solve_lcc(k, cf, cp, c2, rl)
        out["factor"].append(f)
        out["eff"].append(r["eff"])
        out["p_out"].append(r["p_out"])
    return out


def eff_ss_analytic(k: float, rl: float, w: float = W0) -> float:
    """SS efficiency at exact secondary resonance:
    eta = (wM)^2 RL / ((R2+RL)^2 (R1 + (wM)^2/(R2+RL)))."""
    m = mutual(k)
    zr = (w * m) ** 2 / (R2 + rl)
    return (w * m) ** 2 * rl / ((R2 + rl) ** 2 * (R1 + zr))

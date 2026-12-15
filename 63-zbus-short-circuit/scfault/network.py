"""Network definition and sequence-network Zbus construction.

Radial one-line (all values disclosed simulation data):
  utility source: 500 MVA short-circuit level, X/R = 15, 480 V
  transformer:    2 MVA, 480 V, uk = 6 %, X/R = 10, Dyn (Z0 = 0.9 Z1)
  cable:          100 m, 185 mm^2 Cu 3-core: R1 = 9.91 mOhm, X1 = 8 mOhm,
                  Z0 = 3 R1 + j 3.5 X1

Buses: 0 = main LV switchboard bus, 1 = PDU bus.
Thevenin source impedance (source + transformer) shunts bus 0 to the
internal EMF; the cable branches bus 0 -> bus 1.  Zbus = inv(Ybus) per
sequence.
"""

from __future__ import annotations

import numpy as np

UN = 480.0            # line-to-line voltage [V]
C_MAX = 1.10          # c-voltage factor, max (LV, far from gen)

NETWORK = {
    "source": {"mva_sc": 500e6, "x_over_r": 15.0},
    "xfmr": {"s_mva": 2.0, "uk": 0.06, "x_over_r": 10.0, "z0_over_z1": 0.9},
    "cable": {"r1": 9.91e-3, "x1": 8.0e-3, "r0_mult": 3.0, "x0_mult": 3.5},
}

BUS_NAMES = ["main_bus", "pdu_bus"]


def bus_names():
    return list(BUS_NAMES)


def _rx_to_z(mag, x_over_r):
    x = mag * x_over_r / np.sqrt(1 + x_over_r ** 2)
    r = mag / np.sqrt(1 + x_over_r ** 2)
    return complex(r, x)


def source_impedance(seq: int) -> complex:
    """Utility source Thevenin impedance per sequence."""
    z1_mag = UN ** 2 / NETWORK["source"]["mva_sc"]
    z = _rx_to_z(z1_mag, NETWORK["source"]["x_over_r"])
    if seq == 0:
        return 3.0 * z          # high zero-sequence source impedance
    return z


def xfmr_impedance(seq: int) -> complex:
    s = NETWORK["xfmr"]["s_mva"] * 1e6
    z1_mag = NETWORK["xfmr"]["uk"] * UN ** 2 / s
    z = _rx_to_z(z1_mag, NETWORK["xfmr"]["x_over_r"])
    if seq == 0:
        return NETWORK["xfmr"]["z0_over_z1"] * z
    return z


def cable_impedance(seq: int) -> complex:
    c = NETWORK["cable"]
    z1 = complex(c["r1"], c["x1"])
    if seq == 0:
        return complex(c["r0_mult"] * c["r1"], c["x0_mult"] * c["x1"])
    return z1


def build_sequence_zbus():
    """Returns dict seq(0,1,2) -> (names, Zbus 2x2 complex)."""
    out = {}
    for seq in (1, 2, 0):
        z_shunt = source_impedance(seq) + xfmr_impedance(seq)
        z_cab = cable_impedance(seq)
        y = np.zeros((2, 2), dtype=complex)
        y[0, 0] = 1.0 / z_shunt + 1.0 / z_cab
        y[1, 1] = 1.0 / z_cab
        y[0, 1] = y[1, 0] = -1.0 / z_cab
        zbus = np.linalg.inv(y)
        out[seq] = (list(BUS_NAMES), zbus)
    return out

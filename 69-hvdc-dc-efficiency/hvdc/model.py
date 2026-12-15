"""Electrical model of the distribution architectures.

All formulas are the disclosed simulation model:

- conductor resistance (DC, two conductors out+return):
      R = 2 * rho * L / A          [ohm], rho = copper 1.72e-8 ohm m,
      L in m, A in m^2
- line loss at bus voltage V and IT load P:
      I = P / V                    [A]
      P_line = I^2 R = 2 (P/V)^2 rho L / A   [W]
- conversion chain: grid AC -> plant DC bus -> server VRM; each stage
  has a disclosed efficiency eta_i; total eta = product.
      P_conv_loss = P * (1/eta_total - 1)   [W]
- annual waste [kWh/yr] = (P_line + P_conv_loss) * 8760 h / 1000
"""

from __future__ import annotations

RHO_CU = 1.72e-8          # copper resistivity [ohm m] at 20 C
HOURS_YEAR = 8760.0

# Disclosed simulated stage efficiencies (textbook-style numbers):
#   plant: grid AC -> bus DC (rectifier + UPS/battery path)
#   vrm:   bus DC -> 12 V at the server (isolated DC-DC)
ARCHITECTURES = {
    "ac_multistage": {          # 415 V AC -> UPS -> PDU -> server PSU 48 V -> VRM
        "bus_v": 48.0,
        "stages": [("ups", 0.94), ("server_psu_48v", 0.90), ("vrm_12v", 0.90)],
    },
    "48vdc": {                   # 480 V AC -> 48 V plant -> 48 V bus -> VRM
        "bus_v": 48.0,
        "stages": [("plant_48v", 0.93), ("vrm_12v", 0.90)],
    },
    "380vdc": {                  # 415 V AC -> 380 V HVDC plant -> 380 V bus -> VRM
        "bus_v": 380.0,
        "stages": [("plant_380v", 0.965), ("vrm_12v", 0.93)],
    },
}


def efficiency_chain(arch: str) -> float:
    """Product of the stage efficiencies (grid AC to 12 V rail)."""
    eta = 1.0
    for _name, e in ARCHITECTURES[arch]["stages"]:
        eta *= e
    return eta


def bus_current(p_it: float, arch: str) -> float:
    """DC bus current [A] delivering IT load p_it [W]."""
    return p_it / ARCHITECTURES[arch]["bus_v"]


def conductor_resistance(length_m: float, area_mm2: float) -> float:
    """Resistance of the out+return pair [ohm]."""
    return 2.0 * RHO_CU * length_m / (area_mm2 * 1e-6)


def line_loss(p_it: float, arch: str, length_m: float,
              area_mm2: float) -> float:
    """Distribution line loss [W] at the bus of `arch`."""
    i = bus_current(p_it, arch)
    return i * i * conductor_resistance(length_m, area_mm2)


def conversion_loss(p_it: float, arch: str) -> float:
    """Loss in the AC-DC conversion chain [W] for IT load p_it [W]."""
    eta = efficiency_chain(arch)
    return p_it * (1.0 / eta - 1.0)


def total_annual_waste(p_it: float, arch: str, length_m: float,
                       area_mm2: float) -> dict:
    """Annual energy waste [kWh/yr] split into line vs conversion."""
    pl = line_loss(p_it, arch, length_m, area_mm2)
    pc = conversion_loss(p_it, arch)
    return {"line_kwh": pl * HOURS_YEAR / 1e3,
            "conv_kwh": pc * HOURS_YEAR / 1e3,
            "total_kwh": (pl + pc) * HOURS_YEAR / 1e3,
            "line_w": pl, "conv_w": pc, "input_w": p_it + pl + pc}


def waste_matrix(p_it_w: list, lengths_m: list, areas_mm2: list,
                 arch: str) -> "tuple":
    """Annual total waste [kWh/yr] matrices: shape (n_load, n_len, n_area)."""
    import numpy as np
    P = np.asarray(p_it_w, dtype=float)
    L = np.asarray(lengths_m, dtype=float)
    A = np.asarray(areas_mm2, dtype=float)
    tot = np.zeros((len(P), len(L), len(A)))
    for i, p in enumerate(P):
        for j, l in enumerate(L):
            for k, a in enumerate(A):
                tot[i, j, k] = total_annual_waste(p, arch, l, a)["total_kwh"]
    return P, L, A, tot

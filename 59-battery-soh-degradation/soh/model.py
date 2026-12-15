"""Semi-empirical battery degradation model (disclosed constants).

Calendar aging (Arrhenius in temperature, power law in cell voltage):
    f_cal [1/day] = A_CAL * exp(-EA_CAL/(R T[K])) * V^GAMMA
Cyclic aging (Ah-throughput with C-rate and depth-of-discharge stress):
    dQ/Q0 = A_CYC * C^ALPHA * DoD^BETA * dAh/Q0
Resistance growth proportional to total fade:
    dR/R0 = K_R * (f_cal + dQ_cyc/Q0)   per day
Superposition assumed: Q(t) = Q0 - Q0*(F_cal(t) + F_cyc(t)).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

R_GAS = 8.314462618          # J/(mol K)

# Disclosed semi-empirical constants (illustrative, tuned so that a
# 25 C / 3.7 V / 0.4 C / 0.6 DoD / 15 Ah-day profile fades ~2.5%/yr):
A_CAL = 2.0e-1               # 1/day pre-factor
EA_CAL = 35.0e3              # J/mol
GAMMA = 4.0                  # voltage exponent
A_CYC = 1.06e-3              # per (Ah/Q0) at C=DoD=1
ALPHA = 1.2                  # C-rate exponent
BETA = 1.5                   # DoD exponent
K_R = 1.5                    # R grows K_R x faster than Q fades


@dataclass
class Params:
    q0_ah: float = 60.0            # cell capacity [Ah]
    pack_v: float = 400.0          # pack voltage [V]
    years: int = 10
    days_per_year: int = 365
    km_per_day: float = 40.0
    kwh_per_km: float = 0.15
    t_c: float = 25.0              # average storage temperature [C]
    v_cell: float = 3.7            # average cell voltage [V]
    dod: float = 0.6               # depth of discharge per cycle
    c_rate: float = 0.4            # mean C-rate
    eol_soh: float = 0.80          # end-of-life threshold

    @property
    def t_k(self) -> float:
        return self.t_c + 273.15

    def ah_per_day(self) -> float:
        e_kwh = self.km_per_day * self.kwh_per_km
        return e_kwh * 1000.0 / self.pack_v


def calendar_rate_per_day(p: Params) -> float:
    return A_CAL * math.exp(-EA_CAL / (R_GAS * p.t_k)) * p.v_cell ** GAMMA


def cyclic_rate_per_ah(p: Params) -> float:
    """Fade fraction of Q0 per Ah throughput."""
    return A_CYC * p.c_rate ** ALPHA * p.dod ** BETA


def simulate(p: Params):
    """Daily integration.  Returns dict of per-day arrays plus scalars."""
    n_days = p.years * p.days_per_year
    ah_day = p.ah_per_day()
    f_cal = calendar_rate_per_day(p)
    f_cyc_ah = cyclic_rate_per_ah(p)
    days = np.arange(n_days)
    f_cyc = f_cyc_ah * ah_day / p.q0_ah            # per day
    fade = np.cumsum(np.full(n_days, f_cal + f_cyc))
    soh = 1.0 - fade
    r_rel = 1.0 + K_R * fade
    ah_cum = ah_day * (days + 1)
    return {"days": days, "years": days / p.days_per_year,
            "soh": soh, "r_rel": r_rel, "ah_cum": ah_cum,
            "f_cal": f_cal, "f_cyc_ah": f_cyc_ah, "ah_day": ah_day}


def calendar_fade_analytic(p: Params, n_days: int | None = None) -> float:
    n = p.years * p.days_per_year if n_days is None else n_days
    return calendar_rate_per_day(p) * n


def cyclic_fade_analytic(p: Params, ah_total: float) -> float:
    return cyclic_rate_per_ah(p) * ah_total / p.q0_ah


def arrhenius_ratio(t1_c: float, t2_c: float, ea: float = EA_CAL) -> float:
    """Rate(T2)/Rate(T1) for Arrhenius with activation energy ea."""
    return math.exp(-ea / R_GAS * (1.0 / (t2_c + 273.15)
                                    - 1.0 / (t1_c + 273.15)))


def years_to_eol(p: Params) -> float:
    s = simulate(p)
    idx = np.argmax(s["soh"] <= p.eol_soh)
    if s["soh"][-1] > p.eol_soh:
        return math.inf
    return float(s["years"][idx])

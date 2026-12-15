"""soh - multi-year EV battery State-of-Health degradation tracker.

Semi-empirical fade model (all constants disclosed in model.py):
  calendar aging per day:  f_cal = A_cal * exp(-Ea_cal/(R T)) * V^gamma
  cyclic aging per Ah:     dQ/Q0 = A_cyc * C^alpha * DoD^beta * dAh/Q0
  resistance growth:       dR/R0 = K_R * (f_cal + cyclic fade per day)
Superposition: total fade = calendar + cyclic.  SoH = Q/Q0.

Simulated textbook-style semi-empirical model - no real EV fleet data,
no battery warranty claim.
"""

from .model import (Params, R_GAS, simulate, calendar_fade_analytic,
                    cyclic_fade_analytic, arrhenius_ratio, years_to_eol)

__all__ = ["Params", "R_GAS", "simulate", "calendar_fade_analytic",
           "cyclic_fade_analytic", "arrhenius_ratio", "years_to_eol"]

"""coupler - microstrip parallel-line directional coupler S-parameters.

Even/odd-mode analysis of a quarter-wave backward coupler on a
dispersive microstrip line, swept over GHz frequencies.  Simulated,
textbook formulas (Hammerstad quasi-static + simplified dispersion).
"""

from .microstrip import eps_eff, eps_eff_f, z0_microstrip
from .coupler import Coupler, s_params

__all__ = ["Coupler", "eps_eff", "eps_eff_f", "s_params",
           "z0_microstrip"]

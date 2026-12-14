"""coax - distributed-parameter coax cable model with skin effect.

Telegrapher's equations with frequency-dependent per-unit-length
parameters; transient pulses propagated in the frequency domain.
Simulated RG-58-like geometry, textbook formulas, no measured data.
"""

from .skin import (R_dc_per_m, conductor_R_per_m, skin_depth,
                   surface_resistance)
from .line import Cable, alpha_db_per_m, gamma, z0
from .pulse import gaussian_pulse, propagate, rise_time_10_90

__all__ = ["Cable", "R_dc_per_m", "alpha_db_per_m", "conductor_R_per_m",
           "gamma", "gaussian_pulse", "propagate", "rise_time_10_90",
           "skin_depth", "surface_resistance", "z0"]

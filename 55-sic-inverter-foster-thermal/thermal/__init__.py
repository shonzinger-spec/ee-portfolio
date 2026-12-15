"""thermal - SiC traction inverter Foster-network junction temperature.

Aggressive acceleration profile -> phase current -> per-switch
conduction loss (T-dependent Vce/Rds(on)) + switching loss
(f_sw * Vdc * I * k_sw(T)); multi-stage lumped Foster RC network
solved exactly per timestep with a matrix exponential (ZOH update).
Disclosed textbook-style model - no SiC module datasheet, no vehicle,
no thermal-design claim.
"""

from .model import (Params, acceleration_profile, phase_current,
                    v_ce, r_ds_on, p_cond, p_sw, p_module, foster_matrices,
                    step_response_exact, simulate_profile)

__all__ = ["Params", "acceleration_profile", "phase_current", "v_ce",
           "r_ds_on", "p_cond", "p_sw", "p_module", "foster_matrices",
           "step_response_exact", "simulate_profile"]

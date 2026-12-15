"""droop - masterless droop load-sharing of parallel server-blade PSUs.

Averaged-model simulation: each of N hot-swappable DC-DC converters on
a shared midplane bus is an output inductor L behind a commanded source

    V_cmd_i = V0 - m * I_i          (proportional droop, per-converter
                                     firmware, no central master)

with a small series output resistance R_o_i (unit-to-unit spread).  Bus:

    L dI_i/dt   = V_cmd_i - R_o_i I_i - V_bus
    C dV_bus/dt = sum_i I_i - I_load(t)

RK4 integrated, deterministic.  Simulated textbook model - no PSU or
blade enclosure hardware, no load-sharing performance claim.
"""

from .model import (Params, simulate, steady_state, load_profile)

__all__ = ["Params", "simulate", "steady_state", "load_profile"]

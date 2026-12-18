"""bal - EV battery pack active cell balancing (100S string).

Switched-capacitor/flyback-style active balancing abstracted as a
matrix-switch state machine: every iteration it connects the
highest-voltage cell to the lowest-voltage cell and moves charge
dq = alpha * C_cell * (V_hi - V_lo) from hi to lo at efficiency eta
(flyback energy transfer).  Passive bleed balancing (dissipate the
hi cell) provided for comparison.  Disclosed simulated cells - no
battery hardware, no pack/BMS product claim.
"""

from .model import (Params, initial_voltages, step_active, step_passive,
                    run_active, run_passive, pack_energy, iterations_to)

__all__ = ["Params", "initial_voltages", "step_active", "step_passive",
           "run_active", "run_passive", "pack_energy", "iterations_to"]

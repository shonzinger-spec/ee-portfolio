"""foc - PMSM field-oriented control simulator.

Time-domain RK4 integration of stator current + rotor dynamics under
closed-loop FOC: Clarke/Park transforms, decoupled d/q PI current
regulators with clamping anti-windup, speed PI outer loop, and SVPWM
(average inverter model with voltage-circle clamp).  Disclosed
textbook machine parameters - no motor hardware, no drive claim.
"""

from .model import (Params, clarke, inverse_clarke, park, inverse_park,
                    svpwm_duties, pi_step, rk4_step, electrical_rhs,
                    mechanical_rhs, torque_em, simulate)

__all__ = ["Params", "clarke", "inverse_clarke", "park", "inverse_park",
           "svpwm_duties", "pi_step", "rk4_step", "electrical_rhs",
           "mechanical_rhs", "torque_em", "simulate"]

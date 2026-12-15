"""tvc - rocket engine gimbal (TVC) state-space plant + LQR synthesis.

8-state model: pitch angle/rate, one fuel-slosh mode, one aero-structural
flex mode, and the gimbal actuator (2nd-order servo).  LQR via the
continuous algebraic Riccati equation with output-feedback tracking
(feedforward N) under a deterministic wind-shear disturbance.
Simulated textbook model - no vehicle, no flight data.
"""

from .plant import (N_STATES, build_plant, gust, simulate)
from .lqr import care_residual, lqr_gain, tracking_feedforward

__all__ = ["N_STATES", "build_plant", "gust", "simulate", "care_residual",
           "lqr_gain", "tracking_feedforward"]

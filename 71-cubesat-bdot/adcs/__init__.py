"""adcs - CubeSat B-dot magnetic detumbler (LEO ADCS simulation).

Circular LEO orbit, tilted-dipole geomagnetic field in ECI, rigid-body
attitude dynamics with quaternion integration, simulated magnetometer
sampling, and the classic cross-product B-dot law driving magnetorquer
rods.  Simulated textbook physics - no satellite, no flight data.
"""

from .orbit import (MU_EARTH, R_EARTH, dipole_field_eci, orbit_state)
from .dynamics import (I_BODY, quat_normalize, quat_to_dcm, rk4_step,
                       torque)
from .bdot import BdotController

__all__ = ["BdotController", "I_BODY", "MU_EARTH", "R_EARTH",
           "dipole_field_eci", "orbit_state", "quat_normalize",
           "quat_to_dcm", "rk4_step", "torque"]

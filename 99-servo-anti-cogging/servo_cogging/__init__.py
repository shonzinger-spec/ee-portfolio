"""Servo motor anti-cogging feed-forward calibration (project 99).

A synthetic study of a high-precision industrial brushless servo drive:

- ``plant``       mechanical model: position-dependent cogging torque
                  harmonics, viscous + Coulomb friction, load inertia,
                  quantizing absolute encoder, RK4 integration.
- ``drive``       digital velocity servo: PI law with anti-windup and
                  torque saturation, encoder-derived velocity feedback,
                  optional feed-forward torque from a compensation map.
- ``calibrate``   the calibration cycle: slow constant-speed drags in both
                  directions, per-angle-bin torque averaging, Coulomb/viscous
                  cancellation by direction reversal, compensation map build.
- ``feedforward`` the runtime lookup: periodic linear interpolation over the
                  map with encoder-count indexing and wraparound continuity.
- ``profiles``    reference motion profiles (steady sweep, trapezoidal move).
- ``metrics``     ripple statistics and angle-harmonic spectra.

Everything is simulation: no motor, drive, encoder or transducer exists here
and nothing is a claim about any real product.
"""

from .plant import (PlantConfig, MechanicalPlant, cogging_torque,
                    cogging_potential, friction_torque, dissipated_power,
                    encode_angle)
from .drive import DriveConfig, VelocityServo
from .calibrate import CalibrationConfig, CalibrationResult, run_calibration
from .feedforward import CompensationMap, interpolate_map, interpolate_scalar
from .profiles import steady_sweep, trapezoid_velocity
from .metrics import ac_rms, fold_and_bin, angle_harmonics, reduction_factor

__version__ = "1.0.0"

__all__ = [
    "PlantConfig",
    "MechanicalPlant",
    "cogging_torque",
    "cogging_potential",
    "friction_torque",
    "dissipated_power",
    "encode_angle",
    "DriveConfig",
    "VelocityServo",
    "CalibrationConfig",
    "CalibrationResult",
    "run_calibration",
    "CompensationMap",
    "interpolate_map",
    "interpolate_scalar",
    "steady_sweep",
    "trapezoid_velocity",
    "ac_rms",
    "fold_and_bin",
    "angle_harmonics",
    "reduction_factor",
    "__version__",
]

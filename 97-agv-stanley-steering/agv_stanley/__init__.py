"""AGV path tracking with Stanley steering (project 97).

A synthetic study of an autonomous guided vehicle following a pre-mapped
spline path through a warehouse:

- ``path``      waypoints -> cubic spline -> arc-length resampled table with
                tangents and curvature; fast nearest-point search with
                lap-aware wraparound.
- ``vehicle``   kinematic bicycle (rear-axle reference) with a first-order
                drive lag, steering rate and angle limits, and steering lag.
- ``stanley``   the Stanley steering law: delta = psi_e + atan2(k*e_ct, v + k_soft)
                with heading wraparound, front-axle cross-track, gain and
                softening-speed configuration.
- ``simulate``  closed-loop scenarios: offset starts, full circuit, cross-track
                kick, low-speed creep.

Everything is simulation: no vehicle, warehouse or safety system exists here
and nothing is a claim about any real product.
"""

from .path import PathConfig, WarehousePath, build_warehouse_path
from .vehicle import VehicleConfig, KinematicBicycle
from .stanley import StanleyConfig, StanleyController
from .simulate import run_circuit, run_offset_start, run_kick

__version__ = "1.0.0"

__all__ = [
    "PathConfig",
    "WarehousePath",
    "build_warehouse_path",
    "VehicleConfig",
    "KinematicBicycle",
    "StanleyConfig",
    "StanleyController",
    "run_circuit",
    "run_offset_start",
    "run_kick",
    "__version__",
]
